"""Task 2.1: the migrations run up and down cleanly, and the schema's guards hold."""

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from dpdp_lens import db

TABLES = {
    "users", "invite_codes", "scans", "pages", "evidence", "scan_evidence",
    "verdicts", "verdict_evidence", "jobs", "audit_log",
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
    sp = conn.begin_nested()
    with pytest.raises(error):
        run(conn, sql, **params)
    sp.rollback()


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
