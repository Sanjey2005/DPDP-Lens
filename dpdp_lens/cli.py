import argparse
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from dpdp_lens import __version__

DENY_FILE = Path(
    "data/deny-list.txt"
)  # domains that asked not to be scanned; not in git


def _scan_setup(args):
    """Scan folder and the options every scan gets: proxy, deny list, site metadata."""
    from dpdp_lens.site import site_facts

    host = urlsplit(args.url).hostname or "site"
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out = Path(args.out or f"evidence/scans/{stamp}-{host}")
    deny = DENY_FILE.read_text("utf-8").split() if DENY_FILE.is_file() else []
    return out, {"proxy": args.proxy, "deny": deny, "site": site_facts(host)}


def collect_command(args):
    import json

    # Imported here: Playwright loads only when a scan is asked for.
    from dpdp_lens.collect.consent import scan_site

    out, options = _scan_setup(args)
    facts = scan_site(args.url, out, **options)
    record = json.loads((out / "runtime.json").read_text("utf-8"))
    requests = [r for v in record["visits"] for r in v["requests"]]
    shots = [s for v in record["visits"] for s in v["snapshots"]]
    print(f"status: {record['status']} {record['detail']}".rstrip())
    print(
        f"page loads: {record['page_loads']}  requests: {len(requests)}  "
        f"third-party: {sum(r['party'] == 'third' for r in requests)}  "
        f"cookies: {len(shots[0]['cookies']) if shots else 0}  "
        f"screenshot: {'yes' if shots and shots[0].get('screenshot') else 'no'}"
    )
    found = facts.consent.banner_found if facts.consent else None
    print(f"consent banner: {'could not tell' if found is None else found}")
    print(f"folder: {out}")


def audit_command(args) -> int:
    from dpdp_lens import audit

    out, options = _scan_setup(args)
    report = audit.run_audit(args.url, out, **options)
    failed = [c for c in report.checks if c.verdict.value == "fail"]
    cov = report.coverage
    score = "none" if report.score is None else f"{report.score:.0%}"
    print(f"score: {score}  coverage: {cov.determined} of {cov.total} checks decided")
    print(f"to fix: {', '.join(c.id for c in failed if c.scored) or 'nothing'}")
    serious = [c.id for c in failed if c.serious]
    print(f"serious gaps: {', '.join(serious) or 'none'}")
    print(f"report: {out / 'report.html'}")
    print("A readiness measure for a person to review, not legal advice.")
    if audit.gate(report, args.fail_on):
        why = (
            "no scored check could be decided" if report.score is None else "gaps found"
        )
        print(f"failing (--fail-on {args.fail_on}): {why}")
        return 1
    return 0


def worker_command(args):
    import logging
    import os

    from dpdp_lens.db import database_url
    from dpdp_lens.worker import Worker

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    root = args.evidence_root or os.environ.get("DPDP_EVIDENCE_ROOT", "evidence/store")
    options = {"proxy": args.proxy} if args.proxy else {}
    Worker(database_url(), root, scan_options=options).run()


def main(argv=None):
    parser = argparse.ArgumentParser(prog="dpdp")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command")
    collect = commands.add_parser(
        "collect",
        help="scan a site: home page, consent visits, notice and form pages; keep the evidence",
    )
    collect.add_argument("url")
    collect.add_argument(
        "--out", help="scan folder (default: evidence/scans/<time>-<host>)"
    )
    collect.add_argument(
        "--proxy", help="send every browser request through this proxy"
    )
    run = commands.add_parser(
        "audit",
        help="scan a site, apply the rules, write report.json and report.html",
    )
    run.add_argument("url")
    run.add_argument(
        "--out", help="scan folder (default: evidence/scans/<time>-<host>)"
    )
    run.add_argument("--proxy", help="send every browser request through this proxy")
    run.add_argument(
        "--fail-on",
        choices=("serious", "any", "none"),
        default="none",
        help="exit 1 when a serious gap (rules marked serious), any scored gap, or "
        "nothing (default) is found; serious and any also fail a scan with no score",
    )
    work = commands.add_parser(
        "worker",
        help="take scan jobs from the database queue and run them, one at a time",
    )
    work.add_argument(
        "--evidence-root",
        help="where evidence files are kept (default: $DPDP_EVIDENCE_ROOT or evidence/store)",
    )
    work.add_argument("--proxy", help="send every browser request through this proxy")
    args = parser.parse_args(argv)
    if args.command == "collect":
        collect_command(args)
    elif args.command == "audit":
        return audit_command(args)
    elif args.command == "worker":
        worker_command(args)
    return 0
