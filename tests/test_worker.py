"""Task 2.2: the job queue and the scan workers.

Most tests use stand-in scans (tests/worker_stubs.py) so they are fast; two run the real
pipeline with a real browser against the fake sites. None touches a real website.
"""

import hashlib
import itertools
import json
import multiprocessing
import os
import re
import signal
import threading
import time
from pathlib import Path
from uuid import UUID, uuid4

import pytest
import worker_stubs
from conftest import as_owner
from fakesites.server import FakeWeb
from sqlalchemy import create_engine, text

from dpdp_lens import db
from dpdp_lens.collect import Limits
from dpdp_lens.worker import Worker, cancel, enqueue, keep_file, proxy_user

FAST = {"heartbeat_s": 0.2, "poll_s": 0.1, "site_gap_s": 0, "backoff_s": 0}


@pytest.fixture
def dburl(postgres_url, app_db_url):
    """The app's own account: workers run as it (migration 0003)."""
    as_owner(postgres_url, "TRUNCATE users, evidence CASCADE")
    return app_db_url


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


def test_sec_queue_05_eight_workers_take_each_job_once(dburl, tmp_path):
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
    assert all(
        r == {"status": "done", "attempts": 1, "locked_by": None} for r in rows
    ), [
        r
        for r in sql(dburl, "SELECT id, status, attempts, last_error FROM jobs")
        if r["status"] != "done" or r["attempts"] != 1
    ]
    assert len({d[1] for d in done}) > 1  # the work really was shared
    busy = sorted((d[3], d[4]) for d in done if d[2] == "https://busy.test/")
    assert len(busy) == 4
    for (_, end), (start, _) in itertools.pairwise(busy):
        assert start > end  # never two scans of one site at the same time
    assert not list(tmp_path.glob("scan-*"))  # scan folders cleaned up


def test_sec_queue_03_killed_worker_job_is_picked_up_again(dburl, tmp_path):
    # A normal limit: a 1 s one also bound worker-b's own attempt, and a spawned child
    # can take longer than that just to start on a loaded machine.
    [scan] = add_scans(dburl, ["https://killed.test/"], time_limit_seconds=30)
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
    # Stand in for the time passing: the dead worker's lock is older than the reaper's
    # margin (limit + grace + stale) and its heartbeat is stale.
    sql(dburl, "UPDATE jobs SET locked_at = now() - interval '1 hour',"
        " heartbeat_at = now() - interval '1 hour' WHERE scan_id = :s", s=scan)  # fmt: skip

    b = Worker(dburl, tmp_path, name="worker-b", scan=worker_stubs.quick_scan,
               stale_s=1, grace_s=0.5, **FAST)  # fmt: skip
    wait_for(lambda: b.run_once() and job(dburl, scan)["status"] == "done")
    row = job(dburl, scan)
    assert row["attempts"] == 2 and row["locked_by"] is None
    assert row["last_error"] == "worker worker-a stopped sending heartbeats"
    assert scan_row(dburl, scan)["status"] == "done"


def test_sec_ssrf_01_blocked_requests_reach_the_audit_log_even_when_the_scan_fails(dburl, tmp_path):
    """Task 2.6: the collector's blocked.jsonl becomes request-blocked rows, actor the
    scan's owner, target the scan; only known words, never a URL or a site name."""
    [scan] = add_scans(dburl, ["https://rebind.example.test/"], max_attempts=1)
    [owner] = sql(dburl, "SELECT user_id FROM scans WHERE id = :s", s=scan)
    Worker(dburl, tmp_path, scan=worker_stubs.blocked_scan, **FAST).run_once()
    assert scan_row(dburl, scan)["status"] == "failed"
    rows = sql(
        dburl,
        "SELECT actor_user_id, target, detail FROM audit_log"
        " WHERE action = 'request-blocked' AND target = :s ORDER BY id",
        s=scan,
    )
    assert [r["detail"] for r in rows] == [
        {"reason": "private-address", "stage": "collector", "kind": "redirect",
         "address_type": "link-local"},
        {"reason": "private-address", "stage": "proxy", "kind": "robots"},
    ]  # fmt: skip
    assert all(r["actor_user_id"] == owner["user_id"] for r in rows)
    assert "example.test" not in str(rows) and "169.254" not in str(rows)


