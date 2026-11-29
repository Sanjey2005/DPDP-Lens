"""End to end: scan one site, apply the rules, write report.json and report.html.

``run_audit`` is what ``dpdp audit`` runs. ``gate`` decides the exit code for build mode
(``--fail-on``), so a pipeline can stop when a serious gap is found.
"""

import json
from pathlib import Path

from dpdp_lens.collect.collector import scrub_url
from dpdp_lens.collect.consent import scan_site
from dpdp_lens.engine import Report, RequestInfo, Verdict, audit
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


def run_audit(
    url: str,
    out: Path,
    *,
    rules: RuleSet | None = None,
    disabled=(),
    **scan_options,
) -> Report:
    """Scan ``url`` into ``out`` and write ``report.json`` and ``report.html`` there."""
    out = Path(out)
    facts = scan_site(url, out, **scan_options)
    report = audit(facts, rules or load_rules(), disabled)
    add_requests(report, out)
    (out / "report.json").write_text(report.model_dump_json(indent=1), "utf-8")
    render_report(report, out)
    return report
