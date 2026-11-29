"""The one collector. Every page fetch in DPDP-Lens goes through it (masterplan rule 8.2).

A ``Collector`` is one scan job for one site: one browser process, a fresh browser
context per ``visit``. Each main-frame navigation passes through ``_gate``, which applies
every limit before a byte is fetched: deny list, robots.txt, the page budget, the gap
between loads and the site deadline. Redirects are not left to the browser: the gate
fetches with ``max_redirects=0`` and the visit follows each hop itself, so every hop is
counted and spaced like a page load.

The API is narrow on purpose. There is no type, fill, press or submit. The only
interactions are ``Visit.follow_link`` (an ``<a href>`` to an http(s) page, navigated
through the gate) and ``Visit.click_consent`` (a button whose text is consent wording).

Docs: docs/how-it-works/runtime-collector.md.
"""

import hashlib
import json
import re
import time
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import parse_qsl, urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from dpdp_lens import __version__
from dpdp_lens.facts import EvidenceRef, Facts, RuntimeFacts

TOKEN = "DPDP-Lens"  # the name a site uses for us in robots.txt
INFO_URL = "https://github.com/Sanjey2005/DPDP-Lens"
UA_SUFFIX = f"{TOKEN}/{__version__} (+{INFO_URL}; academic research)"

# Text a consent-banner button may carry. Anything else is refused by click_consent.
# ponytail: a word list, widen it in 1.5 when a real banner's wording is missed.
CONSENT_WORDS = re.compile(
    r"\b(accept|agree|allow|consent|reject|decline|deny|refuse|disagree|ok|okay|got it|"
    r"understood|manage|settings|preferences|options|customi[sz]e|choices|necessary|"
    r"essential|save|confirm|close|dismiss|continue without)\b"
    r"|स्वीकार|अस्वीकार|सहमत|ठीक",
    re.IGNORECASE,
)
BLOCKED_STATUS = {401, 403, 429}
CHALLENGE = re.compile(
    r"cf-chl|challenge-platform|captcha-delivery|px-captcha", re.IGNORECASE
)
RENDERABLE = ("text/html", "application/xhtml+xml", "text/plain")

# Second-level suffixes seen on Indian sites. ponytail: not the Public Suffix List; swap
# in a pinned copy if 1.4 adds one.
TWO_PART = {
    "co.in",
    "gov.in",
    "nic.in",
    "org.in",
    "net.in",
    "ac.in",
    "edu.in",
    "res.in",
    "gen.in",
    "firm.in",
    "ind.in",
    "co.uk",
    "com.au",
}


@dataclass(frozen=True)
class Limits:
    max_pages: int = 8  # page loads per site, every redirect hop included
    min_gap_s: float = 3.0  # between two page loads on the site
    site_s: float = 300.0  # hard deadline for the whole scan
    max_redirects: int = 5
    page_timeout_s: float = 30.0
    settle_s: float = 5.0  # wait for the network to go quiet after "load"
    max_requests_per_visit: int = 1000
    max_url_chars: int = 2000
    max_text_chars: int = 2_000_000
    max_file_bytes: int = 10_000_000
    max_scan_bytes: int = 50_000_000


class Refused(Exception):
    """A page load the rules do not allow. ``reason`` is what gets recorded."""


class Stop(Exception):
    """The scan ends. ``status`` is ``robots``, ``blocked``, ``denied`` or ``failed: ...``."""

    def __init__(self, status, detail=""):
        super().__init__(status)
        self.status, self.detail = status, detail


def site_of(host: str) -> str:
    """The registrable domain, naively: ``www.india.gov.in`` -> ``india.gov.in``."""
    labels = (host or "").lower().rstrip(".").split(".")
    n = 3 if ".".join(labels[-2:]) in TWO_PART else 2
    return ".".join(labels[-n:])


def scrub_url(url: str, limit: int = 2000) -> str:
    """Drop query values (they can carry IDs) and the fragment; keep the keys."""
    parts = urlsplit(url)
    keys = [k for k, _ in parse_qsl(parts.query, keep_blank_values=True)]
    query = "&".join(f"{k}=" for k in keys)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, ""))[:limit]