def test_sec_ssrf_08_proxy_only_refusals_reach_the_scans_audit_rows(
    dburl, tmp_path, monkeypatch
):
    """Task 4.8: a refusal only the proxy saw (an HTTPS sub-resource, a WebSocket) is
    linked to its scan by the proxy user name, and becomes that scan's audit row; an
    earlier attempt's lines, other scans' lines and what the collector already recorded
    are not written again."""
    log = tmp_path / "refused.jsonl"
    [scan] = add_scans(dburl, ["https://shop.example.test/"])
    me = proxy_user(scan)
    log.write_text(json.dumps({"user": me, "method": "CONNECT", "url": "old.test:443",
                               "refused": "port"}) + "\n")  # before this attempt  # fmt: skip
    monkeypatch.setenv("DPDP_PROXY_REFUSALS", str(log))
    Worker(dburl, tmp_path / "root", scan=worker_stubs.proxy_log_scan, **FAST).run_once()
    rows = sql(dburl, "SELECT detail FROM audit_log WHERE action = 'request-blocked'"
               " AND target = :s ORDER BY id", s=scan)  # fmt: skip
    assert [r["detail"] for r in rows] == [
        {"reason": "private-address", "stage": "proxy", "kind": "robots"},
        {"reason": "private-address", "stage": "proxy", "kind": "tunnel"},
        {"reason": "internal-name", "stage": "proxy", "kind": "subresource"},
    ]
    assert "example.test" not in str(rows)
    assert re.fullmatch(r"scan-[0-9a-f]{32}", me) and me == f"scan-{UUID(scan).hex}"


def test_sec_queue_04_failed_attempt_is_retried_with_backoff_then_fails(dburl, tmp_path):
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


def test_sec_scan_04_time_limit_stops_a_hanging_scan(dburl, tmp_path):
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


def test_a_cancel_is_never_overwritten_by_the_finished_scan(dburl, tmp_path):
    # The cancel commits after the scan process ended, before its results are stored.
    [early] = add_scans(dburl, ["https://early.test/"])

    class CancelAfterScan(Worker):
        def _execute(self, job, out):
            super()._execute(job, out)
            with create_engine(dburl).begin() as c:
                assert cancel(c, job.scan_id)

    CancelAfterScan(dburl, tmp_path, scan=worker_stubs.quick_scan, **FAST).run_once()
    assert scan_row(dburl, early)["status"] == "cancelled"
    assert job(dburl, early)["status"] == "cancelled"
    for table in ("verdicts", "pages", "scan_evidence"):
        assert not sql(dburl, f"SELECT 1 FROM {table} WHERE scan_id = :s", s=early)

    # A cancel sent while the results are being stored waits for the store's lock on
    # the scan row, then finds the scan done: it never turns a done scan's row around.
    [late] = add_scans(dburl, ["https://late.test/"])
    answers = []

    def cancel_now(scan):
        with create_engine(dburl).begin() as c:
            answers.append(cancel(c, scan))

    class CancelDuringStore(Worker):
        def _store(self, c, job, out):
            self.t = threading.Thread(target=cancel_now, args=(job.scan_id,))
            self.t.start()
            wait_for(lambda: sql(dburl, "SELECT 1 FROM pg_stat_activity "
                                 "WHERE wait_event_type = 'Lock'"))  # fmt: skip
            super()._store(c, job, out)

    w = CancelDuringStore(dburl, tmp_path, scan=worker_stubs.quick_scan, **FAST)
    w.run_once()
    w.t.join(timeout=10)
    assert answers == [False]
    assert scan_row(dburl, late)["status"] == "done"
    assert sql(dburl, "SELECT 1 FROM verdicts WHERE scan_id = :s", s=late)


def test_a_stale_job_is_not_taken_back_while_its_scan_could_still_run(dburl, tmp_path):
    [scan] = add_scans(dburl, ["https://slowpoke.test/"])  # 300 s limit
    stale = "UPDATE jobs SET status = 'running', attempts = 1, locked_by = 'ghost', "
    sql(dburl, stale + "locked_at = now() - interval '200 s', heartbeat_at = locked_at")
    w = Worker(dburl, tmp_path, scan=worker_stubs.quick_scan, stale_s=60, grace_s=30)
    assert not w.run_once()  # heartbeat stale, but the old scan may still be running
    assert job(dburl, scan)["locked_by"] == "ghost"
    sql(dburl, stale + "locked_at = now() - interval '391 s', heartbeat_at = locked_at")
    w.sweep()  # past limit + grace + stale (390 s): the old scan is surely over
    assert job(dburl, scan)["status"] == "queued"


def test_www_and_the_bare_domain_are_one_site(dburl, tmp_path):
    add_scans(dburl, ["https://www.shop.in/", "https://Shop.in/"])
    assert {r["site_host"] for r in sql(dburl, "SELECT site_host FROM jobs")} == {
        "shop.in"
    }
    one, two = (Worker(dburl, tmp_path, name=n, **FAST) for n in ("w1", "w2"))
    assert one.claim() is not None
    assert two.claim() is None  # the site already has a running job


