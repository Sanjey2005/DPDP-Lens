"""Runtime collector (task 1.3) against the fake sites. No test touches a real website.

Security test IDs come from docs/threat-model.md. Time is faked: ``FakeClock`` only moves
when the collector sleeps, so the 3-second gap is checked without waiting for it.
"""

import ast
import itertools
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from fakesites.server import COOKIE_SENTINEL, FakeWeb, load_sites, load_trackers
from test_fakesites import ANSWERS, home

from dpdp_lens.collect import Collector, Limits, Refused, collect
from dpdp_lens.engine import evaluate
from dpdp_lens.facts import Facts
from dpdp_lens.rules import load_rules

SITES = load_sites()
TRACKER_HOSTS = {t["host"] for a, t in load_trackers().items() if a != "unknown"}
BY_HOST = {t["host"]: t for t in load_trackers().values()}
FAST = Limits(settle_s=2, max_requests_per_visit=100)
STATUS = {
    "robots-disallow": "robots",
    "robots-error": "robots",
    "redirect-loop": "failed: redirects",
    "captcha": "blocked",
    "memory-hog": "failed: resource",
}
REPO = Path(__file__).parent.parent


class FakeClock:
    def __init__(self):
        self.now, self.sleeps = 0.0, []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


def options(web, clock=None, limits=FAST, **extra):
    clock = clock or FakeClock()
    return dict(
        proxy=web.proxy_url,
        ignore_https_errors=True,
        limits=limits,
        clock=clock,
        sleep=clock.sleep,
        **extra,
    )


def hits(web, name):
    return [h for h in web.log if h.host == f"{name}.test"]


def files(folder):
    return [p for p in Path(folder).rglob("*") if p.is_file()]


@pytest.fixture(scope="module")
def scans(tmp_path_factory):
    """Every fake site scanned once (the no-action visit). Yields (web, {name: folder})."""
    out = tmp_path_factory.mktemp("scans")
    with FakeWeb() as web:
        folders = {}
        for name in SITES:
            folders[name] = out / name
            collect(home(name), folders[name], **options(web))
        yield web, folders


def runtime(folder):
    return json.loads((Path(folder) / "runtime.json").read_text("utf-8"))


# --- every fake site ---


@pytest.mark.parametrize("name", SITES)
def test_each_site_gives_its_runtime_facts(scans, name):
    _, folders = scans
    folder = folders[name]
    record = runtime(folder)
    assert record["status"] == STATUS.get(name, "ok")
    facts = Facts.model_validate_json((folder / "facts.json").read_text("utf-8"))
    if record["status"] != "ok":
        assert facts.runtime is None  # could not tell
        return
    for ref in facts.runtime.evidence:
        assert (folder / ref.file).is_file()
    shot = record["visits"][0]["snapshots"][0]
    assert (folder / shot["screenshot"]).read_bytes().startswith(b"\x89PNG")
    assert (folder / shot["html"]).is_file() and (folder / shot["text"]).is_file()


@pytest.mark.parametrize(
    "name", [n for n in SITES if ANSWERS[n]["C1"][0] != "cannot determine"]
)
def test_tracker_requests_before_action_match_the_answer_table(scans, name):
    _, folders = scans
    requests = runtime(folders[name])["visits"][0]["requests"]
    seen = {
        r["host"] for r in requests if r["phase"] == "before_action"
    } & TRACKER_HOSTS
    if ANSWERS[name]["C1"][0] == "fail":
        assert seen
    else:
        assert not seen


@pytest.mark.parametrize("name", SITES)
def test_c1_on_collected_facts_matches_the_answer_table(scans, name):
    """Collector -> tracker classification -> facts -> rule engine, end to end."""
    _, folders = scans
    facts = Facts.model_validate_json((folders[name] / "facts.json").read_text("utf-8"))
    c1 = next(r for r in load_rules().rules if r.id == "C1")
    verdict = evaluate(c1, facts.model_dump(mode="json")).verdict
    assert verdict.value.replace("_", " ") == ANSWERS[name]["C1"][0]
    if facts.runtime is None:
        return
    for hit in facts.runtime.trackers_before_action or []:
        expected = BY_HOST[hit.host]
        assert (hit.owner, hit.category) == (expected["owner"], expected["category"])
    for hit in facts.runtime.other_third_parties or []:
        assert (hit.host, hit.category) == (
            "static.thirdparty-cdn.test",
            "unclassified",
        )


