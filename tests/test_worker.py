"""Task 2.2: the job queue and the scan workers.

Most tests use stand-in scans (tests/worker_stubs.py) so they are fast; two run the real
pipeline with a real browser against the fake sites. None touches a real website.
"""

import hashlib
import itertools
import multiprocessing
import os
import signal
import threading
import time
from pathlib import Path
from uuid import uuid4

import pytest
import worker_stubs
from fakesites.server import FakeWeb
from sqlalchemy import create_engine, text

from dpdp_lens import db
from dpdp_lens.collect import Limits
from dpdp_lens.worker import Worker, cancel, enqueue

FAST = {"heartbeat_s": 0.2, "poll_s": 0.1, "site_gap_s": 0, "backoff_s": 0}


@pytest.fixture
def dburl(postgres_url):
    db.upgrade(postgres_url)
    engine = create_engine(postgres_url)
    with engine.begin() as c:
        c.execute(text("TRUNCATE users, evidence CASCADE"))
    yield postgres_url
    engine.dispose()


def sql(url, query, **params):
    engine = create_engine(url)
    try:
        with engine.begin() as c:
            result = c.execute(text(query), params)
            return [r._asdict() for r in result] if result.returns_rows else []
    finally:
        engine.dispose()


def add_scans(url, targets, **job_columns):
    """One user, a scan and a queued job per target. Returns the scan ids."""
    engine = create_engine(url)
    with engine.begin() as c:
        user = c.execute(
            text(
                "INSERT INTO users (email, password_hash) VALUES (:e, 'x') RETURNING id"
            ),
            {"e": f"{uuid4().hex[:8]}@example.in"},
        ).scalar_one()
        ids = []
        for target in targets:
            scan = c.execute(
                text(
                    "INSERT INTO scans (user_id, target_url) VALUES (:u, :t) RETURNING id"
                ),
                {"u": user, "t": target},
            ).scalar_one()
            enqueue(c, scan, target, **job_columns)
            ids.append(str(scan))
    engine.dispose()
    return ids


def job(url, scan):
    [row] = sql(url, "SELECT * FROM jobs WHERE scan_id = :s", s=scan)
    return row


def scan_row(url, scan):
    [row] = sql(url, "SELECT * FROM scans WHERE id = :s", s=scan)
    return row


def wait_for(check, timeout=30.0):
    deadline = time.monotonic() + timeout
    while not check():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.05)


def alive(pid):
    try:
        state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
    except FileNotFoundError:
        return False
    return state != "Z"


def test_eight_workers_take_each_job_once(dburl, tmp_path):
    # 24 sites with one job each, and one busy site with 4 jobs.
    targets = [f"https://site{i}.test/" for i in range(24)] + ["https://busy.test/"] * 4
    add_scans(dburl, targets)
    done, lock = [], threading.Lock()

    class Recording(Worker):
        def process(self, job):
            self._start = time.monotonic()
            super().process(job)

        def _store(self, c, job, out):
            super()._store(c, job, out)
            end = time.monotonic()  # before the commit that frees the site
            with lock:
                done.append((job.id, self.name, job.url, self._start, end))

    def drain(worker):
        while sql(dburl, "SELECT 1 FROM jobs WHERE status IN ('queued', 'running')"):
            if not worker.run_once():
                time.sleep(0.02)

    workers = [
        Recording(dburl, tmp_path, name=f"w{i}", scan=worker_stubs.quick_scan, **FAST)
        for i in range(8)
    ]
    threads = [threading.Thread(target=drain, args=(w,)) for w in workers]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=120)
    assert not any(t.is_alive() for t in threads)

    ids = [d[0] for d in done]
    assert len(ids) == len(targets) and len(set(ids)) == len(ids)  # none taken twice
    rows = sql(dburl, "SELECT status, attempts, locked_by FROM jobs")
    assert all(r == {"status": "done", "attempts": 1, "locked_by": None} for r in rows)
    assert len({d[1] for d in done}) > 1  # the work really was shared
    busy = sorted((d[3], d[4]) for d in done if d[2] == "https://busy.test/")
    assert len(busy) == 4
    for (_, end), (start, _) in itertools.pairwise(busy):
        assert start > end  # never two scans of one site at the same time
    assert not list(tmp_path.glob("scan-*"))  # scan folders cleaned up


