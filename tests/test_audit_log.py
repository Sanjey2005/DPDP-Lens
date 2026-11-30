"""Task 2.4: every action leaves an audit row; rows cannot be changed or deleted; purge.

Runs on a throwaway database (``postgres_url``) and FastAPI's test client; no real site.
"""

import hashlib
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import as_owner
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_api import PASSWORD, SHA, client, invite, sign_in, sign_up, sql, submit

from dpdp_lens import audit_log
from dpdp_lens.api import create_app
from dpdp_lens.api.auth import CSRF_HEADER
from dpdp_lens.cli import main

ADDRESS = "203.0.113.1"  # the test client's address (test_api.client)


@pytest.fixture
def app(postgres_url, app_db_url, tmp_path, monkeypatch):
    monkeypatch.setenv("DPDP_DENY_LIST", str(tmp_path / "deny-list.txt"))
    app = create_app(app_db_url, evidence_root=str(tmp_path / "evidence"))
    as_owner(postgres_url, "TRUNCATE users, evidence, sign_in_failures RESTART IDENTITY CASCADE")
    # The log cannot be emptied, so each test reads only the rows after this one.
    app.state.audit_from = sql(app, "SELECT coalesce(max(id), 0) FROM audit_log")[0][0]
    yield app
    app.state.engine.dispose()


def log(app, action=None):
    rows = sql(
        app,
        "SELECT action, actor_user_id, target, detail, host(request_address) AS ip"
        " FROM audit_log WHERE id > :f ORDER BY id",
        f=app.state.audit_from,
    )
    return [r._asdict() for r in rows if action in (None, r.action)]


def user_id(app, email):
    return sql(app, "SELECT id FROM users WHERE email = :e", e=email)[0][0]


def add_evidence(app, scan, sha, name, path, data=b"bytes"):
    root = app.state.evidence_root
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    if not (root / path).exists():
        (root / path).write_bytes(data)
    sql(app, "INSERT INTO evidence (sha256, size_bytes, media_type, path)"
        " VALUES (:h, 5, 'image/png', :p) ON CONFLICT DO NOTHING", h=sha, p=path)  # fmt: skip
    sql(app, "INSERT INTO scan_evidence (scan_id, name, sha256) VALUES (:s, :n, :h)",
        s=scan, n=name, h=sha)  # fmt: skip


# --- append-only ---


@pytest.mark.parametrize(
    "statement",
    ["UPDATE audit_log SET action = 'purge'", "DELETE FROM audit_log",
     "TRUNCATE audit_log"],
)  # fmt: skip
def test_sec_audit_01_an_audit_row_cannot_be_changed_or_deleted(
    app, postgres_url, statement
):
    """The app's account has no right to (migration 0003); even the owner, who has,
    is stopped by the trigger (migration 0001)."""
    with app.state.engine.begin() as c:
        audit_log.record(c, "sign-out")
    with pytest.raises(DBAPIError, match="permission denied"):
        sql(app, statement)
    with pytest.raises(DBAPIError, match="append-only"):
        as_owner(postgres_url, statement)
    assert [r["action"] for r in log(app)] == ["sign-out"]


def test_the_vocabulary_is_fixed(app):
    with pytest.raises(ValueError), app.state.engine.begin() as c:
        audit_log.record(c, "made-up")


# --- accounts ---


def test_sec_audit_02_sign_up_sign_in_and_sign_out_are_logged(app):
    a = sign_up(app, "a@example.test")
    me = user_id(app, "a@example.test")
    r = sign_in(a, "a@example.test")
    assert r.status_code == 200
    a.headers[CSRF_HEADER] = r.json()["csrf_token"]
    assert a.post("/api/sign-out").status_code == 200
    rows = log(app)
    assert [r["action"] for r in rows] == ["sign-up", "sign-in", "sign-out"]
    assert all(r["actor_user_id"] == me and r["ip"] == ADDRESS for r in rows)


