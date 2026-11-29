"""Consent flow (task 1.5): find the banner, then the three-visit method.

Three fresh visits, each through the collector (so each counts as a page load and keeps
the 3-second gap): ``no-action`` (look only), ``reject`` and ``accept``. Requests made
after the deciding click carry its action id in runtime.json, so the tracker classifier
(task 1.4) can label them per visit. After accepting, the accept visit looks for a control
that lets the visitor change the choice (C3) and counts the clicks it takes.

Banner detection: first the pinned Consent-O-Matic selectors for known banner products
(``cmp_rules.json``, MIT), then a general rule: a fixed, sticky or dialog element, or one
whose id/class says cookie/consent, with consent wording and a consent button in it.

Proof or silence: anything not seen is ``None``. A visit that did not run (page budget,
time, a blocked site) or whose network log was cut off gives ``None`` for what it decides.

Docs: docs/how-it-works/consent-flow.md.
"""

import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Error as PlaywrightError

from dpdp_lens.collect.collector import Collector, Refused, Stop
from dpdp_lens.facts import Banner, ConsentFacts, EvidenceRef, Facts, Withdrawal
from dpdp_lens.trackers import CUT_OFF, third_parties, tracking_cookies

CMP_RULES = json.loads((Path(__file__).parent / "cmp_rules.json").read_text("utf-8"))

# Button kinds, tested in this order ("do not accept" is a reject). Every word here is
# also in collector.CONSENT_WORDS, so click_consent accepts what we classify.
REJECT = re.compile(
    r"\b(reject|decline|deny|refuse|disagree|do not (accept|agree|consent)|"
    r"don'?t (accept|agree|allow)|(only|strictly) (necessary|essential)|"
    r"(necessary|essential)( cookies)? only|continue without (accepting|agreeing))\b"
    r"|अस्वीकार",
    re.IGNORECASE,
)
ACCEPT = re.compile(
    r"\b(accept|agree|allow|consent|got it|ok|okay|understood)\b|स्वीकार|सहमत|ठीक",
    re.IGNORECASE,
)
MORE = re.compile(
    r"\b(manage|settings|preferences|options|customi[sz]e|choices)\b", re.IGNORECASE
)
# Banner wording that treats carrying on as consent: no affirmative action (C2).
IMPLIED = re.compile(
    r"\bby (continuing|using|browsing|staying|navigating|scrolling)\b|"
    r"\b(if you|by) continue\b|\bcontinued use\b",
    re.IGNORECASE,
)
# A DPDP Consent Manager (s.6(7)-(9)) or anything we cannot read: banner_found is None.
CONSENT_MANAGER = re.compile(r"\bconsent manager\b", re.IGNORECASE)
# The control that stays after a choice (C3).
WITHDRAW = re.compile(
    r"\b(cookie|privacy|consent|tracking) (settings|preferences|choices|options|centre|center)\b|"
    r"\b(manage|change|update|review) (my |your )?(cookies|consent|preferences|choices|"
    r"cookie (settings|preferences))\b|\bwithdraw( my)? consent\b|\byour privacy choices\b"
    r"|कुकी सेटिंग",
    re.IGNORECASE,
)

