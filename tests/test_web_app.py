"""Task 3.1: the web pages. Sign in, sign up, submit a URL, progress, report, my scans.

Most tests use FastAPI's test client on a throwaway database (``postgres_url``). The
end-to-end test runs the app with uvicorn, a real worker and a real browser on the fake
sites (tests/fakesites); no test touches a real website.
"""

import json
import re
import socket
import threading
import time
from uuid import uuid4

import pytest
from conftest import as_owner
from fakesites.server import FakeWeb
from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright
from sqlalchemy import text
from test_report_page import ALLOWED_TAGS, HOSTILE_PATHS, PAYLOADS, Page, check, report
from test_worker import FAST, real_worker_options

from dpdp_lens.api import create_app
from dpdp_lens.api.auth import create_invite
from dpdp_lens.worker import Worker

PASSWORD = "correct horse battery"
TOKEN = re.compile(r'name="csrf_token" value="([^"]+)"')
# The layout's own tags, on top of the report's.
PAGE_TAGS = ALLOWED_TAGS | {"link", "nav", "form", "input", "button", "label", "div",
                            "table", "thead", "tbody", "tr", "th", "td"}  # fmt: skip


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


def invite(app):
    with app.state.engine.begin() as c:
        return create_invite(c)[0]


def token(page) -> str:
    return TOKEN.search(page.text).group(1)


def browser(app):
    """A test client that behaves like a browser: cookies, no automatic redirects."""
    return TestClient(app, base_url="https://testserver", follow_redirects=False)


def sign_up(app, email):
    c = browser(app)
    form = {"invite_code": invite(app), "email": email, "password": PASSWORD}
    r = c.post("/sign-up", data={**form, "csrf_token": token(c.get("/sign-up"))})
    assert r.status_code == 303 and r.headers["location"] == "/scans", r.text
    return c


def submit(c, url="https://a.test/"):
    r = c.post("/scans", data={"url": url, "csrf_token": token(c.get("/scans/new"))})
    assert r.status_code == 303, r.text
    return r.headers["location"].rsplit("/", 1)[1]


def assert_strict_headers(r):
    csp = r.headers["content-security-policy"]
    assert "default-src 'none'" in csp and "frame-ancestors 'none'" in csp, csp
    assert "unsafe" not in csp and "script-src" not in csp  # so no script at all
    assert "http" not in csp and "*" not in csp  # no other origin
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["referrer-policy"] == "no-referrer"


# --- signed out ---


def test_sec_abuse_03_a_signed_out_visitor_is_sent_to_sign_in(app):
    c = browser(app)
    scan = uuid4()
    for path in ("/", "/scans", "/scans/new", f"/scans/{scan}", f"/scans/{scan}/report"):
        r = c.get(path)
        assert r.status_code == 303 and r.headers["location"] == "/sign-in", path
    # A form post with a valid (pre-session) token, but nobody signed in.
    r = c.post("/scans", data={"url": "https://a.test/", "csrf_token": token(c.get("/sign-in"))})
    assert r.status_code == 303 and r.headers["location"] == "/sign-in"
    assert sql(app, "SELECT count(*) FROM scans")[0][0] == 0


def test_sign_up_sign_out_and_sign_in_through_the_forms(app):
    c = sign_up(app, "a@example.test")
    assert "a@example.test" in c.get("/scans").text
    r = c.post("/sign-out", data={"csrf_token": token(c.get("/scans"))})
    assert r.status_code == 303 and r.headers["location"] == "/sign-in"
    assert c.get("/scans").status_code == 303

    page = c.get("/sign-in")
    wrong = c.post("/sign-in", data={"email": "a@example.test", "password": "nope",
                                     "csrf_token": token(page)})  # fmt: skip
    assert wrong.status_code == 401 and "wrong e-mail or password" in wrong.text
    assert 'value="a@example.test"' in wrong.text  # the form comes back filled in
    r = c.post("/sign-in", data={"email": "a@example.test", "password": PASSWORD,
                                 "csrf_token": token(wrong)})  # fmt: skip
    assert r.status_code == 303 and r.headers["location"] == "/scans"
    assert c.get("/sign-in").headers["location"] == "/scans"  # already signed in

    bad = browser(app)
    r = bad.post("/sign-up", data={"invite_code": "made-up", "email": "b@example.test",
                                   "password": PASSWORD, "csrf_token": token(bad.get("/sign-up"))})  # fmt: skip
    assert r.status_code == 400 and "sign-up refused" in r.text
    short = bad.post("/sign-up", data={"invite_code": invite(app), "email": "b@example.test",
                                       "password": "short", "csrf_token": token(r)})  # fmt: skip
    assert short.status_code == 400 and "12 to 256 characters" in short.text


