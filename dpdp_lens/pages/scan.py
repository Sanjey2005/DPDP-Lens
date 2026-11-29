"""Reads the pages that matter, within the page budget, and turns them into facts.

Order, because the 8 loads are shared with the consent visits: the privacy notice, a form
page, an Indian-language version of the notice, the HTTP-to-HTTPS probe, then the contact
and login pages. A page that could not be read is recorded in ``page.skipped``, and any
fact that depended on it stays None ("could not tell"), never "found none".

Docs: docs/how-it-works/pages-forms-transport.md.
"""

import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from dpdp_lens.collect.collector import Collector, Refused, Stop, scrub_url
from dpdp_lens.facts import (
    Contact,
    Cookie,
    EvidenceRef,
    Form,
    Link,
    PageFacts,
    Skipped,
    TransportFacts,
)
from dpdp_lens.pages import match
from dpdp_lens.policy.patterns import analyse
from dpdp_lens.policy.text import clean, language

DOM_SCRIPT = Path(__file__).with_name("dom.js").read_text("utf-8")
MAX_POLICY_TRIES = 2  # the second one only if the first link is dead
MAX_INDIAN_TRIES = 2
MAX_LINKS = 5
NOT_A_POLICY = "policy link found but page is not a policy"
# A phone number or an email address: what makes a mention of an officer a "contact".
REACHABLE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+|\+?\d[\d ()-]{8,}\d")
RUNTIME = [EvidenceRef(file="runtime.json")]


@dataclass
class Page:
    url: str  # where the browser ended up
    dom: dict
    text: str | None  # cleaned page text, exactly as saved
    text_file: str | None
    refs: list[EvidenceRef]


def scan(url, out, *, reserve=0, **options):
    """One scan: the home page, then the pages that matter. Writes the scan folder."""
    with Collector(url, out, **options) as collector:
        read_pages(collector, collector.visit(url), reserve=reserve)


def read_pages(collector, home, *, reserve=0):
    """Add the page, transport and policy facts to ``collector``.

    ``home`` is the home page visit. ``reserve`` page loads are left unused for the caller.
    Nothing is added if the home page did not load: every check is then "cannot determine".
    """
    if collector.status != "ok" or home is None or not _loaded(home):
        return
    collector.reserved = reserve
    try:
        _Reader(collector, home).run()
    finally:
        collector.reserved = 0


def _loaded(visit) -> bool:
    return bool(visit.snapshots) and visit.hops[-1]["status"] < 400


def _key(url: str) -> str:
    return url.split("#")[0].rstrip("/") if "#/" not in url else url.rstrip("/")