FIND = """([rules, wordsSrc, kinds, mark]) => {
  document.querySelectorAll('[data-dpdp-lens]').forEach(e => e.removeAttribute('data-dpdp-lens'));
  const words = new RegExp(wordsSrc, 'i');
  const res = kinds.map(k => new RegExp(k, 'i'));
  const visible = e => {
    const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'
      && s.opacity !== '0';
  };
  const label = e => (e.innerText || e.value || e.getAttribute('aria-label') ||
                      e.getAttribute('title') || '').trim().slice(0, 120);
  const clickable = 'button, [role=button], a, input[type=button], input[type=submit]';
  const asks = 'input:not([type]), input[type=text], input[type=email], input[type=password],' +
               'input[type=tel], input[type=number], input[type=date], textarea';
  const buttons = root => [...root.querySelectorAll(clickable)].filter(visible)
    .map(e => [e, label(e)]).filter(([, t]) => res.some(re => re.test(t)));
  let root = null, vendor = null;
  if (mark === 'banner') {
    outer: for (const [name, matchers] of Object.entries(rules)) {
      for (const m of matchers) {
        try {
          const scope = m.parent ? document.querySelector(m.parent) : document;
          for (const e of scope ? scope.querySelectorAll(m.selector) : []) {
            if (!visible(e) || (m.text && !m.text.some(t => e.innerText.includes(t)))) continue;
            root = e; vendor = name;
            // a matcher may hit a part of the banner: climb to an element with buttons
            for (let i = 0; i < 5 && !buttons(root).length && root.parentElement; i++)
              root = root.parentElement;
            break outer;
          }
        } catch (err) {}  // a selector this browser cannot parse
      }
    }
    if (!root) {
      const looks = e => {
        const s = getComputedStyle(e), cls = typeof e.className === 'string' ? e.className : '';
        return ['fixed', 'sticky'].includes(s.position) || e.tagName === 'DIALOG' ||
          ['dialog', 'alertdialog'].includes(e.getAttribute('role')) ||
          e.getAttribute('aria-modal') === 'true' ||
          /cookie|consent|gdpr|\\bcmp\\b|privacy/i.test((e.id || '') + ' ' + cls);
      };
      // document order: the outermost match comes first
      root = [...document.querySelectorAll('body *')].find(e => looks(e) && visible(e) &&
        words.test(e.innerText || '') && !e.querySelector(asks) && buttons(e).length) || null;
    }
    if (!root) return null;
    root.setAttribute('data-dpdp-lens', 'banner');
  } else {
    root = document.body;
  }
  const found = buttons(root).map(([e, t], i) => {
    e.setAttribute('data-dpdp-lens', mark + '-' + i);
    return {mark: mark + '-' + i, text: t,
            leaves: e.tagName === 'A' && !!e.getAttribute('href') &&
                    !/^(#|javascript:)/.test(e.getAttribute('href'))};
  });
  let box = 'banner';
  if (mark !== 'banner') {  // a withdraw control: its parent is the container to name
    const parent = found.length &&
      document.querySelector(`[data-dpdp-lens="${found[0].mark}"]`).parentElement;
    box = parent && !['BODY', 'HTML'].includes(parent.tagName) ? mark : null;
    if (box) parent.setAttribute('data-dpdp-lens', mark);
  }
  return {vendor, box, text: (root.innerText || '').slice(0, 2000), buttons: found};
}"""
WORDS = r"cookie|consent|privacy|tracking|personal data|your data|कुकी|सहमति|गोपनीयता"


def kind(text):
    for name, pattern in (("reject", REJECT), ("accept", ACCEPT), ("more", MORE)):
        if pattern.search(text):
            return name
    return None


