"""The entailment gate with the real models. Skipped unless the pinned weights are cached
(``uv run python -m dpdp_lens.policy.models``); CI never downloads them."""

import pytest

from dpdp_lens.policy import models
from dpdp_lens.policy.entail import gate

pytestmark = pytest.mark.skipif(
    not models.available(), reason="model weights not cached (see models.py)"
)

POLICY = """Privacy Policy
We do not collect your name or email address.
We use cookies to remember your language.
You may withdraw your consent at any time by writing to privacy@example.in.
If there is a breach of your personal data, we will notify you without delay.
We take the security of your data seriously and use encryption."""


@pytest.fixture(scope="module")
def scorers():
    return {"nli": models.Nli(), "embed": models.Embedder()}


def test_supporting_quote_is_accepted(scorers):
    q = "You may withdraw your consent at any time by writing to privacy@example.in."
    r = gate(POLICY, "N4", True, [q], **scorers)
    assert (r.accepted, r.reason) == (True, "supported")


def test_invented_quote_is_rejected(scorers):
    q = "You can withdraw your consent from the settings page."
    r = gate(POLICY, "N4", True, [q], **scorers)
    assert (r.accepted, r.reason) == (False, "quote_not_in_text")


@pytest.mark.parametrize(
    ("check", "quote"),
    [
        ("N2", "We do not collect your name or email address."),  # says the opposite
        ("N4", "We take the security of your data seriously and use encryption."),
        ("B1", "We take the security of your data seriously and use encryption."),
    ],
)
def test_real_quote_that_does_not_support_is_rejected(scorers, check, quote):
    r = gate(POLICY, check, True, [quote], **scorers)
    assert (r.accepted, r.reason) == (False, "not_supported")


def test_absent_is_flagged_when_the_text_says_it(scorers):
    r = gate(POLICY, "B1", False, [], **scorers)
    assert (r.accepted, r.flagged) == (True, True)
    assert "breach" in max(r.passages, key=lambda p: p.entail).text


def test_absent_is_not_flagged_when_the_text_does_not(scorers):
    r = gate(POLICY, "N6", False, [], **scorers)
    assert (r.accepted, r.flagged, r.reason) == (True, False, "absent_no_support_found")
