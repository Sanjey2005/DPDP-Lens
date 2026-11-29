"""The four policy modes, each giving the policy block of the facts (``PolicyFacts``).

- ``patterns``: patterns mode alone (the default, and the fallback).
- ``llm``: the model's answers as given, ungated (the RQ3 baseline). A quote that is not in
  the text still counts; its evidence is then the whole saved text.
- ``llm+entail``: the model's answers through the entailment gate. An accepted "present"
  keeps the located quotes; a rejected one is "cannot determine"; "absent" stays absent.
- ``combined``: patterns, plus what the gated model adds. Present when patterns finds it or
  the gate accepts the model's "present" (quotes from both); otherwise the patterns answer.
  The model can add a checked finding but never removes one of patterns'.

Only the ten checks' findings change (and ``grievance_days``, read from the final N9
quotes); data items, rights named and the X1 claims stay from patterns. When the model, or
the gate's weights, are not available, every mode falls back to patterns and says why.
"""

from dataclasses import dataclass, field

from dpdp_lens.facts import EvidenceRef, PolicyFacts, PolicyFinding
from dpdp_lens.policy import llm, patterns
from dpdp_lens.policy.entail import gate, locate

MODES = ("patterns", "llm", "llm+entail", "combined")
# The ten checks the model answers, and their fact fields
FIELD = {c.id: c.field for c in patterns.load_patterns()[1] if c.id in llm.CHECKS}


@dataclass
class PolicyRun:
    facts: PolicyFacts
    mode: str  # the mode that produced ``facts``: "patterns" after a fallback
    model: str | None = None
    note: str | None = None  # why it fell back, or why the model was not asked
    # per check: the model's answer and the gate result
    detail: dict = field(default_factory=dict)


_scorers = None


def real_scorers():
    """The gate's NLI and embedding models, loaded once; Unavailable if not cached."""
    global _scorers
    from dpdp_lens.policy import models

    if _scorers is None:
        if not models.available():
            raise llm.Unavailable(
                "the gate's model weights are not cached "
                "(uv run python -m dpdp_lens.policy.models)"
            )
        _scorers = models.Nli(), models.Embedder()
    return _scorers


def _finding(text, file, present, quotes, spans=None) -> PolicyFinding:
    if not present:
        return PolicyFinding(present=False, evidence=[EvidenceRef(file=file)])
    if spans is None:  # llm mode: the quotes as given, located where they can be
        spans = [locate(text, q) for q in quotes]
    refs = [EvidenceRef(file=file, start=s[0], end=s[1]) for s in spans if s]
    return PolicyFinding(
        present=True, quotes=quotes, evidence=refs or [EvidenceRef(file=file)]
    )


def _merge(a: PolicyFinding, b: PolicyFinding) -> PolicyFinding:
    """``a``'s quotes, then ``b``'s that do not overlap one of them."""
    keep = list(zip(a.quotes, a.evidence))
    for q, e in zip(b.quotes, b.evidence):
        if not any(e.start < k.end and k.start < e.end for _, k in keep):
            keep.append((q, e))
    keep.sort(key=lambda p: p[1].start)
    return PolicyFinding(
        present=True, quotes=[q for q, _ in keep], evidence=[e for _, e in keep]
    )


def analyse(
    text, evidence_file, mode="patterns", *, client=None, scorers=None
) -> PolicyRun:
    """The policy block in ``mode``. ``client`` and ``scorers`` default to the real ones."""
    if mode not in MODES:
        raise ValueError(f"unknown policy mode {mode!r}")
    base = patterns.analyse(text, evidence_file)
    if mode == "patterns":
        return PolicyRun(base, mode)
    if base.language != "en":  # every check is already "cannot determine"
        return PolicyRun(base, mode, note="not English: the model was not asked")
    try:
        return _with_model(text, evidence_file, mode, base, client, scorers)
    except llm.Unavailable as e:
        note = f"{mode} unavailable, used patterns: {e}"
    except Exception as e:  # noqa: BLE001 - any failure here must still leave a report
        note = f"{mode} failed, used patterns: {type(e).__name__}: {e}"[:500]
    return PolicyRun(base, "patterns", note=note)


def _with_model(text, evidence_file, mode, base, client, scorers) -> PolicyRun:
    if mode != "llm":
        scorers = scorers or real_scorers()
    client = client or llm.Client.from_settings()
    answers = llm.ask(client, text)
    update, detail = {}, {}
    for cid, a in answers.items():
        f = FIELD[cid]
        detail[cid] = {"answer": None if a is None else vars(a)}
        if a is None:
            update[f] = None if mode != "combined" else getattr(base, f)
            continue
        if mode == "llm":
            update[f] = _finding(text, evidence_file, a.present, a.quotes)
            continue
        nli, embed = scorers
        g = gate(text, cid, a.present, a.quotes, nli=nli, embed=embed)
        detail[cid]["gate"] = g.to_dict()
        gated = (
            None
            if not g.accepted
            else _finding(text, evidence_file, a.present, [s.text for s in g.quotes],
                          [(s.start, s.end) for s in g.quotes])
        )  # fmt: skip
        if mode == "llm+entail":
            update[f] = gated
        else:
            p = getattr(base, f)
            if gated and gated.present:
                update[f] = _merge(p, gated) if p and p.present else gated
            else:
                update[f] = p
    g = update.get("grievance")
    update["grievance_days"] = (
        patterns.period_days(g.quotes) if g and g.present else None
    )
    return PolicyRun(base.model_copy(update=update), mode, client.name, detail=detail)