class Flow:
    """The three visits on one collector. ``record`` is what goes into consent.json."""

    def __init__(self, collector: Collector, url: str):
        self.c, self.url = collector, url
        self.record = {"cmp_rules": CMP_RULES["commit"], "visits": {}}

    # --- page reading ---

    def find(self, visit, mark="banner"):
        """The banner (or, with mark='control', withdraw controls) in any frame, or None."""
        pattern = WITHDRAW.pattern if mark == "control" else None
        kinds = [pattern] if pattern else [REJECT.pattern, ACCEPT.pattern, MORE.pattern]
        for frame in visit.page.frames:  # main frame first
            try:
                found = frame.evaluate(FIND, [CMP_RULES["cmps"], WORDS, kinds, mark])
            except PlaywrightError:
                continue
            if found:
                found["frame"] = frame
                for b in found["buttons"]:
                    b["kind"] = "control" if pattern else kind(b["text"])
                if pattern and not found["buttons"]:
                    continue
                return found
        return None

    def button(self, found, wanted):
        return next((b for b in found["buttons"] if b["kind"] == wanted), None)

    def click(self, visit, found, button):
        """Click through the collector, naming the container the button must sit in."""
        frame = found["frame"]
        if found["box"] is None:
            visit.note(f"not clicked: {button['text']!r} sits in no container")
            return False
        locator = frame.locator(f'[data-dpdp-lens="{button["mark"]}"]')
        box = frame.locator(f'[data-dpdp-lens="{found["box"]}"]')
        try:
            return visit.click_consent(locator, banner=box)
        except PlaywrightError as error:
            visit.note(f"click failed: {str(error).splitlines()[0][:200]}")
            return False

    def shoot(self, found):
        """A screenshot of the banner element alone, as evidence."""
        try:
            png = (
                found["frame"]
                .locator('[data-dpdp-lens="banner"]')
                .screenshot(timeout=10_000)
            )
            return self.c.evidence.put(png, "png")
        except (PlaywrightError, Refused):
            return None
        except Stop as stop:
            self.c.end(stop.status, stop.detail)
            return None

    def open_visit(self, label):
        visit = self.c.visit(self.url, label)
        entry = {"ran": bool(visit and visit.snapshots and not visit.closed)}
        self.record["visits"][label] = entry
        if entry["ran"]:
            entry["visit"] = visit.id
            return visit, entry
        return None, entry

    def describe(self, found):
        return {
            "vendor": found["vendor"],
            "text": found["text"][:500],
            "buttons": [
                {k: b[k] for k in ("text", "kind", "leaves")} for b in found["buttons"]
            ],
            "screenshot": self.shoot(found),
        }

    def choose(self, visit, entry, wanted):
        """Click ``wanted`` on the first layer, or open the second layer and click it there."""
        found = self.find(visit)
        entry["banner"] = self.describe(found) if found else None
        if not found:
            return None
        clicks = 0
        for layer in (1, 2):
            target = self.button(found, wanted)
            if target and not target["leaves"]:
                if self.click(visit, found, target):
                    clicks += 1
                    entry |= {
                        "layer": layer,
                        "clicks": clicks,
                        "action": visit.action_id,
                    }
                    return entry
                return None
            opener = self.button(found, "more")
            if layer == 2 or not opener or opener["leaves"]:
                return None
            if not self.click(visit, found, opener):
                return None
            clicks += 1
            found = self.find(visit)
            if not found:
                return None
            entry["second_layer"] = self.describe(found)
        return None

    # --- the method ---

    def run(self, pages=None):
        """No-action visit, then ``pages(home_visit)`` if given, then reject and accept.

        The reject and accept visits load the address the home page ended on, so a
        redirect is not paid for twice.
        """
        visit, entry = self.open_visit("no-action")
        if visit:
            found = self.find(visit)
            entry["banner"] = self.describe(found) if found else None
            self.url = visit.page.url.split("#")[0]
        if pages:
            pages(visit)
        for label, wanted in (("reject", "reject"), ("accept", "accept")):
            visit, entry = self.open_visit(label)
            if visit and self.choose(visit, entry, wanted):
                visit.snapshot(f"after {label}")
                entry["snapshot"] = len(visit.snapshots) - 1
                if label == "accept":
                    entry["withdrawal"] = self.withdrawal(visit, entry["clicks"])
        return self.record

    def withdrawal(self, visit, accept_clicks):
        """After accepting: is there a control to change the choice, and how many clicks?"""
        found = self.find(visit, mark="control")
        if not found:
            return {"found": False}
        control = found["buttons"][0]
        result = {
            "found": True,
            "text": control["text"],
            "in_page": not control["leaves"],
            "steps_to_accept": accept_clicks,
            "steps_to_withdraw": None,
        }
        if control["leaves"] or not self.click(visit, found, control):
            return result
        banner = self.find(visit)
        if banner and self.button(banner, "reject"):
            result["steps_to_withdraw"] = 2
        elif (
            banner
            and (opener := self.button(banner, "more"))
            and self.click(visit, banner, opener)
            and (banner := self.find(visit))
            and self.button(banner, "reject")
        ):
            result["steps_to_withdraw"] = 3
        visit.snapshot("withdraw control opened")
        result["snapshot"] = len(visit.snapshots) - 1
        return result


# --- facts ---


def _truncated(visit):
    return any(n.startswith("requests truncated") for n in visit["notes"])


def _sure(visit, found):
    """As trackers.runtime_facts: an empty list from a cut-off visit is "could not tell"."""
    cut_off = any(n.startswith(CUT_OFF) for n in visit["notes"])
    return None if cut_off and not found else found