def test_sigterm_gives_the_job_back_without_costing_an_attempt(dburl, tmp_path):
    [scan] = add_scans(dburl, ["https://stopped.test/"])
    a = multiprocessing.get_context("spawn").Process(
        target=worker_stubs.serve_until_stopped, args=(dburl, str(tmp_path), "worker-a")
    )
    a.start()
    wait_for(lambda: list(tmp_path.glob("scan-*/pid")))
    orphan = int(next(tmp_path.glob("scan-*/pid")).read_text())
    os.kill(a.pid, signal.SIGTERM)  # what docker compose stop sends
    a.join(timeout=10)
    assert a.exitcode == 0
    row = job(dburl, scan)
    assert (
        row["status"] == "queued" and row["attempts"] == 0 and row["locked_by"] is None
    )
    assert scan_row(dburl, scan)["status"] == "queued"
    assert not alive(orphan)
    [wait] = sql(dburl, "SELECT extract(epoch FROM run_after - now()) AS s FROM jobs")
    assert float(wait["s"]) > 2  # the 3 s site gap, less the moments since


def test_a_store_kept_waiting_by_a_purge_gives_the_job_back(dburl, tmp_path):
    [scan] = add_scans(dburl, ["https://busy-store.test/"])

    class ShortWait(Worker):
        def _store(self, c, job, out):
            c.execute(text("SET LOCAL statement_timeout = '300ms'"))  # not 30 s
            super()._store(c, job, out)

    purge = create_engine(dburl).connect()  # holds the lock as dpdp purge does
    purge.execute(text("SELECT pg_advisory_lock(:k)"), {"k": db.EVIDENCE_LOCK})
    try:
        ShortWait(dburl, tmp_path, scan=worker_stubs.quick_scan, **FAST).run_once()
    finally:
        purge.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": db.EVIDENCE_LOCK})
        purge.close()
    row = job(dburl, scan)
    assert row["status"] == "queued" and row["attempts"] == 0  # no attempt used
    assert not sql(dburl, "SELECT 1 FROM verdicts WHERE scan_id = :s", s=scan)


def test_purge_waits_while_a_store_holds_the_evidence_lock(
    dburl, tmp_path, monkeypatch, capsys
):
    from dpdp_lens.cli import main

    [scan] = add_scans(dburl, ["https://purged.test/"])
    holding, release = threading.Event(), threading.Event()

    class SlowStore(Worker):
        def _keep(self, c, sha, path):  # runs with the shared evidence lock held
            holding.set()
            release.wait(10)
            super()._keep(c, sha, path)

    w = SlowStore(dburl, tmp_path, scan=worker_stubs.quick_scan, **FAST)
    store = threading.Thread(target=w.run_once)
    store.start()
    assert holding.wait(30)
    monkeypatch.setenv("DPDP_DATABASE_URL", dburl)
    purge = threading.Thread(
        target=main, args=(["purge", "--evidence-root", str(tmp_path)],)
    )
    purge.start()
    wait_for(
        lambda: sql(
            dburl, "SELECT 1 FROM pg_stat_activity WHERE wait_event = 'advisory'"
        )
    )
    time.sleep(0.3)
    assert purge.is_alive()  # waiting for the store, not deleting under it
    release.set()
    store.join(timeout=30)
    purge.join(timeout=30)
    assert not purge.is_alive() and scan_row(dburl, scan)["status"] == "done"
    files = sql(
        dburl,
        "SELECT e.path FROM scan_evidence se JOIN evidence e USING (sha256) "
        "WHERE se.scan_id = :s",
        s=scan,
    )
    assert files and all((tmp_path / f["path"]).is_file() for f in files)
    assert "purged 0 unlinked evidence rows" in capsys.readouterr().out


def test_keep_file_with_two_writers_and_a_damaged_file(tmp_path):
    data = os.urandom(3_000_000)
    sha = hashlib.sha256(data).hexdigest()
    dest = tmp_path / f"{sha}.bin"
    start, errors = threading.Barrier(2), []

    def write():
        start.wait()
        try:
            keep_file(dest, sha, data)
        except Exception as error:  # noqa: BLE001 - collected for the assert
            errors.append(error)

    writers = [threading.Thread(target=write) for _ in range(2)]
    for t in writers:
        t.start()
    for t in writers:
        t.join()
    assert errors == []
    assert hashlib.sha256(dest.read_bytes()).hexdigest() == sha
    dest.write_bytes(data[:100])  # a torn file under the right name
    keep_file(dest, sha, data)
    assert dest.read_bytes() == data
    assert [p.name for p in tmp_path.iterdir()] == [dest.name]  # no temp files left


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


