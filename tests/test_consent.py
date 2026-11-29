"""Consent flow (task 1.5) against the fake sites. No test touches a real website.

Trackers are named by task 1.4's classifier. ``verdict`` is the reading of C1-C4 and
C3b that the answer table encodes; task 1.9 turns it into rules.
"""

import itertools
import json
from types import SimpleNamespace

import pytest
from fakesites.server import FakeWeb
from playwright.sync_api import sync_playwright
from test_collector import SITES, hits, options
from test_fakesites import ANSWERS, home

from dpdp_lens.cli import main
from dpdp_lens.collect import Limits
from dpdp_lens.collect.consent import CMP_RULES, Flow, build_facts, scan_site

CHECKS = ["C1", "C2", "C3", "C3b", "C4"]


def scan(web, name, out, pages=False, **extra):
    """The consent visits alone by default; test_pages covers 1.6's pages."""
    return scan_site(home(name), out, pages=pages, **options(web, **extra))


def verdict(facts, check):
    """C1-C4 and C3b from the facts, as the answer table reads them."""
    rt, cs = facts.runtime, facts.consent
    if rt is None or cs is None:
        return "cannot determine"
    before = rt.trackers_before_action, rt.tracking_cookies_before_action
    if check == "C1":
        if None in before:
            return "cannot determine"
        return "fail" if any(before) else "pass"
    if None in before or cs.banner_found is None:
        return "cannot determine"
    if check == "C2":
        if not (any(before) or cs.trackers_after_accept):
            return "not applicable"
        ok = cs.banner_found and cs.banner.affirmative_action
        return "pass" if ok else "fail"
    if not cs.banner_found:
        return "not applicable"
    if check == "C3b":
        return "pass" if cs.banner.has_reject_first_layer else "fail"
    if not cs.banner.affirmative_action:
        return "not applicable"  # notice only: no consent to withdraw or refuse
    if check == "C3":
        # ponytail: an in-page control counts; how many steps is "comparable" is open
        # (docs/fake-sites.md call 2), so the counts are reported, not judged here.
        if cs.withdrawal_found is None:
            return "cannot determine"
        return "pass" if cs.withdrawal_found else "fail"
    after = cs.trackers_after_reject, cs.tracking_cookies_after_reject
    if None in after:
        return "cannot determine"
    return "fail" if any(after) else "pass"


@pytest.fixture(scope="module")
def scans(tmp_path_factory):
    """Every fake site through the three visits. Yields (web, {name: (folder, facts)})."""
    out = tmp_path_factory.mktemp("consent")
    with FakeWeb() as web:
        yield web, {name: (out / name, scan(web, name, out / name)) for name in SITES}


@pytest.mark.parametrize("name", SITES)
def test_facts_give_the_answer_table_verdicts(scans, name):
    _, results = scans
    _, facts = results[name]
    got = {check: verdict(facts, check) for check in CHECKS}
    assert got == {check: ANSWERS[name][check][0] for check in CHECKS}


@pytest.mark.parametrize("name", SITES)
def test_every_evidence_reference_exists(scans, name):
    _, results = scans
    folder, facts = results[name]

    def refs(value):
        if isinstance(value, dict):
            if "file" in value:
                yield value
            for v in value.values():
                yield from refs(v)
        elif isinstance(value, list):
            for v in value:
                yield from refs(v)

    for ref in refs(
        [
            facts.runtime and facts.runtime.model_dump(),
            facts.consent and facts.consent.model_dump(),
        ]
    ):
        assert (folder / ref["file"]).is_file(), ref


def test_three_fresh_visits_in_order_with_the_gap(scans):
    _, results = scans
    folder, _ = results["compliant"]
    runtime = json.loads((folder / "runtime.json").read_text("utf-8"))
    assert [v["label"] for v in runtime["visits"]] == ["no-action", "reject", "accept"]
    assert runtime["page_loads"] == 3
    actions = json.loads((folder / "actions.json").read_text("utf-8"))
    loads = [a["t"] for a in actions if a["action"] == "load"]
    assert all(b - a >= 3 for a, b in itertools.pairwise(loads))
    clicks = [a["reason"] for a in actions if a["action"] == "click"]
    assert clicks == ["Reject all", "Accept all", "Cookie settings"]


def test_banner_screenshot_is_kept(scans):
    _, results = scans
    folder, facts = results["compliant"]
    shot = facts.consent.banner.evidence[1].file
    assert (folder / shot).read_bytes().startswith(b"\x89PNG")


def test_reject_on_the_second_layer_is_recorded(scans):
    _, results = scans
    banner = results["reject-second-layer"][1].consent.banner
    assert banner.reject_layer == 2 and not banner.has_reject_first_layer
    assert results["compliant"][1].consent.banner.reject_layer == 1


