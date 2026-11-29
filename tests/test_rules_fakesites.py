"""End to end (tasks 1.9, 1.10, 1.11): every fake site through ``run_audit``, the answer table.

Each site is scanned once by every collector; the shipped rules give report.json and the
HTML report. A mismatch lists site, check, expected, got, the table's reason and the engine's.
"""

import json

import pytest
from fakesites.server import FakeWeb
from test_collector import SITES, options
from test_fakesites import ANSWERS, home
from test_report_page import ALLOWED_TAGS, Page

from dpdp_lens import audit as audit_mod
from dpdp_lens.cli import main
from dpdp_lens.collect import Limits
from dpdp_lens.collect.collector import scrub_url
from dpdp_lens.engine import Report, Verdict, audit
from dpdp_lens.facts import EvidenceRef, Facts, SiteFacts
from dpdp_lens.rules import load_rules

RULES = load_rules()
NOT_BUILT = {"X3"}  # app checks: the Android add-on
INDICATORS_NOT_IN_TABLE = {"N5b"}
LIMITS = Limits(settle_s=2, max_requests_per_visit=100)
# The two evidence sides of each fusion check (RQ2). Consent facts are runtime evidence too.
SIDES = {
    "X1": (["policy"], ["runtime", "consent"]),
    "X2": (["policy"], ["page"]),
}


def site_meta(name):
    """The fake sites' stand-in for data/sites.csv."""
    return SiteFacts(
        child_directed=SITES[name].get("child_directed", False),
        evidence=[EvidenceRef(file="tests/fakesites/sites.yaml")],
    )


def scan_options(web, name):
    return {**options(web, limits=LIMITS), "site": site_meta(name)}


@pytest.fixture(scope="module")
def scans(tmp_path_factory):
    out = tmp_path_factory.mktemp("audit")
    with FakeWeb() as web:
        for name in SITES:
            audit_mod.run_audit(home(name), out / name, **scan_options(web, name))
    return out


@pytest.fixture(scope="module")
def reports(scans):
    return {
        name: Report.model_validate_json((scans / name / "report.json").read_text())
        for name in SITES
    }


def facts_of(scans, name):
    return Facts.model_validate_json((scans / name / "facts.json").read_text())


def test_every_table_check_has_a_rule():
    table = {c for answers in ANSWERS.values() for c in answers} - NOT_BUILT
    assert {r.id for r in RULES.rules} - INDICATORS_NOT_IN_TABLE == table


@pytest.mark.parametrize("name", SITES)
def test_verdicts_match_the_answer_table(reports, name):
    report = reports[name]
    wrong = []
    for check in report.checks:
        if check.id in INDICATORS_NOT_IN_TABLE:
            continue
        expected, why = ANSWERS[name][check.id]
        if check.verdict != expected:
            wrong.append(
                f"{name} {check.id}: expected {expected}, got {check.verdict.value}"
                f" | table: {why} | engine: {check.reason or check.fix}"
            )
    assert not wrong, "\n".join(wrong)


@pytest.mark.parametrize("name", SITES)
def test_every_verdict_has_evidence_or_is_cannot_determine(reports, name):
    for check in reports[name].checks:
        if check.verdict is Verdict.cannot_determine:
            assert check.reason, f"{name} {check.id}"
        else:
            assert check.evidence, f"{name} {check.id}"


@pytest.mark.parametrize("cid", list(SIDES))
@pytest.mark.parametrize("name", SITES)
def test_fusion_checks_three_ways(scans, name, cid):
    """RQ2: each side alone may only agree with the table or say "cannot determine"."""
    facts = facts_of(scans, name)
    expected = ANSWERS[name][cid][0]
    a, b = SIDES[cid]
    got = {}
    for label, disabled in (("both", []), ("a alone", b), ("b alone", a)):
        check = next(c for c in audit(facts, RULES, disabled).checks if c.id == cid)
        got[label] = check.verdict.value
    assert got["both"] == expected, got
    for label in ("a alone", "b alone"):
        assert got[label] in (expected, "cannot determine"), (name, cid, got)


def test_fusion_single_sources_behave_as_documented(scans):
    def alone(name, cid, keep):
        a, b = SIDES[cid]
        disabled = b if keep == "a" else a
        check = next(
            c
            for c in audit(facts_of(scans, name), RULES, disabled).checks
            if c.id == cid
        )
        return check.verdict.value

    # X1 needs the observed practice: the notice alone never decides it.
    assert alone("compliant", "X1", "a") == "cannot determine"
    # Runtime alone: no tracker means nothing to contradict; trackers need the notice.
    assert alone("kids-clean", "X1", "b") == "pass"
    assert alone("contradiction", "X1", "b") == "cannot determine"
    # X2: no consent form is "not applicable" from the pages alone.
    assert alone("kids-clean", "X2", "b") == "not applicable"
    assert alone("contradiction", "X2", "b") == "cannot determine"


