"""Patterns mode: match each policy check against the saved policy text. No network code.

``analyse(text, evidence_file)`` returns the policy block of the facts (facts.PolicyFacts):
- a finding with ``present=True``, the quoted passages and their offsets when every part of a
  check matches;
- ``present=False`` (looked, found none) when the text is English and a part is missing;
- ``None`` for every check when the text is empty or not English (cannot determine).
"""

import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import yaml

from dpdp_lens.facts import (
    DataItem,
    EvidenceRef,
    NamedRight,
    PolicyFacts,
    PolicyFinding,
)
from dpdp_lens.policy.text import Passage, language, passages

PATTERNS_FILE = Path(__file__).with_name("patterns.yaml")
# ponytail: first hits by position; rank them by strength if reports get noisy.
MAX_QUOTES_PER_PART = 3
# A line this short, with no full stop, that names a kind of data is a list item (X2).
# ponytail: a contact line such as "Email: x@y" counts too; tie items to the N2 heading if that bites.
LIST_LINE_WORDS = 8


WORD_NUMBERS = {
    "a": 1, "one": 1, "two": 2, "three": 3, "five": 5, "seven": 7, "ten": 10,
    "fifteen": 15, "twenty": 20, "twenty-four": 24, "thirty": 30, "forty": 40,
    "forty-eight": 48, "sixty": 60, "seventy-two": 72, "ninety": 90,
}  # fmt: skip
UNIT_DAYS = {"hour": 1 / 24, "day": 1, "week": 7, "month": 30}
PERIOD = re.compile(
    r"\bwithin\s+(?:a\s+(?:period|maximum)\s+of\s+)?(\d+|[a-z]+(?:[- ][a-z]+)?)\b"
    r"(?:\s*\([\w\s-]+\))?\s*(?:business\s+|working\s+|calendar\s+)?(hour|day|week|month)s?\b",
    re.IGNORECASE,
)


def period_days(quotes: list[str]) -> int | None:
    """The longest "within N days/weeks/months/hours" in ``quotes``, in whole days.

    ponytail: business and working days count as calendar days, a month as 30 days.
    """
    found = []
    for q in quotes:
        for number, unit in PERIOD.findall(q):
            n = number.lower().replace(" ", "-")
            n = int(n) if n.isdigit() else WORD_NUMBERS.get(n)
            if n is not None:
                found.append(n * UNIT_DAYS[unit.lower()])
    return max(1, round(max(found))) if found else None


@dataclass(frozen=True)
class Check:
    id: str
    field: str
    # (part name, match items); an item is a tuple of regexes that must all match one passage
    parts: tuple[tuple[str, tuple[tuple[re.Pattern, ...], ...]], ...]


@cache
def load_patterns(path: Path = PATTERNS_FILE) -> tuple[str, tuple[Check, ...]]:
    """Read and compile the patterns file. Returns (version, checks). Bad regexes fail here."""
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    fields = set(PolicyFacts.model_fields) - {"evidence", "language"}
    checks = []
    for cid, spec in doc["checks"].items():
        if spec["field"] not in fields:
            raise ValueError(f"{cid}: unknown policy field {spec['field']!r}")
        parts = []
        for part in spec["parts"]:
            items = tuple(
                tuple(
                    re.compile(r, re.IGNORECASE)
                    for r in ([m] if isinstance(m, str) else m)
                )
                for m in part["match"]
            )
            parts.append((part["name"], items))
        checks.append(Check(cid, spec["field"], tuple(parts)))
    return str(doc["version"]), tuple(checks)


@cache
def load_kinds(
    path: Path = PATTERNS_FILE,
) -> dict[str, tuple[tuple[str, re.Pattern], ...]]:
    """The ``data_items`` and ``rights_named`` tables: (kind, regex) in file order."""
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {
        table: tuple((k, re.compile(rx, re.IGNORECASE)) for k, rx in doc[table].items())
        for table in ("data_items", "rights_named")
    }


def _kinds(
    table, ps: list[Passage], evidence_file: str
) -> list[tuple[str, EvidenceRef]]:
    """Each kind in ``table`` found in ``ps``, with the first passage that names it."""
    found = {}
    for p in ps:
        for kind, rx in table:
            if kind not in found and rx.search(p.text):
                found[kind] = EvidenceRef(file=evidence_file, start=p.start, end=p.end)
    return [(k, found[k]) for k, _ in table if k in found]


def _first_part(field: str, ps: list[Passage]) -> list[Passage]:
    check = next(c for c in load_patterns()[1] if c.field == field)
    return _hits(check.parts[0][1], ps)


def _hits(items, ps: list[Passage]) -> list[Passage]:
    return [p for p in ps if any(all(r.search(p.text) for r in item) for item in items)]


def match(check: Check, ps: list[Passage]) -> list[Passage] | None:
    """The passages that prove the check, or None if some part has no hit."""
    found = []
    for _name, items in check.parts:
        hits = _hits(items, ps)
        if not hits:
            return None
        found += [h for h in hits[:MAX_QUOTES_PER_PART] if h not in found]
    return sorted(found, key=lambda p: p.start)


def analyse(text: str, evidence_file: str) -> PolicyFacts:
    whole = [EvidenceRef(file=evidence_file)]
    lang = language(text)
    findings: dict[str, PolicyFinding | None] = {}
    if lang == "en":
        ps = passages(text)
        for check in load_patterns()[1]:
            hits = match(check, ps)
            findings[check.field] = (
                PolicyFinding(present=False, evidence=whole)
                if hits is None
                else PolicyFinding(
                    present=True,
                    quotes=[h.text for h in hits],
                    evidence=[
                        EvidenceRef(file=evidence_file, start=h.start, end=h.end)
                        for h in hits
                    ],
                )
            )
    items = rights = None
    if lang == "en":
        kinds = load_kinds()
        listing = _first_part("personal_data", ps) + [
            p
            for p in ps
            if len(p.text.split()) <= LIST_LINE_WORDS
            and not p.text.rstrip().endswith(".")
        ]
        items = [
            DataItem(kind=k, evidence=[e])
            for k, e in _kinds(kinds["data_items"], listing, evidence_file)
        ]
        rights = [
            NamedRight(right=k, evidence=[e])
            for k, e in _kinds(
                kinds["rights_named"], _first_part("rights", ps), evidence_file
            )
        ]
    grievance = findings.get("grievance")
    days = period_days(grievance.quotes) if grievance and grievance.present else None
    return PolicyFacts(
        evidence=whole,
        language=lang,
        grievance_days=days,
        data_items=items,
        rights_named=rights,
        **findings,
    )
