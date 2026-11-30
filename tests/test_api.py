"""Task 2.3: the API. Isolation, aggregates, scan limit, sign-in limits, CSRF, deny list.

Every test runs against a throwaway database (``postgres_url``) and FastAPI's test
client; nothing here touches a real website.
"""

import hashlib

import pytest
from conftest import as_owner
from fastapi.testclient import TestClient
from sqlalchemy import text

from dpdp_lens import denylist
from dpdp_lens.api import create_app
from dpdp_lens.api.auth import CSRF_HEADER, PRE_COOKIE, SESSION_COOKIE, create_invite
from dpdp_lens.cli import main

PASSWORD = "correct horse battery"
SHA = "c" * 64


@pytest.fixture
def app(postgres_url, app_db_url, tmp_path, monkeypatch):
    monkeypatch.setenv("DPDP_DENY_LIST", str(tmp_path / "deny-list.txt"))  # empty
    app = create_app(app_db_url, evidence_root=str(tmp_path / "evidence"))
    as_owner(postgres_url, "TRUNCATE users, evidence, sign_in_failures RESTART IDENTITY CASCADE")
    yield app
    app.state.engine.dispose()


def sql(app, statement, **params):
    with app.state.engine.begin() as c:
        result = c.execute(text(statement), params)
        return result.all() if result.returns_rows else None


def client(app, address="203.0.113.1"):
    c = TestClient(app, base_url="https://testserver", client=(address, 50000))
    c.headers[CSRF_HEADER] = c.get("/api/session").json()["csrf_token"]
    return c


def invite(app):
    with app.state.engine.begin() as c:
        return create_invite(c)[0]


def sign_up(app, email, address="203.0.113.1"):
    c = client(app, address)
    r = c.post("/api/sign-up", json={"invite_code": invite(app), "email": email,
                                     "password": PASSWORD})  # fmt: skip
    assert r.status_code == 201, r.text
    c.headers[CSRF_HEADER] = r.json()["csrf_token"]
    return c


def sign_in(c, email, password=PASSWORD):
    return c.post("/api/sign-in", json={"email": email, "password": password})


def submit(c, url="https://a.test/"):
    return c.post("/api/scans", json={"url": url})


# --- per-user isolation ---


def test_sec_iso_01_and_02_user_b_cannot_read_or_list_user_a_scans(app):
    a, b = sign_up(app, "a@example.test"), sign_up(app, "b@example.test")
    scan = submit(a).json()["id"]
    root = app.state.evidence_root
    (root / "evidence").mkdir(parents=True)
    (root / "evidence" / f"{SHA}.png").write_bytes(b"png bytes")
    sql(app, "INSERT INTO evidence (sha256, size_bytes, media_type, path)"
        " VALUES (:h, 9, 'image/png', :p)", h=SHA, p=f"evidence/{SHA}.png")  # fmt: skip
    sql(app, "INSERT INTO scan_evidence (scan_id, name, sha256) VALUES (:s, 'shot.png', :h)",
        s=scan, h=SHA)  # fmt: skip
    sql(app, """UPDATE scans SET status = 'done', report = '{"score": 0.5}' WHERE id = :s""",
        s=scan)  # fmt: skip
    urls = [f"/api/scans/{scan}", f"/api/scans/{scan}/report",
            f"/api/scans/{scan}/evidence/shot.png"]  # fmt: skip

    assert [x["id"] for x in a.get("/api/scans").json()] == [scan]
    assert all(a.get(u).status_code == 200 for u in urls)
    assert a.get(urls[1]).json() == {"score": 0.5}
    shot = a.get(urls[2])
    assert shot.content == b"png bytes"
    assert shot.headers["x-content-type-options"] == "nosniff"
    assert "sandbox" in shot.headers["content-security-policy"]
    assert shot.headers["content-disposition"].startswith("attachment")

    assert b.get("/api/scans").json() == []
    assert [b.get(u).status_code for u in urls] == [404, 404, 404]  # not 403
    assert (
        b.get(urls[0]).json()
        == b.get("/api/scans/00000000-0000-0000-0000-000000000000").json()
    )  # the same answer as a scan that does not exist
    signed_out = TestClient(app, base_url="https://testserver")
    assert [signed_out.get(u).status_code for u in urls] == [401, 401, 401]