def test_sec_evid_02_evidence_cap_stops_the_scan_and_fails_it(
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


def test_sec_queue_06_two_users_one_site_scans_wait_their_turn(dburl, tmp_path):
    """T30: two users submit the same site. Each gets a scan and job of their own (no
    reuse of another user's), and the second waits the 3-second site gap after the
    first, whichever worker takes it."""
    [mine] = add_scans(dburl, ["https://shared.test/"])
    [theirs] = add_scans(dburl, ["https://shared.test/"])
    owners = sql(dburl, "SELECT DISTINCT user_id FROM scans WHERE id IN (:a, :b)",
                 a=mine, b=theirs)  # fmt: skip
    assert len(owners) == 2
    one, two = (Worker(dburl, tmp_path, name=n, scan=worker_stubs.quick_scan,
                       **{**FAST, "site_gap_s": 3}) for n in ("w1", "w2"))  # fmt: skip
    assert one.run_once()
    assert two.claim() is None  # the site is in its gap
    time.sleep(3.2)
    assert two.run_once()
    rows = sql(dburl, "SELECT j.scan_id, j.status, s.started_at, j.finished_at"
               " FROM jobs j JOIN scans s ON s.id = j.scan_id"
               " WHERE j.site_host = 'shared.test' ORDER BY j.finished_at")  # fmt: skip
    assert {str(r["scan_id"]) for r in rows} == {mine, theirs}
    assert all(r["status"] == "done" for r in rows)
    assert (rows[1]["started_at"] - rows[0]["finished_at"]).total_seconds() >= 3


def _proxy_log_rows(dburl, scan, action):
    return [r["detail"] for r in sql(dburl, "SELECT detail FROM audit_log WHERE action = :a"
                                     " AND target = :s ORDER BY id", a=action, s=scan)]  # fmt: skip


def test_sec_ssrf_08_the_refusal_log_is_emptied_only_when_no_scan_reads_it(
    dburl, tmp_path, monkeypatch
):
    """Review of 4.8: the 64 MB log must not fill for good. Over ROTATE_BYTES, the worker
    that finishes empties it, but not while another scan holds it (shared lock)."""
    from dpdp_lens import worker as worker_module
    from dpdp_lens.db import PROXY_LOG_LOCK

    log = tmp_path / "refused.jsonl"
    log.write_text("")
    monkeypatch.setenv("DPDP_PROXY_REFUSALS", str(log))
    monkeypatch.setattr(worker_module, "ROTATE_BYTES", 10)
    w = Worker(dburl, tmp_path / "root", scan=worker_stubs.proxy_log_scan, **FAST)
    held = create_engine(dburl)
    with held.connect() as other:  # another worker's scan is reading the log
        other.execute(text("SELECT pg_advisory_lock_shared(:k)"), {"k": PROXY_LOG_LOCK})
        [first] = add_scans(dburl, ["https://one.test/"], max_attempts=1)
        assert w.run_once()
        assert log.stat().st_size > 10  # kept: the other scan still needs its lines
        other.execute(text("SELECT pg_advisory_unlock_all()"))
    held.dispose()
    [second] = add_scans(dburl, ["https://two.test/"], max_attempts=1)
    assert w.run_once()
    assert log.stat().st_size == 0  # nobody else reading: emptied
    for scan in (first, second):  # each scan's own rows were read first
        assert {"stage": "proxy", "kind": "tunnel", "reason": "private-address"} in (
            _proxy_log_rows(dburl, scan, "request-blocked"))  # fmt: skip
        assert _proxy_log_rows(dburl, scan, "proxy-log-incomplete") == []


def test_sec_ssrf_08_a_scan_that_may_have_lost_refusals_says_so(
    dburl, tmp_path, monkeypatch
):
    """Never silent: a full log (Squid drops lines) or one emptied during the scan gives
    the scan a proxy-log-incomplete row."""
    from dpdp_lens import worker as worker_module

    log = tmp_path / "refused.jsonl"
    log.write_text('{"user": "scan-00", "refused": "-"}\n')
    monkeypatch.setenv("DPDP_PROXY_REFUSALS", str(log))
    [emptied] = add_scans(dburl, ["https://emptied.test/"], max_attempts=1)
    Worker(dburl, tmp_path / "r1", scan=worker_stubs.emptied_log_scan, **FAST).run_once()
    assert _proxy_log_rows(dburl, emptied, "proxy-log-incomplete") == [{"reason": "rotated"}]
    monkeypatch.setattr(worker_module, "log_full", lambda path: True)
    [full] = add_scans(dburl, ["https://full.test/"], max_attempts=1)
    Worker(dburl, tmp_path / "r2", scan=worker_stubs.proxy_log_scan, **FAST).run_once()
    assert _proxy_log_rows(dburl, full, "proxy-log-incomplete") == [{"reason": "full"}]
    assert len(_proxy_log_rows(dburl, full, "request-blocked")) == 3  # what was there
