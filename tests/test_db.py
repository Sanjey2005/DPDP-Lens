"""Task 2.1: the migrations run up and down cleanly, and the schema's guards hold."""

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from dpdp_lens import db

TABLES = {
    "users", "invite_codes", "scans", "pages", "evidence", "scan_evidence",
    "verdicts", "verdict_evidence", "jobs", "audit_log", "study_verdicts",
    "sessions", "sign_in_failures",
}  # fmt: skip


def tables(url):
    with create_engine(url).connect() as c:
        rows = c.execute(
            text(
                "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
            )
        )
        return {r[0] for r in rows} - {"alembic_version"}


def test_migrations_up_down_up(postgres_url):
    db.downgrade(postgres_url)
    assert tables(postgres_url) == set()
    db.upgrade(postgres_url)
    assert tables(postgres_url) == TABLES
    db.downgrade(postgres_url)
    assert tables(postgres_url) == set()
    db.upgrade(postgres_url)
    assert tables(postgres_url) == TABLES


SHA = "a" * 64


@pytest.fixture
def conn(postgres_url):
    db.upgrade(postgres_url)
    with create_engine(postgres_url).connect() as c:
        tx = c.begin()
        yield c
        tx.rollback()


def run(conn, sql, **params):
    return conn.execute(text(sql), params)


def refused(conn, sql, error=IntegrityError, **params):
    """The statement fails, now or at commit (deferred keys are checked at once here)."""
    sp = conn.begin_nested()
    with pytest.raises(error):
        run(conn, sql, **params)
        run(conn, "SET CONSTRAINTS ALL IMMEDIATE")
    sp.rollback()
    run(conn, "SET CONSTRAINTS ALL DEFERRED")  # back to the declared default


def scan(conn, email):
    user = run(conn, "INSERT INTO users (email, password_hash) VALUES (:e, 'h') RETURNING id",
               e=email).scalar()  # fmt: skip
    return run(conn, "INSERT INTO scans (user_id, target_url) VALUES (:u, 'https://a.test/')"
               " RETURNING id", u=user).scalar()  # fmt: skip


def test_schema_guards(conn):
    a = scan(conn, "Ana@example.test")
    b = scan(conn, "bo@example.test")
    refused(
        conn,
        "INSERT INTO users (email, password_hash) VALUES ('ana@EXAMPLE.test', 'h')",
    )

    run(conn, "INSERT INTO evidence (sha256, size_bytes, media_type, path)"
        " VALUES (:s, 1, 'text/plain', 'evidence/x.txt')", s=SHA)  # fmt: skip
    for bad in ("../x", "/etc/passwd", "a/../../x"):
        refused(conn, "INSERT INTO evidence (sha256, size_bytes, media_type, path)"
                " VALUES (:s, 1, 'text/plain', :p)", s="b" * 64, p=bad)  # fmt: skip
    refused(conn, "INSERT INTO evidence (sha256, size_bytes, media_type, path)"
            " VALUES ('NOTAHASH', 1, 'text/plain', 'y')")  # fmt: skip

    run(conn, "INSERT INTO scan_evidence (scan_id, name, sha256) VALUES (:a, 'x.txt', :s)",
        a=a, s=SHA)  # fmt: skip
    v = run(conn, "INSERT INTO verdicts (scan_id, check_id, rule_version, ruleset_version,"
            " check_class, basis, verdict, scored, weight) VALUES (:a, 'N1', 1, '0.3.0', 'A',"
            " 'runtime', 'fail', true, 1) RETURNING id", a=a).scalar()  # fmt: skip
    run(conn, "INSERT INTO scan_evidence (scan_id, name, sha256) VALUES (:b, 'y.txt', :s)",
        b=b, s=SHA)  # fmt: skip
    ev = ("INSERT INTO verdict_evidence (verdict_id, scan_id, position, name)"
          " VALUES (:v, :s, :p, :n)")  # fmt: skip
    run(conn, ev, v=v, s=a, p=0, n="x.txt")
    for s in (a, b):  # scan B's file cannot be cited by scan A's verdict, either way
        refused(conn, ev, v=v, s=s, p=1, n="y.txt")
    refused(conn, "INSERT INTO verdicts (scan_id, check_id, rule_version, ruleset_version,"
            " check_class, basis, verdict, scored, weight) VALUES (:a, 'N2', 1, '0.3.0', 'A',"
            " 'runtime', 'maybe', true, 1)", a=a)  # fmt: skip

    refused(conn, "INSERT INTO jobs (scan_id, site_host, status) VALUES (:a, 'a.test',"
            " 'running')", a=a)  # running without a lock holder  # fmt: skip
    run(conn, "INSERT INTO jobs (scan_id, site_host) VALUES (:a, 'a.test')", a=a)

    run(conn, "INSERT INTO audit_log (action) VALUES ('sign-in')")
    refused(conn, "UPDATE audit_log SET action = 'x'", ProgrammingError)
    refused(conn, "DELETE FROM audit_log", ProgrammingError)