def test_fix_text_names_what_the_evidence_shows(reports):
    fixes = {
        (name, c.id): c.fix for name, r in reports.items() for c in r.checks if c.fix
    }
    assert "www.google-analytics.com" in fixes["reject-ignored", "C4"]
    assert "stats.g.doubleclick.net" in fixes["kids-ads", "K2"]
    assert "180 days" in fixes["contradiction", "N9"]
    assert "http://http-form.test/subscribe" in fixes["http-form", "S1"]
    assert "/signup" in fixes["form-no-notice", "C6"]
    assert "We do not use cookies" in fixes["contradiction", "X1"]
    assert "date_of_birth" in fixes["contradiction", "X2"]


def test_rights_are_reported_per_right(reports):
    n5b = {
        name: next(c for c in r.checks if c.id == "N5b") for name, r in reports.items()
    }
    assert n5b["compliant"].verdict is Verdict.passed
    assert n5b["bare-policy"].verdict is Verdict.failed
    assert n5b["no-policy-link"].verdict is Verdict.cannot_determine
    assert not n5b["compliant"].scored


def test_report_json_carries_legal_refs_kinds_and_requests(reports):
    c4 = next(c for c in reports["reject-ignored"].checks if c.id == "C4")
    rule = next(r for r in RULES.rules if r.id == "C4")
    assert c4.legal == [x.ref for x in rule.legal]
    requests = [e for e in c4.evidence if e.request_id]
    assert requests and all(e.kind == "network request" for e in requests)
    assert all(e.request and e.request.url.startswith("http") for e in requests)
    assert all(scrub_url(e.request.url) == e.request.url for e in requests)
    kinds = {e.kind for r in reports.values() for c in r.checks for e in c.evidence}
    assert {"screenshot", "saved page", "saved text", "network request"} <= kinds


def test_score_uses_the_published_weights(reports):
    for name, r in reports.items():
        decided = [
            c for c in r.checks if c.scored and c.verdict.value in ("pass", "fail")
        ]
        total = sum(c.weight for c in decided)
        want = (
            sum(c.weight for c in decided if c.verdict is Verdict.passed) / total
            if total
            else None
        )
        assert r.score == want, name
        assert r.coverage.total == len(r.checks)


@pytest.mark.parametrize("name", SITES)
def test_report_page_renders_for_every_fake_site(scans, reports, name):
    page = Page((scans / name / "report.html").read_text("utf-8"))
    assert "script" not in page.tags and set(page.tags) <= ALLOWED_TAGS
    assert page.csp and "script-src 'none'" in page.csp


def test_sec_xss_01_injection_site_cannot_run_script_in_its_report(scans):
    html = (scans / "injection" / "report.html").read_text("utf-8")
    page = Page(html)
    assert "script" not in page.tags
    assert set(page.tags) <= ALLOWED_TAGS
    for attr, value in page.attrs:
        assert not attr.startswith("on"), (attr, value)
        if attr in ("href", "src"):
            assert ":" not in value and not value.startswith(("/", "javascript")), value
    assert page.csp and "default-src 'none'" in page.csp and "unsafe" not in page.csp
    # The payloads are there, as text: the policy quotes carry them into the page.
    assert "&lt;script&gt;__xss(" in html


def test_gate_on_the_fake_sites(reports):
    gate = audit_mod.gate
    assert not gate(reports["compliant"], "any")
    assert gate(reports["preticked"], "serious")  # C5, a pre-ticked consent box
    assert not gate(reports["preticked"], "none")
    assert gate(
        reports["robots-disallow"], "serious"
    )  # no score: nothing scored could be decided
    assert gate(reports["bare-policy"], "any")  # N2-N9 gaps; no serious one
    assert not gate(reports["bare-policy"], "serious")


@pytest.mark.parametrize("name, code", [("compliant", 0), ("preticked", 1)])
def test_audit_command_exit_code(tmp_path, monkeypatch, capsys, name, code):
    real = audit_mod.run_audit
    with FakeWeb() as web:
        monkeypatch.setattr(
            audit_mod,
            "run_audit",
            lambda url, out, **o: real(url, out, **{**o, **scan_options(web, name)}),
        )
        got = main(
            ["audit", home(name), "--out", str(tmp_path), "--fail-on", "serious",
             "--proxy", web.proxy_url]
        )  # fmt: skip
    assert got == code
    said = capsys.readouterr().out
    assert "not legal advice" in said
    assert ("failing" in said) == bool(code)
    assert json.loads((tmp_path / "report.json").read_text())["checks"]
    assert (tmp_path / "report.html").is_file()


def test_site_metadata_comes_from_the_sample_file(tmp_path):
    from dpdp_lens.site import site_facts

    csv = tmp_path / "sites.csv"
    csv.write_text(
        "domain,name,sector,child_directed,split\n"
        "kids.example.in,Kids,education,true,dev\n"
        "shop.example.in,Shop,retail,false,test\n",
        "utf-8",
    )
    assert site_facts("www.kids.example.in", csv).child_directed is True
    assert site_facts("shop.example.in", csv).child_directed is False
    assert site_facts("other.example.in", csv) is None
    assert site_facts("kids.example.in", tmp_path / "missing.csv") is None