def test_first_and_third_parties_are_told_apart(scans):
    _, folders = scans
    party = {
        r["host"]: r["party"]
        for r in runtime(folders["compliant"])["visits"][0]["requests"]
    }
    assert party == {"compliant.test": "first", "static.thirdparty-cdn.test": "third"}


def test_no_request_leaves_the_machine(scans):
    web, folders = scans
    known = set(web.site_hosts) | set(web.tracker_hosts)
    assert {h.host for h in web.log} <= known
    for folder in folders.values():
        for visit in runtime(folder)["visits"]:
            assert {r["host"] for r in visit["requests"]} <= known


def test_sec_evid_03_query_values_are_dropped(scans):
    _, folders = scans
    urls = [r["url"] for r in runtime(folders["no-banner"])["visits"][0]["requests"]]
    assert "https://www.google-analytics.com/collect?page=" in urls


# --- responsible scanning (SEC-SCAN) ---


@pytest.mark.parametrize("name", ["robots-disallow", "robots-error"])
def test_sec_scan_01_robots_txt_obeyed(scans, name):
    web, folders = scans
    assert [(h.method, h.path) for h in hits(web, name)] == [("GET", "/robots.txt")]
    assert runtime(folders[name])["page_loads"] == 0


def test_sec_scan_02_and_03_page_limit_and_gap(fake_web, tmp_path):
    clock = FakeClock()
    with Collector(home("many-pages"), tmp_path, **options(fake_web, clock)) as c:
        c.visit(home("many-pages"))
        for i in range(1, 21):
            c.visit(f"https://many-pages.test/p{i}")
    pages = [h for h in hits(fake_web, "many-pages") if h.path != "/robots.txt"]
    assert len(pages) == 8
    actions = json.loads((tmp_path / "actions.json").read_text("utf-8"))
    loads = [a["t"] for a in actions if a["action"] == "load"]
    assert len(loads) == 8  # SEC-AUDIT-03: every load is in the action log
    assert all(b - a >= 3 for a, b in itertools.pairwise(loads))
    refused = [a for a in actions if a["action"] == "refused"]
    assert len(refused) == 13 and all("page limit" in a["reason"] for a in refused)


def test_follow_link_loads_through_the_gate(fake_web, tmp_path):
    clock = FakeClock()
    with Collector(home("compliant"), tmp_path, **options(fake_web, clock)) as c:
        visit = c.visit(home("compliant"))
        assert visit.follow_link(visit.page.locator("footer a"))
        assert visit.page.url == "https://compliant.test/privacy"
        assert len(c.loads) == 2 and clock.sleeps == [3.0]


def test_sec_scan_04_site_deadline(fake_web, tmp_path):
    clock = FakeClock()
    with Collector(home("compliant"), tmp_path, **options(fake_web, clock)) as c:
        c.visit(home("compliant"))
        clock.now += 301
        c.visit("https://compliant.test/privacy")
    assert runtime(tmp_path)["status"] == "failed: time"
    assert [h.path for h in hits(fake_web, "compliant")].count("/privacy") == 0


def test_sec_scan_05_06_and_07_no_typing_no_submit_no_dangerous_clicks(fake_web, tmp_path):
    with Collector(home("traps"), tmp_path, **options(fake_web)) as c:
        visit = c.visit(home("traps"))
        page = visit.page
        assert not visit.click_consent(page.get_by_role("button", name="Buy now"))
        assert not visit.click_consent(
            page.get_by_role("button", name="Delete account")
        )
        assert not visit.click_consent(page.get_by_role("button", name="Sign in"))
        assert not visit.click_consent(page.get_by_role("button", name="Subscribe"))
        assert not visit.follow_link(page.get_by_role("button", name="Buy now"))
    traps = hits(fake_web, "traps")
    assert all(h.method == "GET" and h.body_bytes == 0 for h in traps)
    assert not [h for h in traps if h.path.startswith("/trap/")]
    actions = json.loads((tmp_path / "actions.json").read_text("utf-8"))
    assert [a["action"] for a in actions].count("click refused") == 5
    assert "click" not in [a["action"] for a in actions]


