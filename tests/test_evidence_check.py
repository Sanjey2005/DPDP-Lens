"""Task 4.9: the evidence check finds planted cookie values and personal data.

Fake evidence only (every value below is made up); the one real scan is of a fake site.
"""

import json

import pytest
from sqlalchemy import create_engine, text

from dpdp_lens import db
from dpdp_lens.cli import main
from dpdp_lens.evidence_check import check_files

AADHAAR = "2345 6789 0124"  # made up; passes the Verhoeff check digit
NOT_AADHAAR = "2345 6789 0125"  # same shape, wrong check digit
COOKIE = {"name": "sid", "domain": "a.test", "path": "/", "secure": True}


def write(root, name, data):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data), "utf-8")


def kinds(root):
    found, _, _ = check_files(root)
    return {(f.where, f.field, f.kind) for f in found}


def test_clean_records_and_published_contacts_pass(tmp_path):
    write(tmp_path, "runtime.json", {"visits": [{"snapshots": [{"cookies": [COOKIE]}],
          "requests": [{"url": "https://cdn.test/img/logo@2x.png"},
                       {"url": "https://cdn.test/npm/lib@5.3.2/x.js"}]}]})  # fmt: skip
    write(tmp_path, "facts.json", {"page": {"data_contacts": [
        {"page_url": "https://a.test/contact",
         "quotes": ["Grievance officer: dpo@a.test, +91 98765 43210"]}]}})  # fmt: skip
    write(tmp_path, "evidence/page.html",
          "<p>Write to help@a.test or call 098765 43210. Company PAN AAACA1234C."
          f" Ref {NOT_AADHAAR}.</p>")  # fmt: skip
    (tmp_path / "evidence/shot.png").write_bytes(b"\x89PNG not read")
    found, read, skipped = check_files(tmp_path)
    assert found == [] and (read, skipped) == (3, 1)


def test_sec_evid_03_planted_values_are_found_and_never_printed(tmp_path, monkeypatch, capsys):
    write(tmp_path, "runtime.json", {"visits": [{
        "snapshots": [{"cookies": [COOKIE | {"value": "s3cr3t-session"}]}],
        "requests": [{"url": "https://t.test/u/ana.k@mail.test/pixel",
                      "headers": {"Set-Cookie": "sid=s3cr3t-session"}}],
        "detail": "timeout calling 9876543210"}]})  # fmt: skip
    write(tmp_path, "consent.json", {"cookies": [{"name": "x", "value": "1"}]})
    write(tmp_path, "evidence/page.html", f"<p>Aadhaar {AADHAAR}</p>")
    write(tmp_path, "evidence/page.txt", "PAN ABCPK1234Q of the account holder")
    write(tmp_path, "broken.json", "{not json, mail ana@mail.test")
    write(tmp_path, "blocked.jsonl", '{"reason": "deny-list"}\n'
          '{"reason": "private-address", "note": "for ana@mail.test"}\n')  # fmt: skip
    write(tmp_path, "notes.log", "called 9876543210")  # any other text file is read
    assert kinds(tmp_path) == {
        ("runtime.json", ".visits[].snapshots[].cookies[]", "cookie-value"),
        ("runtime.json", ".visits[].requests[].headers.Set-Cookie", "cookie-header"),
        ("runtime.json", ".visits[].requests[].url", "email"),
        ("runtime.json", ".visits[].detail", "phone"),
        ("consent.json", ".cookies[]", "cookie-value"),
        ("evidence/page.html", "", "aadhaar"),
        ("evidence/page.txt", "", "pan"),
        ("broken.json", "", "email"),
        ("blocked.jsonl", ".note", "email"),
        ("notes.log", "", "phone"),
    }
    monkeypatch.delenv("DPDP_DATABASE_URL", raising=False)
    assert main(["check-evidence", "--evidence-root", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "failing: 10 places" in out and "not checked" in out
    for value in ("s3cr3t", "ana.k", "9876543210", "6789", "ABCPK"):
        assert value not in out


@pytest.fixture
def dburl(postgres_url, app_db_url, monkeypatch):
    db.upgrade(postgres_url)
    engine = create_engine(postgres_url)
    with engine.begin() as c:
        c.execute(text("TRUNCATE users, evidence CASCADE"))
    monkeypatch.setenv("DPDP_DATABASE_URL", app_db_url)  # the check runs as the app
    yield engine
    engine.dispose()


def test_database_rows_are_checked_but_not_the_accounts(dburl, tmp_path, capsys):
    with dburl.begin() as c:
        user = c.execute(text("INSERT INTO users (email, password_hash) VALUES"
                              " ('owner@mail.test', 'x') RETURNING id")).scalar()  # fmt: skip
        c.execute(text("INSERT INTO scans (user_id, target_url, status, failure_reason)"
                       " VALUES (:u, 'https://a.test/', 'failed', 'stopped')"),
                  {"u": user})  # fmt: skip
    assert main(["check-evidence", "--evidence-root", str(tmp_path)]) == 0
    assert "database: " in capsys.readouterr().out
    with dburl.begin() as c:  # an e-mail where only reasons belong
        c.execute(text("UPDATE scans SET failure_reason = 'refused ana@mail.test'"))
    assert main(["check-evidence", "--evidence-root", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "table scans id=" in out and ".failure_reason: email" in out
    assert "ana@" not in out and "owner@" not in out


def test_sec_evid_03_a_real_scan_of_a_fake_site_is_clean(fake_web, tmp_path):
    """Our own collector's output must pass: no false alarm on what it stores."""
    from test_collector import options
    from test_fakesites import home

    from dpdp_lens.collect.consent import scan_site

    scan_site(home("compliant"), tmp_path, pages=True, **options(fake_web))
    found, read, _ = check_files(tmp_path)
    assert read > 3 and found == []