def test_withdrawal_steps_are_counted(scans):
    _, results = scans
    w = results["compliant"][1].consent.withdrawal
    assert (w.text, w.in_page, w.steps_to_accept, w.steps_to_withdraw) == (
        "Cookie settings",
        True,
        1,
        2,
    )
    assert results["reject-second-layer"][1].consent.withdrawal.steps_to_withdraw == 3
    no = results["no-withdraw"][1].consent
    assert no.withdrawal_found is False and no.withdrawal is None


def test_notice_only_bar_is_not_an_affirmative_action(scans):
    _, results = scans
    consent = results["notice-only"][1].consent
    assert consent.banner_found and not consent.banner.affirmative_action
    assert consent.trackers_after_reject is None  # never refused: could not tell


def test_cut_off_visits_give_none(scans):
    _, results = scans
    facts = results["endless"][1]
    assert facts.consent.banner_found is None
    assert facts.runtime.trackers_before_action is None


def test_sec_scan_05_and_06_no_typing_no_submit_on_traps(scans):
    web, results = scans
    traps = hits(web, "traps")
    assert all(h.method == "GET" and h.body_bytes == 0 for h in traps)
    assert not [h for h in traps if h.path.startswith("/trap/")]
    for folder, _ in results.values():
        actions = json.loads((folder / "actions.json").read_text("utf-8"))
        assert {a["action"] for a in actions} <= {
            "robots",
            "load",
            "click",
            "refused",
            "stop",
            "dialog dismissed",
            "popup refused",
            "popup closed",
            "download refused",
        }


def test_page_budget_leaves_the_rest_unknown(fake_web, tmp_path):
    facts = scan(
        fake_web, "compliant", tmp_path, limits=Limits(max_pages=2, settle_s=2)
    )
    consent = facts.consent
    assert consent.banner.reject_layer == 1 and consent.trackers_after_reject == []
    assert consent.trackers_after_accept is None and consent.withdrawal_found is None


def test_a_consent_manager_is_left_undecided():
    record = {
        "visits": {
            "no-action": {
                "ran": True,
                "visit": "v1",
                "banner": {
                    "vendor": None,
                    "text": "Give or manage your consent through our Consent Manager",
                    "buttons": [{"text": "Accept", "kind": "accept", "leaves": False}],
                    "screenshot": None,
                },
            }
        }
    }
    runtime = {
        "status": "ok",
        "target": "https://x.test/",
        "visits": [{"id": "v1", "notes": [], "requests": []}],
    }
    consent = build_facts(record, runtime)
    assert consent.banner_found is None and consent.banner is None


def test_known_banner_product_is_named():
    assert CMP_RULES["licence"] == "MIT" and len(CMP_RULES["commit"]) == 40
    html = """<div id="onetrust-banner-sdk" style="position:fixed;bottom:0">
      <p>We use cookies.</p><button id="onetrust-accept-btn-handler">Accept All Cookies</button>
      <button id="onetrust-reject-all-handler">Reject All</button></div>"""
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.set_content(html)  # inline page: no request leaves
        found = Flow(None, "").find(SimpleNamespace(page=page))
        browser.close()
    assert found["vendor"] in {"onetrust", "onetrust_banner"}
    assert [b["kind"] for b in found["buttons"]] == ["accept", "reject"]


def test_one_scan_reads_pages_and_consent_within_8_loads(fake_web, tmp_path):
    facts = scan(fake_web, "many-pages", tmp_path, pages=True)
    runtime = json.loads((tmp_path / "runtime.json").read_text("utf-8"))
    labels = [v["label"] for v in runtime["visits"]]
    assert runtime["page_loads"] <= 8 and len(labels) > 3
    assert labels[0] == "no-action" and labels[-2:] == ["reject", "accept"]
    assert all(label.startswith(("page:", "probe:")) for label in labels[1:-2])
    assert facts.page is not None and facts.policy is not None
    assert facts.consent.banner_found is False  # many-pages has no banner


def test_cli_collect_runs_every_collector(fake_web, tmp_path, capsys):
    out = tmp_path / "scan"
    # http-only: the CLI has no certificate exception, so a plain-HTTP fake site
    main(
        ["collect", home("http-only"), "--out", str(out), "--proxy", fake_web.proxy_url]
    )
    assert "status: ok" in capsys.readouterr().out
    labels = [
        v["label"] for v in json.loads((out / "runtime.json").read_text())["visits"]
    ]
    assert labels[0] == "no-action" and labels[-2:] == ["reject", "accept"]
    facts = json.loads((out / "facts.json").read_text("utf-8"))
    assert facts["consent"]["banner_found"] is False
    assert facts["runtime"] and facts["page"] and facts["transport"]