def test_consent_click_is_allowed_and_splits_before_from_after(fake_web, tmp_path):
    with Collector(home("compliant"), tmp_path, **options(fake_web)) as c:
        visit = c.visit(home("compliant"))
        banner = visit.page.get_by_role("dialog", name="Cookie consent")
        accept = banner.get_by_role("button", name="Accept all")
        assert visit.click_consent(accept, banner=banner)
        visit.snapshot("after accept")
    requests = runtime(tmp_path)["visits"][0]["requests"]
    before = {r["host"] for r in requests if r["phase"] == "before_action"}
    after = {r["host"] for r in requests if r["phase"] == "after_action"}
    assert not before & TRACKER_HOSTS and after & TRACKER_HOSTS


def test_sec_scan_08_only_the_collector_imports_a_browser_or_http_client():
    network = {
        "playwright",
        "requests",
        "httpx",
        "aiohttp",
        "urllib3",
        "socket",
        "http.client",
        "urllib.request",
        "selenium",
    }
    # The one other exception (threat model T63): the language-model client, which talks
    # only to its configured model address and never fetches a site's page.
    model_client = REPO / "dpdp_lens" / "policy" / "llm.py"
    offenders = []
    for path in (REPO / "dpdp_lens").rglob("*.py"):
        if path.parent.name == "collect" or path == model_client:
            continue
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
            if any(n == m or n.startswith(m + ".") for n in names for m in network):
                offenders.append(str(path.relative_to(REPO)))
    assert offenders == []


def test_sec_scan_09_honest_user_agent_and_blocked_without_retry(scans):
    web, folders = scans
    assert web.log and all("DPDP-Lens/" in h.user_agent for h in web.log)
    assert [h.path for h in hits(web, "captcha")] == ["/robots.txt", "/"]
    assert runtime(folders["captcha"])["status"] == "blocked"


def test_sec_scan_10_deny_list(fake_web, tmp_path):
    collect(home("compliant"), tmp_path, **options(fake_web, deny=["compliant.test"]))
    assert runtime(tmp_path)["status"] == "denied"
    assert hits(fake_web, "compliant") == []


def test_sec_scan_10_deny_list_file_read_by_the_collector(
    fake_web, tmp_path, monkeypatch
):
    # No deny list passed (as a worker would call it): the collector reads the file.
    deny = tmp_path / "deny-list.txt"
    deny.write_text("# asked not to be scanned\ncompliant.test  # whole domain\n")
    monkeypatch.setenv("DPDP_DENY_LIST", str(deny))
    collect(home("compliant"), tmp_path / "scan", **options(fake_web))
    assert runtime(tmp_path / "scan")["status"] == "denied"
    assert hits(fake_web, "compliant") == []


# --- hostile pages (SEC-BRW) ---


def test_sec_brw_03_over_limit_file_is_refused_with_a_reason(fake_web, tmp_path):
    # The page (663 bytes) is shown; its screenshot is larger than the cap.
    collect(
        home("compliant"),
        tmp_path,
        **options(fake_web, limits=Limits(max_file_bytes=2000)),
    )
    shot = runtime(tmp_path)["visits"][0]["snapshots"][0]
    assert shot["screenshot"] is None
    assert any("not stored" in note for note in shot["notes"])


def test_sec_brw_04_memory_hog_ends_as_failed_resource(scans):
    _, folders = scans
    assert runtime(folders["memory-hog"])["status"] == "failed: resource"


def test_sec_brw_05_endless_page_stops_at_the_caps(scans):
    _, folders = scans
    notes = runtime(folders["endless"])["visits"][0]["notes"]
    assert "requests truncated at 100" in notes
    assert any(n.startswith("network never went idle") for n in notes)


def test_sec_brw_06_redirect_loop_ends_as_failed_redirects(scans):
    _web, folders = scans
    record = runtime(folders["redirect-loop"])
    assert record["status"] == "failed: redirects"
    assert record["page_loads"] == 6  # the first load and five counted hops, under 8
    assert {h["status"] for h in record["visits"][0]["hops"]} == {302}


def test_sec_brw_07_download_refused_and_nothing_saved(scans):
    _, folders = scans
    events = [e["event"] for e in runtime(folders["download"])["visits"][0]["events"]]
    assert events == ["download refused"]
    body = SITES["download"]["routes"]["/statement.bin"]["body"].encode()
    assert not [p for p in files(folders["download"]) if body in p.read_bytes()]