# --- the API's checks, through the pages ---


def test_sec_iso_01_another_users_scan_page_is_not_found(app):
    a, b = sign_up(app, "a@example.test"), sign_up(app, "b@example.test")
    scan = submit(a)
    assert a.get(f"/scans/{scan}").status_code == 200
    assert "a.test" in a.get("/scans").text
    for path in (f"/scans/{scan}", f"/scans/{scan}/report"):
        r = b.get(path)
        assert r.status_code == 404 and "scan not found" in r.text, path
    assert "a.test" not in b.get("/scans").text
    # The same answer as a scan that does not exist, and audited like the API.
    assert b.get(f"/scans/{uuid4()}").text.replace(str(scan), "") == b.get(
        f"/scans/{scan}"
    ).text.replace(str(scan), "")
    rows = sql(app, "SELECT detail->>'route' FROM audit_log WHERE action = 'not-found'"
               " AND target = :s", s=scan)  # fmt: skip
    assert sorted(r[0] for r in rows) == ["report", "status", "status"]


def test_sec_auth_04_a_form_post_without_the_csrf_token_is_refused(app):
    a = sign_up(app, "a@example.test")
    for data in ({"url": "https://a.test/"}, {"url": "https://a.test/", "csrf_token": "x" * 64}):
        r = a.post("/scans", data=data)
        assert r.status_code == 403
    assert sql(app, "SELECT count(*) FROM scans")[0][0] == 0
    routes = sql(app, "SELECT detail->>'route' FROM audit_log WHERE action = 'csrf-refused'"
                 " AND detail->>'route' = '/scans'")  # the log is append-only: other tests' rows stay
    assert [r[0] for r in routes] == ["/scans", "/scans"]

    assert a.post("/sign-out", data={}).status_code == 403
    assert a.get("/scans").status_code == 200  # still signed in
    fresh = browser(app)
    fresh.get("/sign-in")  # has the pre-session cookie, but sends no token
    r = fresh.post("/sign-in", data={"email": "a@example.test", "password": PASSWORD})
    assert r.status_code == 403 and "__Host-dpdp_session" not in r.headers.get("set-cookie", "")


def test_submission_refusals_come_back_as_the_form_with_the_apis_message(app):
    a = sign_up(app, "a@example.test")
    page = a.get("/scans/new")
    r = a.post("/scans", data={"url": "http://localhost/", "csrf_token": token(page)})
    assert r.status_code == 400 and "not an internal one" in r.text
    assert 'value="http://localhost/"' in r.text
    sql(app, "UPDATE users SET daily_scan_limit = 0")
    r = a.post("/scans", data={"url": "https://a.test/", "csrf_token": token(page)})
    assert r.status_code == 429 and "daily scan limit of 0 reached" in r.text
    reasons = sql(app, "SELECT detail->>'reason' FROM audit_log WHERE action = 'scan-refused'"
                  " ORDER BY id")  # fmt: skip
    assert [r[0] for r in reasons] == ["internal-name", "daily-limit"]


# --- hostile content and the security headers ---