def test_sec_audit_02_and_04_refused_sign_ups_are_logged_without_the_code_or_email(app):
    c = client(app)
    bad = c.post("/api/sign-up", json={"invite_code": "no-such-code",
                                       "email": "x@example.test", "password": PASSWORD})  # fmt: skip
    assert bad.status_code == 400
    sign_up(app, "taken@example.test")
    taken = client(app).post("/api/sign-up", json={
        "invite_code": invite(app),
        "email": "taken@example.test", "password": PASSWORD})  # fmt: skip
    assert taken.status_code == 400
    refused = log(app, "sign-up-refused")
    assert [r["detail"] for r in refused] == [
        {"reason": "invite"},
        {"reason": "email-taken"},
    ]
    assert all(r["actor_user_id"] is None for r in refused)
    text_of_log = str(log(app))
    assert "no-such-code" not in text_of_log and "@example.test" not in text_of_log


def test_sec_audit_02_and_04_failed_and_throttled_sign_ins_name_the_account_never_the_email(app):
    sign_up(app, "a@example.test")
    me = user_id(app, "a@example.test")
    c = client(app)
    for _ in range(5):
        assert sign_in(c, "A@example.test", "wrong password").status_code == 401
    assert sign_in(c, "a@example.test", "wrong password").status_code == 429
    failed, refused = log(app, "sign-in-failed"), log(app, "sign-in-refused")
    assert len(failed) == 5 and len(refused) == 1
    assert all(r["detail"] == {} and r["actor_user_id"] == me for r in failed)
    assert refused[0]["actor_user_id"] == me
    assert list(refused[0]["detail"]) == ["wait"] and refused[0]["detail"]["wait"] > 0
    text_of_log = str(log(app))
    assert "wrong password" not in text_of_log and "@example.test" not in text_of_log
    assert hashlib.sha256(b"a@example.test").hexdigest() not in text_of_log


def test_an_unknown_email_gets_the_same_reply_and_no_actor(app):
    sign_up(app, "a@example.test")
    known = sign_in(client(app, "203.0.113.2"), "a@example.test", "wrong password")
    unknown = sign_in(client(app, "203.0.113.3"), "nobody@example.test", "wrong pw")
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())
    for _ in range(5):
        sign_in(client(app, "203.0.113.3"), "nobody@example.test", "wrong pw")
    assert (
        sign_in(client(app, "203.0.113.3"), "nobody@example.test", "x").status_code
        == 429
    )
    rows = [r for r in log(app) if r["ip"] == "203.0.113.3"]
    assert {r["action"] for r in rows} == {"sign-in-failed", "sign-in-refused"}
    assert all(r["actor_user_id"] is None for r in rows)
    assert hashlib.sha256(b"nobody@example.test").hexdigest() not in str(rows)


def test_sec_audit_02_a_bad_csrf_token_is_logged(app):
    a = sign_up(app, "a@example.test")
    a.headers[CSRF_HEADER] = "forged"
    assert submit(a).status_code == 403
    scan = "00000000-0000-0000-0000-000000000001"
    assert a.delete(f"/api/scans/{scan}").status_code == 403
    first, second = log(app, "csrf-refused")
    assert first["detail"] == {"method": "POST", "route": "/api/scans"}
    # The route template, never the raw path with its ids.
    assert second["detail"] == {"method": "DELETE", "route": "/api/scans/{scan_id}"}
    assert first["ip"] == ADDRESS
    assert "forged" not in str(log(app))


# --- scans ---


def test_sec_audit_02_and_sec_abuse_01_scans_submitted_and_refused_are_logged(app, tmp_path):
    (tmp_path / "deny-list.txt").write_text("blocked.test\n")
    a = sign_up(app, "a@example.test")
    me = user_id(app, "a@example.test")
    scan = submit(a).json()["id"]
    assert submit(a, "ftp://a.test/").status_code == 400
    assert submit(a, "https://blocked.test/").status_code == 403
    sql(app, "UPDATE users SET daily_scan_limit = 1")
    assert submit(a).status_code == 429
    (submitted,) = log(app, "scan-submitted")
    assert submitted["target"] == scan and submitted["actor_user_id"] == me
    refused = log(app, "scan-refused")
    assert [r["detail"]["reason"] for r in refused] == [
        "bad-url",
        "deny-list",
        "daily-limit",
    ]
    assert all(r["actor_user_id"] == me for r in refused)
    assert "blocked.test" not in str(log(app))  # no site names in the log


