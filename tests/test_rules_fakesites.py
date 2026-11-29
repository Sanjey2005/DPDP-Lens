"""Task 1.9 end to end: every fake site, every collector, the shipped rules, the answer table.

The fusion checks X1 and X2 come in task 1.10. A mismatch lists site, check, expected,
got, the table's reason and the engine's.
"""

import pytest
from fakesites.server import FakeWeb
from test_collector import SITES, options
from test_fakesites import ANSWERS, home

from dpdp_lens.collect import Limits
from dpdp_lens.collect.consent import scan_site
from dpdp_lens.engine import audit
from dpdp_lens.facts import EvidenceRef, SiteFacts
from dpdp_lens.rules import load_rules

RULES = load_rules()
FUSION = {"X1", "X2", "X3"}
LIMITS = Limits(settle_s=2, max_requests_per_visit=100)


def site_meta(name):
    """The fake sites' stand-in for data/sites.csv."""
    return SiteFacts(
        child_directed=SITES[name].get("child_directed", False),
        evidence=[EvidenceRef(file="tests/fakesites/sites.yaml")],
    )


@pytest.fixture(scope="module")
def reports(tmp_path_factory):
    out = tmp_path_factory.mktemp("audit")
    with FakeWeb() as web:
        yield {
            name: audit(
                scan_site(
                    home(name),
                    out / name,
                    site=site_meta(name),
                    **options(web, limits=LIMITS),
                ),
                RULES,
            )
            for name in SITES
        }


def test_every_single_source_check_has_a_rule():
    table = {c for answers in ANSWERS.values() for c in answers} - FUSION
    assert {r.id for r in RULES.rules} == table


@pytest.mark.parametrize("name", SITES)
def test_verdicts_match_the_answer_table(reports, name):
    report = reports[name]
    wrong = []
    for check in report.checks:
        expected, why = ANSWERS[name][check.id]
        if check.verdict != expected:
            wrong.append(
                f"{name} {check.id}: expected {expected}, got {check.verdict.value}"
                f" | table: {why} | engine: {check.reason or check.fix}"
            )
    assert not wrong, "\n".join(wrong)


@pytest.mark.parametrize("name", SITES)
def test_every_decided_verdict_has_evidence(reports, name):
    for check in reports[name].checks:
        if check.verdict.value in ("pass", "fail"):
            assert check.evidence, f"{name} {check.id}"


def test_fix_text_names_what_the_evidence_shows(reports):
    fixes = {
        (name, c.id): c.fix for name, r in reports.items() for c in r.checks if c.fix
    }
    assert "www.google-analytics.com" in fixes["reject-ignored", "C4"]
    assert "stats.g.doubleclick.net" in fixes["kids-ads", "K2"]
    assert "180 days" in fixes["contradiction", "N9"]
    assert "http://http-form.test/subscribe" in fixes["http-form", "S1"]
    assert "/signup" in fixes["form-no-notice", "C6"]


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
