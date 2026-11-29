"""The job queue and the scan worker (task 2.2). Docs: docs/how-it-works/queue.md.

The queue is the ``jobs`` table. A worker claims one queued job with
``SELECT ... FOR UPDATE SKIP LOCKED``, so many workers never take the same row, and it
skips sites that already have a running job (the unique index ``jobs_running_host`` is the
backstop). The scan itself runs in a child process: the parent sends heartbeats, watches
the time limit, the evidence size and cancellation, and can kill the whole process group
(browser included). When the scan finishes, its files, pages and verdicts go into the
database in one transaction. A worker that dies stops sending heartbeats; any worker then
puts its job back in the queue, or fails it once its attempts are used up.
"""

import hashlib
import json
import logging
import mimetypes
import multiprocessing
import os
import platform
import shutil
import signal
import tempfile
import threading
import time
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.parse import urlsplit

from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

log = logging.getLogger("dpdp_lens.worker")

EVIDENCE_CAP = 50_000_000  # bytes per scan (owner's answer, docs/checkpoints.md)
NOT_EVIDENCE = {"report.json", "report.html"}  # the report lives in scans.report
ERROR_FILE = "worker-error.txt"  # the child's last words, read by the parent


class JobFailed(Exception):
    """This attempt failed. ``retry``: try again later if attempts are left."""

    def __init__(self, reason, retry):
        super().__init__(reason)
        self.reason, self.retry = reason[:1000], retry


class Cancelled(Exception):
    """The scan was cancelled."""


class Lost(Exception):
    """The job is no longer ours (another worker put it back after missed heartbeats)."""


@dataclass
class Job:
    id: int
    scan_id: str
    url: str
    time_limit: int
    attempts: int
    bytes: int = 0


def site_host(url: str) -> str:
    """The site a job belongs to, for the one-running-job-per-site rule."""
    from dpdp_lens.trackers import site_of

    return site_of(urlsplit(url).hostname or "")


def enqueue(conn, scan_id, url, **columns) -> int:
    """Queue a job for an existing scan, inside the caller's transaction."""
    names = ", ".join(["scan_id", "site_host", *columns])
    values = ", ".join([":scan_id", ":site_host", *(f":{c}" for c in columns)])
    return conn.execute(
        text(f"INSERT INTO jobs ({names}) VALUES ({values}) RETURNING id"),
        {"scan_id": scan_id, "site_host": site_host(url), **columns},
    ).scalar_one()


def cancel(conn, scan_id) -> bool:
    """Cancel a scan. A queued job is dropped at the next sweep; a running one is stopped
    by its worker at the next heartbeat. False if the scan had already ended."""
    return bool(
        conn.execute(
            text(
                "UPDATE scans SET status = 'cancelled', finished_at = now() "
                "WHERE id = :s AND status IN ('queued', 'running')"
            ),
            {"s": scan_id},
        ).rowcount
    )


# One job, chosen and locked in one statement. Rows another worker is claiming are
# skipped, not waited for. A site with a running job, or one that finished less than
# :gap seconds ago, is skipped too (the collector's gap between page loads, kept across
# scans). Two workers can still pick two jobs of one site at the same instant; the unique
# index then refuses the second, and claim() treats that as "nothing to do now".
CLAIM = text("""
WITH j AS (
    UPDATE jobs SET status = 'running', attempts = attempts + 1, locked_by = :worker,
                    locked_at = now(), heartbeat_at = now(), evidence_bytes = 0
    WHERE id = (
        SELECT q.id FROM jobs q JOIN scans s ON s.id = q.scan_id
        WHERE q.status = 'queued' AND q.run_after <= now()
          AND q.attempts < q.max_attempts AND s.status <> 'cancelled'
          AND NOT EXISTS (
              SELECT 1 FROM jobs r WHERE r.site_host = q.site_host
                AND (r.status = 'running'
                     OR r.finished_at > now() - make_interval(secs => CAST(:gap AS float8))))
        ORDER BY q.run_after, q.id
        LIMIT 1
        FOR UPDATE OF q SKIP LOCKED)
    RETURNING id, scan_id, time_limit_seconds, attempts)
UPDATE scans s SET status = 'running', started_at = coalesce(s.started_at, now())
FROM j WHERE s.id = j.scan_id
RETURNING j.id, j.scan_id, s.target_url, j.time_limit_seconds, j.attempts
""")