FORGERY = {  # task 2.6: URL -> (reason, kind of address) in the scan-refused row
    "http://localhost/": ("internal-name", None),
    "http://127.0.0.1/": ("private-address", "loopback"),
    "http://2130706433/": ("private-address", "loopback"),  # 127.0.0.1 in decimal
    "http://169.254.169.254/latest/meta-data/": ("private-address", "link-local"),
    "http://db/": ("internal-name", None),
    "http://host.docker.internal/": ("internal-name", None),
    "http://[::1]/": ("private-address", "loopback"),
    "http://[::ffff:127.0.0.1]/": ("private-address", "loopback"),
    "http://[64:ff9b::a9fe:a9fe]/": ("private-address", "private"),  # NAT64 metadata
    "http://private.example.test/": ("private-address", "private"),  # DNS: 10.0.0.5
    "http://two.example.test/": ("private-address", "loopback"),  # public + 127.0.0.1
    "https://a.test:8443/": ("bad-port", None),
}


def test_sec_ssrf_01_to_09_api_refuses_forgery_and_logs_why(app, monkeypatch):
    a = sign_up(app, "a@example.test")
    me = user_id(app, "a@example.test")
    for url in FORGERY:
        r = submit(a, url)
        assert r.status_code == 400, url
        assert "detail" in r.json() and "Traceback" not in r.text
    monkeypatch.setattr("dpdp_lens.collect.urlcheck.resolve", lambda host: [])
    assert submit(a, "https://gone.example.test/").status_code == 400
    assert sql(app, "SELECT count(*) FROM scans")[0][0] == 0
    rows = log(app, "scan-refused")
    assert [(r["detail"]["reason"], r["detail"].get("address_type")) for r in rows] == [
        *FORGERY.values(),
        ("no-address", None),
    ]
    assert all(r["actor_user_id"] == me and r["target"] is None for r in rows)
    text_of_log = str(log(app))
    for host in ("private.example.test", "two.example.test", "gone", "a.test"):
        assert host not in text_of_log  # the kind of address, never the site


def test_sec_audit_02_report_and_evidence_views_and_other_users_scans_are_logged(app):
    a, b = sign_up(app, "a@example.test"), sign_up(app, "b@example.test")
    scan = submit(a).json()["id"]
    add_evidence(app, scan, SHA, "shot.png", f"evidence/{SHA}.png")
    sql(app, """UPDATE scans SET status = 'done', report = '{"score": 1}' WHERE id = :s""",
        s=scan)  # fmt: skip
    assert a.get(f"/api/scans/{scan}/report").status_code == 200
    assert a.get(f"/api/scans/{scan}/evidence/shot.png").status_code == 200
    sql(app, "UPDATE scans SET report = NULL")
    assert a.get(f"/api/scans/{scan}/report").status_code == 404  # not ready
    (not_ready,) = log(app, "report-refused")
    assert not_ready["target"] == scan and not_ready["detail"] == {
        "reason": "not-ready"
    }
    (report,) = log(app, "report-viewed")
    (evidence,) = log(app, "evidence-viewed")
    assert report["target"] == evidence["target"] == scan
    assert evidence["detail"] == {"name": "shot.png"}

    urls = ["", "/report", "/evidence/shot.png"]
    assert [b.get(f"/api/scans/{scan}{u}").status_code for u in urls] == [404] * 3
    assert b.delete(f"/api/scans/{scan}").status_code == 404
    rows = log(app, "not-found")
    assert [r["detail"]["route"] for r in rows] == [
        "status",
        "report",
        "evidence",
        "delete",
    ]
    bob = user_id(app, "b@example.test")
    assert all(r["actor_user_id"] == bob and r["target"] == scan for r in rows)


# --- purge ---


