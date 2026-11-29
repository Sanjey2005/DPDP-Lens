"""Known-answer tests: made-up facts in, expected verdicts out."""

import json

import pytest

from dpdp_lens.engine import Report, Verdict, audit
from dpdp_lens.facts import Facts
from dpdp_lens.rules import RuleSet, load_rules

RULES = load_rules()


def ev(name):
    return [{"file": f"evidence/{name}"}]


def tracker(host, owner):
    return {
        "host": host,
        "owner": owner,
        "category": "advertising",
        "evidence": [{"file": "har/home.json", "request_id": host}],
    }


def facts(**sources):
    base = {
        "runtime": {
            "evidence": ev("home.har"),
            "trackers_before_action": [],
            "tracking_cookies_before_action": [],
        },
        "consent": {"evidence": ev("banner.png"), "banner_found": False},
        "page": {
            "evidence": ev("home.html"),
            "privacy_links": [
                {"url": "/privacy", "text": "Privacy", "evidence": ev("home.html#a12")}
            ],
        },
    }
    for name, override in sources.items():
        base[name] = None if override is None else {**base[name], **override}
    return Facts(target="fake.test", scan_date="2026-11-29", **base)


def verdict(report, rule_id):
    return next(c for c in report.checks if c.id == rule_id)


TRACKING = {
    "trackers_before_action": [tracker("ads.test", "AdCo"), tracker("px.test", "PixCo")]
}
GOOD_BANNER = {
    "banner_found": True,
    "banner": {
        "has_accept": True,
        "has_reject_first_layer": True,
        "affirmative_action": True,
        "evidence": ev("banner.png"),
    },
}


@pytest.mark.parametrize(
    "rule_id, sources, expected",
    [
        ("N1", {}, Verdict.passed),
        ("N1", {"page": {"privacy_links": []}}, Verdict.failed),
        ("N1", {"page": {"privacy_links": None}}, Verdict.cannot_determine),
        ("C1", {}, Verdict.passed),
        ("C1", {"runtime": TRACKING}, Verdict.failed),
        (
            "C1",
            {
                "runtime": {
                    "tracking_cookies_before_action": [
                        {
                            "name": "_fbp",
                            "domain": "fake.test",
                            "secure": True,
                            "http_only": False,
                            "evidence": ev("cookies.json"),
                        }
                    ]
                }
            },
            Verdict.failed,
        ),
        ("C1", {"runtime": {"trackers_before_action": None}}, Verdict.cannot_determine),
        ("C2", {"runtime": TRACKING, "consent": GOOD_BANNER}, Verdict.passed),
        ("C2", {"runtime": TRACKING}, Verdict.failed),  # no banner
        (
            "C2",
            {
                "runtime": TRACKING,
                "consent": {
                    **GOOD_BANNER,
                    "banner": {**GOOD_BANNER["banner"], "affirmative_action": False},
                },
            },
            Verdict.failed,
        ),
        (
            "C2",
            {"runtime": TRACKING, "consent": {"banner_found": None}},
            Verdict.cannot_determine,
        ),
        ("C2", {}, Verdict.not_applicable),  # no trackers
    ],
)
def test_known_answers(rule_id, sources, expected):
    check = verdict(audit(facts(**sources), RULES), rule_id)
    assert check.verdict is expected
    if expected is not Verdict.cannot_determine:
        assert check.evidence, "every decided verdict links to evidence"


def test_fail_evidence_and_fix_name_the_trackers():
    check = verdict(audit(facts(runtime=TRACKING), RULES), "C1")
    assert {"ads.test", "px.test"} <= {e.request_id for e in check.evidence}
    assert "ads.test, px.test" in check.fix
    assert "tracking cookies none" in check.fix


def test_pass_has_no_fix_and_empty_fail_falls_back_to_source_evidence():
    report = audit(facts(page={"privacy_links": []}), RULES)
    assert verdict(report, "C1").fix is None
    assert [e.file for e in verdict(report, "N1").evidence] == ["evidence/home.html"]


def test_source_switched_off_gives_cannot_determine_never_a_guess():
    f = facts(runtime=TRACKING, consent=GOOD_BANNER)
    on = audit(f, RULES)
    off = audit(f, RULES, disabled=["consent"])
    assert verdict(on, "C2").verdict is Verdict.passed
    c2 = verdict(off, "C2")
    assert c2.verdict is Verdict.cannot_determine
    assert c2.reason == "no facts from source: consent"
    assert c2.fix is None
    # checks that do not need the switched-off source are unchanged
    assert verdict(off, "N1").verdict is Verdict.passed
    assert verdict(off, "C1").verdict is Verdict.failed
    assert off.disabled_sources == ["consent"]


