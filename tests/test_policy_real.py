"""Patterns mode on the saved real policies. Skipped when data/policies/ is absent (CI)."""

import re
from pathlib import Path

import pytest
import yaml

from dpdp_lens.policy.patterns import analyse, load_patterns

POLICIES = Path(__file__).parents[1] / "data" / "policies"
EXPECTED = yaml.safe_load(
    (Path(__file__).with_name("policy_expected.yaml")).read_text()
)
FIELD = {c.id: c.field for c in load_patterns()[1]}

pytestmark = pytest.mark.skipif(
    not POLICIES.is_dir(), reason="saved real policies are not committed"
)


def _text(pid):
    path = POLICIES / f"{pid}.txt"
    if not path.exists():
        pytest.skip(f"{pid} not saved")
    return path.read_text(encoding="utf-8")


def _cases(mark_known_errors=False):
    for pid, checks in EXPECTED["policies"].items():
        for cid, exp in checks.items():
            known = mark_known_errors and "tool" in exp
            marks = (
                [pytest.mark.xfail(strict=True, reason=exp["note"])] if known else []
            )
            yield pytest.param(pid, cid, exp, id=f"{pid}-{cid}", marks=marks)


def _snippet_regex(snippet):
    words = [re.escape(w) for w in snippet.split()]
    rx = (
        r"\s+".join(words)
        .replace(r"\[site\]", r".{1,40}?")
        .replace(r"\[email\]", r"\S+@\S+?")
    )
    return re.compile(rx)


def test_expected_file_matches_patterns_version():
    assert EXPECTED["patterns_version"] == load_patterns()[0]


@pytest.mark.parametrize("pid,cid,exp", list(_cases(mark_known_errors=True)))
def test_real_policy_verdict(pid, cid, exp):
    finding = getattr(analyse(_text(pid), f"{pid}.txt"), FIELD[cid])
    assert finding is not None
    assert finding.present == (exp["expected"] == "present")


@pytest.mark.parametrize("pid,cid,exp", list(_cases()))
def test_expected_snippet_is_in_text(pid, cid, exp):
    if "snippet" in exp:
        assert len(exp["snippet"].split()) <= 15
        assert _snippet_regex(exp["snippet"]).search(_text(pid))


@pytest.mark.parametrize("pid", list(EXPECTED["policies"]))
def test_every_quote_is_verbatim_at_its_offsets(pid):
    text = _text(pid)
    facts = analyse(text, f"{pid}.txt")
    assert facts.language == "en"
    for field in FIELD.values():
        f = getattr(facts, field)
        if f.present:
            assert f.quotes
            for q, ev in zip(f.quotes, f.evidence, strict=True):
                assert text[ev.start : ev.end] == q