# Give a running job back: to the queue with exponential back-off, or failed for good.
# The scan follows its job, unless it was cancelled. {reason}, {bytes} and {where} are
# filled from constants in this file only, never from data.
RELEASE = """
WITH j AS (
    UPDATE jobs SET
        status = CASE WHEN :retry AND attempts < max_attempts THEN 'queued' ELSE 'failed' END,
        finished_at = CASE WHEN :retry AND attempts < max_attempts THEN NULL ELSE now() END,
        run_after = now() + make_interval(
            secs => CAST(:backoff AS float8) * power(2, attempts - 1)),
        last_error = {reason}, evidence_bytes = {bytes},
        locked_by = NULL, locked_at = NULL, heartbeat_at = NULL
    WHERE status = 'running' AND {where}
    RETURNING scan_id, status, last_error)
UPDATE scans s SET
    status = j.status,
    failure_reason = CASE WHEN j.status = 'failed' THEN j.last_error END,
    finished_at = CASE WHEN j.status = 'failed' THEN now() END
FROM j WHERE s.id = j.scan_id AND s.status <> 'cancelled'
"""
FAIL = text(
    RELEASE.format(
        reason=":reason", bytes=":bytes", where="id = :id AND locked_by = :worker"
    )
)
REAP = text(
    RELEASE.format(
        reason="'worker ' || locked_by || ' stopped sending heartbeats'",
        bytes="evidence_bytes",
        where="heartbeat_at < now() - make_interval(secs => CAST(:stale AS float8))",
    )
)
DROP_CANCELLED = text("""
UPDATE jobs j SET status = 'cancelled', finished_at = now() FROM scans s
WHERE s.id = j.scan_id AND s.status = 'cancelled' AND j.status = 'queued'
""")
HEARTBEAT = text("""
UPDATE jobs j SET heartbeat_at = now(), evidence_bytes = :bytes FROM scans s
WHERE j.id = :id AND j.locked_by = :worker AND j.status = 'running' AND s.id = j.scan_id
RETURNING s.status
""")
LOCK = text("""
SELECT s.status FROM jobs j JOIN scans s ON s.id = j.scan_id
WHERE j.id = :id AND j.locked_by = :worker AND j.status = 'running'
FOR UPDATE OF j
""")
CANCEL_JOB = text("""
UPDATE jobs SET status = 'cancelled', finished_at = now(), evidence_bytes = :bytes,
                locked_by = NULL, locked_at = NULL, heartbeat_at = NULL
WHERE id = :id AND locked_by = :worker AND status = 'running'
""")


def audit_job(url, out: Path, options: dict) -> None:
    """The default scan, run in the child process: the same pipeline as ``dpdp audit``."""
    from dpdp_lens.audit import run_audit
    from dpdp_lens.cli import DENY_FILE
    from dpdp_lens.facts import EvidenceRef
    from dpdp_lens.site import site_facts

    options = dict(options)
    if "deny" not in options:
        options["deny"] = (
            DENY_FILE.read_text("utf-8").split() if DENY_FILE.is_file() else []
        )
    if "site" not in options:
        site = site_facts(urlsplit(url).hostname or "")
        if site is not None:
            # Cite this site's own tags, not the whole sample file: a scan's evidence is
            # served to its owner, and data/sites.csv names every site in the study.
            (out / "site.json").write_text(
                site.model_dump_json(exclude={"evidence"}), "utf-8"
            )
            site = site.model_copy(update={"evidence": [EvidenceRef(file="site.json")]})
        options["site"] = site
    run_audit(url, out, **options)