def test_sec_audit_02_the_owner_purges_a_scan_and_another_user_cannot(app):
    a, b = sign_up(app, "a@example.test"), sign_up(app, "b@example.test")
    scan = submit(a).json()["id"]
    assert sql(app, "SELECT status FROM scans")[0][0] == "queued"  # queued: deletable
    assert b.delete(f"/api/scans/{scan}").status_code == 404
    assert sql(app, "SELECT count(*) FROM scans")[0][0] == 1
    a.headers[CSRF_HEADER] = "forged"
    assert a.delete(f"/api/scans/{scan}").status_code == 403
    assert sql(app, "SELECT count(*) FROM scans")[0][0] == 1
    a.headers[CSRF_HEADER] = a.get("/api/session").json()["csrf_token"]
    assert a.delete(f"/api/scans/{scan}").json() == {"id": scan, "deleted": True}
    assert sql(app, "SELECT count(*) FROM scans")[0][0] == 0
    assert sql(app, "SELECT count(*) FROM jobs")[0][0] == 0
    (purge,) = log(app, "purge")
    assert purge["target"] == scan and purge["detail"] == {"scope": "scan"}
    assert purge["actor_user_id"] == user_id(app, "a@example.test")
    assert a.delete(f"/api/scans/{scan}").status_code == 404  # gone


def test_a_running_scan_cannot_be_deleted(app):
    a = sign_up(app, "a@example.test")
    scan = submit(a).json()["id"]
    sql(app, "UPDATE scans SET status = 'running'")
    r = a.delete(f"/api/scans/{scan}")
    assert r.status_code == 409 and "running" in r.json()["detail"]
    assert sql(app, "SELECT count(*) FROM scans")[0][0] == 1
    assert sql(app, "SELECT count(*) FROM jobs")[0][0] == 1
    (refused,) = log(app, "purge-refused")
    assert refused["target"] == scan and refused["detail"] == {"reason": "running"}
    assert log(app, "purge") == []


RUN_JOB = "UPDATE jobs SET status = 'running', locked_by = 'w1', locked_at = now()"


def test_a_cancelled_scan_with_a_running_job_cannot_be_deleted(app):
    a = sign_up(app, "a@example.test")
    scan = submit(a).json()["id"]
    sql(app, "UPDATE scans SET status = 'cancelled'")
    sql(app, RUN_JOB)
    assert a.delete(f"/api/scans/{scan}").status_code == 409
    assert sql(app, "SELECT count(*) FROM scans")[0][0] == 1
    sql(app, "DELETE FROM jobs")  # a scan with no job row can still be deleted
    assert a.delete(f"/api/scans/{scan}").status_code == 200
    assert sql(app, "SELECT count(*) FROM scans")[0][0] == 0


def test_a_scan_started_during_the_delete_is_kept(app):
    """The delete locks the job, then the scan, as the worker does: no deadlock.

    A worker holds the job lock, then locks the scan and starts it. The delete waits on
    the job lock without having taken the scan's, then sees the job running.
    """
    a = sign_up(app, "a@example.test")
    scan = submit(a).json()["id"]
    with ThreadPoolExecutor(1) as pool, app.state.engine.connect() as worker:
        tx = worker.begin()
        worker.execute(text("SET LOCAL lock_timeout = '3s'"))
        worker.execute(text("SELECT 1 FROM jobs FOR UPDATE"))
        pending = pool.submit(a.delete, f"/api/scans/{scan}")
        time.sleep(0.5)
        assert not pending.done()  # waiting on the job's lock
        # The worker can still lock the scan: the delete has not taken it out of order.
        worker.execute(text("SELECT 1 FROM scans FOR UPDATE"))
        worker.execute(text(RUN_JOB))
        worker.execute(text("UPDATE scans SET status = 'running'"))
        tx.commit()
        assert pending.result(timeout=10).status_code == 409
    assert sql(app, "SELECT count(*) FROM scans")[0][0] == 1


