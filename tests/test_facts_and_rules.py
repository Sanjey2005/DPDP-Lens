"""Schema tests: the facts contract and the rule loader."""

import re
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from dpdp_lens.facts import Cookie, EvidenceRef, Facts, TrackerHit
from dpdp_lens.rules import DEFAULT_RULESET, RuleError, load_rules

EV = [{"file": "har/home.json", "request_id": "r1"}]
DOCS = Path(__file__).resolve().parent.parent / "docs"


# --- facts ---


def test_cookie_value_is_rejected():
    with pytest.raises(ValidationError, match="value"):
        Cookie(
            name="_ga",
            domain="x.test",
            secure=True,
            http_only=False,
            value="GA1.2",
            evidence=EV,
        )


def test_every_fact_needs_evidence():
    with pytest.raises(ValidationError, match="evidence"):
        TrackerHit(host="t.test", evidence=[])


def test_evidence_span_must_be_whole_and_ordered():
    EvidenceRef(file="policy.txt", start=3, end=9)
    for bad in ({"start": 3}, {"start": 9, "end": 3}):
        with pytest.raises(ValidationError):
            EvidenceRef(file="policy.txt", **bad)


def test_facts_schema_version_is_pinned():
    Facts(target="a.test", scan_date="2026-11-29")
    with pytest.raises(ValidationError, match="schema_version"):
        Facts(schema_version="0.9", target="a.test", scan_date="2026-11-29")


# --- rule set ---


def test_shipped_ruleset_loads():
    rs = load_rules()
    assert rs.version == "0.3.0"
    notice = ["N1", "N2", "N3", "N4", "N5", "N5b", "N6", "N7", "N8", "N9"]
    rest = ["C1", "C2", "C3", "C3b", "C4", "C5", "C6", "K1", "K2", "R1", "B1", "S1"]
    assert [r.id for r in rs.rules] == notice + rest + ["X1", "X2"]


def test_weights_follow_the_published_formula():
    """1, plus 1 for class A (observed directly), plus 1 for stated in the law."""
    for r in load_rules().rules:
        if r.scored:
            want = 1 + (r.check_class == "A") + (r.basis == "stated in the law")
            assert r.weight == want, r.id
            assert r.weight_reason.count("1") == want, r.id
        else:
            assert r.weight == 0 and not r.serious, r.id


def test_serious_rules_are_the_class_a_scored_gaps():
    serious = {r.id for r in load_rules().rules if r.serious}
    assert serious == {"N1", "C2", "C4", "C5"}


def test_every_quote_is_verbatim_from_the_legal_reading():
    docs = "".join(p.read_text(encoding="utf-8") for p in DOCS.glob("obligations*.md"))
    docs = re.sub(r"\s+", " ", docs)
    for rule in load_rules().rules:
        for ref in rule.legal:
            assert ref.quote in docs, (
                f"{rule.id}: quote not found in docs/obligations*.md"
            )


def good_rule(**over):
    r = {
        "id": "Z9",
        "version": 1,
        "title": "t",
        "legal": [{"ref": "Act s.1", "quote": "q", "source": "ACT p.1"}],
        "basis": "our reading",
        "class": "A",
        "scored": True,
        "weight": 1,
        "weight_reason": "r",
        "sources": ["runtime"],
        "pass_if": {"path": "runtime.trackers_before_action", "op": "empty"},
        "fix": "Remove {runtime.trackers_before_action.host}.",
    }
    r.update(over)
    return r


def write(tmp_path, rules, version="9.9"):
    p = tmp_path / "rules.yaml"
    p.write_text(yaml.safe_dump({"version": version, "rules": rules}))
    return p


def test_good_rule_loads(tmp_path):
    assert load_rules(write(tmp_path, [good_rule()])).rules[0].id == "Z9"


