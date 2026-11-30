import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from dpdp_lens import __version__


def _scan_setup(args):
    """Scan folder and the options every scan gets: proxy, deny list, site metadata."""
    from dpdp_lens.site import site_facts

    host = urlsplit(args.url).hostname or "site"
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out = Path(args.out or f"evidence/scans/{stamp}-{host}")
    if args.no_proxy:
        from dpdp_lens.collect.collector import NO_PROXY_WARNING

        print(NO_PROXY_WARNING, file=sys.stderr)
    # No deny list passed: the collector reads data/deny-list.txt itself. Without
    # --proxy or --no-proxy the collector refuses to start.
    options = {"proxy": args.proxy, "no_proxy": args.no_proxy}
    return out, options | {"site": site_facts(host)}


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
    report = audit.run_audit(args.url, out, policy_mode=args.policy_mode, **options)
    if report.policy_note:
        print(f"policy: {report.policy_note}", file=sys.stderr)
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


def policy_command(args) -> int:
    """Each mode over saved policy texts. Stops at the first fallback (rate limit, budget,
    no key or network); stored replies are kept, so the same command resumes."""
    from dpdp_lens.policy import modes

    wanted = list(modes.MODES) if "all" in args.mode else args.mode
    ids = list(modes.FIELD)
    print("file  mode  model  " + " ".join(ids))
    for path in map(Path, args.files):
        text = path.read_text("utf-8")
        for mode in wanted:
            run = modes.analyse(text, path.name, mode)
            if run.mode != mode:
                print(f"stopped at {path.name} {mode}: {run.note}", file=sys.stderr)
                print("Stored replies are kept: run the same command again to resume.")
                return 1
            marks = []
            for cid in ids:
                f = getattr(run.facts, modes.FIELD[cid])
                marks.append("?" if f is None else "P" if f.present else "-")
            line = f"{path.name}  {mode}  {run.model or '-'}  " + "   ".join(marks)
            print(line + (f"  ({run.note})" if run.note else ""))
    print("P present, - absent, ? cannot determine")
    return 0


def compare_command(args) -> int:
    import json

    from dpdp_lens import compare

    try:
        old, new = (json.loads(Path(p).read_text("utf-8")) for p in (args.old, args.new))
        print(compare.as_text(compare.compare(old, new)))
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"cannot compare: {error!r} (give two report.json files)", file=sys.stderr)
        return 2
    return 0


def worker_command(args):
    import logging
    import os

    from dpdp_lens.db import database_url
    from dpdp_lens.worker import Worker

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    root = args.evidence_root or os.environ.get("DPDP_EVIDENCE_ROOT", "evidence")
    options = {"proxy": args.proxy} if args.proxy else {}
    Worker(database_url(), root, scan_options=options).serve()


def invite_command(args):
    from sqlalchemy import create_engine

    from dpdp_lens import db
    from dpdp_lens.api.auth import create_invite

    with create_engine(db.database_url()).begin() as c:
        code, expires = create_invite(c)
    print(f"invite code: {code}")
    print(f"single use, expires {expires}. Only its hash is stored: copy it now.")


# Old scans whose evidence `dpdp purge --older-than` may drop: not running, and not
# locked by anyone (SKIP LOCKED: a worker or a delete holding the row is using it, and
# waiting on it while holding the evidence lock could deadlock with a worker's store).
OLD_SCANS = (
    "SELECT id FROM scans WHERE coalesce(finished_at, created_at)"
    " < now() - make_interval(days => :d) AND status <> 'running'"
    " ORDER BY id FOR UPDATE SKIP LOCKED"
)


def _drop_old_links(c, days: int) -> int:
    """Unlink the evidence of scans older than ``days``; returns how many scans had some.

    The scan, its verdicts and score stay (the study needs them); its proof rows and
    evidence links go, so the files become unlinked unless a newer scan shares them.
    """
    from sqlalchemy import text

    ids = [r[0] for r in c.execute(text(OLD_SCANS), {"d": days})]
    jobs = c.execute(
        text(
            "SELECT scan_id, status FROM jobs WHERE scan_id = ANY(:ids)"
            " FOR UPDATE SKIP LOCKED"
        ),
        {"ids": ids},
    ).all()
    locked = {s for s, status in jobs if status != "running"}
    has_job = {r[0] for r in c.execute(
        text("SELECT scan_id FROM jobs WHERE scan_id = ANY(:ids)"), {"ids": ids}
    )}  # fmt: skip
    # A cancelled scan can still have a running job; a job someone holds is skipped.
    keep = [s for s in ids if s not in has_job or s in locked]
    c.execute(text("DELETE FROM verdict_evidence WHERE scan_id = ANY(:k)"), {"k": keep})
    gone = c.execute(
        text("DELETE FROM scan_evidence WHERE scan_id = ANY(:k) RETURNING scan_id"),
        {"k": keep},
    )
    return len({r[0] for r in gone})