def test_dpdp_purge_keeps_evidence_another_scan_still_links(
    app, app_db_url, tmp_path, monkeypatch, capsys
):
    a, b = sign_up(app, "a@example.test"), sign_up(app, "b@example.test")
    mine, theirs = submit(a).json()["id"], submit(b).json()["id"]
    shared, only_mine, link = "1" * 64, "2" * 64, "3" * 64
    add_evidence(app, mine, shared, "shared.png", "evidence/shared.png")
    add_evidence(app, theirs, shared, "shared.png", "evidence/shared.png")
    add_evidence(app, mine, only_mine, "mine.png", "evidence/mine.png")
    outside = tmp_path / "outside.txt"  # a symlink out of the root: only the link goes
    outside.write_text("not evidence")
    root = app.state.evidence_root
    (root / "evidence" / "link.png").symlink_to(outside)
    add_evidence(app, mine, link, "link.png", "evidence/link.png")

    a.delete(f"/api/scans/{mine}")
    monkeypatch.setenv("DPDP_DATABASE_URL", app_db_url)
    main(["purge", "--evidence-root", str(root)])
    assert "purged 2 unlinked evidence rows and 2 files" in capsys.readouterr().out

    assert {r[0] for r in sql(app, "SELECT sha256 FROM evidence")} == {shared}
    assert (root / "evidence/shared.png").exists()
    assert b.get(f"/api/scans/{theirs}/evidence/shared.png").status_code == 200
    assert not (root / "evidence/mine.png").exists()
    assert not (root / "evidence/link.png").is_symlink()
    assert outside.read_text() == "not evidence"
    purges = [r["detail"] for r in log(app, "purge")]
    assert purges == [{"scope": "scan"}, {"scope": "evidence", "rows": 2, "files": 2}]


def test_sec_audit_04_no_password_token_or_code_in_the_log(app):
    """T44: after sign-up, sign-in, a scan and sign-out, the whole log holds none of the
    secrets that passed through, nor the e-mail."""
    code = invite(app)
    c = client(app)
    r = c.post("/api/sign-up", json={"invite_code": code, "email": "a@example.test",
                                     "password": PASSWORD})  # fmt: skip
    assert r.status_code == 201
    secrets_seen = {PASSWORD, code, r.json()["csrf_token"], "a@example.test"}
    secrets_seen |= set(c.cookies.values())  # the sign-up's session
    c = client(app)  # sign in again from a fresh browser
    r = sign_in(c, "a@example.test")
    c.headers[CSRF_HEADER] = r.json()["csrf_token"]
    secrets_seen |= {r.json()["csrf_token"], *c.cookies.values()}
    assert submit(c).status_code == 201
    assert c.post("/api/sign-out").status_code == 200
    rows = sql(app, "SELECT row_to_json(a)::text FROM audit_log a WHERE id > :f",
               f=app.state.audit_from)  # fmt: skip
    text_of_log = " ".join(r[0] for r in rows)
    assert len(rows) >= 4
    for secret in secrets_seen:
        assert secret and secret not in text_of_log
        assert hashlib.sha256(secret.encode()).hexdigest() not in text_of_log


def _cite(app, scan, name):
    """A verdict of ``scan`` citing its evidence file ``name`` as proof."""
    sql(app, "INSERT INTO verdicts (scan_id, check_id, rule_version, ruleset_version,"
        " check_class, basis, verdict, scored, weight) VALUES (:s, 'R1', 1, 'v1', 'A',"
        " 'runtime', 'pass', true, 1)", s=scan)  # fmt: skip
    sql(app, "INSERT INTO verdict_evidence (verdict_id, scan_id, position, name)"
        " SELECT id, scan_id, 0, :n FROM verdicts WHERE scan_id = :s", s=scan, n=name)  # fmt: skip