def test_killed_worker_job_is_picked_up_again(dburl, tmp_path):
    [scan] = add_scans(dburl, ["https://killed.test/"])
    a = multiprocessing.get_context("spawn").Process(
        target=worker_stubs.serve, args=(dburl, str(tmp_path), "worker-a")
    )
    a.start()
    wait_for(lambda: list(tmp_path.glob("scan-*/pid")))
    assert job(dburl, scan)["locked_by"] == "worker-a"
    os.kill(a.pid, signal.SIGKILL)  # no clean-up, no goodbye
    a.join()
    orphan = int(next(tmp_path.glob("scan-*/pid")).read_text())
    wait_for(lambda: not alive(orphan), timeout=10)  # its scan stopped with it

    b = Worker(dburl, tmp_path, name="worker-b", scan=worker_stubs.quick_scan,
               stale_s=1, **FAST)  # fmt: skip
    wait_for(lambda: b.run_once() and job(dburl, scan)["status"] == "done")
    row = job(dburl, scan)
    assert row["attempts"] == 2 and row["locked_by"] is None
    assert row["last_error"] == "worker worker-a stopped sending heartbeats"
    assert scan_row(dburl, scan)["status"] == "done"


def test_failed_attempt_is_retried_with_backoff_then_fails(dburl, tmp_path):
    [scan] = add_scans(dburl, ["https://broken.test/"], max_attempts=2)
    w = Worker(dburl, tmp_path, scan=worker_stubs.broken_scan,
               **{**FAST, "backoff_s": 60})  # fmt: skip
    assert w.run_once()
    row = job(dburl, scan)
    assert row["status"] == "queued" and row["attempts"] == 1
    assert "RuntimeError: the fake scan broke" in row["last_error"]
    [delay] = sql(
        dburl,
        "SELECT extract(epoch FROM run_after - now()) AS s FROM jobs WHERE scan_id = :s",
        s=scan,
    )
    assert 50 < float(delay["s"]) <= 60  # back-off: 60 s after the first failure
    assert scan_row(dburl, scan)["status"] == "queued"
    assert not w.run_once()  # not before its time

    sql(dburl, "UPDATE jobs SET run_after = now()")
    assert w.run_once()
    row, s = job(dburl, scan), scan_row(dburl, scan)
    assert row["status"] == "failed" and row["attempts"] == 2
    assert s["status"] == "failed" and "the fake scan broke" in s["failure_reason"]


def test_time_limit_stops_a_hanging_scan(dburl, tmp_path):
    [scan] = add_scans(
        dburl, ["https://hangs.test/"], time_limit_seconds=1, max_attempts=1
    )
    pid_file = tmp_path / "pids"
    w = Worker(dburl, tmp_path / "root", scan=worker_stubs.slow_scan, grace_s=0.5,
               scan_options={"pid_file": str(pid_file)}, **FAST)  # fmt: skip
    started = time.monotonic()
    assert w.run_once()
    assert time.monotonic() - started < 10
    row = job(dburl, scan)
    assert row["status"] == "failed" and row["last_error"].startswith("time limit")
    assert scan_row(dburl, scan)["failure_reason"] == row["last_error"]
    [pid] = pid_file.read_text().split()
    assert not alive(int(pid))  # killed, not left running


def test_cancel_before_and_while_running(dburl, tmp_path):
    first, second = add_scans(dburl, ["https://one.test/", "https://two.test/"])
    w = Worker(dburl, tmp_path, scan=worker_stubs.slow_scan, **FAST)
    engine = create_engine(dburl)
    with engine.begin() as c:
        assert cancel(c, first)
    t = threading.Thread(target=w.run_once)
    t.start()  # skips the cancelled scan and hangs on the second
    wait_for(lambda: job(dburl, second)["status"] == "running")
    assert job(dburl, first)["status"] == "cancelled"
    with engine.begin() as c:
        assert cancel(c, second)
    t.join(timeout=10)
    assert not t.is_alive()  # stopped at the next heartbeat, not after 120 s
    assert job(dburl, second)["status"] == "cancelled"
    assert scan_row(dburl, second)["status"] == "cancelled"
    with engine.begin() as c:
        assert not cancel(c, second)  # already ended
    engine.dispose()