# What a purge would delete, read only: no lock is taken, so it never holds up a
# worker. The real purge decides again under its locks, so its numbers can differ.
DRY_RUN = """
WITH old AS (
    SELECT s.id FROM scans s LEFT JOIN jobs j ON j.scan_id = s.id
    WHERE coalesce(s.finished_at, s.created_at) < now() - make_interval(days => :d)
      AND s.status <> 'running' AND j.status IS DISTINCT FROM 'running'
)
SELECT (SELECT count(DISTINCT scan_id) FROM scan_evidence
        WHERE scan_id IN (SELECT id FROM old)) AS scans,
       array(SELECT path FROM evidence e WHERE NOT EXISTS
             (SELECT 1 FROM scan_evidence se WHERE se.sha256 = e.sha256
              AND se.scan_id NOT IN (SELECT id FROM old))) AS paths
"""


def _files_inside(root: Path, paths) -> list[Path]:
    """The files of these evidence paths, only inside the root; a symlink is itself the
    file (removed, never followed)."""
    files = []
    for path in paths:
        f = (root / path).parent.resolve() / Path(path).name
        if f.is_relative_to(root) and (f.is_symlink() or f.is_file()):
            files.append(f)
    return files


def purge_command(args) -> int:
    """Delete evidence rows no scan links any more, then their files inside the root.

    ``--older-than Nd`` first unlinks the evidence of scans older than N days.
    ``--dry-run`` only counts, read only: no lock, no delete, no audit row.
    Exit 1 if a file could not be deleted (its row is gone; a second audit row says so).
    """
    import os
    import re

    from sqlalchemy import create_engine, text

    from dpdp_lens import audit_log, db

    days = None
    if args.older_than is not None:
        if not (m := re.fullmatch(r"([1-9][0-9]*)d", args.older_than)):
            print("--older-than takes days, e.g. 90d", file=sys.stderr)
            return 2
        days = int(m[1])
    root = Path(
        args.evidence_root or os.environ.get("DPDP_EVIDENCE_ROOT") or "evidence"
    ).resolve()
    old = f" (evidence of {{}} scans older than {days} days)" if days else ""
    engine = create_engine(db.database_url())
    if args.dry_run:
        with engine.connect() as c, c.begin():
            c.execute(text("SET TRANSACTION READ ONLY"))
            scans, paths = c.execute(text(DRY_RUN), {"d": days}).one()
        engine.dispose()
        files = _files_inside(root, paths)
        print(f"would purge {len(paths)} unlinked evidence rows and {len(files)} files"
              + old.format(scans))  # fmt: skip
        return 0
    lock = {"k": db.EVIDENCE_LOCK}
    failed = []
    with engine.connect() as c:
        # Exclusive for the whole purge: delete, commit and file removal. A worker storing
        # evidence holds the shared lock, so the two never interleave (queue.md).
        c.execute(text("SELECT pg_advisory_lock(:k)"), lock)
        c.commit()
        try:
            with c.begin():
                scans = _drop_old_links(c, days) if days else 0
                # A link added meanwhile makes this DELETE fail on the foreign key.
                paths = c.execute(
                    text(
                        "DELETE FROM evidence e WHERE NOT EXISTS"
                        " (SELECT 1 FROM scan_evidence se WHERE se.sha256 = e.sha256)"
                        " RETURNING path"
                    )
                ).scalars().all()
                files = _files_inside(root, paths)
                age = {"older_than_days": days, "scans": scans} if days else {}
                audit_log.record(
                    c, "purge", scope="evidence", rows=len(paths), files=len(files),
                    **age,
                )  # fmt: skip
            # Files go only after the commit, so a failed purge never loses a file it
            # still needs.
            for f in files:
                try:
                    f.unlink(missing_ok=True)
                except OSError:
                    failed.append(f.relative_to(root).as_posix())
            if failed:  # the row above counted them; this one says which stayed
                with c.begin():
                    audit_log.record(c, "purge", scope="evidence", files_failed=failed)
        finally:
            c.execute(text("SELECT pg_advisory_unlock(:k)"), lock)
            c.commit()
    engine.dispose()
    print(f"purged {len(paths)} unlinked evidence rows and "
          f"{len(files) - len(failed)} files" + old.format(scans))  # fmt: skip
    for path in failed:  # an evidence path (a sha256 name), never its content
        print(f"could not delete {path} (its row is gone: remove it by hand)",
              file=sys.stderr)  # fmt: skip
    return 1 if failed else 0


