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
import os
import re
import secrets
import signal
import threading
import time
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from dpdp_lens import __version__, denylist
from dpdp_lens.collect import urlcheck
from dpdp_lens.collect.robots import Robots
from dpdp_lens.facts import EvidenceRef, Facts
from dpdp_lens.trackers import runtime_facts, site_of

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
# Text that is never consent wording, even next to it ("Accept and pay").
DANGER_WORDS = re.compile(
    r"\b(buy|pay|payment|order|checkout|cart|purchase|delete|remove|account|log ?in|"
    r"log ?out|sign ?in|sign ?up|register|subscribe|unsubscribe|card|donate|download|"
    r"install|submit|send|book)\b",
    re.IGNORECASE,
)
# Speculation rules (<script type="speculationrules">, a Speculation-Rules header) make
# Chromium prefetch or prerender pages, and on the pinned build some of those requests
# never reach Playwright, so the gate cannot count them. Feature switches did not stop
# them, and a second --disable-features replaces Playwright's own (both checked). So the
# rules are neutralised: stripped from documents the gate serves, refused by an init
# script when a page script sets them. ponytail: a script that builds one through
# document.write or createContextualFragment gets past the init script; the egress
# proxy is the backstop.
SPECULATION_TAG = re.compile(
    rb"(<script\b[^>]*?\btype\s*=\s*[\"']?)\s*speculationrules", re.IGNORECASE
)
NO_SPECULATION = """(() => {
  const off = v => String(v).trim().toLowerCase() === 'speculationrules';
  const type = Object.getOwnPropertyDescriptor(HTMLScriptElement.prototype, 'type');
  Object.defineProperty(HTMLScriptElement.prototype, 'type', {...type,
    set(v) { type.set.call(this, off(v) ? 'text/x-dpdp-lens-off' : v); }});
  const setAttribute = Element.prototype.setAttribute;
  Element.prototype.setAttribute = function (name, v) {
    if (this instanceof HTMLScriptElement && String(name).toLowerCase() === 'type' && off(v))
      v = 'text/x-dpdp-lens-off';
    return setAttribute.call(this, name, v);
  };
})();"""
BROWSER_ARGS = [
    "--js-flags=--max-old-space-size=512",  # a memory-eating page crashes fast (SEC-BRW-04)
    "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",  # SEC-BRW-09
    "--disable-quic",  # no HTTP/3 over UDP: every byte goes to the proxy over TCP
]
REDACTED = "[cookie value]"
BLOCKED_STATUS = {401, 403, 429}
CHALLENGE = re.compile(
    r"cf-chl|challenge-platform|captcha-delivery|px-captcha", re.IGNORECASE
)
RENDERABLE = ("text/html", "application/xhtml+xml", "text/plain")
# Requests refused as request forgery (task 2.6), one JSON object per line, written as
# they happen so a killed scan keeps them too. The worker turns each into an audit row.
BLOCKED_FILE = "blocked.jsonl"
MAX_BLOCKED = 100  # distinct records per scan; a page cannot flood the audit log
# Every scan's requests carry its own proxy user name, so each refusal in the proxy's
# log names its scan (task 4.8, squid.conf). A label, not a secret: the password is fixed.
PROXY_USER = re.compile(r"scan-[0-9a-f]{32}")
PROXY_PASSWORD = "scan"


def proxy_settings(server: str, user: str | None = None) -> dict:
    """Playwright proxy settings for one scan; ``user`` defaults to a fresh random one."""
    user = user or f"scan-{secrets.token_hex(16)}"
    if not PROXY_USER.fullmatch(user):
        raise ValueError(f"proxy user must look like scan-<32 hex>, not {user!r}")
    return {"server": server, "username": user, "password": PROXY_PASSWORD}


NO_PROXY = (
    "a proxy is required: start the egress proxy (docker compose up -d proxy) and pass "
    "--proxy http://127.0.0.1:3128, or pass --no-proxy to scan without one"
)
NO_PROXY_WARNING = (
    "warning: --no-proxy: the browser connects directly, so private and internal "
    "addresses are not fully blocked (redirects of images and frames, and DNS answers "
    "that change, go past the collector's checks). Use it only for trusted sites."
)