def cookie_record(c: dict) -> dict:
    """Name, domain and flags only. The value is never read into evidence."""
    expires = c.get("expires", -1)
    return {
        "name": c["name"][:200],
        "domain": c["domain"],
        "path": c.get("path", "/"),
        "secure": c.get("secure", False),
        "http_only": c.get("httpOnly", False),
        "same_site": c.get("sameSite"),
        "expires": None if expires is None or expires < 0 else int(expires),
    }


class Evidence:
    """Files named by content hash (SEC-EVID-01) under a per-scan size cap (SEC-EVID-02)."""

    def __init__(self, out: Path, limits: Limits):
        self.out, self.limits, self.total = out, limits, 0
        (out / "evidence").mkdir(parents=True, exist_ok=True)

    def put(self, data: bytes, ext: str) -> str:
        if len(data) > self.limits.max_file_bytes:
            raise Refused(f"file over {self.limits.max_file_bytes} bytes not stored")
        if self.total + len(data) > self.limits.max_scan_bytes:
            raise Stop("failed: evidence size", "the scan's evidence cap was reached")
        name = f"evidence/{hashlib.sha256(data).hexdigest()}.{ext}"
        path = self.out / name
        if not path.exists():
            path.write_bytes(data)
            self.total += len(data)
        return name