def test_sec_evid_01_evidence_never_leaves_the_evidence_root(app, tmp_path):
    a = sign_up(app, "a@example.test")
    scan = submit(a).json()["id"]
    secret = tmp_path / "outside.txt"
    secret.write_text("not evidence")
    root = app.state.evidence_root
    root.mkdir(parents=True)
    (root / "link.txt").symlink_to(secret)
    sql(app, "INSERT INTO evidence (sha256, size_bytes, media_type, path)"
        " VALUES (:h, 1, 'text/plain', 'link.txt')", h=SHA)  # fmt: skip
    sql(app, "INSERT INTO scan_evidence (scan_id, name, sha256) VALUES (:s, 'x.txt', :h)",
        s=scan, h=SHA)  # fmt: skip
    assert a.get(f"/api/scans/{scan}/evidence/x.txt").status_code == 404
    assert a.get(f"/api/scans/{scan}/evidence/../../outside.txt").status_code in (
        404,
        422,
    )


def test_sec_xss_04_saved_pages_are_served_as_downloads_not_html(app):
    a = sign_up(app, "a@example.test")
    scan = submit(a).json()["id"]
    root = app.state.evidence_root
    root.mkdir(parents=True)
    (root / "page.html").write_text("<script>alert(1)</script>")
    sql(app, "INSERT INTO evidence (sha256, size_bytes, media_type, path)"
        " VALUES (:h, 1, 'text/html', 'page.html')", h=SHA)  # fmt: skip
    sql(app, "INSERT INTO scan_evidence (scan_id, name, sha256) VALUES (:s, 'p.html', :h)",
        s=scan, h=SHA)  # fmt: skip
    r = a.get(f"/api/scans/{scan}/evidence/p.html")
    # Its source as text, a download named .txt, sandboxed, never framed (4.8 review).
    assert r.headers["content-type"] == "text/plain; charset=utf-8"
    assert r.headers["content-disposition"] == 'attachment; filename="p.html.txt"'
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "sandbox" in r.headers["content-security-policy"]
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]


# --- aggregates ---


def test_sec_iso_03_aggregates_contain_nothing_from_a_private_scan(app):
    a = sign_up(app, "a@example.test")
    private = submit(a).json()["id"]
    # 5 study scans: the minimum group size for a figure (task 3.4).
    study = sql(app, "INSERT INTO scans (user_id, kind, target_url, status) SELECT id,"
                " 'study', 'https://s' || n || '.test/', 'done' FROM users,"
                " generate_series(1, 5) n RETURNING id")  # fmt: skip
    verdict = ("INSERT INTO verdicts (scan_id, check_id, rule_version, ruleset_version,"
               " check_class, basis, verdict, scored, weight) VALUES (:s, :c, 1, '0.3.0',"
               " 'A', 'runtime', :v, true, 1)")  # fmt: skip
    sql(app, "UPDATE scans SET status = 'done' WHERE id = :s", s=private)
    sql(app, verdict, s=private, c="PRIVATE-ONLY", v="fail")
    sql(app, verdict, s=private, c="N1", v="fail")
    for (s,) in study:
        sql(app, verdict, s=s, c="N1", v="pass")
    sql(app, verdict, s=study[0][0], c="N2", v="fail")  # one scan: under 5, withheld
    assert a.get("/api/aggregates").json() == {
        "study_sites": 5,
        "min_group": 5,
        "checks": {
            "N1": {"pass": 5, "fail": 0, "not applicable": 0, "cannot determine": 0}
        },
        "suppressed": ["N2"],
    }


# --- daily scan limit ---


def test_sec_queue_01_and_sec_abuse_01_a_user_over_the_daily_limit_is_refused(app):
    a = sign_up(app, "a@example.test")
    assert sql(app, "SELECT daily_scan_limit FROM users")[0][0] == 10
    for _ in range(10):
        assert submit(a, "https://Shop.Example.TEST./x").status_code == 201
    r = submit(a)
    assert r.status_code == 429 and "limit" in r.json()["detail"]
    assert sql(app, "SELECT count(*) FROM scans")[0][0] == 10
    # site_host is the registrable domain (the worker's rule): shop.example.test and
    # example.test are one site for the one-scan-per-site limit.
    assert {h for (h,) in sql(app, "SELECT site_host FROM jobs")} == {"example.test"}
    assert {k for (k,) in sql(app, "SELECT kind FROM scans")} == {"private"}

    # The day is the calendar day in India: yesterday's scans there do not count.
    sql(app, "UPDATE scans SET created_at = date_trunc('day', now() AT TIME ZONE"
        " 'Asia/Kolkata') AT TIME ZONE 'Asia/Kolkata' - interval '1 second'")  # fmt: skip
    assert submit(a).status_code == 201