class _Reader:
    def __init__(self, collector, home):
        self.c, self.home = collector, home
        self.pages: list[Page] = []
        self.skipped: list[Skipped] = []
        self.opened: set[str] = set()
        self.snapshots = list(home.snapshots)

    # --- loading ---

    def skip(self, url, kind, reason):
        self.skipped.append(
            Skipped(url=scrub_url(url), kind=kind, reason=reason, evidence=RUNTIME)
        )

    def load(self, url, label, follow=True):
        """One visit through the collector. Returns (visit or None, why it did not show)."""
        if self.c.stopped:
            return None, f"scan ended: {self.c.status}"
        before = len(self.c.actions)
        visit = self.c.visit(url, label=label, follow=follow)
        why = [a.get("reason") for a in self.c.actions[before:] if a["action"] in ("refused", "download refused")]  # fmt: skip
        if self.c.stopped:
            return visit, f"scan ended: {self.c.status}"
        if visit is None or not visit.snapshots:
            notes = visit.notes if visit else []
            return visit, (why or notes or ["the page did not load"])[-1]
        return visit, None

    def open(self, url, kind) -> tuple[Page | None, int | None]:
        """Read one more page. Returns (page, HTTP status); a skipped page is recorded."""
        self.opened.add(_key(url))
        if urlsplit(url).path.lower().endswith(".pdf"):
            self.skip(url, kind, "a PDF: found, not read")
            return None, None
        visit, why = self.load(url, f"page:{kind}")
        status = visit.hops[-1]["status"] if visit and visit.hops else None
        page = None
        if why:
            if visit and any(e["event"] == "download refused" for e in visit.events):
                why = f"not an HTML page ({why}): found, not read"
            self.skip(url, kind, why)
        elif status >= 400:
            self.skip(url, kind, f"the server answered {status}")
        else:
            self.snapshots += visit.snapshots
            page = self.read(visit)
            if page is None:
                self.skip(url, kind, "the page could not be read")
            else:
                self.pages.append(page)
        if visit:
            visit.close()
        return page, status

    def read(self, visit) -> Page | None:
        dom = visit.read(DOM_SCRIPT)
        if dom is None:
            return None
        shot = visit.snapshots[0]
        refs = [EvidenceRef(file=f) for f in (shot.get("html"), shot.get("screenshot")) if f]  # fmt: skip
        text = name = None
        if shot.get("html"):
            raw = (self.c.out / shot["html"]).read_text("utf-8")
            text = clean(raw)
            try:
                name = self.c.evidence.put(text.encode("utf-8"), "txt")
            except Refused:
                text = None
            except Stop as stop:
                self.c.end(stop.status, stop.detail)
                text = None
        return Page(visit.page.url, dom, text, name, refs or RUNTIME)

    # --- the plan ---

    def run(self):
        home = self.read(self.home)
        if home is None:
            return
        self.pages.append(home)
        self.opened.add(_key(home.url))

        links, policy = self.find_policy(home)
        others = {
            kind: match.page_candidate(kind, home.dom["links"], home.url)
            for kind in match.PAGES
        }
        form_kind = next((k for k, link in others.items() if link), None)
        form_page = None
        if form_kind:
            form_page = self.follow(others.pop(form_kind), form_kind)
        languages = self.find_languages(policy, home)
        enforced = self.https_enforced()
        for kind, link in others.items():
            if link:
                self.follow(link, kind)
        # The form page we planned for was not read: "found none" would be a guess.
        unread = form_kind is not None and form_page is None
        self.finish(home, links, policy, languages, enforced, unread)

    def follow(self, link, kind) -> Page | None:
        url = link["url"]
        if _key(url) in self.opened:
            done = [p for p in self.pages if _key(p.url) == _key(url)]
            return done[0] if done else None
        return self.open(url, kind)[0]

    def find_policy(self, home: Page):
        """(links to list as ``privacy_links`` or None, the notice page if it was read)."""
        candidates = match.privacy_candidates(home.dom["links"], home.url)
        dead, wrong, tried, policy = [], [], [], None
        for link in candidates[:MAX_POLICY_TRIES]:
            tried.append(link)
            policy, status = self.open(link["url"], "policy")
            if policy and _key(policy.url) == _key(home.url):
                self.pages.remove(policy)
                self.skip(link["url"], "policy", "led back to the home page: not read")
                policy = None
            elif (
                policy
                and policy.text is not None
                and not match.is_policy_page(
                    policy.dom["title"], policy.dom["heading"], policy.text
                )
            ):
                # Patterns mode on a news story gives "fail"s it has no proof for.
                self.skip(link["url"], "policy", NOT_A_POLICY)
                wrong.append(link)
                policy = None
                continue
            if policy or status not in (404, 410):
                break
            dead.append(link)
        live = [link for link in candidates if link not in dead + wrong]
        if wrong and all(x in dead + wrong for x in tried):
            found = None  # links that say "privacy" but lead elsewhere: cannot tell
        elif live:
            found = [
                Link(url=scrub_url(x["url"]), text=x["text"], evidence=home.refs)
                for x in live[:MAX_LINKS]
            ]
        elif candidates:
            found = []  # every notice link leads nowhere
        else:
            found = None if match.script_privacy_control(home.dom["links"]) else []
        return found, policy

    def find_languages(self, policy: Page | None, home: Page):
        """(all notice languages, Indian ones, evidence); the lists are None if unsure."""
        if policy is None or not policy.text:
            return None, None, []
        found, unsure = {}, False
        evidence = [EvidenceRef(file=policy.text_file)]
        main = language(policy.text)
        if main == "en":
            found["en"] = None
        elif main and main.startswith("und-") and main != "und-Latn":
            declared = match.code(policy.dom["lang"])
            found[declared if declared in match.INDIAN else main] = None
        elif main != "und-Latn":  # empty, or too little to tell
            return None, None, []

        # (url, declared language, is a head "alternate" of the notice itself)
        candidates = [
            (a["url"], match.code(a["hreflang"]), True)
            for a in policy.dom["alternates"]
        ]
        for link in policy.dom["links"]:
            declared = match.code(link["hreflang"] or link["lang"])
            if link["tag"] == "a" and (
                declared in match.INDIAN or match.LANGUAGE_NAMES.search(link["text"])
            ):
                candidates.append((link["url"], declared, False))
        candidates += [
            (link["url"], match.code(link["hreflang"] or link["lang"]), False)
            for link in match.privacy_candidates(home.dom["links"], home.url)
            if not link["text"].isascii()
        ]
        seen, tries = {_key(policy.url), _key(home.url)}, 0
        for url, declared, alternate in candidates:
            if alternate and declared not in match.INDIAN:
                continue
            if not alternate and not match.same_site(url, policy.url):
                continue
            if _key(url) in seen or not match.web(url) or tries == MAX_INDIAN_TRIES:
                continue
            seen.add(_key(url))
            tries += 1
            page, status = self.open(url, "indian_notice")
            if page is None or not page.text:
                unsure |= status not in (404, 410)
                continue
            script = language(page.text) or ""
            about = (
                f"{page.dom['title']} {page.dom['heading']} {urlsplit(page.url).path}"
            )
            if (
                script.startswith("und-")
                and script != "und-Latn"
                and (alternate or match.PRIVACY_WORDS.search(about))
            ):
                actual = match.code(page.dom["lang"])
                best = next(
                    (c for c in (declared, actual) if c in match.INDIAN), script
                )
                found[best] = None
                evidence.append(EvidenceRef(file=page.text_file))
        indian = [c for c in found if c != "en"]
        if not indian:
            # A language menu we cannot follow may hold the version we did not see.
            menu = any(match.LANGUAGE_NAMES.search(c) for c in policy.dom["choices"])
            followed = any(
                match.LANGUAGE_NAMES.search(x["text"]) and match.web(x["url"])
                for x in policy.dom["links"]
            )
            if unsure or (menu and not followed):
                return (list(found) or None), None, evidence
        return list(found), indian, evidence

    def https_enforced(self) -> bool | None:
        """Does plain HTTP end up on HTTPS? Read from the home visit, else one probe."""
        first = self.home.hops[0]["url"]
        if first.startswith("http:"):
            hops = self.home.hops
            if any(h["url"].startswith("https:") for h in hops):
                return True
            return False if hops[-1]["status"] < 300 else None
        url = f"http://{urlsplit(self.c.target).hostname}/"
        why = "more than three redirects over plain HTTP"
        for _ in range(3):  # http -> http -> https is still enforced
            visit, failed = self.load(url, "probe:http", follow=False)
            if visit is None or not visit.hops:
                why = failed or "no reply over plain HTTP"
                break
            visit.close()
            hop = visit.hops[0]
            location = hop.get("location", "")
            if location.startswith("https:"):
                return True
            if 200 <= hop["status"] < 300:
                return False
            if not location.startswith("http:"):
                why = f"plain HTTP answered {hop['status']}"
                break
            url = location
        self.skip(url, "http_probe", why)
        return None

    # --- the facts ---

    def forms(self) -> list[tuple[Form, bool]]:
        """Each distinct form once, with whether it puts personal data on plain HTTP."""
        found = {}
        for page in self.pages:
            on_page = any(
                match.is_privacy(x) and match.web(x["url"]) for x in page.dom["links"]
            )
            for raw in page.dom["forms"]:
                form = _form(page, raw, on_page)
                if form:
                    key = form.model_dump_json(exclude={"page_url", "evidence"})
                    found.setdefault(key, (form, _insecure(page, raw, form)))
        return list(found.values())

    def contacts(self, policy: Page | None) -> tuple[list[Contact], bool]:
        """(contacts on pages other than the notice, whether any such page was English)."""
        found, english = [], False
        for page in self.pages:
            if page is policy or not page.text:
                continue
            result = analyse(page.text, page.text_file)
            english |= result.language == "en"
            finding = result.contact
            if not (finding and finding.present):
                continue
            proof = [
                (quote, ref)
                for quote, ref in zip(finding.quotes, finding.evidence)
                # an officer named with no way to reach them is not a contact
                if REACHABLE.search(page.text[ref.start : ref.end + 200])
            ]
            if proof:
                found.append(
                    Contact(
                        page_url=scrub_url(page.url),
                        quotes=[q for q, _ in proof],
                        evidence=[r for _, r in proof],
                    )
                )
        return found, english

    def finish(self, home, links, policy, languages, enforced, unread):
        every, indian, language_refs = languages
        pairs = self.forms()
        forms = [form for form, _ in pairs]

        def or_unknown(found):
            return found if found or not unread else None

        consent = [f for f in forms if f.asks_consent and f.personal_fields]
        silent = [f for f in consent if f.notice_link_nearby is False]
        if not silent and (
            unread or any(f.notice_link_nearby is None for f in consent)
        ):
            silent = None
        contacts, english = self.contacts(policy)
        missed_contact = any(s.kind == "contact" for s in self.skipped)
        if not contacts and (missed_contact or not english):
            contacts = None
        self.c.blocks["page"] = PageFacts(
            evidence=home.refs + language_refs,
            privacy_links=links,
            notice_languages=every,
            indian_notice_languages=indian,
            data_contacts=contacts,
            forms=or_unknown(forms),
            consent_forms=or_unknown(consent),
            consent_forms_without_notice=silent,
            preticked_consent_forms=or_unknown(
                [f for f in forms if f.pre_ticked_consent]
            ),
            skipped=self.skipped,
        )
        https = [h for h in self.home.hops if h["url"].startswith("https:")]
        cookies = {
            (c["name"], c["domain"]): c
            for shot in self.snapshots
            for c in shot.get("cookies", [])
        }
        self.c.blocks["transport"] = TransportFacts(
            evidence=RUNTIME,
            https_enforced=enforced,
            hsts=https[-1]["hsts"] if https else None,
            insecure_form_posts=or_unknown([f for f, bad in pairs if bad]),
            cookies=[
                Cookie(
                    name=c["name"],
                    domain=c["domain"],
                    secure=c["secure"],
                    http_only=c["http_only"],
                    same_site=c["same_site"]
                    if c["same_site"] in ("Strict", "Lax", "None")
                    else None,
                    evidence=RUNTIME,
                )
                for c in cookies.values()
            ],
        )
        if policy and policy.text is not None:
            self.c.blocks["policy"] = analyse(policy.text, policy.text_file)


