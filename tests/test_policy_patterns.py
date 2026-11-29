"""Patterns mode on synthetic policy snippets written for these tests. No real site, no network."""

import re
from pathlib import Path

import pytest
import yaml

from dpdp_lens.facts import PolicyFacts
from dpdp_lens.policy.patterns import analyse, load_patterns
from dpdp_lens.policy.text import clean, language, passages

FIELD = {c.id: c.field for c in load_patterns()[1]}
FILLER = (
    "Welcome to Example Shop. We sell books and stationery to readers across India. "
    "Our team works hard to keep our pages up to date and easy to read for everyone."
)

PRESENT = {
    "N2": "We collect personal data such as your name, email address and mobile number when you register.",
    "N3": "We use your contact details to send you order updates and to improve our service.",
    "N4": "You may withdraw your consent at any time by writing to privacy@example.test.",
    "N5": "You have the right to access, correct or erase your personal data by contacting us.",
    "N6": "If you are not satisfied, you may complain to the Data Protection Board of India.",
    "N8": "Questions about your personal data can be sent to dpo@example.test.",
    "N9": "You may raise a grievance with our Grievance Officer. We will resolve every grievance within 30 days of receipt.",
    "K1": "We do not knowingly collect data from children under 18 without verifiable parental consent.",
    "R1": "We retain your personal data for as long as your account is active and for 3 years afterwards.",
    "B1": "In the event of a personal data breach, we will notify affected users without delay.",
}

# Near misses: wording a naive keyword search would take as "present".
NEAR_MISS = {
    "N2": "Collecting stamps is a hobby of our founder.",
    "N4": "You can opt out of our newsletter at any time.",
    "N5": "We may refuse access to the shop if you are rude to our staff.",
    "N6": "Our board of directors meets every quarter.",
    "N8": "Write to sales@example.test for bulk orders.",
    "N9": "You may raise a grievance with our Grievance Officer at grievance@example.test.",
    "K1": "Our children's books section has picture books.",
    "R1": "Keep your receipt safe.",
    "B1": "No security system can prevent all security breaches, so choose a strong password.",
}


def test_patterns_cover_every_policy_topic():
    derived = {"evidence", "language", "grievance_days", "data_items", "rights_named"}
    topics = set(PolicyFacts.model_fields) - derived
    assert set(FIELD.values()) == topics


@pytest.mark.parametrize("cid", list(PRESENT))
def test_present_with_verbatim_quote_and_offsets(cid):
    text = f"{FILLER}\n{PRESENT[cid]}\n{FILLER}"
    f = getattr(analyse(text, "p.txt"), FIELD[cid])
    assert f.present
    for q, ev in zip(f.quotes, f.evidence, strict=True):
        assert ev.file == "p.txt"
        assert text[ev.start : ev.end] == q
        assert q in PRESENT[cid]


def test_absent_when_looked_and_found_none():
    facts = analyse(FILLER, "p.txt")
    assert facts.language == "en"
    for field in FIELD.values():
        f = getattr(facts, field)
        assert f is not None and f.present is False and f.quotes == []
        assert f.evidence[0].start is None  # proof of absence is the whole saved text


@pytest.mark.parametrize("cid", list(NEAR_MISS))
def test_near_miss_is_absent(cid):
    f = getattr(analyse(f"{FILLER}\n{NEAR_MISS[cid]}", "p.txt"), FIELD[cid])
    assert f.present is False


def test_non_english_is_cannot_determine():
    hindi = (
        "हम आपकी व्यक्तिगत जानकारी एकत्र करते हैं। आप किसी भी समय अपनी सहमति वापस ले सकते हैं।"
    )
    facts = analyse(hindi, "p.txt")
    assert facts.language == "und-Deva"
    assert all(getattr(facts, f) is None for f in FIELD.values())


def test_non_english_latin_script_is_cannot_determine():
    spanish = "Recopilamos sus datos personales, como su nombre y correo, para prestar el servicio."
    facts = analyse(spanish, "p.txt")
    assert facts.language == "und-Latn"
    assert facts.personal_data is None