@pytest.mark.parametrize(
    "over, message",
    [
        ({"class": "C"}, "class"),
        ({"basis": "vibes"}, "basis"),
        ({"legal": []}, "legal"),
        ({"weight": 0}, "weight > 0"),
        ({"sources": ["radio"]}, "sources"),
        ({"surprise": 1}, "surprise"),
        ({"pass_if": {"path": "runtime.nope", "op": "empty"}}, "unknown fact path"),
        (
            {"pass_if": {"path": "consent.banner_found", "op": "eq", "value": True}},
            "not listed in sources",
        ),
        (
            {"pass_if": {"path": "runtime.trackers_before_action", "op": "matches"}},
            "op",
        ),
        (
            {"pass_if": {"path": "runtime.trackers_before_action", "op": "eq"}},
            "value goes with op eq",
        ),
        ({"pass_if": {"path": "runtime.trackers_before_action"}}, "needs an op"),
        ({"pass_if": {"all": [], "any": []}}, "exactly one"),
        ({"pass_if": {"all": []}}, "at least one"),
        ({"pass_if": "__import__('os').system('true')"}, "pass_if"),
        ({"fix": "Remove {runtime.trackerz.host}."}, "unknown fact path"),
        (
            {
                "pass_if": {
                    "path": "runtime.trackers_before_action.host",
                    "op": "eq",
                    "value": "x",
                }
            },
            "eq/le need a single value",
        ),
        (
            {
                "sources": ["consent"],
                "fix": "f",
                "pass_if": {"path": "consent.banner_found", "op": "empty"},
            },
            "other ops a list",
        ),
        ({"weight_reason": None}, "needs a weight_reason"),
        ({"scored": False, "weight": 0, "serious": True}, "weight_reason"),
        (
            {"scored": False, "weight": 0, "weight_reason": None, "serious": True},
            "only a scored rule can be serious",
        ),
        (
            {
                "pass_if": {
                    "path": "runtime.trackers_before_action.host",
                    "op": "subset",
                }
            },
            "of goes with op subset",
        ),
        (
            {
                "pass_if": {
                    "path": "runtime.trackers_before_action.host",
                    "op": "contains",
                }
            },
            "value goes with op eq, le or contains",
        ),
        (
            {
                "pass_if": {
                    "path": "runtime.trackers_before_action.host",
                    "op": "subset",
                    "of": "runtime.trackerz.host",
                }
            },
            "unknown fact path",
        ),
    ],
)
def test_bad_rule_fails_loudly_with_its_id(tmp_path, over, message):
    with pytest.raises(RuleError, match=r"rule Z9:(.|\n)*" + re.escape(message)):
        load_rules(write(tmp_path, [good_rule(**over)]))


def test_missing_field_names_the_rule(tmp_path):
    r = good_rule()
    del r["pass_if"]
    with pytest.raises(RuleError, match=r"rule Z9:(.|\n)*pass_if"):
        load_rules(write(tmp_path, [r]))


def test_duplicate_id_is_rejected(tmp_path):
    with pytest.raises(RuleError, match="rule Z9: duplicate id"):
        load_rules(write(tmp_path, [good_rule(), good_rule()]))


def test_ruleset_needs_a_version(tmp_path):
    with pytest.raises(RuleError, match="version"):
        load_rules(write(tmp_path, [good_rule()], version=None))


def test_default_ruleset_path_exists():
    assert DEFAULT_RULESET.is_file()


def test_sec_brw_03_oversized_text_and_unknown_fields_are_refused():
    """What a hostile browser sends back is bounded and schema-checked: a huge title or
    reason is cut (the over-limit file is test_collector's), a fact with a field the
    contract does not know is refused, and the error names the field."""
    from dpdp_lens.collect.collector import scrub_text

    assert len(scrub_text("<title>" + "x" * 100_000)) == 500
    with pytest.raises(ValidationError, match="planted"):
        TrackerHit(host="t.test", evidence=EV, planted="anything")
    with pytest.raises(ValidationError, match="planted"):
        EvidenceRef(file="a.json", planted=1)