def test_missing_source_block_is_cannot_determine():
    check = verdict(audit(facts(page=None), RULES), "N1")
    assert check.verdict is Verdict.cannot_determine
    assert check.reason == "no facts from source: page"


def test_score_counts_only_scored_applicable_determined_checks():
    rules = RuleSet(
        version="t", rules=[r for r in RULES.rules if r.id in ("N1", "C1", "C2")]
    )
    # N1 pass (w1), C1 fail but unscored, C2 fail (w1) -> 1 / 2
    r = audit(facts(runtime=TRACKING), rules)
    assert r.score == 0.5
    assert (r.coverage.determined, r.coverage.total) == (3, 3)
    # switch consent off: C2 drops out of the score and the coverage
    r = audit(facts(runtime=TRACKING), rules, disabled=["consent"])
    assert r.score == 1.0
    assert (r.coverage.determined, r.coverage.total) == (2, 3)
    # nothing scorable -> no score, not zero
    r = audit(facts(page=None), rules)
    assert r.score is None


def test_report_json_shape_round_trips():
    r = audit(facts(runtime=TRACKING), RULES)
    data = json.loads(r.model_dump_json())
    assert {
        "report_schema_version",
        "pipeline_version",
        "facts_schema_version",
        "ruleset_version",
        "scan_date",
        "checks",
        "score",
        "coverage",
    } <= data.keys()
    check = data["checks"][0]
    assert {"id", "class", "basis", "verdict", "evidence", "fix"} <= check.keys()
    assert check["verdict"] in {v.value for v in Verdict}
    assert Report.model_validate(data) == r


def test_report_holds_no_cookie_values():
    text = audit(facts(), RULES).model_dump_json()
    assert '"value"' not in text


def _rule(pass_if, sources):
    from dpdp_lens.rules import Rule

    return Rule.model_validate(
        {"id": "Z1", "version": 1, "title": "t", "basis": "our reading", "class": "B",
         "legal": [{"ref": "r", "quote": "q", "source": "s"}], "scored": False,
         "weight": 0, "sources": sources, "pass_if": pass_if, "fix": "f"}
    )  # fmt: skip


def _policy(items):
    ev = [{"file": "evidence/p.txt", "start": 0, "end": 4}]
    return {"evidence": ev, "data_items": [{"kind": k, "evidence": ev} for k in items]}


@pytest.mark.parametrize(
    "fields, items, expected",
    [
        (["name", "email"], ["email", "name", "phone"], Verdict.passed),
        (["name", "pan"], ["name"], Verdict.failed),
        ([], [], Verdict.passed),
        (["name"], None, Verdict.cannot_determine),
    ],
)
def test_subset_compares_two_sources(fields, items, expected):
    from dpdp_lens.engine import evaluate

    rule = _rule(
        {
            "path": "page.forms.personal_fields",
            "op": "subset",
            "of": "policy.data_items.kind",
        },
        ["page", "policy"],
    )
    form = {"page_url": "/", "action": "", "personal_fields": fields, "pre_ticked": [],
            "evidence": ev("form.html")}  # fmt: skip
    data = {
        "page": {"evidence": ev("home.html"), "forms": [form]},
        "policy": None if items is None else _policy(items),
    }
    result = evaluate(rule, data)
    assert result.verdict is expected
    if items:
        assert {"file": "evidence/p.txt", "start": 0, "end": 4} in [
            e.model_dump(include={"file", "start", "end"}) for e in result.evidence
        ]


def test_contains_and_evidence_kind():
    from dpdp_lens.engine import evaluate

    rule = _rule(
        {"path": "runtime.trackers_before_action.category", "op": "contains", "value": "advertising"},
        ["runtime"],
    )  # fmt: skip
    data = {"runtime": {"evidence": ev("home.png"),
                        "trackers_before_action": [tracker("ads.test", "Ads")]}}  # fmt: skip
    result = evaluate(rule, data)
    assert result.verdict is Verdict.passed
    from dpdp_lens.engine import evidence_kind
    from dpdp_lens.facts import EvidenceRef

    kinds = {
        ("runtime.json", "v1-r2"): "network request",
        ("runtime.json", None): "network record",
        ("consent.json", None): "consent visits record",
        ("evidence/ab.png", None): "screenshot",
        ("evidence/ab.html", None): "saved page",
        ("evidence/ab.txt", None): "saved text",
        ("evidence/ab.bin", None): None,
    }
    for (file, rid), kind in kinds.items():
        assert evidence_kind(EvidenceRef(file=file, request_id=rid)) == kind
    data["runtime"]["trackers_before_action"] = []
    assert evaluate(rule, data).verdict is Verdict.failed