def test_empty_text_is_cannot_determine():
    facts = analyse("", "p.txt")
    assert facts.language is None and facts.withdrawal is None


def test_language():
    assert language(FILLER) == "en"
    assert language("தனியுரிமைக் கொள்கை மற்றும் உங்கள் தரவு") == "und-Taml"


def test_clean_html():
    html = (
        "<html><head><title>x</title><style>p{}</style></head><body>"
        "<nav>Home</nav><script>var a = 'withdraw consent';</script>"
        "<h1>Privacy&nbsp;Policy</h1><p>We   collect\n your <b>name</b>.</p>"
        '<p>Mail <span class="__cf_email__" data-cfemail="2a5a58435c4b49536a4f524b475a464f045e4f595e">'
        "[email&#160;protected]</span> today.</p></body></html>"
    )
    assert (
        clean(html)
        == "Home\nPrivacy Policy\nWe collect your name.\nMail privacy@example.test today."
    )


def test_clean_plain_text_keeps_lines():
    assert clean("  a  b \n\n\n c ") == "a b\nc"


def test_passages_are_sentences_with_offsets():
    text = "First one. Second one; third one.\nNew line (here). e.g. lower"
    ps = passages(text)
    assert [p.text for p in ps] == [
        "First one.",
        "Second one; third one.",
        "New line (here). e.g. lower",
    ]
    assert all(text[p.start : p.end] == p.text for p in ps)


def test_spot_check_table_matches_expected_yaml():
    root = Path(__file__).parents[1]
    expected = yaml.safe_load((root / "tests" / "policy_expected.yaml").read_text())
    want = {
        (pid, cid): e["expected"]
        for pid, checks in expected["policies"].items()
        for cid, e in checks.items()
    }
    rows = [
        [c.strip() for c in line.split("|")[1:4]]
        for line in (root / "docs" / "policy-patterns-expected.md")
        .read_text()
        .splitlines()
        if re.match(r"\| P\d", line)
    ]
    assert {(p, c): e for p, c, e in rows} == want


CLAIMS = {
    "We do not use cookies, trackers or analytics tools.": ("no_tracking_claim", True),
    "We never share, sell or disclose your personal data to anyone.": ("no_sharing_claim", True),
    "We do not use cookies other than those strictly necessary.": ("no_tracking_claim", False),
    "We do not share your data with third parties except our payment processor.": ("no_sharing_claim", False),
    "We do not sell your personal data.": ("no_sharing_claim", False),
}  # fmt: skip


@pytest.mark.parametrize("sentence", list(CLAIMS))
def test_x1_claims_only_unqualified(sentence):
    field, present = CLAIMS[sentence]
    f = getattr(analyse(f"{FILLER}\n{sentence}\n{FILLER}", "p.txt"), field)
    assert f.present is present


def test_data_items_from_collect_sentences_and_list_lines():
    text = (
        f"{FILLER}\nPersonal data we collect\nyour name\nyour account password, stored as a hash\n"
        "We collect personal data such as your mobile number and date of birth.\n"
        "Write to sales@example.test for bulk orders about our postal address.\n"
    )
    facts = analyse(text, "p.txt")
    kinds = [d.kind for d in facts.data_items]
    assert sorted(kinds) == ["date_of_birth", "name", "password", "phone"]
    for d in facts.data_items:
        e = d.evidence[0]
        assert e.file == "p.txt" and e.start < e.end


def test_rights_named_from_the_rights_passages():
    text = f"{FILLER}\nYou can ask us to correct or erase your personal data by email to dpo@example.test."
    assert [r.right for r in analyse(text, "p.txt").rights_named] == [
        "correction",
        "erasure",
    ]
    assert analyse(FILLER, "p.txt").rights_named == []


def test_new_lists_are_none_when_not_english():
    facts = analyse("यह गोपनीयता सूचना है। हम आपका नाम और ईमेल एकत्र करते हैं।", "p.txt")
    assert facts.data_items is None and facts.rights_named is None
