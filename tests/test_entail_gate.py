"""The entailment gate with fake scorers: no weights, no network (task 3.5)."""

import json
import re
import zlib

import numpy as np
import pytest

from dpdp_lens.policy import models
from dpdp_lens.policy.entail import CLAIMS, REASONS, gate, locate, retrieve
from dpdp_lens.policy.patterns import load_patterns

POLICY = """Privacy Policy
We collect your name, email address and phone number when you register.
We use your email address to send you order updates.
You may withdraw your consent at any time by writing to privacy@example.in.
We take the security of your data seriously and use encryption."""
WITHDRAW = "You may withdraw your consent at any time by writing to privacy@example.in."


class FakeNli:
    """Entails every claim when the premise has ``word``; records what it was asked."""

    def __init__(self, word):
        self.word, self.calls = word, []

    def __call__(self, pairs):
        self.calls += pairs
        return [0.95 if self.word in p.lower() else 0.02 for p, _ in pairs]


def fake_embed(texts, query=False):
    """Bag of words hashed into 64 slots, unit length."""
    v = np.zeros((len(texts), 64))
    for i, t in enumerate(texts):
        for w in re.findall(r"\w+", t.lower()):
            v[i, zlib.crc32(w.encode()) % 64] += 1
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)


def run(check, present, quotes, word="withdraw", text=POLICY):
    nli = FakeNli(word)
    return gate(text, check, present, quotes, nli=nli, embed=fake_embed), nli


# --- locate: whitespace and quote characters only ---


@pytest.mark.parametrize(
    "quote",
    [
        WITHDRAW,
        "  You may withdraw   your consent at any time ",
        "Policy We collect your name",  # across a line break
    ],
)
def test_locate_finds_the_quote_word_for_word(quote):
    start, end = locate(POLICY, quote)
    assert " ".join(POLICY[start:end].split()) == " ".join(quote.split())


def test_locate_treats_curly_and_straight_quotes_alike():
    text = "We call it the “Platform”. It’s ours."
    start, end = locate(text, '"Platform". It\'s ours.')
    assert text[start:end] == "“Platform”. It’s ours."


@pytest.mark.parametrize(
    "quote",
    [
        "you may withdraw your consent",  # case
        "You can withdraw your consent at any time",  # one word changed
        "You may withdraw consent at any time",  # a word dropped
        "We collect your name, email address, and phone number",  # punctuation
    ],
)
def test_locate_is_not_looser_than_that(quote):
    assert locate(POLICY, quote) is None


# --- present answers ---


def test_real_supporting_quote_is_accepted_with_its_position():
    r, _ = run("N4", True, [WITHDRAW])
    assert (r.accepted, r.reason) == (True, "supported")
    (q,) = r.quotes
    assert POLICY[q.start : q.end] == q.text == WITHDRAW


def test_invented_quote_is_rejected_before_any_scoring():
    r, nli = run(
        "N4", True, ["You can withdraw consent from the account settings page."]
    )
    assert (r.accepted, r.reason) == (False, "quote_not_in_text")
    assert nli.calls == []


def test_one_invented_quote_rejects_the_whole_answer():
    r, _ = run("N4", True, [WITHDRAW, "Withdrawal takes effect within 7 days."])
    assert (r.accepted, r.reason) == (False, "quote_not_in_text")


def test_real_quote_that_does_not_support_the_claim_is_rejected():
    r, nli = run(
        "N4", True, ["We take the security of your data seriously and use encryption."]
    )
    assert (r.accepted, r.reason) == (False, "not_supported")
    assert r.entail < 0.5
    assert {h for _, h in nli.calls} == set(CLAIMS["N4"])


def test_quotes_read_together_can_support():
    # Neither sentence has the word alone; joined in text order they do ("updates. You").
    r, _ = run(
        "N9", True, ["You may withdraw your consent", "We use your email address to send you order updates."],
        word="updates. you",
    )  # fmt: skip
    assert (r.accepted, r.reason) == (True, "supported")
    assert [q.start for q in r.quotes] == sorted(q.start for q in r.quotes)


@pytest.mark.parametrize(
    ("quotes", "reason"),
    [([], "no_quote"), (["withdraw consent"], "quote_too_short")],
)
def test_present_without_a_usable_quote_is_rejected(quotes, reason):
    r, _ = run("N4", True, quotes)
    assert (r.accepted, r.reason) == (False, reason)


# --- absent answers ---


def test_absent_is_accepted_and_not_flagged_when_nothing_supports_it():
    r, _ = run("B1", False, [], word="breach")
    assert (r.accepted, r.flagged, r.reason) == (True, False, "absent_no_support_found")
    assert r.passages and all(p.entail < 0.9 for p in r.passages)


def test_absent_is_accepted_but_flagged_when_a_passage_supports_it():
    r, _ = run("N4", False, [])
    assert (r.accepted, r.flagged, r.reason) == (True, True, "absent_support_found")
    best = max(r.passages, key=lambda p: p.entail)
    assert POLICY[best.start : best.end] == WITHDRAW


def test_absent_on_empty_text_is_cannot_judge():
    r, _ = run("N4", False, [], text="")
    assert (r.accepted, r.reason) == (False, "not_english")


def test_not_english_is_never_judged():
    hindi = "आप किसी भी समय अपनी सहमति वापस ले सकते हैं"
    r, _ = run("N4", True, [hindi], text=hindi + "।")
    assert (r.accepted, r.reason) == (False, "not_english")


# --- retrieval, shape, coverage ---


def test_retrieve_puts_the_closest_passage_first():
    top = retrieve(POLICY, "N4", fake_embed, k=2)
    assert len(top) == 2
    assert top[0].text == WITHDRAW


def test_unknown_check_is_an_error():
    with pytest.raises(KeyError):
        run("C1", True, [WITHDRAW])


def test_result_is_plain_data_with_a_known_reason():
    r, _ = run("N4", True, [WITHDRAW])
    d = json.loads(json.dumps(r.to_dict()))
    assert d["reason"] in REASONS and d["version"] and d["quotes"][0]["start"] >= 0


def test_claims_cover_the_policy_checks():
    ids = {c.id for c in load_patterns()[1]}
    assert set(CLAIMS) == {"N2", "N3", "N4", "N5", "N6", "N8", "N9", "K1", "R1", "B1"}
    assert set(CLAIMS) <= ids


def test_models_are_pinned():
    for pin in models.PINS:
        assert re.fullmatch(r"[0-9a-f]{40}", pin.revision) and pin.licence
        assert "onnx/model.onnx" in pin.files and "tokenizer.json" in pin.files
        assert all(re.fullmatch(r"[0-9a-f]{64}", s) for s in pin.files.values())