def hostile_scan(app, c):
    """A finished scan whose report carries every payload, with a quoted evidence file."""
    scan = submit(c)
    p = " | ".join(PAYLOADS)
    root = app.state.evidence_root
    (root / "evidence").mkdir(parents=True)
    (root / "evidence" / "policy.txt").write_text(p, encoding="utf-8")
    (root / "evidence" / "shot.png").write_bytes(b"png bytes")
    for sha, name, path in (("a" * 64, "evidence/policy.txt", "evidence/policy.txt"),
                            ("b" * 64, "evidence/shot.png", "evidence/shot.png")):
        sql(app, "INSERT INTO evidence (sha256, size_bytes, media_type, path)"
            " VALUES (:h, 1, 'text/plain', :p)", h=sha, p=path)
        sql(app, "INSERT INTO scan_evidence (scan_id, name, sha256) VALUES (:s, :n, :h)",
            s=scan, n=name, h=sha)  # fmt: skip
    ev = [{"file": f, "request_id": p} for f in HOSTILE_PATHS] + [
        {"file": "evidence/policy.txt", "start": 0, "end": len(p)},
        {"file": "evidence/shot.png"},
    ]
    checks = [
        check("<script>alert(0)</script>", v, cls=cl, title=p, basis=p, evidence=ev, **extra)
        for v, cl, extra in [("pass", "A", {}), ("fail", "B", {"fix": p}),
                             ("cannot determine", "B", {"reason": p})]
    ]  # fmt: skip
    data = report(checks, target=p, ruleset_version=p, pipeline_version=p)
    sql(app, "UPDATE scans SET status = 'done', report = CAST(:r AS jsonb) WHERE id = :s",
        r=json.dumps(data), s=scan)  # fmt: skip
    return scan


def test_sec_xss_03_hostile_report_through_the_report_page(app):
    a = sign_up(app, "a@example.test")
    scan = hostile_scan(app, a)
    r = a.get(f"/scans/{scan}/report")
    assert r.status_code == 200
    assert_strict_headers(r)
    page = Page(r.text)
    assert "script" not in page.tags and set(page.tags) <= PAGE_TAGS, set(page.tags)
    links = []
    for name, value in page.attrs:
        assert not name.startswith("on") and name != "style", (name, value)
        if name in ("href", "src", "action"):
            assert value.startswith("/") and ":" not in value and ".." not in value, value
            links.append(value)
    evidence = f"/api/scans/{scan}/evidence/"
    assert {v for v in links if v.startswith("/api/")} == {
        evidence + "evidence/policy.txt", evidence + "evidence/shot.png"
    }  # only the scan's own files; every hostile path is shown as text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in r.text  # shown, not dropped
    assert r.text.count("&lt;script&gt;alert(1)&lt;/script&gt;") > len(PAYLOADS)  # quote too
    assert sql(app, "SELECT count(*) FROM audit_log WHERE action = 'report-viewed'"
               " AND target = :s", s=scan)[0][0] == 1  # fmt: skip


def test_sec_xss_01_every_page_carries_the_strict_headers_and_no_script(app):
    out = browser(app)
    pages = [out.get(p) for p in ("/sign-in", "/sign-up", "/static/app.css", "/static/report.css")]
    a = sign_up(app, "a@example.test")
    scan = hostile_scan(app, a)
    pages += [a.get(p) for p in ("/scans", "/scans/new", f"/scans/{scan}", f"/scans/{scan}/report",
                                 f"/scans/{uuid4()}", "/api/session")]  # fmt: skip
    pages.append(a.post("/scans", data={"url": "x"}))  # refused: no token
    for r in pages:
        assert_strict_headers(r)
        if r.headers["content-type"].startswith("text/html"):
            assert "<script" not in r.text and "style=" not in r.text
    assert out.get("/static/../pages.py").status_code == 404
    assert out.get("/docs").status_code == 404  # it would load script from a CDN
    # Evidence keeps its own, stricter policy.
    shot = a.get(f"/api/scans/{scan}/evidence/evidence/shot.png")
    assert "sandbox" in shot.headers["content-security-policy"]


# --- end to end: a real browser, the app, a worker, a fake site ---


@pytest.fixture
def served(app):
    """The app on a free local port, served by uvicorn in a thread."""
    import uvicorn

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", proxy_headers=False))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        assert time.monotonic() < deadline, "the app did not start"
        time.sleep(0.05)
    yield f"http://127.0.0.1:{sock.getsockname()[1]}"
    server.should_exit = True
    thread.join(timeout=10)
    sock.close()