def test_the_daily_limit_comes_before_the_dns_question(app, monkeypatch):
    """Task 2.6 review: a user over the limit cannot make the API ask DNS."""
    asked = []
    monkeypatch.setattr(
        "dpdp_lens.collect.urlcheck.resolve",
        lambda host: asked.append(host) or ["100.0.0.1"],
    )
    a = sign_up(app, "a@example.test")
    assert submit(a, "https://first.test/").status_code == 201
    sql(app, "UPDATE users SET daily_scan_limit = 1")
    assert submit(a, "https://second.test/").status_code == 429
    assert asked == ["first.test"]


def test_sec_ssrf_09_scan_url_basic_checks(app):
    a = sign_up(app, "a@example.test")
    for bad in (
        "ftp://a.test/",
        "javascript:alert(1)",
        "https://",
        "a.test",
        "http://[::1",
        # Parsed differently by Python and Chromium, so refused outright.
        "http://example.com\\@other.org/",
        "http://exa%6dple.com/",
        "http://example.com%2e/",
        "http://exa mple.com/",
        "http://example.com\t/",
        "http://exam\x00ple.com/",
        "http://a.test:99999/",
    ):
        assert submit(a, bad).status_code == 400, bad
    assert sql(app, "SELECT count(*) FROM scans")[0][0] == 0


def test_the_canonical_url_and_host_are_stored_and_checked(app, tmp_path):
    a = sign_up(app, "a@example.test")
    url = "https://user:pw@Shop.Example.TEST.:443/x?q=1#frag"
    assert submit(a, url).status_code == 201
    assert sql(app, "SELECT s.target_url, j.site_host FROM scans s JOIN jobs j"
               " ON j.scan_id = s.id") == [("https://shop.example.test/x?q=1",
                                            "example.test")]  # fmt: skip
    assert submit(a, "http://bücher.test").status_code == 201
    assert ("http://xn--bcher-kva.test/",) in sql(app, "SELECT target_url FROM scans")
    (tmp_path / "deny-list.txt").write_text("xn--bcher-kva.test\n")
    assert submit(a, "http://WWW.Bücher.test./").status_code == 403


# --- sign-in limits ---


def age(app, seconds):
    """Move every recorded failure back in time, as if that long had passed."""
    sql(
        app,
        "UPDATE sign_in_failures SET at = at - make_interval(secs => :s)",
        s=seconds,
    )


def test_sec_auth_03_failed_sign_ins_are_slowed_then_refused_for_15_minutes(app):
    sign_up(app, "a@example.test")
    c = client(app, "198.51.100.7")
    for _ in range(5):
        assert sign_in(c, "a@example.test", "wrong").status_code == 401
    slowed = sign_in(c, "a@example.test", PASSWORD)  # even the right password waits
    assert slowed.status_code == 429 and slowed.headers["retry-after"] == "1"
    for n in range(6, 11):  # each gap is respected, so each attempt is checked
        age(app, 60)
        assert sign_in(c, "a@example.test", "wrong").status_code == 401, n
        if n < 10:
            assert sign_in(c, "a@example.test", "wrong").status_code == 429
    refused = sign_in(c, "a@example.test", PASSWORD)
    assert refused.status_code == 429 and int(refused.headers["retry-after"]) > 890
    age(app, 14 * 60)
    assert sign_in(c, "a@example.test", PASSWORD).status_code == 429
    age(app, 61)
    assert sign_in(c, "a@example.test", PASSWORD).status_code == 200


def test_sec_auth_03_one_address_trying_many_accounts_is_refused(app):
    sign_up(app, "a@example.test")
    c = client(app, "198.51.100.8")
    for n in range(10):
        if n >= 5:
            age(app, 60)
        assert sign_in(c, f"guess{n}@example.test", "wrong").status_code == 401
    assert sign_in(c, "a@example.test", PASSWORD).status_code == 429
    other = client(app, "198.51.100.9")  # the account itself is not locked
    assert sign_in(other, "a@example.test", PASSWORD).status_code == 200


def test_sign_in_never_reveals_whether_an_email_exists(app):
    sign_up(app, "a@example.test")
    c = client(app)
    known = sign_in(c, "a@example.test", "wrong")
    unknown = sign_in(c, "nobody@example.test", "wrong")
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())
    stored = {h for (h,) in sql(app, "SELECT email_hash FROM sign_in_failures")}
    assert stored == {hashlib.sha256(b"nobody@example.test").hexdigest(),
                      hashlib.sha256(b"a@example.test").hexdigest()}  # fmt: skip


# --- sign-up, passwords, sessions ---


