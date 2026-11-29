"""End to end: scan one site, apply the rules, write report.json and report.html.

``run_audit`` is what ``dpdp audit`` runs. ``gate`` decides the exit code for build mode
(``--fail-on``), so a pipeline can stop when a serious gap is found.
"""

import json
import os
from pathlib import Path

from dpdp_lens.collect.collector import scrub_url
from dpdp_lens.collect.consent import scan_site
from dpdp_lens.engine import Report, RequestInfo, Verdict, audit
from dpdp_lens.facts import Facts
from dpdp_lens.report import render_report
from dpdp_lens.rules import RuleSet, load_rules

FAIL_ON = ("serious", "any", "none")


def add_requests(report: Report, scan_dir: Path) -> None:
    """Give each network-request evidence its method and URL from runtime.json (scrubbed)."""
    runtime = Path(scan_dir) / "runtime.json"
    if not runtime.is_file():
        return
    record = json.loads(runtime.read_text("utf-8"))
    by_id = {r["id"]: r for v in record.get("visits", []) for r in v["requests"]}
    for check in report.checks:
        for e in check.evidence:
            r = by_id.get(e.request_id) if e.file == "runtime.json" else None
            if r:
                e.request = RequestInfo(method=r["method"], url=scrub_url(r["url"]))


def gate(report: Report, fail_on: str) -> bool:
    """True when build mode should fail.

    serious: a scored rule flagged ``serious`` fails. any: any scored rule fails.
    none: never. With serious or any, a scan with no score (no scored check applied and
    could be decided) also fails, so a blocked or broken scan never passes a pipeline
    silently.
    """
    if fail_on == "none":
        return False
    if report.score is None:
        return True
    return any(
        c.verdict is Verdict.failed and c.scored and (c.serious or fail_on == "any")
        for c in report.checks
    )


# The ungated ``llm`` mode is the RQ3 baseline only (``dpdp policy``, evaluation): a
# verdict in a report must rest on proof, so audits never use it.
AUDIT_MODES = ("patterns", "llm+entail", "combined")


def apply_policy_mode(facts: Facts, out: Path, mode: str) -> tuple[Facts, dict]:
    """``facts`` with the policy block from ``mode``, and the report's policy fields.

    Not patterns: the saved notice text is read again in ``mode``, ``facts.json`` is
    rewritten with the result, and ``policy-llm.json`` keeps each check's model answer and
    gate result. Any failure keeps patterns' facts, with the reason in ``policy_note``, so
    a scan always gets its report.
    """
    if mode not in AUDIT_MODES:
        note = f"policy mode {mode!r} is not for audits; used patterns"
        return facts, {"policy_mode": "patterns", "policy_note": note}
    if mode == "patterns" or facts.policy is None:
        return facts, {"policy_mode": mode}
    from dpdp_lens.policy import modes

    try:
        file = facts.policy.evidence[0].file
        run = modes.analyse((out / file).read_text("utf-8"), file, mode)
        info = {
            "policy_mode": run.mode,
            "policy_model": run.model,
            "policy_note": run.note,
        }
        record = info | {"asked": mode, "checks": run.detail}
        (out / "policy-llm.json").write_text(json.dumps(record, indent=1), "utf-8")
        new = facts.model_copy(update={"policy": run.facts})
        (out / "facts.json").write_text(new.model_dump_json(indent=1), "utf-8")
    except Exception as e:  # noqa: BLE001 - the scan's report comes first
        note = f"{mode} failed, used patterns: {type(e).__name__}: {e}"[:500]
        return facts, {"policy_mode": "patterns", "policy_note": note}
    return new, info


def run_audit(
    url: str,
    out: Path,
    *,
    rules: RuleSet | None = None,
    disabled=(),
    policy_mode: str | None = None,
    **scan_options,
) -> Report:
    """Scan ``url`` into ``out`` and write ``report.json`` and ``report.html`` there.

    ``policy_mode`` (patterns, llm+entail or combined) defaults to ``DPDP_POLICY_MODE``,
    else patterns. A bad ``policy_mode`` is refused before the scan; a bad
    ``DPDP_POLICY_MODE`` gives patterns with a note.
    """
    if policy_mode is not None and policy_mode not in AUDIT_MODES:
        raise ValueError(
            f"policy mode {policy_mode!r} is not for audits; "
            f"one of {', '.join(AUDIT_MODES)}"
        )
    mode = policy_mode or os.environ.get("DPDP_POLICY_MODE") or "patterns"
    out = Path(out)
    facts = scan_site(url, out, **scan_options)
    facts, info = apply_policy_mode(facts, out, mode)
    report = audit(facts, rules or load_rules(), disabled).model_copy(update=info)
    add_requests(report, out)
    (out / "report.json").write_text(report.model_dump_json(indent=1), "utf-8")
    render_report(report, out)
    return report