@pytest.fixture
def worker(app, app_db_url):
    """One real worker in a thread: real pipeline and browser, the fake web as its proxy."""
    stop = threading.Event()
    with FakeWeb() as web:
        w = Worker(app_db_url, app.state.evidence_root,
                   scan_options=real_worker_options(web), **FAST)  # fmt: skip

        def loop():
            while not stop.is_set():
                if not w.run_once():
                    time.sleep(0.1)

        thread = threading.Thread(target=loop, daemon=True)
        thread.start()
        yield
        stop.set()
        thread.join(timeout=120)


def test_a_full_scan_is_started_and_read_in_the_browser(app, served, worker):
    code = invite(app)
    headers = []  # (url, kind, CSP) of every response from our app
    with sync_playwright() as p:
        b = p.chromium.launch()
        context = b.new_context()
        # If the hostile site's script ever ran, it would call __xss(). Init scripts run
        # whatever the page's CSP says, so this hook is there to notice.
        context.add_init_script("window.__xss = () => { window.__xssRan = true; }")
        page = context.new_page()
        dialogs = []
        page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
        page.on("response", lambda r: r.url.startswith(served) and headers.append(
            (r.url, r.request.resource_type, r.headers.get("content-security-policy"))))

        page.goto(served + "/")
        expect(page).to_have_url(served + "/sign-in")
        page.get_by_role("link", name="Sign up with an invite code").click()
        page.get_by_label("Invite code").fill(code)
        page.get_by_label("E-mail").fill("e2e@example.test")
        page.get_by_label("Password").fill(PASSWORD)
        page.get_by_role("button", name="Sign up").click()
        expect(page).to_have_url(served + "/scans")
        expect(page.get_by_text("No scans yet.")).to_be_visible()

        page.get_by_role("button", name="Sign out").click()
        expect(page).to_have_url(served + "/sign-in")
        page.get_by_label("E-mail").fill("e2e@example.test")
        page.get_by_label("Password").fill(PASSWORD)
        page.get_by_role("button", name="Sign in").click()
        expect(page).to_have_url(served + "/scans")

        # The hostile fake site: title, cookies, links, labels and policy carry script.
        page.get_by_role("link", name="New scan").click()
        page.get_by_label("Website address").fill("https://injection.test/")
        page.get_by_role("button", name="Start the scan").click()
        expect(page).to_have_url(re.compile(re.escape(served) + r"/scans/[0-9a-f-]{36}$"))
        scan = page.url.rsplit("/", 1)[1]
        expect(page.locator("#status")).to_have_text(re.compile("queued|running|done"))
        expect(page.locator("#status")).to_have_text("done", timeout=180_000)  # reloads

        page.get_by_role("link", name="Open the report").click()
        expect(page).to_have_url(f"{served}/scans/{scan}/report")
        expect(page.get_by_role("heading", name="DPDP readiness report")).to_be_visible()
        expect(page.get_by_text("injection.test").first).to_be_visible()
        assert page.locator("script").count() == 0
        assert page.evaluate("window.__xssRan") is None and not dialogs
        assert page.evaluate(
            "[...document.querySelectorAll('*')].flatMap(e => [...e.attributes])"
            ".filter(a => a.name.startsWith('on')).length"
        ) == 0
        assert "&lt;script&gt;__xss(" in page.content()  # the payloads show, as text

        page.get_by_role("navigation").get_by_role("link", name="My scans").click()
        row = page.locator("tr", has_text="injection.test")
        expect(row).to_contain_text("done")
        expect(row.get_by_role("link", name="Report")).to_have_attribute(
            "href", f"/scans/{scan}/report"
        )
        b.close()

    kinds = {kind for _, kind, _ in headers}
    assert {"document", "stylesheet"} <= kinds
    for url, kind, csp in headers:
        assert csp and "default-src 'none'" in csp, url
        if kind == "document":
            assert "frame-ancestors 'none'" in csp and "script-src" not in csp, url