class Collector:
    """One scan job for one site. Use as a context manager; ``finish`` writes the files."""

    def __init__(
        self,
        target,
        out,
        *,
        limits=Limits(),
        proxy=None,
        ignore_https_errors=False,
        deny=(),
        clock=time.monotonic,
        sleep=time.sleep,
    ):
        self.target, self.out, self.limits = target, Path(out), limits
        self.proxy = {"server": proxy} if proxy else None
        self.ignore_https_errors = ignore_https_errors
        self.deny = {d.lower().strip(".") for d in deny}
        self.clock, self.sleep = clock, sleep
        self.out.mkdir(parents=True, exist_ok=True)
        self.evidence = Evidence(self.out, limits)
        self.actions, self.visits, self.loads = [], [], []
        self.robots: dict[str, dict] = {}  # origin -> {"status", "parser"}
        self.status, self.detail = "ok", ""
        self.stopped = False
        self.rendered = 0  # pages actually shown (not redirects, not refused downloads)
        self.clicks = 0
        self.robots_files: dict[str, str] = {}
        self.reserved = 0  # page loads held back for a later step; only ever tightens
        self.blocks: dict = {}  # facts blocks other collectors add before finish()

    # --- lifecycle ---

    def __enter__(self):
        self.started = self.clock()
        self.started_at = datetime.now(UTC)
        self._pw = sync_playwright().start()
        self.browser = self._pw.chromium.launch(
            proxy=self.proxy,
            # A smaller JS heap makes a memory-eating page crash fast (SEC-BRW-04).
            args=["--js-flags=--max-old-space-size=512"],
        )
        probe = self.browser.new_page()  # about:blank, makes no request
        self.user_agent = f"{probe.evaluate('navigator.userAgent')} {UA_SUFFIX}"
        probe.close()
        self.api = self._pw.request.new_context(
            user_agent=self.user_agent,
            proxy=self.proxy,
            ignore_https_errors=self.ignore_https_errors,
        )
        return self

    def __exit__(self, *exc):
        for visit in self.visits:
            visit.close()
        self.api.dispose()
        self.browser.close()
        self._pw.stop()
        self.finish()

    def log(self, action, url=None, reason=None, **extra):
        entry = {
            "t": round(self.clock() - self.started, 3),
            "at": datetime.now(UTC).isoformat(timespec="seconds"),
            "action": action,
        }
        if url is not None:
            entry["url"] = scrub_url(url, self.limits.max_url_chars)
        if reason:
            entry["reason"] = reason
        self.actions.append(entry | extra)

    def end(self, status, detail=""):
        if not self.stopped:
            self.status, self.detail, self.stopped = status, detail, True
            self.log("stop", reason=f"{status} {detail}".strip())

    def remaining(self) -> float:
        return self.limits.site_s - (self.clock() - self.started)

    # --- the rules, checked before every page load ---

    def robots_allows(self, url) -> bool:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self.robots:
            self.robots[origin] = self._fetch_robots(origin)
        entry = self.robots[origin]
        parser = entry["parser"]
        return parser is not None and parser.can_fetch(TOKEN, url)

    def _fetch_robots(self, origin) -> dict:
        """RFC 9309: 4xx = no rules; 5xx or unreachable = everything disallowed."""
        url = f"{origin}/robots.txt"
        try:
            reply = self.api.get(url, max_redirects=5, timeout=10_000)
            status = reply.status
            body = (
                reply.body()[:512_000].decode("utf-8", "replace")
                if status < 300
                else ""
            )
        except PlaywrightError as error:
            status, body = None, str(error).splitlines()[0][:200]
        parser = RobotFileParser()
        if status is not None and status < 300:
            parser.parse(body.splitlines())
        elif status is not None and status < 500:
            parser.parse([])  # 4xx: no robots.txt, nothing is disallowed
        else:
            parser = None  # 5xx or unreachable: assume complete disallow
        self.log("robots", url, reason=f"status {status}" if status else body)
        if status is not None and status < 300:
            self.robots_files[origin] = self.evidence.put(body.encode(), "txt")
        return {"status": status, "parser": parser}

    def admit(self, url):
        """Raise ``Refused`` or ``Stop`` unless a page load of ``url`` may happen now."""
        if self.stopped:
            raise Refused(f"scan already ended: {self.status}")
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https"):
            raise Refused("not an http(s) page")
        host = (parts.hostname or "").lower()
        if any(host == d or host.endswith("." + d) for d in self.deny):
            raise Stop("denied", "the domain asked not to be scanned")
        if self.remaining() <= 0:
            raise Stop("failed: time", f"{self.limits.site_s:.0f} s limit")
        if not self.robots_allows(url):
            if (
                not self.rendered
            ):  # nothing shown yet: the site as a whole is off limits
                raise Stop(
                    "robots", "robots.txt disallows this page or could not be read"
                )
            raise Refused("robots.txt disallows this page")
        if len(self.loads) >= self.limits.max_pages - self.reserved:
            held = f" ({self.reserved} held back)" if self.reserved else ""
            raise Refused(f"page limit of {self.limits.max_pages} reached{held}")
        if self.loads:
            wait = self.loads[-1] + self.limits.min_gap_s - self.clock()
            if wait > 0:
                self.sleep(wait)
        if self.remaining() <= 0:
            raise Stop("failed: time", f"{self.limits.site_s:.0f} s limit")
        self.loads.append(self.clock())
        self.log("load", url)

    # --- visits ---

    def visit(self, url, label="no-action", follow=True) -> "Visit | None":
        """A fresh browser context, then a load of ``url``. None if the scan has ended.

        ``follow=False`` stops at the first reply: a redirect is recorded, not followed.
        """
        if self.stopped:
            self.log("refused", url, reason=f"scan already ended: {self.status}")
            return None
        visit = Visit(self, label, len(self.visits) + 1)
        self.visits.append(visit)
        if visit.goto(url, follow):
            visit.snapshot("loaded")
        return visit

    # --- output ---

    def finish(self):
        """Write runtime.json, actions.json and facts.json into the scan folder."""
        first = next((v for v in self.visits if v.snapshots), None)
        runtime = {
            "collector_version": __version__,
            "target": scrub_url(self.target, self.limits.max_url_chars),
            "started_at": self.started_at.isoformat(timespec="seconds"),
            "status": self.status,
            "detail": self.detail,
            "user_agent": self.user_agent,
            "limits": asdict(self.limits),
            "robots": {
                o: {"status": r["status"], "file": self.robots_files.get(o)}
                for o, r in self.robots.items()
            },
            "page_loads": len(self.loads),
            "visits": [v.record() for v in self.visits],
        }
        dump = lambda name, data: (self.out / name).write_text(
            json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8"
        )
        dump("runtime.json", runtime)
        dump("actions.json", self.actions)
        facts = Facts(target=runtime["target"], scan_date=date.today(), **self.blocks)
        if first is not None and self.status == "ok":
            evidence = [EvidenceRef(file="runtime.json")]
            if shot := first.snapshots[0].get("screenshot"):
                evidence.append(EvidenceRef(file=shot))
            # Which third parties are trackers is task 1.4's call; until it classifies the
            # hosts in runtime.json these stay None ("could not tell"), never a guess.
            facts.runtime = RuntimeFacts(evidence=evidence)
        (self.out / "facts.json").write_text(facts.model_dump_json(indent=1), "utf-8")