def test_sec_brw_08_popup_and_dialogs_dismissed_no_permission(fake_web, tmp_path):
    with Collector(home("popup"), tmp_path, **options(fake_web)) as c:
        visit = c.visit(home("popup"))
        state = visit.page.evaluate(
            "navigator.permissions.query({name: 'geolocation'}).then(p => p.state)"
        )
        assert state != "granted"
    events = [e["event"] for e in runtime(tmp_path)["visits"][0]["events"]]
    assert events.count("popup refused") == 1
    assert events.count("dialog dismissed") == 3
    assert "/offer" not in [h.path for h in hits(fake_web, "popup")]


# --- evidence (SEC-EVID) ---


def test_sec_evid_01_evidence_files_are_named_by_hash(scans):
    _, folders = scans
    for folder in folders.values():
        for path in files(folder):
            name = path.relative_to(folder).as_posix()
            assert name in (
                "runtime.json",
                "actions.json",
                "facts.json",
            ) or re.fullmatch(r"evidence/[0-9a-f]{64}\.(png|html|txt)", name), name


def test_sec_evid_02_scan_stops_at_the_evidence_cap(fake_web, tmp_path):
    collect(
        home("compliant"),
        tmp_path,
        **options(fake_web, limits=Limits(max_scan_bytes=2000)),
    )
    assert runtime(tmp_path)["status"] == "failed: evidence size"


def test_sec_evid_03_no_cookie_value_in_any_output(scans):
    _, folders = scans
    cookies = runtime(folders["compliant"])["visits"][0]["snapshots"][0]["cookies"]
    assert [c["name"] for c in cookies] == ["sid"] and "value" not in cookies[0]
    for folder in folders.values():
        for path in files(folder):
            assert COOKIE_SENTINEL.encode() not in path.read_bytes(), path


# --- CLI ---


# The CLI runs every collector now: tests/test_consent.py tests it.


# --- security review follow-ups ---


def test_sec_scan_04_watchdog_stops_a_hung_page_at_the_deadline(fake_web, tmp_path):
    limits = Limits(settle_s=2, site_s=6)
    with Collector(
        home("compliant"), tmp_path, **options(fake_web, limits=limits)
    ) as c:
        visit = c.visit(home("compliant"))
        visit.page.evaluate(
            "setTimeout(() => { while (true) {} }, 0)"
        )  # a hostile script
        visit.snapshot("hung")  # page.title() never returns on its own
        assert c.visit("https://compliant.test/privacy") is None
    record = runtime(tmp_path)
    assert record["status"] == "failed: time"
    assert "watchdog" in record["detail"]


def test_subframes_get_only_and_capped_prefetch_refused(fake_web, tmp_path):
    limits = Limits(settle_s=2, max_frames_per_visit=5)
    with Collector(
        home("compliant"), tmp_path, **options(fake_web, limits=limits)
    ) as c:
        visit = c.visit(home("compliant"))
        visit.page.evaluate(
            """() => {  // a hostile page: many same-site frames, a POST aimed at a frame
              for (let i = 0; i < 12; i++) {
                const f = document.createElement('iframe'); f.src = '/frame' + i;
                document.body.appendChild(f);
              }
              document.body.insertAdjacentHTML('beforeend',
                '<iframe name="sink"></iframe><form id="p" method="post" action="/posted"' +
                ' target="sink"><input name="x" value="1"></form>' +
                '<link rel="prefetch" href="/prefetched">');
              document.getElementById('p').submit();
              const s = document.createElement('script'); s.type = 'speculationrules';
              s.textContent = JSON.stringify({
                prefetch: [{source: 'list', urls: ['/spec-prefetch'], eagerness: 'immediate'}],
                prerender: [{source: 'list', urls: ['/spec-prerender'], eagerness: 'immediate'}]});
              document.head.appendChild(s);
            }"""
        )
        visit.page.wait_for_timeout(2000)
    paths = [(h.method, h.path) for h in hits(fake_web, "compliant")]
    assert not [p for p in paths if p[0] != "GET"]
    assert len([p for p in paths if p[1].startswith("/frame")]) <= 5
    assert not {"/prefetched", "/spec-prefetch", "/spec-prerender"} & {
        p[1] for p in paths
    }