def test_sec_evid_04_purge_older_than_drops_old_evidence_but_never_shared_or_running(
    app, app_db_url, monkeypatch, capsys
):
    """Task 4.9: --older-than unlinks old scans' evidence; the scans and verdicts stay."""
    a = sign_up(app, "a@example.test")
    old, new, running = (submit(a, f"https://{n}.test/").json()["id"]
                         for n in ("old", "new", "running"))  # fmt: skip
    shared, old_only, run_only = "4" * 64, "5" * 64, "6" * 64
    add_evidence(app, old, shared, "shared.png", "shared.png")
    add_evidence(app, new, shared, "shared.png", "shared.png")
    add_evidence(app, old, old_only, "old.png", "old.png")
    add_evidence(app, running, run_only, "run.png", "run.png")
    _cite(app, old, "old.png")  # proof rows must not block the unlink
    sql(app, "UPDATE scans SET status = 'done', finished_at = now() - interval '100 days'"
        " WHERE id IN (:o, :r)", o=old, r=running)  # fmt: skip
    sql(app, "UPDATE scans SET status = 'done', finished_at = now() WHERE id = :n", n=new)
    sql(app, RUN_JOB + " WHERE scan_id = :r", r=running)  # cancelled-but-running job
    sql(app, "UPDATE scans SET status = 'cancelled' WHERE id = :r", r=running)
    monkeypatch.setenv("DPDP_DATABASE_URL", app_db_url)
    root = app.state.evidence_root

    assert main(["purge", "--evidence-root", str(root), "--older-than", "90d",
                 "--dry-run"]) == 0  # fmt: skip
    assert "would purge 1 unlinked evidence rows and 1 files" in capsys.readouterr().out
    assert (root / "old.png").exists() and log(app, "purge") == []
    assert sql(app, "SELECT count(*) FROM scan_evidence")[0][0] == 4

    assert main(["purge", "--evidence-root", str(root), "--older-than", "90d"]) == 0
    out = capsys.readouterr().out
    assert "purged 1 unlinked evidence rows and 1 files" in out
    assert "evidence of 1 scans older than 90 days" in out
    assert not (root / "old.png").exists()
    assert (root / "shared.png").exists() and (root / "run.png").exists()
    links = {(str(s), n) for s, n in sql(app, "SELECT scan_id, name FROM scan_evidence")}
    assert links == {(new, "shared.png"), (running, "run.png")}
    assert sql(app, "SELECT count(*) FROM verdicts WHERE scan_id = :o", o=old)[0][0] == 1
    assert sql(app, "SELECT count(*) FROM verdict_evidence")[0][0] == 0
    assert sql(app, "SELECT count(*) FROM scans")[0][0] == 3
    (row,) = log(app, "purge")
    assert row["detail"] == {"scope": "evidence", "rows": 1, "files": 1,
                             "older_than_days": 90, "scans": 1}  # fmt: skip


def test_sec_evid_04_purge_older_than_skips_a_scan_someone_holds(app, app_db_url, monkeypatch):
    a = sign_up(app, "a@example.test")
    scan = submit(a).json()["id"]
    add_evidence(app, scan, "7" * 64, "x.png", "x.png")
    sql(app, "UPDATE scans SET status = 'done', finished_at = now() - interval '9 days'")
    monkeypatch.setenv("DPDP_DATABASE_URL", app_db_url)
    with app.state.engine.connect() as other:  # a worker or a delete holding the job
        tx = other.begin()
        other.execute(text("SELECT 1 FROM jobs FOR UPDATE"))
        main(["purge", "--evidence-root", str(app.state.evidence_root),
              "--older-than", "5d"])  # fmt: skip
        tx.rollback()
    assert sql(app, "SELECT count(*) FROM scan_evidence")[0][0] == 1
    assert main(["purge", "--older-than", "5days"]) == 2  # days only, e.g. 5d


def test_purge_counts_only_files_it_deleted(app, app_db_url, monkeypatch, capsys):
    a = sign_up(app, "a@example.test")
    scan = submit(a).json()["id"]
    add_evidence(app, scan, "8" * 64, "x.png", "stuck/x.png")
    add_evidence(app, scan, "9" * 64, "y.png", "y.png")
    a.delete(f"/api/scans/{scan}")
    monkeypatch.setenv("DPDP_DATABASE_URL", app_db_url)
    root = app.state.evidence_root
    assert main(["purge", "--evidence-root", str(root), "--dry-run"]) == 0
    assert "would purge 2 unlinked evidence rows and 2 files" in capsys.readouterr().out
    (root / "stuck").chmod(0o500)  # the file cannot be removed
    try:
        assert main(["purge", "--evidence-root", str(root)]) == 1
    finally:
        (root / "stuck").chmod(0o700)
    out, err = capsys.readouterr()
    assert "purged 2 unlinked evidence rows and 1 files" in out
    assert "could not delete stuck/x.png" in err
    assert [r["detail"] for r in log(app, "purge")][1:] == [
        {"scope": "evidence", "rows": 2, "files": 2},
        {"scope": "evidence", "files_failed": ["stuck/x.png"]},
    ]