def open_browser(playwright, proxy, no_proxy=False):
    """The one place a browser is started; nothing else in the code starts one.

    With ``DPDP_BROWSER_WS`` set (compose sets it for the workers) the browser is a fresh
    Chromium in the sandboxed browser container, started for this connection and driven
    over it; its only way out is the egress proxy (docs/how-it-works/sandbox.md).
    Otherwise it starts here, as for ``dpdp audit`` on this machine. Without a proxy it
    refuses to start unless ``no_proxy`` says so: a local Chromium follows sub-resource
    and frame redirects, and resolves names again, past the collector's checks (2.6).
    """
    if not proxy and not no_proxy:
        raise RuntimeError(NO_PROXY)
    endpoint = os.environ.get("DPDP_BROWSER_WS")
    if not endpoint:
        return playwright.chromium.launch(proxy=proxy, args=BROWSER_ARGS)
    if not proxy:
        # The sandboxed browser can reach nothing but the proxy, so every scan would end
        # as "robots" (cannot determine). Fail loudly instead.
        raise RuntimeError("DPDP_BROWSER_WS is set, so a proxy is required (--proxy)")
    # The browser server (playwright run-server --unsafe) takes its launch options from
    # us. Never pass expose_network: it would tunnel the browser's traffic out through
    # this process, around the proxy.
    options = {"args": BROWSER_ARGS, "chromiumSandbox": True, "proxy": proxy}
    return playwright.chromium.connect(
        endpoint, headers={"x-playwright-launch-options": json.dumps(options)}
    )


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
    max_file_bytes: int = 10_000_000  # also the largest document the gate will show
    max_scan_bytes: int = 50_000_000
    max_frames_per_visit: int = 20  # iframe documents; more are refused
    max_log_entries: int = 5000  # actions.json and each visit's events


class Refused(Exception):
    """A page load the rules do not allow. ``reason`` is what gets recorded."""


class Stop(Exception):
    """The scan ends. ``status`` is ``robots``, ``blocked``, ``denied`` or ``failed: ...``."""

    def __init__(self, status, detail=""):
        super().__init__(status)
        self.status, self.detail = status, detail


def scrub_url(url: str, limit: int = 2000) -> str:
    """Drop query values, bare query tokens, user:password@ and the fragment; keep keys."""
    parts = urlsplit(url)
    keys = [p.split("=", 1)[0] for p in parts.query.split("&") if "=" in p]
    host = parts.hostname or ""
    if ":" in host:
        host = f"[{host}]"
    try:
        port = parts.port
    except ValueError:
        port = None
    netloc = f"{host}:{port}" if port else host
    query = "&".join(f"{k}=" for k in keys)
    return urlunsplit((parts.scheme, netloc, parts.path, query, ""))[:limit]


URL_IN_TEXT = re.compile(r"\b(?:https?|wss?)://[^\s\"'<>]+")


def scrub_text(text: str, limit: int = 500) -> str:
    """Scrub every URL inside a message (Playwright errors quote the full URL)."""
    return URL_IN_TEXT.sub(lambda m: scrub_url(m.group()), str(text))[:limit]


def redact(text: str, cookies: list[dict]) -> str:
    """Replace each cookie value found in saved page text.

    ponytail: values shorter than 8 characters are left ("1", "en", "accept"): they
    identify nobody and replacing them would garble the page. Lower it if one does.
    """
    for value in {c.get("value", "") for c in cookies}:
        if len(value) >= 8:
            text = text.replace(value, REDACTED).replace(
                quote(value, safe=""), REDACTED
            )
    return text


