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

import contextlib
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
from uuid import UUID

from psycopg.errors import QueryCanceled
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from dpdp_lens.db import EVIDENCE_LOCK, PROXY_LOG_LOCK

log = logging.getLogger("dpdp_lens.worker")

EVIDENCE_CAP = 50_000_000  # bytes per scan (owner's answer, docs/checkpoints.md)
NOT_EVIDENCE = {"report.json", "report.html"}  # the report lives in scans.report
ERROR_FILE = "worker-error.txt"  # the child's last words, read by the parent
# The words a request-blocked audit row may carry, read from the collector's
# blocked.jsonl; a record with any other value is not written.
BLOCKED_WORDS = {
    "reason": {"bad-url", "bad-port", "internal-name", "private-address", "no-address"},
    "stage": {"collector", "proxy"},
    # tunnel: an HTTPS request or a WebSocket (a CONNECT) that only the proxy's log shows
    "kind": {"navigation", "redirect", "websocket", "subresource", "robots", "tunnel"},
    "address_type": {
        None,
        "loopback",
        "link-local",
        "multicast",
        "unspecified",
        "private",
    },
}
# No database call may hang the worker: connecting gives up after 10 s, a statement
# (lock waits included) after 30 s, and a dead connection is noticed by TCP keepalives.
DB_LIMITS = {
    "connect_timeout": 10,
    "options": "-c statement_timeout=30000",
    "keepalives": 1,
    "keepalives_idle": 30,
    "keepalives_interval": 10,
    "keepalives_count": 3,
}


class JobFailed(Exception):
    """This attempt failed. ``retry``: try again later if attempts are left."""

    def __init__(self, reason, retry):
        super().__init__(reason)
        self.reason, self.retry = reason[:1000], retry


class Cancelled(Exception):
    """The scan was cancelled."""


class GiveBack(Exception):
    """Put the job back in the queue without using an attempt."""


class Stopping(GiveBack):
    """The worker was asked to stop (SIGTERM)."""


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
    refusals_from: int = 0  # where the proxy's refusal log ended when this attempt began


def proxy_user(scan_id: str) -> str:
    """The proxy user name of a scan's requests (collector.PROXY_USER)."""
    return f"scan-{UUID(scan_id).hex}"


def refusals_path() -> Path | None:
    """The proxy's refusal log (squid.conf, compose volume proxy-log), if mounted."""
    path = os.environ.get("DPDP_PROXY_REFUSALS")
    return Path(path) if path else None


def log_size(path: Path | None) -> int:
    try:
        return path.stat().st_size if path else 0
    except OSError:
        return 0


def _endpoint(url) -> tuple | None:
    """(host, port) of a URL, or of a tunnel's ``host:port`` as Squid logs a CONNECT."""
    try:
        parts = urlsplit(url if "://" in url else f"//{url}")
        default = {"http": 80, "ws": 80, "https": 443, "wss": 443}.get(parts.scheme)
        return parts.hostname, parts.port or default
    except (ValueError, TypeError):
        return None


# The refusal log is emptied by a worker that finishes a scan when no other scan is
# reading it, once it is over this size; the volume holds 64 MB (compose.yaml).
ROTATE_BYTES = 4_000_000
FULL_MARGIN = 1_000_000  # less free than this on the volume: lines may have been dropped


def log_full(path: Path) -> bool:
    try:
        st = os.statvfs(path.parent)
    except OSError:
        return False
    return st.f_bavail * st.f_frsize < FULL_MARGIN