def check_evidence_command(args) -> int:
    """Exit 1 if stored evidence holds a cookie value or personal data (task 4.9)."""
    import os

    from dpdp_lens import evidence_check

    root = Path(args.evidence_root or os.environ.get("DPDP_EVIDENCE_ROOT") or "evidence")
    found, read, skipped = evidence_check.check_files(root)
    print(f"files: {read} read, {skipped} not readable as text (images), under {root}")
    if url := os.environ.get("DPDP_DATABASE_URL"):
        from sqlalchemy import create_engine

        engine = create_engine(url)
        try:
            with engine.connect() as c:
                more, rows = evidence_check.check_database(c)
        finally:
            engine.dispose()
        found += more
        print(f"database: {rows} rows read")
    else:
        print("database: not checked (DPDP_DATABASE_URL is not set)")
    for f in sorted(set(found), key=str):
        print(f"found {f}")  # where and what kind, never the value
    if found:
        print(f"failing: {len(set(found))} places hold data that should not be stored")
        return 1
    print("no cookie values or personal data found where none should be")
    return 0


def serve_command(args):
    import uvicorn

    from dpdp_lens.api import create_app

    # No proxy headers: X-Forwarded-For must not fake the address the sign-in limits count.
    uvicorn.run(create_app(), host=args.host, port=args.port, proxy_headers=False)


def export_static_command(args) -> int:
    import os

    from sqlalchemy import create_engine

    from dpdp_lens import db
    from dpdp_lens.dashboard import NO_SITES, export_static
    from dpdp_lens.site import SITES_CSV

    sites = Path(args.sites or os.environ.get("DPDP_SITES_CSV") or SITES_CSV)
    if not sites.is_file():
        print(f"refused: {NO_SITES} (give --sites)", file=sys.stderr)
        return 1
    engine = create_engine(db.database_url())
    try:
        found = export_static(engine, Path(args.outdir), sites, args.eval)
    finally:
        engine.dispose()
    if found:
        # Counts only: a public CI log must never show the name (threat model T68).
        files = len({f for f, _, _ in found})
        print(f"refused: {len(found)} site name or domain matches in {files} files "
              f"of {args.outdir}; do not publish it", file=sys.stderr)  # fmt: skip
        return 1
    print(f"static site written to {args.outdir}; no listed site name or domain in it")
    return 0


def eval_command(args) -> int:
    from dpdp_lens import evaluation as ev

    try:
        results = ev.evaluate(Path(args.labels), Path(args.scans), args.set)
    except (OSError, ValueError) as error:
        print(f"cannot evaluate: {error}", file=sys.stderr)
        return 2
    m = results["metrics"]
    if not m["checks"]:
        print(f"no {args.set} labels in {args.labels}", file=sys.stderr)
        return 1
    for path in ev.write(results, Path(args.out)):
        print(f"wrote {path}")
    print(f"{m['label_set']} set ({m['note']}): {m['sites_labelled']} sites labelled, "
          f"{m['sites_scanned']} with a saved scan; RQ3 on "
          f"{results['rq3']['sites_all_modes']} sites with all four modes")  # fmt: skip
    if args.set != "test":
        print("dev numbers tune the tool; they are not accuracy: no checks.json written")
    return 0