def _label(box: dict) -> str:
    return box["label"] or box["name"] or "(a box with no label)"


def _form(page: Page, raw: dict, link_on_page: bool) -> Form | None:
    """The facts of one form, or None if it asks for no personal data and no consent."""
    if raw["search"]:
        return None
    controls = raw["controls"]
    fields = list(dict.fromkeys(filter(None, map(match.field_kind, controls))))
    boxes = [c for c in controls if c["type"] == "checkbox"]
    consent_box = any(match.is_consent_box(c["label"], c["name"]) for c in boxes)
    ticked = [
        c for c in boxes if c["checked"] and match.is_consent_box(c["label"], c["name"])
    ]
    # Without personal data, only a consent box inside a form (or ticked) makes it matter.
    if not fields and not ticked and (raw["orphan"] or not consent_box):
        return None
    if raw["orphan"]:
        # No container to look in: only "no link anywhere on the page" is certain.
        nearby = None if link_on_page else False
    else:
        nearby = any(match.is_privacy(x) and match.web(x["url"]) for x in raw["links"])
    return Form(
        page_url=scrub_url(page.url),
        action=scrub_url(raw["action"]) if raw["action"] else "",
        method=raw["method"],
        personal_fields=fields,
        pre_ticked=[_label(c) for c in boxes if c["checked"]],
        pre_ticked_consent=[_label(c) for c in ticked],
        asks_consent=consent_box or match.consent_wording(raw["text"]),
        notice_link_nearby=nearby,
        evidence=page.refs,
    )


def _insecure(page: Page, raw: dict, form: Form) -> bool:
    """Personal data served on, or sent to, plain HTTP. The action is read as written."""
    if not form.personal_fields:
        return False
    targets = [raw["action"] or page.url, *filter(None, raw["formactions"])]
    sent = (urljoin(page.dom["base"], t) for t in targets)
    return page.url.startswith("http:") or any(t.startswith("http:") for t in sent)