def proxy_refusals(path: Path | None, since: int, user: str) -> tuple[list[dict], str | None]:
    """This scan's refusals in the proxy's log, written after ``since``: one dict per
    line with ``endpoint``, ``reason`` (our word) and ``kind``; and why the lines may be
    incomplete (``full``, ``rotated``), or None."""
    from dpdp_lens.collect.urlcheck import PROXY_REASONS

    if path is None:
        return [], None
    try:
        with open(path, "rb") as f:
            size = os.fstat(f.fileno()).st_size
            gap = "rotated" if size < since else None  # emptied under us: lines lost
            f.seek(since if size >= since else 0)
            # ponytail: reads every line since the scan began, other scans' too; bounded
            # by the volume (64 MB) and by rotation (ROTATE_BYTES).
            lines = f.read().splitlines()
    except OSError:
        return [], None
    if log_full(path):
        gap = "full"
    out = []
    for line in lines:
        try:
            entry = json.loads(line)
            reason = PROXY_REASONS.get(entry["refused"])
            if entry["user"] != user or reason is None:
                continue
            out.append({
                "endpoint": _endpoint(entry["url"]),
                "reason": reason,
                "kind": "tunnel" if entry["method"] == "CONNECT" else "subresource",
            })  # fmt: skip
        except (ValueError, TypeError, KeyError):
            continue  # a line cut short, or not ours
    return out, gap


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
    by its worker at the next heartbeat. False if the scan had already ended.

    Locks the job row before the scan row, the order every path here and the API's
    DELETE use, so they cannot deadlock."""
    conn.execute(
        text("SELECT 1 FROM jobs WHERE scan_id = :s FOR UPDATE"), {"s": scan_id}
    )
    return bool(
        conn.execute(
            text(
                "UPDATE scans SET status = 'cancelled', finished_at = now() "
                "WHERE id = :s AND status IN ('queued', 'running')"
            ),
            {"s": scan_id},
        ).rowcount
    )


# One job, chosen and locked in one statement. The job and its scan are both locked, so
# a cancel cannot slip in between; rows another worker (or a cancel) holds are skipped,
# not waited for (so the claim never waits on a lock and cannot deadlock). A site with
# a running job, or one that finished less than :gap seconds ago, is skipped too (the
# collector's gap between page loads, kept across scans). Two workers can still pick two
# jobs of one site at the same instant; the unique index then refuses the second, and
# claim() treats that as "nothing to do now".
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
        FOR UPDATE OF q, s SKIP LOCKED)
    RETURNING id, scan_id, time_limit_seconds, attempts)
UPDATE scans s SET status = 'running', started_at = coalesce(s.started_at, now())
FROM j WHERE s.id = j.scan_id AND s.status <> 'cancelled'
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
# A job is taken back only when its heartbeat is stale AND its attempt is older than its
# time limit + grace + the stale period. By then the old scan cannot still be loading
# pages: the collector's watchdog ends it at the time limit, its worker kills it at the
# limit + grace (a hung database call is cut by statement_timeout within the stale
# period), and it kills itself when its worker dies. So one site never has two scans.
REAP = text(
    RELEASE.format(
        reason="'worker ' || locked_by || ' stopped sending heartbeats'",
        bytes="evidence_bytes",
        where="heartbeat_at < now() - make_interval(secs => CAST(:stale AS float8)) "
        "AND locked_at < now() - make_interval(secs => time_limit_seconds "
        "+ CAST(:grace AS float8) + CAST(:stale AS float8))",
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
# Before storing: lock the job, then the scan (two statements, so the order is fixed:
# jobs before scans, as in cancel() and the API's DELETE). A cancel then waits for the
# store to finish, and finds the scan done, instead of being overwritten by it.
LOCK_JOB = text("""
SELECT 1 FROM jobs WHERE id = :id AND locked_by = :worker AND status = 'running'
FOR UPDATE
""")
LOCK_SCAN = text("SELECT status FROM scans WHERE id = :s FOR UPDATE")
GIVE_BACK = text("""
WITH j AS (
    -- Not before the site gap: the scan just killed may have loaded a page a moment ago.
    UPDATE jobs SET status = 'queued', attempts = attempts - 1,
                    run_after = now() + make_interval(secs => CAST(:gap AS float8)),
                    locked_by = NULL, locked_at = NULL, heartbeat_at = NULL
    WHERE id = :id AND locked_by = :worker AND status = 'running'
    RETURNING scan_id)
