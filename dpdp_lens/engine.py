"""Rule evaluator and the report.json shape.

Conditions use three-valued logic: True, False, or None (unknown). A path that leads to
``None``, or into a source that is missing or switched off, is unknown. ``all`` is False if
any part is False, ``any`` is True if any part is True; otherwise unknown wins. An unknown
result is the verdict "cannot determine"; the engine never guesses.
"""

from collections.abc import Iterable
from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import ConfigDict, Field

from dpdp_lens import __version__
from dpdp_lens.facts import FACTS_SCHEMA_VERSION, EvidenceRef, Facts, Source, Strict
from dpdp_lens.rules import PLACEHOLDER, Condition, Rule, RuleSet

# 1.1: each check carries its legal references and the serious flag; evidence carries
# its kind and, for a recorded request, the method and scrubbed URL (task 1.10).
# 1.2: the policy mode that produced the policy findings, its model, and why it fell back
# (task 3.7).
REPORT_SCHEMA_VERSION = "1.2"


class Verdict(StrEnum):
    passed = "pass"
    failed = "fail"
    not_applicable = "not applicable"
    cannot_determine = "cannot determine"


class RequestInfo(Strict):
    method: str
    url: str  # query values dropped (collector's scrub_url)


class Evidence(EvidenceRef):
    """An evidence reference as the report shows it."""

    kind: str | None = None  # screenshot, saved page, saved text, network request, ...
    request: RequestInfo | None = None  # filled by dpdp_lens.audit from runtime.json


# ponytail: kind from the file name; collectors name files by hash plus extension.
_KINDS = {
    "runtime.json": "network record",
    "consent.json": "consent visits record",
    "actions.json": "scanner action log",
}
_SUFFIX_KINDS = {
    ".png": "screenshot",
    ".jpg": "screenshot",
    ".jpeg": "screenshot",
    ".html": "saved page",
    ".txt": "saved text",
    ".csv": "site list",
    ".yaml": "site list",
}


def evidence_kind(ref: EvidenceRef) -> str | None:
    name = ref.file.rsplit("/", 1)[-1]
    if name == "runtime.json" and ref.request_id:
        return "network request"
    if name in _KINDS:
        return _KINDS[name]
    return _SUFFIX_KINDS.get("." + name.rsplit(".", 1)[-1].lower())


class CheckResult(Strict):
    model_config = ConfigDict(
        extra="forbid", validate_by_name=True, serialize_by_alias=True
    )

    id: str
    rule_version: int
    title: str
    check_class: Literal["A", "B"] = Field(alias="class")
    basis: str
    legal: list[str] = Field(default_factory=list)  # references, e.g. "Act s.5(1)"
    scored: bool
    weight: float
    serious: bool = False
    verdict: Verdict
    reason: str | None = None  # why it could not be determined
    evidence: list[Evidence]
    fix: str | None = None  # only for fail


class Coverage(Strict):
    determined: int
    total: int
    share: float | None


class Report(Strict):
    report_schema_version: str = REPORT_SCHEMA_VERSION
    pipeline_version: str = __version__
    facts_schema_version: str = FACTS_SCHEMA_VERSION
    ruleset_version: str
    target: str
    scan_date: date
    disabled_sources: list[Source]
    # patterns, llm, llm+entail or combined (dpdp_lens.policy.modes); "patterns" after a
    # fallback, with policy_note saying why
    policy_mode: str = "patterns"
    policy_model: str | None = None
    policy_note: str | None = None
    checks: list[CheckResult]
    score: float | None  # None when no scored check is applicable and determined
    coverage: Coverage


def resolve(facts: dict, path: str):
    """Value at a dotted path (mapping over lists) and the evidence of the deepest facts on the way."""
    value, evidence = facts, []
    for seg in path.split("."):
        if value is None:
            return None, evidence
        if isinstance(value, list):
            mapped = [item[seg] for item in value]
            value = [y for x in mapped for y in (x if isinstance(x, list) else [x])]
        else:
            value = value[seg]
        nodes = value if isinstance(value, list) else [value]
        found = [r for n in nodes if isinstance(n, dict) for r in n.get("evidence", [])]
        if found:
            evidence = found
    return value, evidence