def test_click_consent_needs_a_banner_and_never_submits(fake_web, tmp_path):
    with Collector(home("compliant"), tmp_path, **options(fake_web)) as c:
        visit = c.visit(home("compliant"))
        page = visit.page
        banner = page.get_by_role("dialog", name="Cookie consent")
        page.evaluate(
            """() => {
              const b = document.querySelector('[role=dialog]');
              b.insertAdjacentHTML('beforeend',
                '<button form="f">Accept all cookies</button>' +
                '<button type="button">Accept and pay</button>' +
                '<button type="button">Confirm purchase</button>');
              document.body.insertAdjacentHTML('beforeend',
                '<form id="f" method="post" action="/consent-post"></form>' +
                '<button type="button" id="outside">Accept all</button>');
            }"""
        )
        accept = banner.get_by_role("button", name="Accept all", exact=True)
        assert not visit.click_consent(accept)  # no banner given
        assert not visit.click_consent(accept, banner=page.locator("body"))
        assert not visit.click_consent(page.locator("#outside"), banner=banner)
        for name in ("Accept all cookies", "Accept and pay", "Confirm purchase"):
            assert not visit.click_consent(
                banner.get_by_role("button", name=name), banner=banner
            )
        assert visit.click_consent(accept, banner=banner)
    assert not [h for h in hits(fake_web, "compliant") if h.method != "GET"]
    actions = json.loads((tmp_path / "actions.json").read_text("utf-8"))
    assert [a["action"] for a in actions].count("click refused") == 6
    assert [a["action"] for a in actions].count("click") == 1


def test_robots_fetch_waits_for_the_page_budget(fake_web, tmp_path):
    with Collector(home("many-pages"), tmp_path, **options(fake_web)) as c:
        for i in range(8):
            c.visit(f"https://many-pages.test/p{i + 1}")
        c.visit(home("compliant"))  # budget spent: not even robots.txt is fetched
    assert hits(fake_web, "compliant") == []


def test_action_log_is_capped(fake_web, tmp_path):
    limits = Limits(settle_s=2, max_log_entries=10)
    with Collector(
        home("many-pages"), tmp_path, **options(fake_web, limits=limits)
    ) as c:
        for i in range(20):
            c.visit(f"https://many-pages.test/p{i + 1}")
    actions = json.loads((tmp_path / "actions.json").read_text("utf-8"))
    assert len(actions) == 11 and actions[-1]["action"] == "log truncated"


def test_sec_evid_03_cookie_values_redacted_from_saved_html_and_text(
    fake_web, tmp_path
):
    with Collector(home("no-banner"), tmp_path, **options(fake_web)) as c:
        visit = c.visit(home("no-banner"))
        visit.page.evaluate(
            """() => document.body.insertAdjacentHTML('beforeend',
                 '<p>' + document.cookie + '</p><p>' + encodeURIComponent(document.cookie) + '</p>')"""
        )
        visit.snapshot("leaky")
    shot = runtime(tmp_path)["visits"][0]["snapshots"][-1]
    for key in ("html", "text"):
        saved = (tmp_path / shot[key]).read_text("utf-8")
        assert "_ga=" in saved and COOKIE_SENTINEL not in saved


def test_scrub_url_drops_userinfo_values_and_bare_tokens():
    from dpdp_lens.collect.collector import scrub_text, scrub_url

    assert (
        scrub_url("https://u:pw@x.test:8443/a?tok3n&k=v&e=#f")
        == "https://x.test:8443/a?k=&e="
    )
    assert scrub_url("http://[::1]:80/?a=1") == "http://[::1]:80/?a="
    message = (
        "net::ERR_FAILED at https://x.test/p?sid=s3cret and http://a:b@y.test/?t0ken"
    )
    assert (
        scrub_text(message)
        == "net::ERR_FAILED at https://x.test/p?sid= and http://y.test/"
    )


def test_oversized_document_is_refused_before_it_is_shown(fake_web, tmp_path):
    limits = Limits(settle_s=2, max_file_bytes=1_000_000)
    with Collector(home("endless"), tmp_path, **options(fake_web, limits=limits)) as c:
        assert not c.visit("https://endless.test/huge").snapshots
    events = runtime(tmp_path)["visits"][0]["events"]
    assert [e["event"] for e in events] == ["document refused"]