def proxy_options(command):
    """--proxy, or an explicit --no-proxy: a scan never runs without one of them."""
    way = command.add_mutually_exclusive_group(required=True)
    way.add_argument(
        "--proxy",
        help="send every browser request through this egress proxy "
        "(after docker compose up -d proxy: http://127.0.0.1:3128)",
    )
    way.add_argument(
        "--no-proxy",
        action="store_true",
        help="scan without a proxy; private addresses are then not fully blocked",
    )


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
    proxy_options(collect)
    run = commands.add_parser(
        "audit",
        help="scan a site, apply the rules, write report.json and report.html",
    )
    run.add_argument("url")
    run.add_argument(
        "--out", help="scan folder (default: evidence/scans/<time>-<host>)"
    )
    proxy_options(run)
    run.add_argument(
        "--policy-mode",
        choices=("patterns", "llm+entail", "combined"),
        help="how the notice text is read (default: $DPDP_POLICY_MODE, else patterns); "
        "without the model it falls back to patterns and says so. The ungated llm "
        "mode is for dpdp policy only",
    )
    run.add_argument(
        "--fail-on",
        choices=("serious", "any", "none"),
        default="none",
        help="exit 1 when a serious gap (rules marked serious), any scored gap, or "
        "nothing (default) is found; serious and any also fail a scan with no score",
    )
    policy = commands.add_parser(
        "policy",
        help="read saved policy texts in each policy mode (a pass that can stop and resume)",
    )
    policy.add_argument("files", nargs="+", help="saved policy text files (.txt)")
    policy.add_argument(
        "--mode",
        action="append",
        choices=("patterns", "llm", "llm+entail", "combined", "all"),
        default=None,
        help="repeat for several; all for the four (default: patterns)",
    )
    diff = commands.add_parser(
        "compare",
        help="compare two report.json files of the same site: fixed, still open, new",
    )
    diff.add_argument("old", help="the earlier report.json")
    diff.add_argument("new", help="the later report.json")
    work = commands.add_parser(
        "worker",
        help="take scan jobs from the database queue and run them, one at a time",
    )
    work.add_argument(
        "--evidence-root",
        help="where evidence files are kept (default: $DPDP_EVIDENCE_ROOT or evidence)",
    )
    work.add_argument("--proxy", help="send every browser request through this proxy")
    invite = commands.add_parser("invite", help="manage sign-up invite codes")
    invite_commands = invite.add_subparsers(dest="invite_command", required=True)
    invite_commands.add_parser(
        "create", help="print a new single-use invite code (valid 14 days)"
    )
    purge = commands.add_parser(
        "purge", help="delete evidence files that no scan links any more (audited)"
    )
    purge.add_argument(
        "--evidence-root", help="default: DPDP_EVIDENCE_ROOT, else ./evidence"
    )
    purge.add_argument(
        "--older-than",
        metavar="DAYS",
        help="also drop the evidence of scans finished more than this long ago, e.g. "
        "90d (the scan, its verdicts and score stay; files a newer scan shares stay)",
    )
    purge.add_argument(
        "--dry-run",
        action="store_true",
        help="count what would go, then roll back: nothing deleted, no audit row",
    )
    check = commands.add_parser(
        "check-evidence",
        help="fail if stored evidence (files and database rows) holds cookie values "
        "or personal data",
    )
    check.add_argument(
        "--evidence-root", help="default: DPDP_EVIDENCE_ROOT, else ./evidence"
    )
    serve = commands.add_parser(
        "serve", help="run the API (database: DPDP_DATABASE_URL)"
    )
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    export = commands.add_parser(
        "export-static",
        help="write the study dashboard and method page as a static site (GitHub Pages)",
    )
    export.add_argument("outdir")
    export.add_argument(
        "--sites",
        help="sites list for sectors and the no-names check "
        "(default: $DPDP_SITES_CSV or data/sites.csv)",
    )
    export.add_argument(
        "--eval",
        help="precision and recall file from dpdp eval "
        "(default: $DPDP_EVAL_RESULTS or results/eval/checks.json)",
    )
    evaluate = commands.add_parser(
        "eval",
        help="score saved scans against label CSVs: precision, recall, coverage, "
        "agreement, RQ2 and RQ3 (no fetch, no model call)",
    )
    evaluate.add_argument("--set", required=True, choices=("dev", "test"),
                          help="label set; dev and test are never mixed")  # fmt: skip
    evaluate.add_argument("--labels", default="results/raw/labels",
                          help="folder of <labeller>.csv files")  # fmt: skip
    evaluate.add_argument("--scans", default="evidence/scans",
                          help="folder of saved scan folders (facts.json)")  # fmt: skip
    evaluate.add_argument("--out", default="results/eval",
                          help="results folder; checks.json goes here (test only)")  # fmt: skip
    args = parser.parse_args(argv)
    if args.command == "collect":
        collect_command(args)
    elif args.command == "audit":
        return audit_command(args)
    elif args.command == "policy":
        args.mode = args.mode or ["patterns"]
        return policy_command(args)
    elif args.command == "compare":
        return compare_command(args)
    elif args.command == "worker":
        worker_command(args)
    elif args.command == "invite":
        invite_command(args)
    elif args.command == "purge":
        return purge_command(args)
    elif args.command == "check-evidence":
        return check_evidence_command(args)
    elif args.command == "serve":
        serve_command(args)
    elif args.command == "eval":
        return eval_command(args)
    elif args.command == "export-static":
        return export_static_command(args)
    return 0