class Visit:
    """One fresh browser context and its page. Everything it sees is recorded."""

    def __init__(self, collector: Collector, label: str, number: int):
        self.c, self.label, self.id = collector, label, f"v{number}"
        self.requests, self.events, self.notes, self.hops, self.snapshots = (
            [],
            [],
            [],
            [],
            [],
        )
        self.action_id = None  # set by click_consent; requests after it are "after"
        self.closed, self._redirect, self._loaded, self._status = (
            False,
            None,
            False,
            None,
        )
        c = collector
        self.context = c.browser.new_context(
            user_agent=c.user_agent,
            proxy=c.proxy,
            ignore_https_errors=c.ignore_https_errors,
            accept_downloads=False,
            service_workers="block",
            permissions=[],
            viewport={"width": 1366, "height": 768},
            locale="en-IN",
            timezone_id="Asia/Kolkata",
        )
        self.context.route("**/*", self._gate)
        self.page = self.context.new_page()
        self.context.on("page", self._popup)
        self.page.on("request", self._request)
        self.page.on("dialog", self._dialog)
        self.page.on("crash", lambda _: self._crashed())
        self.crashed = False

    # --- browser events ---

    def _gate(self, route, request):
        """Every main-frame navigation of this visit's page passes here first."""
        if not request.is_navigation_request():
            route.continue_()  # sub-resources are part of the page
            return
        try:
            frame = request.frame
        except PlaywrightError:  # a popup's first request comes before its frame exists
            frame = None
        if frame is not None and frame.parent_frame is not None:
            route.continue_()  # iframes are part of the page
            return
        if frame is None or frame.page is not self.page:
            self.event("popup refused", request.url)
            route.abort("blockedbyclient")
            return
        if request.method != "GET":
            self.event(
                "navigation refused", request.url, f"{request.method} is never sent"
            )
            route.abort("blockedbyclient")
            return
        try:
            self.c.admit(request.url)
        except Refused as refusal:
            self.c.log("refused", request.url, reason=str(refusal))
            route.abort("blockedbyclient")
            return
        except Stop as stop:
            self.c.end(stop.status, stop.detail)
            route.abort("blockedbyclient")
            return
        try:
            reply = route.fetch(max_redirects=0, timeout=self._timeout_ms())
        except PlaywrightError as error:
            self.notes.append(f"fetch failed: {str(error).splitlines()[0][:200]}")
            route.abort("failed")
            return
        headers = reply.headers
        hop = {
            "url": scrub_url(request.url, self.c.limits.max_url_chars),
            "status": reply.status,
            "hsts": "strict-transport-security" in headers,
            "content_type": headers.get("content-type", "")[:100],
        }
        self.hops.append(hop)
        location = headers.get("location")
        if 300 <= reply.status < 400 and location:
            # The visit follows the hop itself, through admit(). The browser gets the
            # 3xx without its Location, so it cannot follow on its own.
            self._redirect = urljoin(request.url, location)
            hop["location"] = scrub_url(self._redirect, self.c.limits.max_url_chars)
            kept = {k: v for k, v in headers.items() if k != "location"}
            route.fulfill(status=reply.status, headers=kept, body=b"")
            return
        kind = hop["content_type"].split(";")[0].strip().lower()
        attachment = "attachment" in headers.get("content-disposition", "").lower()
        if attachment or (kind and not kind.startswith(RENDERABLE)):
            self.event("download refused", request.url, kind or "attachment")
            route.fulfill(status=204, body=b"")  # 204: the browser stays where it is
            return
        self._loaded, self._status = True, reply.status
        self.c.rendered += 1
        route.fulfill(response=reply)

    def _request(self, request):
        if len(self.requests) >= self.c.limits.max_requests_per_visit:
            note = f"requests truncated at {self.c.limits.max_requests_per_visit}"
            if note not in self.notes:
                self.notes.append(note)
            return
        host = urlsplit(request.url).hostname or ""
        first = site_of(host) == site_of(urlsplit(self.c.target).hostname or "")
        self.requests.append(
            {
                "id": f"{self.id}-r{len(self.requests) + 1}",
                "url": scrub_url(request.url, self.c.limits.max_url_chars),
                "host": host,
                "method": request.method,
                "type": request.resource_type,
                "party": "first" if first else "third",
                "phase": "before_action" if self.action_id is None else "after_action",
                "after": self.action_id,
            }
        )

    def _dialog(self, dialog):
        self.event("dialog dismissed", None, f"{dialog.type}: {dialog.message[:200]}")
        dialog.dismiss()

    def _popup(self, page):
        if page is not self.page:
            self.event("popup closed", page.url)
            page.close()

    def _crashed(self):
        self.crashed = True
        self.c.end("failed: resource", "the page crashed the browser tab")

    def event(self, kind, url=None, reason=None):
        self.events.append(
            {"event": kind, "url": scrub_url(url) if url else None, "reason": reason}
        )
        self.c.log(kind, url, reason=reason, visit=self.id)

    def _timeout_ms(self) -> float:
        left = min(self.c.limits.page_timeout_s, self.c.remaining())
        return max(left, 0.1) * 1000

    # --- what the caller may do ---

    def goto(self, url, follow=True) -> bool:
        """Load ``url`` through the gate, one counted hop per redirect. True if a page showed."""
        self._loaded = False
        for _ in range(self.c.limits.max_redirects + 1):
            self._redirect = None
            try:
                self.page.goto(url, wait_until="load", timeout=self._timeout_ms())
            except PlaywrightError as error:
                self._navigation_error(error)
            if self._redirect is None or self.c.stopped or not follow:
                break
            url = self._redirect
        else:
            self.c.end(
                "failed: redirects",
                f"more than {self.c.limits.max_redirects} redirects",
            )
        if self.crashed or not self._loaded:
            if self.crashed:
                self.close()
            return False
        self._check_blocked()
        try:
            self.page.wait_for_load_state(
                "networkidle", timeout=self.c.limits.settle_s * 1000
            )
        except PlaywrightError:
            self.notes.append(
                f"network never went idle; cut off after {self.c.limits.settle_s:g} s"
            )
        if self.crashed:
            self.close()
            return False
        return True

    def _navigation_error(self, error):
        message = str(error).splitlines()[0][:200]
        if self.crashed or "crash" in message.lower():
            self._crashed()
        elif "ERR_BLOCKED_BY_CLIENT" in message or "ERR_ABORTED" in message:
            pass  # refused or cancelled by us; already logged
        elif "Timeout" in message:
            self.notes.append(f"load timed out: {message}")
        elif not self.hops and not self.c.rendered:  # the site never showed a page
            self.c.end("failed: error", message)
        else:
            self.notes.append(f"navigation error: {message}")
        if self.c.remaining() <= 0:
            self.c.end("failed: time", f"{self.c.limits.site_s:.0f} s limit")

    def _check_blocked(self):
        status = self._status
        try:
            html = self.page.content()[:200_000]
        except PlaywrightError:
            html = ""
        if status in BLOCKED_STATUS or CHALLENGE.search(html):
            # Recorded and never worked around (threat model T64).
            self.c.end("blocked", f"status {status}" if status else "challenge page")

    def follow_link(self, locator):
        """'Click' an ordinary link: an ``<a href>`` to an http(s) page, loaded via the gate."""
        info = locator.evaluate("e => [e.tagName, e.href || '']", timeout=5000)
        tag, href = info[0].lower(), info[1]
        if tag != "a" or urlsplit(href).scheme not in ("http", "https"):
            self.c.log(
                "click refused", reason=f"not an ordinary link: <{tag}>", visit=self.id
            )
            return False
        self.c.log("follow link", href, visit=self.id)
        return self.goto(href.split("#")[0])

    def click_consent(self, locator) -> bool:
        """Click a consent-banner button. Anything that is not one is refused, not clicked."""
        info = locator.evaluate(
            """e => ({tag: e.tagName.toLowerCase(), role: e.getAttribute('role') || '',
                      type: (e.getAttribute('type') || '').toLowerCase(),
                      inForm: !!e.closest('form'), href: e.getAttribute('href'),
                      text: (e.innerText || e.value || e.getAttribute('aria-label') || '')
                              .trim().slice(0, 80)})""",
            timeout=5000,
        )
        problem = None
        buttonish = (
            info["tag"] in ("button", "a")
            or info["role"] == "button"
            or (info["tag"] == "input" and info["type"] in ("button", "submit"))
        )
        if not buttonish:
            problem = f"<{info['tag']}> is not a button"
        elif info["inForm"] and info["type"] in ("", "submit"):
            problem = "a submit control inside a form"
        elif (
            info["tag"] == "a"
            and info["href"]
            and not info["href"].startswith(("#", "javascript:"))
        ):
            problem = "a link that leaves the page; use follow_link"
        elif not CONSENT_WORDS.search(info["text"]):
            problem = f"text {info['text']!r} is not consent wording"
        if problem:
            self.c.log("click refused", reason=problem, visit=self.id)
            return False
        self.c.clicks += 1
        self.action_id = f"{self.id}-a{self.c.clicks}"
        self.c.log(
            "click", reason=info["text"], visit=self.id, action_id=self.action_id
        )
        locator.click(timeout=5000, no_wait_after=True)
        try:
            self.page.wait_for_load_state(
                "networkidle", timeout=self.c.limits.settle_s * 1000
            )
        except PlaywrightError:
            self.notes.append("network never went idle after the click")
        return True

    def read(self, script):
        """Run one of our own read-only DOM scripts. None if the page could not be read."""
        if self.closed:
            return None
        try:
            return self.page.evaluate(script)
        except PlaywrightError as error:
            self.notes.append(f"page not read: {str(error).splitlines()[0][:200]}")
            return None

    def snapshot(self, label):
        """Save what the page looks like now: screenshot, HTML, text and cookie flags."""
        if self.closed:
            return None
        shot = {"label": label, "after": self.action_id, "notes": []}
        try:
            shot["url"] = scrub_url(self.page.url, self.c.limits.max_url_chars)
            shot["title"] = self.page.title()[:300]
            shot["cookies"] = [cookie_record(c) for c in self.context.cookies()]
            files = (
                ("screenshot", lambda: self.page.screenshot(timeout=10_000), "png"),
                ("html", lambda: self.page.content().encode(), "html"),
                (
                    "text",
                    lambda: (
                        self.page.locator("body")
                        .inner_text(timeout=5000)[: self.c.limits.max_text_chars]
                        .encode()
                    ),
                    "txt",
                ),
            )
            for key, make, ext in files:
                try:
                    shot[key] = self.c.evidence.put(make(), ext)
                except (PlaywrightError, Refused) as error:
                    shot[key] = None
                    shot["notes"].append(f"{key}: {str(error).splitlines()[0][:200]}")
        except Stop as stop:
            self.c.end(stop.status, stop.detail)
        except PlaywrightError as error:
            shot["notes"].append(str(error).splitlines()[0][:200])
            if self.crashed:
                self.close()
        self.snapshots.append(shot)
        return shot

    def close(self):
        if not self.closed:
            self.closed = True
            try:
                self.context.close()
            except PlaywrightError:
                pass

    def record(self) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "hops": self.hops,
            "requests": self.requests,
            "events": self.events,
            "notes": self.notes,
            "snapshots": self.snapshots,
        }


def collect(url, out, **options) -> dict:
    """Scan the home page once (the no-action visit) and write the scan folder."""
    with Collector(url, out, **options) as collector:
        collector.visit(url)
    return json.loads((Path(out) / "runtime.json").read_text("utf-8"))