def test_sec_auth_01_and_02_sign_up_needs_a_valid_single_use_invite(app):
    code = invite(app)
    c = client(app)
    body = {"invite_code": code, "email": "Ana@example.test", "password": PASSWORD}
    assert (
        c.post("/api/sign-up", json={**body, "invite_code": "made-up"}).status_code
        == 400
    )
    assert c.post("/api/sign-up", json=body).status_code == 201
    again = client(app).post("/api/sign-up", json={**body, "email": "bo@example.test"})
    assert again.status_code == 400  # used
    taken_code = invite(app)
    taken = client(app).post("/api/sign-up", json={**body, "invite_code": taken_code,
                                                   "email": "ana@EXAMPLE.test"})  # fmt: skip
    assert (taken.status_code, taken.json()) == (again.status_code, again.json())
    # That code is now spent: one invite cannot be used to test e-mail after e-mail.
    spent = client(app).post("/api/sign-up", json={**body, "invite_code": taken_code,
                                                   "email": "new@example.test"})  # fmt: skip
    assert spent.status_code == 400
    old = invite(app)
    sql(app, "UPDATE invite_codes SET created_at = now() - interval '15 days',"
        " expires_at = now() - interval '1 day' WHERE code_hash = :h",
        h=hashlib.sha256(old.encode()).hexdigest())  # fmt: skip
    r = client(app).post("/api/sign-up", json={**body, "invite_code": old,
                                               "email": "cy@example.test"})  # fmt: skip
    assert r.status_code == 400  # expired
    assert client(app).post(
        "/api/sign-up", json={**body, "invite_code": invite(app), "password": "short"}
    ).status_code == 422  # fmt: skip

    (stored,) = sql(app, "SELECT password_hash FROM users")[0]
    assert stored.startswith("scrypt$") and PASSWORD not in stored
    assert (
        sql(app, "SELECT count(*) FROM invite_codes WHERE code_hash = :c", c=code)[0][0]
        == 0
    )


def test_sec_auth_04_session_cookie_is_hashed_flagged_and_ends_at_sign_out(app):
    c = client(app)
    r = c.post("/api/sign-up", json={"invite_code": invite(app), "email": "a@example.test",
                                     "password": PASSWORD})  # fmt: skip
    cookie = r.headers["set-cookie"]
    assert cookie.startswith(f"{SESSION_COOKIE}=")
    assert all(f in cookie for f in ("HttpOnly", "Secure", "SameSite=lax", "Path=/"))
    token = c.cookies[SESSION_COOKIE]
    (stored,) = sql(app, "SELECT token_hash FROM sessions")[0]
    assert stored == hashlib.sha256(token.encode()).hexdigest() != token
    assert PRE_COOKIE not in c.cookies  # the pre-session seed is dropped at sign-in

    c.headers[CSRF_HEADER] = r.json()["csrf_token"]
    assert c.get("/api/session").json()["email"] == "a@example.test"
    assert c.post("/api/sign-out").status_code == 200
    assert sql(app, "SELECT count(*) FROM sessions")[0][0] == 0
    old = TestClient(
        app, base_url="https://testserver", cookies={SESSION_COOKIE: token}
    )
    assert old.get("/api/scans").status_code == 401  # the old cookie no longer works


def test_disabled_or_expired_sessions_stop_working(app):
    a = sign_up(app, "a@example.test")
    sql(app, "UPDATE users SET disabled = true")
    assert a.get("/api/scans").status_code == 401
    assert sign_in(client(app), "a@example.test").status_code == 401
    sql(app, "UPDATE users SET disabled = false")
    sql(app, "UPDATE sessions SET created_at = now() - interval '2 days',"
        " expires_at = now() - interval '1 day'")  # fmt: skip
    assert a.get("/api/scans").status_code == 401


# --- anti-forgery (CSRF) ---


def test_sec_auth_04_a_forged_request_is_refused(app):
    a = sign_up(app, "a@example.test")
    b = sign_up(app, "b@example.test")
    token = a.headers.pop(CSRF_HEADER)
    # What another site can make the browser send: the cookie, but not the token.
    assert submit(a).status_code == 403
    assert a.post("/api/scans", data={"url": "https://a.test/"}).status_code == 403
    assert a.post("/api/sign-out").status_code == 403
    assert a.post("/api/scans", json={"url": "https://a.test/"},
                  headers={CSRF_HEADER: "0" * 64}).status_code == 403  # fmt: skip
    assert a.post("/api/scans", json={"url": "https://a.test/"},
                  headers={CSRF_HEADER: b.headers[CSRF_HEADER]}).status_code == 403  # fmt: skip
    assert sql(app, "SELECT count(*) FROM scans")[0][0] == 0
    assert a.get("/api/scans").status_code == 200  # reading needs no token

    # The real token works in the header or as a form field (for Phase 3 pages).
    assert a.post("/api/scans", json={"url": "https://a.test/"},
                  headers={CSRF_HEADER: token}).status_code == 201  # fmt: skip
    assert a.post("/api/sign-out", data={"csrf_token": token}).status_code == 200

    # Sign-in and sign-up need the pre-session token too (no forged sign-in).
    fresh = TestClient(app, base_url="https://testserver")
    assert sign_in(fresh, "a@example.test").status_code == 403