# --- the real pipeline, real browser, fake sites ---

LIMITS = Limits(settle_s=2, max_requests_per_visit=100, min_gap_s=0.2)


@pytest.fixture(scope="module")
def web():
    with FakeWeb() as w:
        yield w


def real_worker_options(web):
    return {
        "proxy": web.proxy_url,
        "ignore_https_errors": True,
        "limits": LIMITS,
        "site": None,  # no sample file in tests
        "deny": [],
    }


def real_worker(url, root, web, **options):
    return Worker(
        url, root, scan_options=real_worker_options(web), **{**FAST, **options}
    )


def page_loads(web):
    return [
        h for h in web.log if h.host == "compliant.test" and h.path != "/robots.txt"
    ]


def test_worker_stores_a_real_scan(dburl, tmp_path, web):
    [scan] = add_scans(dburl, ["https://compliant.test/"])
    assert real_worker(dburl, tmp_path, web).run_once()

    s, row = scan_row(dburl, scan), job(dburl, scan)
    assert s["status"] == "done" and row["status"] == "done", row["last_error"]
    report = s["report"]
    assert s["score"] == report["score"] and s["ruleset_version"]
    assert s["coverage_total"] == report["coverage"]["total"]
    pages = sql(
        dburl, "SELECT * FROM pages WHERE scan_id = :s ORDER BY position", s=scan
    )
    assert [p["position"] for p in pages] == list(range(1, len(pages) + 1))
    assert (
        pages[0]["url"] == "https://compliant.test/" and pages[0]["kind"] == "no-action"
    )
    assert len(pages) <= 8
    verdicts = sql(dburl, "SELECT * FROM verdicts WHERE scan_id = :s", s=scan)
    assert {v["check_id"] for v in verdicts} == {c["id"] for c in report["checks"]}
    proof = sql(dburl, "SELECT * FROM verdict_evidence WHERE scan_id = :s", s=scan)
    cited = {(e["file"]) for c in report["checks"] for e in c["evidence"]}
    assert proof and {p["name"] for p in proof} == cited

    files = sql(
        dburl,
        "SELECT se.name, se.page_id, e.* FROM scan_evidence se "
        "JOIN evidence e USING (sha256) WHERE se.scan_id = :s",
        s=scan,
    )
    names = {f["name"] for f in files}
    assert {"runtime.json", "actions.json", "consent.json", "facts.json"} <= names
    assert not names & {"report.json", "report.html"}
    for f in files:  # each file kept once, under its own fingerprint
        data = (tmp_path / f["path"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == f["sha256"] == f["path"][:64]
        assert len(data) == f["size_bytes"]
    assert any(f["page_id"] for f in files if f["name"].endswith(".png"))
    assert row["evidence_bytes"] == sum(f["size_bytes"] for f in files)
    assert not list(tmp_path.glob("scan-*"))


@pytest.fixture(scope="module")
def full_scan_loads(web, tmp_path_factory):
    """How many requests a whole scan of the site makes, outside the worker."""
    from dpdp_lens.audit import run_audit

    before = len(page_loads(web))
    out = tmp_path_factory.mktemp("full")
    run_audit("https://compliant.test/", out, **real_worker_options(web))
    return len(page_loads(web)) - before


def test_evidence_cap_stops_the_scan_and_fails_it(
    dburl, tmp_path, web, full_scan_loads
):
    [scan] = add_scans(dburl, ["https://compliant.test/"])
    before = len(page_loads(web))
    assert real_worker(dburl, tmp_path, web, cap=50_000).run_once()
    loads = len(page_loads(web)) - before

    row, s = job(dburl, scan), scan_row(dburl, scan)
    assert row["status"] == "failed" and row["attempts"] == 1  # not retried
    assert row["last_error"].startswith("evidence size cap")
    assert row["evidence_bytes"] > 50_000  # the overshoot is recorded
    assert s["status"] == "failed" and s["failure_reason"] == row["last_error"]
    assert not sql(dburl, "SELECT 1 FROM verdicts WHERE scan_id = :s", s=scan)
    assert not sql(dburl, "SELECT 1 FROM pages WHERE scan_id = :s", s=scan)
    assert 0 < loads < full_scan_loads / 2  # stopped part way
