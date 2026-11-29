"""Passage retrieval and the entailment gate over a model's answer to one policy check.

A language model (task 3.7) answers a check with "present" and verbatim quotes, or "absent".
``gate()`` checks that answer against the saved policy text:

- **present**: accepted only if every quote is really in the text (``locate``: whitespace and
  quote characters normalised, nothing looser) and the NLI model says the quotes, read
  together, entail one of the check's claims. Otherwise rejected, with the reason.
- **absent**: always accepted (a model may miss things; the gate cannot prove absence), but
  flagged when retrieval finds a passage that the NLI model says strongly entails a claim.
  The flagged passages come back so a reviewer, or the ``combined`` mode, can see them.

The scorers are passed in, so the logic is tested with fakes and no weights:
``embed(texts, query=False) -> unit vectors (n, d)`` and ``nli(pairs) -> P(entailment)``.
The real ones are ``models.Embedder`` and ``models.Nli``.
"""

import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, field

import numpy as np

from dpdp_lens.policy.text import language, passages

GATE_VERSION = "0.1.0"
# Each check's claims, phrased the way a policy sentence would say it (an NLI model compares
# two statements about the world, not a statement and a description of a document).
# A quote supports the check if it entails any one claim. Part of the frozen pipeline.
CLAIMS: dict[str, tuple[str, ...]] = {
    "N2": ("We collect information that identifies users.",),
    "N3": (
        "Personal information is used to provide or improve a service.",
        "The data is used in order to achieve a goal.",
        "Personal information is used for marketing.",
    ),
    "N4": ("Users can withdraw their consent.",),
    "N5": (
        "Users can access their personal information.",
        "Users can correct their personal information.",
        "Users can have their personal information deleted.",
    ),
    "N6": ("Users can complain to the Data Protection Board.",),
    "N8": ("Users can contact someone about privacy questions.",),
    "N9": ("We will respond to a grievance within a fixed period.",),
    "K1": (
        "The personal information of children is handled with parental consent.",
        "The service is not meant for children.",
    ),
    "R1": ("Personal information is kept only for a limited time.",),
    "B1": (
        "If there is a data breach, we will inform the affected users.",
        "We will notify users if their personal data is breached.",
    ),
}
ENTAIL_MIN = 0.5  # P(entailment) for a quote to support a claim (calibration knob)
FLAG_MIN = 0.9  # P(entailment) for a retrieved passage to flag an "absent" answer
TOP_K = 5
MIN_QUOTE_WORDS = 3  # "consent" alone is in every policy and proves nothing

Embed = Callable[..., np.ndarray]
Score = Callable[[list[tuple[str, str]]], list[float]]

_QUOTES = str.maketrans({c: "'" for c in "‘’‚‛′ʼ"} | {c: '"' for c in "“”„‟″"})


def _normalise(s: str) -> tuple[str, list[int]]:
    """``s`` with every whitespace run as one space and curly quotes as straight ones, plus
    the offset in ``s`` of each output character."""
    out, where = [], []
    for i, c in enumerate(s.translate(_QUOTES)):
        if c.isspace():
            if out and out[-1] == " ":
                continue
            c = " "
        out.append(c)
        where.append(i)
    return "".join(out), where


def locate(text: str, quote: str) -> tuple[int, int] | None:
    """Offsets of ``quote`` in ``text`` after normalising both (case and words untouched)."""
    norm, where = _normalise(text)
    q = _normalise(quote)[0].strip()
    i = norm.find(q) if q else -1
    return None if i < 0 else (where[i], where[i + len(q) - 1] + 1)


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    text: str  # text[start:end], word for word from the saved file
    entail: float | None = None  # best P(entailment) over the check's claims


@dataclass(frozen=True)
class GateResult:
    check: str
    answer_present: bool
    accepted: bool
    reason: str  # one of REASONS
    flagged: bool = False
    # present: the best P(entailment) of the quotes; absent: of the best retrieved passage
    entail: float | None = None
    # present: where each quote was found; absent: the top retrieved passages
    quotes: list[Span] = field(default_factory=list)
    passages: list[Span] = field(default_factory=list)
    version: str = GATE_VERSION

    def to_dict(self) -> dict:
        return asdict(self)


REASONS = {
    "supported": "every quote is in the text and together they entail a claim",
    "no_quote": "present, but no quote was given",
    "quote_too_short": f"a quote has fewer than {MIN_QUOTE_WORDS} words",
    "quote_not_in_text": "a quote is not in the saved text",
    "not_supported": "the quotes are in the text but do not entail any claim",
    "not_english": "the text is empty or not English, so the NLI model cannot judge it",
    "absent_no_support_found": "absent, and no retrieved passage strongly entails a claim",
    "absent_support_found": "absent, but a retrieved passage strongly entails a claim",
}


def _best(nli: Score, premise: str, claims: tuple[str, ...]) -> float:
    return max(nli([(premise, c) for c in claims]))


def retrieve(text: str, check: str, embed: Embed, k: int = TOP_K) -> list[Span]:
    """The ``k`` passages of ``text`` closest to any of the check's claims, best first."""
    ps = passages(text)
    if not ps:
        return []
    sims = embed([p.text for p in ps]) @ embed(list(CLAIMS[check]), query=True).T
    best = sims.max(axis=1)
    return [Span(ps[i].start, ps[i].end, ps[i].text) for i in np.argsort(-best)[:k]]


def gate(
    text: str,
    check: str,
    present: bool,
    quotes: list[str],
    *,
    nli: Score,
    embed: Embed,
) -> GateResult:
    """Check one model answer (``present`` and its ``quotes``) for ``check`` against ``text``."""
    claims = CLAIMS[check]  # KeyError: not a policy check the gate knows
    if language(text) != "en":
        return GateResult(check, present, accepted=False, reason="not_english")
    if not present:
        found = [
            Span(s.start, s.end, s.text, _best(nli, s.text, claims))
            for s in retrieve(text, check, embed)
        ]
        top = max((s.entail for s in found), default=None)
        flagged = top is not None and top >= FLAG_MIN
        return GateResult(
            check, False, accepted=True, flagged=flagged, entail=top, passages=found,
            reason="absent_support_found" if flagged else "absent_no_support_found",
        )  # fmt: skip
    if not quotes:
        return GateResult(check, True, accepted=False, reason="no_quote")
    spans = []
    for q in quotes:
        if len(re.findall(r"\w+", q)) < MIN_QUOTE_WORDS:
            return GateResult(check, True, accepted=False, reason="quote_too_short")
        at = locate(text, q)
        if at is None:
            return GateResult(check, True, accepted=False, reason="quote_not_in_text")
        spans.append(Span(*at, text[at[0] : at[1]]))
    spans.sort(key=lambda s: s.start)
    # Each quote alone, and all of them together in text order (N9 may need a route in one
    # sentence and a period in another); the best one counts.
    premises = [s.text for s in spans]
    if len(spans) > 1:
        premises.append(" ".join(premises))
    score = max(_best(nli, p, claims) for p in premises)
    ok = score >= ENTAIL_MIN
    return GateResult(
        check, True, accepted=ok, entail=score, quotes=spans,
        reason="supported" if ok else "not_supported",
    )  # fmt: skip