def page(conn, scan_id):
    return run(
        conn,
        "INSERT INTO pages (scan_id, position, url, kind) VALUES (:s, 1, 'https://a.test/',"
        " 'home') RETURNING id",
        s=scan_id,
    ).scalar()


def test_page_and_proof_links(conn):
    a = scan(conn, "a@example.test")
    b = scan(conn, "b@example.test")
    run(conn, "INSERT INTO evidence (sha256, size_bytes, media_type, path)"
        " VALUES (:s, 1, 'text/plain', 'evidence/x.txt')", s=SHA)  # fmt: skip
    link = "INSERT INTO scan_evidence (scan_id, name, sha256, page_id) VALUES (:s, :n, :h, :p)"
    refused(conn, link, s=a, n="x.txt", h=SHA, p=page(conn, b))  # another scan's page
    run(conn, link, s=a, n="x.txt", h=SHA, p=page(conn, a))
    refused(conn, "INSERT INTO pages (scan_id, position, url, kind)"
            " VALUES (:s, 9, 'https://a.test/9', 'home')", s=a)  # over 8 pages  # fmt: skip

    v = run(conn, "INSERT INTO verdicts (scan_id, check_id, rule_version, ruleset_version,"
            " check_class, basis, verdict, scored, weight) VALUES (:a, 'N1', 1, '0.3.0', 'A',"
            " 'runtime', 'fail', true, 1) RETURNING id", a=a).scalar()  # fmt: skip
    run(conn, "INSERT INTO verdict_evidence (verdict_id, scan_id, position, name)"
        " VALUES (:v, :s, 0, 'x.txt')", v=v, s=a)  # fmt: skip
    # Proof cannot be unlinked on its own, and the page going only clears page_id.
    refused(conn, "DELETE FROM scan_evidence WHERE scan_id = :s", s=a)
    run(conn, "DELETE FROM pages WHERE scan_id = :s", s=a)
    assert (
        run(conn, "SELECT page_id FROM scan_evidence WHERE scan_id = :s", s=a).scalar()
        is None
    )

    # Only finished study scans reach the aggregates.
    assert run(conn, "SELECT count(*) FROM study_verdicts").scalar() == 0
    run(conn, "UPDATE scans SET kind = 'study', status = 'done' WHERE id = :s", s=a)
    assert run(conn, "SELECT count(*) FROM study_verdicts").scalar() == 1

    # Deleting the whole scan takes its verdicts, proof and links with it.
    run(conn, "DELETE FROM scans WHERE id = :s", s=a)
    run(conn, "SET CONSTRAINTS ALL IMMEDIATE")  # the commit-time check passes
    for t in ("verdicts", "verdict_evidence", "scan_evidence"):
        assert (
            run(conn, f"SELECT count(*) FROM {t} WHERE scan_id = :s", s=a).scalar() == 0
        )


def test_jobs_one_running_per_site(conn):
    job = ("INSERT INTO jobs (scan_id, site_host, status, locked_by, locked_at)"
           " VALUES (:s, 'a.test', :st, 'w1', now())")  # fmt: skip
    run(conn, job, s=scan(conn, "a@example.test"), st="running")
    refused(
        conn, job, s=scan(conn, "b@example.test"), st="running"
    )  # same site, same time
    run(conn, "INSERT INTO jobs (scan_id, site_host, status) VALUES (:s, 'a.test',"
        " 'cancelled')", s=scan(conn, "c@example.test"))  # fmt: skip
    refused(conn, "INSERT INTO jobs (scan_id, site_host, time_limit_seconds)"
            " VALUES (:s, 'b.test', 301)", s=scan(conn, "d@example.test"))  # fmt: skip
