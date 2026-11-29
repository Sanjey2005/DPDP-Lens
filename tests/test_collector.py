"""Runtime collector (task 1.3) against the fake sites. No test touches a real website.

Security test IDs come from docs/threat-model.md. Time is faked: ``FakeClock`` only moves
when the collector sleeps, so the 3-second gap is checked without waiting for it.
"""

import ast
import itertools
import json
import re
from pathlib import Path

import pytest
from fakesites.server import COOKIE_SENTINEL, FakeWeb, load_sites, load_trackers
from test_fakesites import ANSWERS, home

from dpdp_lens.cli import main
from dpdp_lens.collect import Collector, Limits, collect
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


def test_query_values_are_dropped(scans):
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


def test_sec_scan_05_and_06_no_typing_no_submit_no_dangerous_clicks(fake_web, tmp_path):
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
        assert visit.click_consent(visit.page.get_by_role("button", name="Accept all"))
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
    offenders = []
    for path in (REPO / "dpdp_lens").rglob("*.py"):
        if path.parent.name == "collect":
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


# --- hostile pages (SEC-BRW) ---


def test_sec_brw_03_over_limit_file_is_refused_with_a_reason(fake_web, tmp_path):
    collect(
        home("compliant"),
        tmp_path,
        **options(fake_web, limits=Limits(max_file_bytes=500)),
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


def test_cli_collect_writes_a_scan_folder(fake_web, tmp_path, capsys):
    main(
        [
            "collect",
            "http://http-only.test/",
            "--out",
            str(tmp_path),
            "--proxy",
            fake_web.proxy_url,
        ]
    )
    assert "status: ok" in capsys.readouterr().out
    assert runtime(tmp_path)["page_loads"] == 1
    assert (tmp_path / "facts.json").is_file()