UPDATE scans s SET status = 'queued' FROM j WHERE s.id = j.scan_id AND s.status = 'running'
""")
CANCEL_JOB = text("""
UPDATE jobs SET status = 'cancelled', finished_at = now(), evidence_bytes = :bytes,
                locked_by = NULL, locked_at = NULL, heartbeat_at = NULL
WHERE id = :id AND locked_by = :worker AND status = 'running'
""")


def audit_job(url, out: Path, options: dict) -> None:
    """The default scan, run in the child process: the same pipeline as ``dpdp audit``."""
    from dpdp_lens.audit import run_audit
    from dpdp_lens.facts import EvidenceRef
    from dpdp_lens.site import site_facts

    options = dict(options)  # no deny list given: the collector reads DPDP_DENY_LIST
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
    report = run_audit(url, out, **options)
    if report.policy_note:
        log.warning("policy: %s", report.policy_note)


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
        self.engine = create_engine(url, pool_pre_ping=True, connect_args=DB_LIMITS)
        self.root = Path(evidence_root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.name = name or f"{platform.node()}-{os.getpid()}"
        self.scan, self.scan_options, self.cap = scan, scan_options or {}, cap
        self.heartbeat_s, self.stale_s, self.poll_s = heartbeat_s, stale_s, poll_s
        self.backoff_s, self.grace_s, self.site_gap_s = backoff_s, grace_s, site_gap_s
        self.stop = threading.Event()  # set by SIGTERM: claim nothing more, give back

    # --- the loop ---

    def serve(self):
        """``dpdp worker``: run until SIGTERM or SIGINT, then give the running job back."""
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda *_: self.stop.set())
        self.run()
        log.info("worker %s stopped", self.name)

    def run(self, idle_s=2.0):
        log.info("worker %s started", self.name)
        while not self.stop.is_set():
            # A database outage must not end the worker. If it held a job, that job's
            # heartbeat lapses and a sweep puts it back.
            try:
                busy = self.run_once()
            except Exception:
                log.exception("worker %s: loop error", self.name)
                busy = False
            if not busy:
                self.stop.wait(idle_s)

    def run_once(self) -> bool:
        """Sweep, then claim and process one job. False if there was nothing to do."""
        self.sweep()
        if self.stop.is_set():  # SIGTERM may arrive during the sweep
            return False
        job = self.claim()
        if job is None:
            return False
        self.process(job)
        return True

    def sweep(self):
        """Put back jobs of dead workers; drop queued jobs of cancelled scans."""
        with self.engine.begin() as c:
            c.execute(
                REAP,
                {
                    "stale": self.stale_s,
                    "grace": self.grace_s,
                    "backoff": self.backoff_s,
                    "retry": True,
                },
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
            with self._reading_refusal_log(job):
                try:
                    self._execute(job, out)
                finally:  # before the scan's outcome is stored, so a reader sees both
                    self._audit_blocked(job, out)
            with self.engine.begin() as c:
                if (
                    c.execute(LOCK_JOB, {"id": job.id, "worker": self.name}).first()
                    is None
                ):
                    raise Lost
                state = c.execute(LOCK_SCAN, {"s": job.scan_id}).scalar()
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
        except GiveBack as why:
            log.info("worker %s: job %s given back: %s", self.name, job.id, why)
            with self.engine.begin() as c:
                c.execute(
                    GIVE_BACK,
                    {"id": job.id, "worker": self.name, "gap": self.site_gap_s},
                )
        except Lost:
            log.warning("worker %s: job %s was taken back", self.name, job.id)
        except Exception as error:  # noqa: BLE001 - any crash is stored as the reason
            self._fail(job, f"{type(error).__name__}: {error}", retry=True)
        finally:
            shutil.rmtree(out, ignore_errors=True)

    @contextlib.contextmanager
    def _reading_refusal_log(self, job):
        """Hold the proxy refusal log for this scan (shared lock, from where it ends now
        until this scan's lines are read), then empty it if it is big and no other scan
        holds it. Its own connection: a session lock must not go back to the pool."""
        path = refusals_path()
        if path is None:
            yield
            return
        conn = self.engine.connect()
        try:
            conn.execute(text("SELECT pg_advisory_lock_shared(:k)"), {"k": PROXY_LOG_LOCK})
            conn.commit()
            job.refusals_from = log_size(path)
            yield
        finally:
            try:
                conn.execute(text("SELECT pg_advisory_unlock_all()"))
                if log_size(path) > ROTATE_BYTES and conn.execute(
                    text("SELECT pg_try_advisory_lock(:k)"), {"k": PROXY_LOG_LOCK}
                ).scalar():
                    os.truncate(path, 0)  # Squid appends (O_APPEND): it goes on at 0
                    log.info("worker %s: proxy refusal log emptied", self.name)
            except Exception:
                log.exception("worker %s: proxy refusal log not emptied", self.name)
            finally:
                conn.invalidate()  # closed, not pooled: its locks go with it
                conn.close()

    def _audit_blocked(self, job, out: Path):
        """One ``request-blocked`` audit row per request the scan refused as request
        forgery (task 2.6), whatever the scan's outcome. Own small transaction.

        Two sources: the collector's ``blocked.jsonl``, and the proxy's refusal log
        (task 4.8), whose lines name the scan by its proxy user. A proxy refusal the
        collector already recorded (same host and port) is not written twice."""
        from dpdp_lens import audit_log
        from dpdp_lens.collect.collector import BLOCKED_FILE, MAX_BLOCKED

        try:
            lines = (out / BLOCKED_FILE).read_text("utf-8").splitlines()[:MAX_BLOCKED]
        except FileNotFoundError:
            lines = []
        rows, seen = [], set()  # seen: endpoints the collector's proxy records name
        for line in lines:
            # Only our own fixed words reach the log: never a URL or a site's name.
            try:
                record = json.loads(line)
                detail = {k: record.get(k) for k in BLOCKED_WORDS}
                if all(v in BLOCKED_WORDS[k] for k, v in detail.items()):
                    rows.append({k: v for k, v in detail.items() if v})
                    if detail["stage"] == "proxy":
                        seen.add(_endpoint(record.get("url")))
            except (ValueError, TypeError, AttributeError):
                continue  # e.g. a line cut short when the scan was killed
        logged, gap = proxy_refusals(
            refusals_path(), job.refusals_from, proxy_user(job.scan_id)
        )
        if gap:
            log.error("worker %s: job %s: proxy refusal log %s", self.name, job.id, gap)
        written = set()  # one row per endpoint and reason, however often it was asked
        for entry in logged:
            key = (entry["endpoint"], entry["reason"])
            if len(rows) >= MAX_BLOCKED or entry["endpoint"] in seen or key in written:
                continue
            written.add(key)
            rows.append({"stage": "proxy", "kind": entry["kind"], "reason": entry["reason"]})
        if not rows and not gap:
            return
        try:
            with self.engine.begin() as c:
                owner = c.execute(
                    text("SELECT user_id FROM scans WHERE id = :s"), {"s": job.scan_id}
                ).scalar()
                for detail in rows:
                    audit_log.record(
                        c, "request-blocked", actor=owner, target=job.scan_id, **detail
                    )
                if gap:  # never silent: the scan says its proxy refusals may be partial
                    audit_log.record(c, "proxy-log-incomplete", actor=owner,
                                     target=job.scan_id, reason=gap)  # fmt: skip
        except Exception:  # the job's own outcome is already settled
            log.exception(
                "worker %s: job %s: audit rows not written", self.name, job.id
            )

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
        options["proxy_user"] = proxy_user(job.scan_id)  # its refusals name the scan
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
                if self.stop.is_set():
                    raise Stopping("worker stopping")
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
        try:
            with self.engine.begin() as c:
                state = c.execute(
                    HEARTBEAT, {"id": job.id, "worker": self.name, "bytes": job.bytes}
                ).scalar()
        except DBAPIError:
            # Database away for a moment: keep supervising (time limit, cap). The
            # reaper's margin outlasts this attempt, so nobody rescans meanwhile.
            log.warning("worker %s: heartbeat failed", self.name, exc_info=True)
            return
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

        # Shared with other workers, exclusive with `dpdp purge`, until this transaction
        # commits: purge never deletes a file between our check and our row.
        try:
            c.execute(
                text("SELECT pg_advisory_xact_lock_shared(:k)"), {"k": EVIDENCE_LOCK}
            )
        except DBAPIError as error:
            if isinstance(
                error.orig, QueryCanceled
            ):  # a long purge: not the scan's fault
                raise GiveBack("evidence store busy with a purge") from error
            raise
        job.bytes, files = 0, {}  # name -> (sha256, path)
        for path in sorted(out.rglob("*")):
            if not path.is_file() or path.name in NOT_EVIDENCE:
                continue
            job.bytes += path.stat().st_size
            if job.bytes > self.cap:
                raise JobFailed(self._cap_reason(job.bytes), retry=False)
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            files[path.relative_to(out).as_posix()] = (sha, path)
        # Evidence rows are shared between scans: insert them in sha256 order, so two
        # workers storing overlapping files lock them in the same order (no deadlock).
        paths = {}
        for sha, path in sorted(files.values()):
            paths.setdefault(sha, path)
        for sha, path in paths.items():
            self._keep(c, sha, path)
        for name, (sha, _) in files.items():
            c.execute(
                text(
                    "INSERT INTO scan_evidence (scan_id, name, sha256, page_id) "
                    "VALUES (:s, :n, :h, :p)"
                ),
                {"s": job.scan_id, "n": name, "h": sha, "p": page_of.get(name)},
            )
        stored = set(files)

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

        done = c.execute(
            text(
                "UPDATE scans SET status = 'done', ruleset_version = :rs, "
                "pipeline_version = :pv, score = :score, coverage_determined = :cd, "
                "coverage_total = :ct, report = CAST(:report AS jsonb), "
                "failure_reason = NULL, finished_at = now() "
                "WHERE id = :s AND status = 'running'"
            ),
            {"s": job.scan_id, "rs": report.ruleset_version,
             "pv": report.pipeline_version, "score": report.score,
             "cd": report.coverage.determined, "ct": report.coverage.total,
             "report": report.model_dump_json()},
        ).rowcount  # fmt: skip
        if not done:  # never reached while LOCK_SCAN holds the row; kept as a guard
            raise Cancelled
        c.execute(
            text(
                "UPDATE jobs SET status = 'done', finished_at = now(), "
                "evidence_bytes = :b, locked_by = NULL, "
                "locked_at = NULL, heartbeat_at = NULL WHERE id = :id"
            ),
            {"id": job.id, "b": job.bytes},
        )

    def _keep(self, c, sha, path):
        """Store a file once, named by its sha256, under the evidence root."""
        data = path.read_bytes()
        rel = f"{sha}{path.suffix}"
        row = c.execute(
            text(
                "INSERT INTO evidence (sha256, size_bytes, media_type, path) "
                "VALUES (:h, :n, :m, :p) ON CONFLICT (sha256) DO UPDATE "
                "SET sha256 = excluded.sha256 RETURNING path"
            ),
            {"h": sha, "n": len(data),
             "m": mimetypes.guess_type(rel)[0] or "application/octet-stream", "p": rel},
        ).scalar_one()  # fmt: skip
        # ponytail: a file written here for a transaction that then rolls back stays on
        # disk unreferenced; harmless (same bytes, same name), a sweep can remove it.
        keep_file(self.root / row, sha, data)


def keep_file(dest: Path, sha: str, data: bytes):
    """Write ``data`` to ``dest`` unless a file with the right bytes is already there.

    Replicas share the evidence volume, so two workers may write one file at once. Each
    writes its own unique temporary file and renames it into place, which is atomic: a
    reader sees the old file or the whole new one. A file whose bytes do not match its
    name (a torn write, a damaged disk) is replaced.
    """
    try:
        if hashlib.sha256(dest.read_bytes()).hexdigest() == sha:
            return
    except FileNotFoundError:
        pass
    fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, dest)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