def build_facts(record, runtime):
    """ConsentFacts from the consent record and the runtime record (runtime.json shape).

    Trackers and tracking cookies are named by task 1.4's classifier (dpdp_lens.trackers).
    C1's lists (trackers before any action) are the runtime block's, filled by the
    collector from the no-action visit; they are not repeated here.
    """
    if runtime["status"] != "ok":
        return None
    target = urlsplit(runtime["target"]).hostname or ""
    visits = {v["id"]: v for v in runtime["visits"]}
    entries = record["visits"]
    evidence = [EvidenceRef(file="consent.json")]
    facts = ConsentFacts(evidence=evidence)

    def visit_of(label):
        entry = entries.get(label, {})
        v = visits.get(entry.get("visit"))
        return (entry, v) if v and not _truncated(v) else (entry, None)

    entry, v1 = visit_of("no-action")
    if v1 is None:
        return facts
    banner = entry.get("banner")
    if banner is None:
        facts.banner_found = False
        return facts
    accept_found = any(b["kind"] == "accept" for b in banner["buttons"])
    if not accept_found or CONSENT_MANAGER.search(banner["text"]):
        return facts  # a banner we cannot read, or a Consent Manager: None
    facts.banner_found = True
    reject, v2 = visit_of("reject")
    accept, v3 = visit_of("accept")
    shot = [EvidenceRef(file=banner["screenshot"])] if banner["screenshot"] else []
    reject_layer = reject.get("layer") if v2 else None
    facts.banner = Banner(
        vendor=banner["vendor"],
        has_accept=True,
        has_reject_first_layer=any(b["kind"] == "reject" for b in banner["buttons"]),
        # ponytail: "by continuing you agree" with no reject anywhere = notice only
        affirmative_action=not (IMPLIED.search(banner["text"]) and not reject_layer),
        reject_layer=reject_layer,
        evidence=evidence + shot,
    )
    if reject_layer:
        after = [r for r in v2["requests"] if r["after"] == reject["action"]]
        known = {(c["name"], c["domain"]) for c in v2["snapshots"][0]["cookies"]}
        new = [
            c
            for c in v2["snapshots"][reject["snapshot"]]["cookies"]
            if (c["name"], c["domain"]) not in known
        ]
        facts.trackers_after_reject = _sure(v2, third_parties(after)[0])
        facts.tracking_cookies_after_reject = _sure(v2, tracking_cookies(new, target))
    if v3 and accept.get("action"):
        after = [r for r in v3["requests"] if r["after"] == accept["action"]]
        facts.trackers_after_accept = _sure(v3, third_parties(after)[0])
        w = accept["withdrawal"]
        facts.withdrawal_found = w["found"]
        if w["found"]:
            refs = [EvidenceRef(file="consent.json")]
            if (n := w.get("snapshot")) is not None and (
                png := v3["snapshots"][n].get("screenshot")
            ):
                refs.append(EvidenceRef(file=png))
            steps = w["steps_to_withdraw"], w["steps_to_accept"]
            facts.withdrawal = Withdrawal(
                text=w["text"],
                in_page=w["in_page"],
                steps_to_withdraw=steps[0],
                steps_to_accept=steps[1],
                extra_steps=None if None in steps else steps[0] - steps[1],
                evidence=refs,
            )
    return facts


def scan_site(url, out, *, pages=True, site=None, **options) -> Facts:
    """One site, every collector: the scan behind ``dpdp collect``.

    Page loads (8 in all, redirect hops included), in this order:
    1. the home page, no action (consent: banner; runtime: C1);
    2. task 1.6's pages (notice, form page, Indian-language notice, HTTP probe, contact,
       login), with ``RESERVE`` loads held back so the consent visits always get theirs;
    3. the reject visit, 4. the accept visit (consent: C3b, C4, C2, C3).
    ``site`` is the site's metadata block (dpdp_lens.site.site_facts), kept as given.
    Writes runtime.json, actions.json, consent.json and facts.json into ``out``.
    """
    from dpdp_lens.pages.scan import read_pages  # pages imports the collector

    out = Path(out)
    with Collector(url, out, **options) as collector:
        if site is not None:
            collector.blocks["site"] = site
        flow = Flow(collector, url)
        read = (
            (lambda home: read_pages(collector, home, reserve=RESERVE))
            if pages
            else None
        )
        record = flow.run(read)
        (out / "consent.json").write_text(
            json.dumps(record, indent=1, ensure_ascii=False), "utf-8"
        )
        runtime = {
            "status": collector.status,
            "target": url,
            "visits": [v.record() for v in collector.visits],
        }
        if consent := build_facts(record, runtime):
            collector.blocks["consent"] = consent
    return Facts.model_validate_json((out / "facts.json").read_text("utf-8"))


RESERVE = 2  # loads held back during 1.6's pages for the reject and accept visits