def test_with_a_session_only_the_session_token_counts(app):
    a = sign_up(app, "a@example.test")
    pre = TestClient(app, base_url="https://testserver")
    pre_token = pre.get("/api/session").json()["csrf_token"]
    both = TestClient(app, base_url="https://testserver", cookies={
        SESSION_COOKIE: a.cookies[SESSION_COOKIE], PRE_COOKIE: pre.cookies[PRE_COOKIE]})  # fmt: skip
    assert both.post("/api/scans", json={"url": "https://a.test/"},
                     headers={CSRF_HEADER: pre_token}).status_code == 403  # fmt: skip
    assert both.post("/api/scans", json={"url": "https://a.test/"},
                     headers={CSRF_HEADER: a.headers[CSRF_HEADER]}).status_code == 201  # fmt: skip


# --- deny list ---


def test_deny_list_file_rules(tmp_path):
    f = tmp_path / "deny.txt"
    f.write_text(
        "# sites that asked not to be scanned\n\nBlocked.TEST.  # note\nxn--bcher-kva.test\n"
    )
    domains = denylist.load(f)
    assert domains == {"blocked.test", "xn--bcher-kva.test"}
    assert denylist.denied("www.blocked.test", domains)
    assert denylist.denied("BLOCKED.test.", domains)
    assert denylist.denied("bücher.test", domains)
    assert not denylist.denied("notblocked.test", domains)
    assert denylist.load(tmp_path / "missing.txt") == frozenset()


def test_sec_scan_10_a_denied_site_is_refused_at_the_api(app, tmp_path):
    (tmp_path / "deny-list.txt").write_text("blocked.test\n")
    a = sign_up(app, "a@example.test")
    r = submit(a, "https://WWW.Blocked.test./page")
    assert r.status_code == 403 and "asked not to be scanned" in r.json()["detail"]
    assert sql(app, "SELECT count(*) FROM scans")[0][0] == 0
    assert submit(a, "https://notblocked.test/").status_code == 201


# --- command line ---


def test_invite_create_prints_a_code_and_stores_only_its_hash(app, app_db_url,
                                                              monkeypatch, capsys):  # fmt: skip
    monkeypatch.setenv("DPDP_DATABASE_URL", app_db_url)
    main(["invite", "create"])
    code = capsys.readouterr().out.split("invite code: ")[1].split()[0]
    (stored,) = sql(app, "SELECT code_hash FROM invite_codes")[0]
    assert stored == hashlib.sha256(code.encode()).hexdigest()
    c = client(app)
    r = c.post("/api/sign-up", json={"invite_code": code, "email": "a@example.test",
                                     "password": PASSWORD})  # fmt: skip
    assert r.status_code == 201


# --- task 4.8: rows that had no test of their own ---


def test_sec_queue_02_one_url_per_job_and_a_length_limit(app):
    a = sign_up(app, "a@example.test")
    long = "https://a.test/" + "x" * 2000  # over the 2000-character limit
    assert submit(a, long).status_code == 422
    assert a.post("/api/scans", json={"url": ["https://a.test/", "https://b.test/"]}
                  ).status_code == 422  # fmt: skip
    assert submit(a, "https://a.test/" + "x" * 1900).status_code == 201
    assert sql(app, "SELECT count(*) FROM jobs")[0][0] == 1
    # The other bound on a job, 8 pages and 300 s, is held by the database too.
    assert sql(app, "SELECT time_limit_seconds FROM jobs")[0][0] == 300


def test_sec_abuse_03_scanning_needs_a_session(app):
    c = client(app)  # anonymous, though with a valid anti-forgery token
    assert submit(c).status_code == 401
    scan = "00000000-0000-0000-0000-000000000001"
    for url in ("/api/scans", f"/api/scans/{scan}", f"/api/scans/{scan}/report",
                f"/api/scans/{scan}/evidence/x.png"):  # fmt: skip
        assert c.get(url).status_code == 401, url
    assert c.delete(f"/api/scans/{scan}").status_code == 401
    assert sql(app, "SELECT count(*) FROM scans")[0][0] == 0