def _child(scan, url, out, options):
    """Child process entry: own process group, dies with its parent, reports errors."""
    os.setsid()  # the parent kills the group: this process, Playwright and the browser
    parent = os.getppid()

    def orphan_guard():  # the worker was killed: stop scanning at once
        while os.getppid() == parent:
            time.sleep(0.5)
        os.killpg(0, signal.SIGKILL)

    threading.Thread(target=orphan_guard, daemon=True).start()
    try:
        scan(url, Path(out), options)
    except BaseException as error:
        (Path(out) / ERROR_FILE).write_text(f"{type(error).__name__}: {error}"[:500])
        raise


def _kill(proc):
    """Kill the child's whole process group, even after a clean exit (no stray browser)."""
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        if proc.exitcode is None:
            proc.kill()  # it had not made its own group yet
    proc.join()


def folder_bytes(out: Path) -> int:
    """Bytes of evidence a scan has written so far."""
    total = 0
    for path in out.rglob("*"):
        try:
            if path.is_file() and path.name not in NOT_EVIDENCE:
                total += path.stat().st_size
        except FileNotFoundError:
            pass  # written and moved while we looked
    return total


class Worker:
    """One worker: claims jobs one at a time and runs each scan in a child process."""

    def __init__(
        self,
        url,
        evidence_root,
        *,
        name=None,
        scan=audit_job,
        scan_options=None,
        cap=EVIDENCE_CAP,
        heartbeat_s=10.0,
        stale_s=60.0,
        poll_s=1.0,
        backoff_s=30.0,
        grace_s=30.0,
        site_gap_s=3.0,
    ):
        self.engine = create_engine(url, pool_pre_ping=True)
        self.root = Path(evidence_root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.name = name or f"{platform.node()}-{os.getpid()}"
        self.scan, self.scan_options, self.cap = scan, scan_options or {}, cap
        self.heartbeat_s, self.stale_s, self.poll_s = heartbeat_s, stale_s, poll_s
        self.backoff_s, self.grace_s, self.site_gap_s = backoff_s, grace_s, site_gap_s

    # --- the loop ---

    def run(self, stop: threading.Event | None = None, idle_s=2.0):
        stop = stop or threading.Event()
        log.info("worker %s started", self.name)
        while not stop.is_set():
            # A database outage must not end the worker. If it held a job, that job's
            # heartbeat lapses and a sweep puts it back.
            try:
                busy = self.run_once()
            except Exception:
                log.exception("worker %s: loop error", self.name)
                busy = False
            if not busy:
                stop.wait(idle_s)

    def run_once(self) -> bool:
        """Sweep, then claim and process one job. False if there was nothing to do."""
        self.sweep()
        job = self.claim()
        if job is None:
            return False
        self.process(job)
        return True

    def sweep(self):
        """Put back jobs of dead workers; drop queued jobs of cancelled scans."""
        with self.engine.begin() as c:
            c.execute(
                REAP, {"stale": self.stale_s, "backoff": self.backoff_s, "retry": True}
            )
            c.execute(DROP_CANCELLED)

    def claim(self) -> Job | None:
        try:
            with self.engine.begin() as c:
                row = c.execute(
                    CLAIM, {"worker": self.name, "gap": self.site_gap_s}
                ).first()
        except IntegrityError as error:
            if getattr(error.orig.diag, "constraint_name", None) == "jobs_running_host":
                return None  # another worker took this site at the same instant
            raise
        if row is None:
            return None
        log.info("worker %s: job %s, attempt %s", self.name, row[0], row[4])
        return Job(row[0], str(row[1]), row[2], row[3], row[4])

    def process(self, job: Job):
        out = Path(tempfile.mkdtemp(prefix=f"scan-{job.id}-", dir=self.root))
        try:
            self._execute(job, out)
            with self.engine.begin() as c:
                state = c.execute(LOCK, {"id": job.id, "worker": self.name}).scalar()
                if state is None:
                    raise Lost
                if state == "cancelled":
                    raise Cancelled
                self._store(c, job, out)
            log.info("worker %s: job %s done", self.name, job.id)
        except JobFailed as failed:
            self._fail(job, failed.reason, failed.retry)
        except Cancelled:
            with self.engine.begin() as c:
                c.execute(
                    CANCEL_JOB, {"id": job.id, "worker": self.name, "bytes": job.bytes}
                )
        except Lost:
            log.warning("worker %s: job %s was taken back", self.name, job.id)
        except Exception as error:  # noqa: BLE001 - any crash is stored as the reason
            self._fail(job, f"{type(error).__name__}: {error}", retry=True)
        finally:
            shutil.rmtree(out, ignore_errors=True)

    def _fail(self, job, reason, retry):
        log.warning("worker %s: job %s: %s", self.name, job.id, reason)
        with self.engine.begin() as c:
            c.execute(
                FAIL,
                {"id": job.id, "worker": self.name, "reason": reason[:1000],
                 "bytes": job.bytes, "retry": retry, "backoff": self.backoff_s},
            )  # fmt: skip

    def _cap_reason(self, size):
        return (
            f"evidence size cap: the scan stored {size} bytes, over the cap of "
            f"{self.cap} bytes, so it was stopped"
        )

    # --- one attempt, supervised ---

    def _execute(self, job: Job, out: Path):
        """Run the scan in a child process until it ends, or stop it. Raises on failure."""
        from dpdp_lens.collect import Limits

        options = dict(self.scan_options)
        limits = options.get("limits", Limits())
        options["limits"] = replace(limits, site_s=min(limits.site_s, job.time_limit))
        proc = multiprocessing.get_context("spawn").Process(
            target=_child, args=(self.scan, job.url, str(out), options)
        )
        proc.start()
        deadline = time.monotonic() + job.time_limit + self.grace_s
        next_beat = time.monotonic() + self.heartbeat_s
        try:
            while True:
                proc.join(self.poll_s)
                job.bytes = folder_bytes(out)
                if job.bytes > self.cap:
                    raise JobFailed(self._cap_reason(job.bytes), retry=False)
                if proc.exitcode is not None:
                    break
                if time.monotonic() > deadline:
                    raise JobFailed(
                        f"time limit: the attempt passed {job.time_limit} s "
                        f"(+{self.grace_s:g} s grace) and was stopped",
                        retry=True,
                    )
                if time.monotonic() >= next_beat:
                    next_beat = time.monotonic() + self.heartbeat_s
                    self._heartbeat(job)
        finally:
            _kill(proc)
        if proc.exitcode != 0:
            error = out / ERROR_FILE
            why = error.read_text() if error.is_file() else "no message"
            raise JobFailed(f"scan process exited with {proc.exitcode}: {why}", True)

    def _heartbeat(self, job):
        with self.engine.begin() as c:
            state = c.execute(
                HEARTBEAT, {"id": job.id, "worker": self.name, "bytes": job.bytes}
            ).scalar()
        if state is None:
            raise Lost
        if state == "cancelled":
            raise Cancelled

    # --- results into the database ---

    def _store(self, c, job: Job, out: Path):
        """Pages, evidence files, verdicts and the report, inside the caller's transaction."""
        from dpdp_lens.engine import Report

        runtime = json.loads((out / "runtime.json").read_text("utf-8"))
        status = runtime["status"]
        if status == "failed: evidence size":
            raise JobFailed(self._cap_reason(folder_bytes(out)), retry=False)
        if status not in ("ok", "robots", "blocked"):  # denied, failed: time, ...
            detail = f": {runtime['detail']}" if runtime.get("detail") else ""
            raise JobFailed(f"scan stopped: {status}{detail}", retry=False)
        report = Report.model_validate_json((out / "report.json").read_text("utf-8"))

        page_of, position = {}, 0  # evidence file name -> the page it was taken on
        for visit in runtime["visits"]:
            page = None
            for hop in visit["hops"]:
                position += 1
                page = c.execute(
                    text(
                        "INSERT INTO pages (scan_id, position, url, kind, http_status) "
                        "VALUES (:s, :p, :u, :k, :h) RETURNING id"
                    ),
                    {"s": job.scan_id, "p": position, "u": hop["url"],
                     "k": visit["label"], "h": hop.get("status")},
                ).scalar_one()  # fmt: skip
            for shot in visit["snapshots"]:
                for key in ("screenshot", "html", "text"):
                    if shot.get(key):
                        page_of[shot[key]] = page

        job.bytes, stored = 0, set()
        for path in sorted(out.rglob("*")):
            if not path.is_file() or path.name in NOT_EVIDENCE:
                continue
            data = path.read_bytes()
            job.bytes += len(data)
            if job.bytes > self.cap:
                raise JobFailed(self._cap_reason(job.bytes), retry=False)
            name = path.relative_to(out).as_posix()
            sha = hashlib.sha256(data).hexdigest()
            self._keep(c, sha, path.suffix, data)
            c.execute(
                text(
                    "INSERT INTO scan_evidence (scan_id, name, sha256, page_id) "
                    "VALUES (:s, :n, :h, :p)"
                ),
                {"s": job.scan_id, "n": name, "h": sha, "p": page_of.get(name)},
            )
            stored.add(name)

        cited = {e.file for check in report.checks for e in check.evidence}
        if cited - stored:  # proof or silence: never a verdict pointing at nothing
            missing = ", ".join(sorted(cited - stored))
            raise JobFailed(
                f"verdicts cite files the scan did not keep: {missing}", False
            )
        for check in report.checks:
            verdict = c.execute(
                text(
                    "INSERT INTO verdicts (scan_id, check_id, rule_version, "
                    "ruleset_version, check_class, basis, verdict, scored, weight, "
                    "serious, reason, fix) VALUES (:s, :id, :rv, :rs, :cl, :b, :v, :sc, "
                    ":w, :se, :r, :f) RETURNING id"
                ),
                {"s": job.scan_id, "id": check.id, "rv": check.rule_version,
                 "rs": report.ruleset_version, "cl": check.check_class, "b": check.basis,
                 "v": check.verdict.value, "sc": check.scored, "w": check.weight,
                 "se": check.serious, "r": check.reason, "f": check.fix},
            ).scalar_one()  # fmt: skip
            for i, e in enumerate(check.evidence):
                c.execute(
                    text(
                        "INSERT INTO verdict_evidence (verdict_id, scan_id, position, "
                        "name, request_id, span_start, span_end) "
                        "VALUES (:v, :s, :p, :n, :r, :a, :b)"
                    ),
                    {"v": verdict, "s": job.scan_id, "p": i, "n": e.file,
                     "r": e.request_id, "a": e.start, "b": e.end},
                )  # fmt: skip

        c.execute(
            text(
                "UPDATE scans SET status = 'done', ruleset_version = :rs, "
                "pipeline_version = :pv, score = :score, coverage_determined = :cd, "
                "coverage_total = :ct, report = CAST(:report AS jsonb), "
                "failure_reason = NULL, finished_at = now() WHERE id = :s"
            ),
            {"s": job.scan_id, "rs": report.ruleset_version,
             "pv": report.pipeline_version, "score": report.score,
             "cd": report.coverage.determined, "ct": report.coverage.total,
             "report": report.model_dump_json()},
        )  # fmt: skip
        c.execute(
            text(
                "UPDATE jobs SET status = 'done', finished_at = now(), "
                "evidence_bytes = :b, locked_by = NULL, "
                "locked_at = NULL, heartbeat_at = NULL WHERE id = :id"
            ),
            {"id": job.id, "b": job.bytes},
        )

    def _keep(self, c, sha, suffix, data):
        """Store a file once, named by its sha256, under the evidence root."""
        rel = f"{sha}{suffix}"
        row = c.execute(
            text(
                "INSERT INTO evidence (sha256, size_bytes, media_type, path) "
                "VALUES (:h, :n, :m, :p) ON CONFLICT (sha256) DO UPDATE "
                "SET sha256 = excluded.sha256 RETURNING path"
            ),
            {"h": sha, "n": len(data),
             "m": mimetypes.guess_type(rel)[0] or "application/octet-stream", "p": rel},
        ).scalar_one()  # fmt: skip
        dest = self.root / row
        if not dest.exists():
            # ponytail: a file written here for a transaction that then rolls back stays
            # on disk unreferenced; harmless (same bytes, same name), a sweep can remove it.
            tmp = dest.with_name(f".{dest.name}.{os.getpid()}.tmp")
            tmp.write_bytes(data)
            os.replace(tmp, dest)