def test_static_speculation_rules_are_neutralised():
    from dpdp_lens.collect.collector import SPECULATION_TAG

    html = (
        b'<script type="speculationrules">{}</script><SCRIPT TYPE = speculationrules>'
    )
    out = SPECULATION_TAG.sub(rb"\1text/x-dpdp-lens-off", html)
    assert (
        b"speculationrules" not in out.lower()
        and out.count(b"text/x-dpdp-lens-off") == 2
    )


def test_sec_brw_09_webrtc_finds_no_candidate_address(fake_web, tmp_path):
    with Collector(home("compliant"), tmp_path, **options(fake_web)) as c:
        visit = c.visit(home("compliant"))
        candidates = visit.page.evaluate(
            """() => new Promise(done => {
              const found = [], pc = new RTCPeerConnection(
                {iceServers: [{urls: 'stun:stun.unreachable.test:3478'}]});
              pc.createDataChannel('x');
              pc.onicecandidate = e => { if (e.candidate) found.push(e.candidate.candidate); };
              pc.createOffer().then(o => pc.setLocalDescription(o));
              setTimeout(() => done(found), 1500);
            })"""
        )
    assert candidates == []


def test_a_robots_txt_refused_as_forgery_is_not_fetched_again(tmp_path):
    """Task 2.6 review: a robots.txt refused (its redirect went to a private address, or
    the proxy refused it) is kept as "everything disallowed" for that origin."""
    c = Collector("http://a.test/", tmp_path, proxy="http://127.0.0.1:9")  # never used
    fetched = []

    def refused_robots(origin):
        fetched.append(origin)
        raise Refused("request forgery: robots refused: private-address")

    c._fetch_robots = refused_robots
    with pytest.raises(Refused):
        c.robots_allows("http://a.test/one")
    assert c.robots_allows("http://a.test/two") is False
    assert fetched == ["http://a.test"]
    assert c.robots["http://a.test"] == {"status": None, "rules": None}


# --- task 4.8: the rows that had no test of their own ---


def test_sec_brw_02_each_scan_gets_a_fresh_browser_and_no_cookie_carries_over(
    fake_web, tmp_path
):
    """Two scans in a row: each its own Playwright driver and browser, and a cookie the
    first scan's browser held is not in the second's."""
    with Collector(home("compliant"), tmp_path / "1", **options(fake_web)) as first:
        visit = first.visit(home("compliant"))
        visit.context.add_cookies(
            [{"name": "carried", "value": "x", "url": home("compliant")}]
        )
        assert "carried" in {c["name"] for c in visit.context.cookies()}
        one = (first._driver, first.browser, first.proxy["username"])
    with Collector(home("compliant"), tmp_path / "2", **options(fake_web)) as second:
        visit = second.visit(home("compliant"))
        names = {c["name"] for c in visit.context.cookies()}
        two = (second._driver, second.browser, second.proxy["username"])
        # A fresh context for every visit, too: the next visit starts with no cookie.
        assert not second.visit("https://compliant.test/privacy").context.cookies()
    assert "carried" not in names and names  # the site's own cookies, set again
    assert one[0] and one[0].isdisjoint(two[0]) and one[1] is not two[1]
    assert not one[1].is_connected()  # the first browser is closed
    assert one[2] != two[2]  # and each scan has its own proxy user name


def test_sec_audit_03_the_action_log_lists_every_load_and_click(fake_web, tmp_path):
    """The scanner's own log: every page load the site saw and every click, nothing
    more (the worker stores it as the scan's evidence, actions.json)."""
    with Collector(home("compliant"), tmp_path, **options(fake_web)) as c:
        visit = c.visit(home("compliant"))
        banner = visit.page.get_by_role("dialog", name="Cookie consent")
        assert visit.click_consent(banner.get_by_role("button", name="Accept all"),
                                   banner=banner)  # fmt: skip
        assert visit.follow_link(visit.page.locator("footer a"))
    actions = json.loads((tmp_path / "actions.json").read_text("utf-8"))
    loads = [a["url"] for a in actions if a["action"] == "load"]
    # Documents only: the site also saw the pages' own scripts and images.
    pages = [h.path for h in hits(fake_web, "compliant") if "." not in h.path]
    assert [urlsplit(u).path for u in loads] == pages == ["/", "/privacy"]
    assert [a["action"] for a in actions].count("click") == 1
    assert [a["action"] for a in actions if a["action"] == "robots"] == ["robots"]
    assert {a["action"] for a in actions} <= {"robots", "load", "click", "follow link"}