def _children() -> dict[int, list[int]]:
    """Parent pid -> child pids, read from /proc (Linux). Empty elsewhere."""
    kids: dict[int, list[int]] = {}
    for name in os.listdir("/proc") if os.path.isdir("/proc") else ():
        if not name.isdigit():
            continue
        try:
            with open(f"/proc/{name}/stat") as stat:
                ppid = int(stat.read().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            continue
        kids.setdefault(ppid, []).append(int(name))
    return kids


def _tree(roots) -> list[int]:
    kids, out, todo = _children(), [], list(roots)
    while todo:
        pid = todo.pop()
        out.append(pid)
        todo += kids.get(pid, [])
    return out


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
        proxy_user=None,
        no_proxy=False,
        ignore_https_errors=False,
        deny=None,
        clock=time.monotonic,
        sleep=time.sleep,
    ):
        if not proxy and not no_proxy:  # before anything starts (see open_browser)
            raise RuntimeError(NO_PROXY)
        self.target, self.out, self.limits = target, Path(out), limits
        self.proxy = proxy_settings(proxy, proxy_user) if proxy else None
        self.no_proxy = no_proxy
        self.ignore_https_errors = ignore_https_errors
        # None: read data/deny-list.txt, so a caller cannot skip the check by forgetting it.
        self.deny = (
            denylist.load() if deny is None else {denylist.normalize(d) for d in deny}
        )
        self.clock, self.sleep = clock, sleep
        self.out.mkdir(parents=True, exist_ok=True)
        self.evidence = Evidence(self.out, limits)
        self.actions, self.visits, self.loads = [], [], []
        self.robots: dict[str, dict] = {}  # origin -> {"status", "rules"}
        self.status, self.detail = "ok", ""
        self.stopped = False
        self.rendered = 0  # pages actually shown (not redirects, not refused downloads)
        self.clicks = 0
        self.robots_files: dict[str, str] = {}
        self.watchdog = None
        self.reserved = 0  # page loads held back for a later step; only ever tightens
        self.blocks: dict = {}  # facts blocks other collectors add before finish()
        self._blocked: set = set()  # request-forgery records already written

    # --- lifecycle ---

    def __enter__(self):
        self.started = self.clock()
        self.started_at = datetime.now(UTC)
        before = set(_children().get(os.getpid(), []))
        self._pw = sync_playwright().start()
        # The Playwright driver we just started; the browser runs under it.
        self._driver = set(_children().get(os.getpid(), [])) - before
        # The hard stop: a page can hang page.title() or page.content() for ever, so a
        # timer kills the browser at the site deadline whatever the main thread is doing.
        # ponytail: one scan per process; two collectors in one process would race here.
        self.watchdog = threading.Timer(self.limits.site_s, self._kill)
        self.watchdog.daemon = True
        self.watchdog.start()
        self.browser = open_browser(self._pw, self.proxy, self.no_proxy)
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
        if self.watchdog:
            self.watchdog.cancel()
        for visit in self.visits:
            visit.close()
        for close in (self.api.dispose, self.browser.close):
            try:
                close()
            except PlaywrightError:
                pass  # the watchdog already killed the browser
        self._pw.stop()
        self.finish()

    def _kill(self):
        """Watchdog thread: end the scan and kill the driver and browser processes."""
        self.end("failed: time", "the watchdog closed the browser at the site deadline")
        for pid in _tree(self._driver):
            try:
                os.kill(pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass

    def log(self, action, url=None, reason=None, **extra):
        entry = {
            "t": round(self.clock() - self.started, 3),
            "at": datetime.now(UTC).isoformat(timespec="seconds"),
            "action": action,
        }
        if url is not None:
            entry["url"] = scrub_url(url, self.limits.max_url_chars)
        if reason:
            entry["reason"] = scrub_text(reason)
        if len(self.actions) < self.limits.max_log_entries:
            self.actions.append(entry | extra)
        elif self.actions[-1]["action"] != "log truncated":
            self.actions.append(
                {"t": entry["t"], "at": entry["at"], "action": "log truncated"}
            )

    def end(self, status, detail=""):
        if not self.stopped:
            self.status, self.detail, self.stopped = status, scrub_text(detail), True
            self.log("stop", reason=f"{status} {detail}".strip())

    def remaining(self) -> float:
        return self.limits.site_s - (self.clock() - self.started)

    # --- the rules, checked before every page load ---

    def robots_allows(self, url) -> bool:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self.robots:
            if len(self.robots) >= self.limits.max_pages:
                raise Refused("robots.txt fetch limit reached")
            try:
                self.robots[origin] = self._fetch_robots(origin)
            except (Refused, Stop):
                # Refused as request forgery: kept as "everything disallowed", so the
                # same robots.txt is never fetched again in a loop.
                self.robots[origin] = {"status": None, "rules": None}
                raise
        rules = self.robots[origin]["rules"]
        path = parts.path + (f"?{parts.query}" if parts.query else "")
        return rules is not None and rules.allows(TOKEN, path or "/")

    def _fetch_robots(self, origin) -> dict:
        """RFC 9309: 4xx = no rules; 5xx or unreachable = everything disallowed."""
        url, cap = f"{origin}/robots.txt", 512_000  # RFC 9309 asks for at least 500 KiB
        body, hop = "", url
        status, reason = None, "more than 5 redirects"
        try:
            # RFC 9309: follow at least 5 redirects. Followed here, not by Playwright, so
            # each hop passes the request-forgery check first (task 2.6).
            for _ in range(6):
                reply = self.api.get(hop, max_redirects=0, timeout=10_000)
                location = reply.headers.get("location")
                if 300 <= reply.status < 400 and location:
                    reply.dispose()
                    hop = urljoin(hop, location)
                    if why := self.screen(hop, "robots"):
                        self.forgery("robots", why)
                    continue
                headers = reply.headers
                status, reason = reply.status, f"status {reply.status}"
                if status < 300:
                    size = int(headers.get("content-length") or 0)
                    # ponytail: Playwright buffers the whole reply before we see it; the
                    # content-length check spares our memory; the proxy caps plain HTTP.
                    data = b"" if size > self.limits.max_file_bytes else reply.body()
                    body = data[:cap].decode("utf-8", "replace")
                reply.dispose()
                self.proxy_refused(hop, headers, "robots")
                break
        except PlaywrightError as error:
            self.proxy_refused(hop, str(error), "robots")  # a refused tunnel
            status, reason = None, str(error).splitlines()[0]
        if status is not None and status < 500:
            rules = Robots(body)  # 4xx: no robots.txt, so nothing is disallowed
        else:
            rules = None  # 5xx or unreachable: assume complete disallow
        self.log("robots", url, reason=reason)
        if status is not None and status < 300:
            self.robots_files[origin] = self.evidence.put(body.encode(), "txt")
        return {"status": status, "rules": rules}

    # --- request forgery (task 2.6, docs/how-it-works/request-forgery.md) ---

    def screen(self, url, kind, dns=True) -> str | None:
        """None if ``url`` may be requested; else why not, recorded for the audit log.

        Behind a proxy the name is resolved here only when ``DPDP_DNS_SERVER`` says where
        (in compose the worker has no DNS of its own); a name that does not resolve here
        is then left to the proxy, which resolves it itself and is the binding check.
        """
        schemes = ("ws", "wss") if kind == "websocket" else ("http", "https")
        try:
            _, host = urlcheck.check(url, schemes)
            if dns and (self.proxy is None or os.environ.get("DPDP_DNS_SERVER")):
                urlcheck.check_dns(host, need_address=self.proxy is None)
        except urlcheck.Blocked as blocked:
            if kind == "subresource" and blocked.reason == "bad-url":
                return None  # an odd sub-resource URL is the proxy's to judge
            self.blocked(url, "collector", kind, blocked.reason, blocked.address)
            return blocked.reason
        return None

    def blocked(self, url, stage, kind, reason, address_type=None):
        """Record one refused request (stage: collector or proxy) in blocked.jsonl."""
        record = {"stage": stage, "kind": kind, "reason": reason,
                  "address_type": address_type,
                  "url": scrub_url(url, self.limits.max_url_chars)}  # fmt: skip
        key = tuple(record.values())
        if key in self._blocked or len(self._blocked) >= MAX_BLOCKED:
            return
        self._blocked.add(key)
        with open(self.out / BLOCKED_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
        self.log("request blocked", url, reason=f"{stage}: {kind} {reason}")

    def forgery(self, kind, reason):
        """Raise for a request refused as request forgery: ``Stop`` if no page has been
        shown yet (the scan cannot start), else ``Refused`` (this load only)."""
        detail = f"{kind} refused: {reason}"
        if not self.rendered:
            raise Stop("failed: request forgery", detail)
        raise Refused(f"request forgery: {detail}")

    def proxy_refused(self, url, headers, kind):
        """Raise if this reply is the egress proxy refusing the request (recorded)."""
        if self.proxy and (why := urlcheck.proxy_refusal(headers)):
            self.blocked(url, "proxy", kind, why)
            self.forgery(kind, why)

    def admit(self, url, kind="navigation"):
        """Raise ``Refused`` or ``Stop`` unless a page load of ``url`` may happen now.

        ``kind``: navigation, or redirect (a hop the visit follows), for the audit log.
        """
        if self.stopped:
            raise Refused(f"scan already ended: {self.status}")
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https"):
            raise Refused("not an http(s) page")
        if why := self.screen(url, kind):
            self.forgery(kind, why)
        if denylist.denied(parts.hostname, self.deny):
            raise Stop("denied", "the domain asked not to be scanned")
        if self.remaining() <= 0:
            raise Stop("failed: time", f"{self.limits.site_s:.0f} s limit")
        # Budget and gap come before robots.txt, so robots fetches are bounded too.
        if len(self.loads) >= self.limits.max_pages - self.reserved:
            held = f" ({self.reserved} held back)" if self.reserved else ""
            raise Refused(f"page limit of {self.limits.max_pages} reached{held}")
        if self.loads:
            wait = self.loads[-1] + self.limits.min_gap_s - self.clock()
            if wait > 0:
                self.sleep(wait)
        if not self.robots_allows(url):
            if (
                not self.rendered
            ):  # nothing shown yet: the site as a whole is off limits
                raise Stop(
                    "robots", "robots.txt disallows this page or could not be read"
                )
            raise Refused("robots.txt disallows this page")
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
            host = urlsplit(self.target).hostname or ""
            facts.runtime = runtime_facts(first.record(), host, evidence)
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
        self.frames = 0  # iframe documents loaded in this visit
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
        self.context.add_init_script(NO_SPECULATION)
        self.context.route("**/*", self._gate)
        self.context.route_web_socket(lambda url: True, self._websocket)
        self._kind = "navigation"  # or "redirect" while goto follows a hop
        self.page = self.context.new_page()
        self.context.on("page", self._popup)
        self.page.on("request", self._request)
        self.page.on("response", self._response)
        self.page.on("dialog", self._dialog)
        self.page.on("crash", lambda _: self._crashed())
        self.crashed = False

    # --- browser events ---

    def _gate(self, route, request):
        """Every request of this visit passes here; page loads get the full rules."""
        if "prefetch" in request.headers.get("sec-purpose", "").lower():
            route.abort("blockedbyclient")  # we load only what a visitor is shown
            return
        if not request.is_navigation_request():
            # Sub-resources are part of the page; the address check only (no DNS).
            if self.c.screen(request.url, "subresource", dns=False):
                route.abort("blockedbyclient")
            else:
                route.continue_()
            return
        try:
            frame = request.frame
        except PlaywrightError:  # a popup's first request comes before its frame exists
            frame = None
        if frame is not None and frame.parent_frame is not None:
            self._subframe(route, request)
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
            self.c.admit(request.url, self._kind)
            try:
                reply = route.fetch(max_redirects=0, timeout=self._timeout_ms())
            except PlaywrightError as error:  # a refused tunnel shows up as an error
                self.c.proxy_refused(request.url, str(error), self._kind)
                raise
            self.c.proxy_refused(request.url, reply.headers, self._kind)
        except Refused as refusal:
            self.c.log("refused", request.url, reason=str(refusal))
            route.abort("blockedbyclient")
            return
        except Stop as stop:
            self.c.end(stop.status, stop.detail)
            route.abort("blockedbyclient")
            return
        except PlaywrightError as error:
            self.note(f"fetch failed: {str(error).splitlines()[0]}")
            route.abort("failed")
            return
        cap = self.c.limits.max_file_bytes
        size = int(reply.headers.get("content-length") or 0)
        # ponytail: a chunked reply is already buffered by Playwright when we measure it;
        # the egress proxy caps plain-HTTP ones. A declared size is refused without reading.
        if size > cap or (not size and len(reply.body()) > cap):
            self.event("document refused", request.url, f"over {cap} bytes")
            route.fulfill(status=204, body=b"")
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
        body = reply.body()
        if SPECULATION_TAG.search(body) or "speculation-rules" in headers:
            body = SPECULATION_TAG.sub(rb"\1text/x-dpdp-lens-off", body)
            kept = {k: v for k, v in headers.items() if k != "speculation-rules"}
            route.fulfill(status=reply.status, headers=kept, body=body)
            return
        route.fulfill(response=reply)

    def _subframe(self, route, request):
        """An iframe document is part of the page that embeds it, like an image, but:
        GET only (a form aimed at a frame is never sent) and at most
        ``max_frames_per_visit`` per visit, so a page cannot reload frames for ever."""
        if request.method != "GET":
            self.event("frame refused", request.url, f"{request.method} is never sent")
            route.abort("blockedbyclient")
        elif self.frames >= self.c.limits.max_frames_per_visit:
            self.note(f"frames refused after {self.c.limits.max_frames_per_visit}")
            route.abort("blockedbyclient")
        elif self.c.screen(request.url, "subresource", dns=False):
            route.abort("blockedbyclient")
        else:
            self.frames += 1
            route.continue_()

    def _websocket(self, ws):
        """Every WebSocket of the page: checked like a page load, then connected (still
        through the proxy). A refused one is closed before it opens."""
        if self.c.stopped or self.c.screen(ws.url, "websocket"):
            ws.close()
        else:
            ws.connect_to_server()

    def _response(self, response):
        """A sub-resource the proxy refused: its 403 carries the proxy's reason."""
        if self.c.proxy and (why := urlcheck.proxy_refusal(response.headers)):
            self.c.blocked(response.url, "proxy", "subresource", why)

    def _request(self, request):
        if len(self.requests) >= self.c.limits.max_requests_per_visit:
            self.note(f"requests truncated at {self.c.limits.max_requests_per_visit}")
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
        reason = scrub_text(reason) if reason else None
        if len(self.events) < self.c.limits.max_log_entries:
            self.events.append(
                {
                    "event": kind,
                    "url": scrub_url(url) if url else None,
                    "reason": reason,
                }
            )
        self.c.log(kind, url, reason=reason, visit=self.id)

    def note(self, text):
        text = scrub_text(text, 300)
        if text not in self.notes and len(self.notes) < 100:
            self.notes.append(text)

    def _timeout_ms(self) -> float:
        left = min(self.c.limits.page_timeout_s, self.c.remaining())
        return max(left, 0.1) * 1000

    # --- what the caller may do ---

    def goto(self, url, follow=True) -> bool:
        """Load ``url`` through the gate, one counted hop per redirect. True if a page showed."""
        self._loaded = False
        for hop in range(self.c.limits.max_redirects + 1):
            self._redirect = None
            self._kind = "redirect" if hop else "navigation"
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
        self._kind = "navigation"  # what the page starts itself from now on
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
            self.note(
                f"network never went idle; cut off after {self.c.limits.settle_s:g} s"
            )
        if self.crashed:
            self.close()
            return False
        return True

    def _navigation_error(self, error):
        message = scrub_text(str(error).splitlines()[0], 200)
        if self.crashed or "crash" in message.lower():
            self._crashed()
        elif "ERR_BLOCKED_BY_CLIENT" in message or "ERR_ABORTED" in message:
            pass  # refused or cancelled by us; already logged
        elif "Timeout" in message:
            self.note(f"load timed out: {message}")
        elif not self.hops and not self.c.rendered:  # the site never showed a page
            self.c.end("failed: error", message)
        else:
            self.note(f"navigation error: {message}")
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

    def click_consent(self, locator, banner=None) -> bool:
        """Click a consent-banner button. Anything that is not one is refused, not clicked.

        ``banner`` is the banner container the button must sit in (a Locator, an
        ElementHandle or a CSS selector), as found by the consent module (1.5).
        """
        if isinstance(banner, str):
            banner = self.page.locator(banner).first
        if banner is not None and not hasattr(banner, "as_element"):
            banner = banner.element_handle(timeout=5000)  # a Locator
        info = locator.evaluate(
            """(e, b) => ({tag: e.tagName.toLowerCase(), role: e.getAttribute('role') || '',
                      type: (typeof e.type === 'string' ? e.type : '').toLowerCase(),
                      form: !!e.form, href: e.getAttribute('href'),
                      inBanner: !!b && b !== e && b.contains(e),
                      bannerTag: b ? b.tagName.toLowerCase() : '',
                      text: (e.innerText || e.value || e.getAttribute('aria-label') || '')
                              .trim().slice(0, 80)})""",
            banner,
            timeout=5000,
        )
        buttonish = (
            info["tag"] in ("button", "a")
            or info["role"] == "button"
            or (info["tag"] == "input" and info["type"] in ("button", "submit"))
        )
        problem = None
        if banner is None:
            problem = "no banner container given"
        elif info["bannerTag"] in ("body", "html"):
            problem = "the banner container is the whole page"
        elif not info["inBanner"]:
            problem = "the element is not inside the banner"
        elif not buttonish:
            problem = f"<{info['tag']}> is not a button"
        elif info["form"] and info["type"] in ("submit", "reset", "image"):
            problem = "it would submit or reset a form"
        elif (
            info["tag"] == "a"
            and info["href"]
            and not info["href"].startswith(("#", "javascript:"))
        ):
            problem = "a link that leaves the page; use follow_link"
        elif DANGER_WORDS.search(info["text"]):
            problem = f"text {info['text']!r} is not only consent wording"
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
        self._settle()
        return True

    def _settle(self, quiet_s=0.5):
        """Wait until no request starts for ``quiet_s``, at most ``settle_s``.

        Not ``wait_for_load_state("networkidle")``: that state fires once per page load,
        so after a click it returns at once and the snapshot misses what the click set off.
        """
        count, waited = -1, 0.0
        while count != len(self.requests) and waited < self.c.limits.settle_s:
            count = len(self.requests)
            self.page.wait_for_timeout(quiet_s * 1000)
            waited += quiet_s
        if count != len(self.requests):
            self.note("network never went idle after the click")

    def read(self, script):
        """Run one of our own read-only DOM scripts. None if the page could not be read."""
        if self.closed:
            return None
        try:
            return self.page.evaluate(script)
        except PlaywrightError as error:
            self.note(f"page not read: {str(error).splitlines()[0][:200]}")
            return None

    def snapshot(self, label):
        """Save what the page looks like now: screenshot, HTML, text and cookie flags."""
        if self.closed:
            return None
        shot = {"label": label, "after": self.action_id, "notes": []}
        try:
            shot["url"] = scrub_url(self.page.url, self.c.limits.max_url_chars)
            shot["title"] = self.page.title()[:300]
            cookies = self.context.cookies()
            shot["cookies"] = [cookie_record(c) for c in cookies]
            text_cap = self.c.limits.max_text_chars
            files = (
                ("screenshot", lambda: self.page.screenshot(timeout=10_000), "png"),
                ("html", lambda: redact(self.page.content(), cookies).encode(), "html"),
                (
                    "text",
                    lambda: redact(
                        self.page.locator("body").inner_text(timeout=5000)[:text_cap],
                        cookies,
                    ).encode(),
                    "txt",
                ),
            )
            for key, make, ext in files:
                try:
                    shot[key] = self.c.evidence.put(make(), ext)
                except (PlaywrightError, Refused) as error:
                    shot[key] = None
                    shot["notes"].append(
                        scrub_text(f"{key}: {str(error).splitlines()[0]}")
                    )
        except Stop as stop:
            self.c.end(stop.status, stop.detail)
        except PlaywrightError as error:
            shot["notes"].append(scrub_text(str(error).splitlines()[0]))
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