class _Run:
    def __init__(self, facts: dict):
        self.facts = facts
        self.evidence: list[dict] = []
        self.unknown: list[str] = []

    def test(self, c: Condition) -> bool | None:
        if c.all is not None:
            return _and(self.test(x) for x in c.all)
        if c.any is not None:
            return _or(self.test(x) for x in c.any)
        if c.not_ is not None:
            r = self.test(c.not_)
            return None if r is None else not r
        value, ev = resolve(self.facts, c.path)
        self.evidence += ev
        if value is None:
            self.unknown.append(c.path)
            return None
        if c.op == "empty":
            return len(value) == 0
        if c.op == "not_empty":
            return len(value) > 0
        if c.op == "le":
            return value <= c.value
        if c.op == "contains":
            return c.value in value
        if c.op == "subset":
            other, ev = resolve(self.facts, c.of)
            self.evidence += ev
            if other is None:
                self.unknown.append(c.of)
                return None
            return set(value) <= set(other)
        return value == c.value


def _and(results: Iterable[bool | None]) -> bool | None:
    rs = list(results)  # evaluate every part so all evidence is collected
    return False if False in rs else None if None in rs else True


def _or(results: Iterable[bool | None]) -> bool | None:
    rs = list(results)
    return True if True in rs else None if None in rs else False


def _dedupe(refs: list[dict]) -> list[dict]:
    seen, out = set(), []
    for r in refs:
        key = tuple(sorted(r.items()))
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out


def _fill(template: str, facts: dict) -> str:
    def one(m):
        value, _ = resolve(facts, m.group(1))
        if value is None:
            return "(not recorded)"
        if isinstance(value, list):
            return ", ".join(dict.fromkeys(str(v) for v in value)) or "none"
        return str(value)

    return PLACEHOLDER.sub(one, template)


def evaluate(rule: Rule, facts: dict) -> CheckResult:
    """``facts`` is ``Facts.model_dump(mode="json")`` with switched-off sources set to None."""
    run = _Run(facts)
    applies = run.test(rule.applies_if) if rule.applies_if else True
    if applies is False:
        verdict = Verdict.not_applicable
    elif applies is None:
        verdict = Verdict.cannot_determine
    else:
        outcome = run.test(rule.pass_if)
        verdict = {
            True: Verdict.passed,
            False: Verdict.failed,
            None: Verdict.cannot_determine,
        }[outcome]
    reason = None
    if verdict is Verdict.cannot_determine:
        missing = [s.value for s in rule.sources if facts.get(s.value) is None]
        reason = (
            f"no facts from source: {', '.join(missing)}"
            if missing
            else f"not determined by the collector: {', '.join(dict.fromkeys(run.unknown))}"
        )
    return CheckResult(
        id=rule.id,
        rule_version=rule.version,
        title=rule.title,
        check_class=rule.check_class,
        basis=rule.basis,
        legal=[x.ref for x in rule.legal],
        scored=rule.scored,
        weight=rule.weight,
        serious=rule.serious,
        verdict=verdict,
        reason=reason,
        evidence=[
            Evidence(**r, kind=evidence_kind(EvidenceRef(**r)))
            for r in _dedupe(run.evidence)
        ],
        fix=_fill(rule.fix, facts) if verdict is Verdict.failed else None,
    )


def audit(facts: Facts, ruleset: RuleSet, disabled: Iterable[Source] = ()) -> Report:
    disabled = sorted({Source(s) for s in disabled})
    data = facts.model_dump(mode="json")
    for s in disabled:
        data[s.value] = None
    checks = [evaluate(r, data) for r in ruleset.rules]

    decided = [
        c for c in checks if c.scored and c.verdict in (Verdict.passed, Verdict.failed)
    ]
    total_weight = sum(c.weight for c in decided)
    score = (
        sum(c.weight for c in decided if c.verdict is Verdict.passed) / total_weight
        if total_weight
        else None
    )
    determined = sum(c.verdict is not Verdict.cannot_determine for c in checks)
    return Report(
        ruleset_version=ruleset.version,
        target=facts.target,
        scan_date=facts.scan_date,
        disabled_sources=disabled,
        checks=checks,
        score=score,
        coverage=Coverage(
            determined=determined,
            total=len(checks),
            share=determined / len(checks) if checks else None,
        ),
    )
