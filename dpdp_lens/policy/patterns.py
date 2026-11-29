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

from dpdp_lens.facts import EvidenceRef, PolicyFacts, PolicyFinding
from dpdp_lens.policy.text import Passage, language, passages

PATTERNS_FILE = Path(__file__).with_name("patterns.yaml")
# ponytail: first hits by position; rank them by strength if reports get noisy.
MAX_QUOTES_PER_PART = 3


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
    return PolicyFacts(evidence=whole, language=lang, **findings)
