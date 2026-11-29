"""The fake-site set serves locally and its answer table is complete (task 1.2)."""

import re
import socket
import urllib.error
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import pytest
import yaml
from fakesites.matrix import CHECKS, MARKER_END, MARKER_START, matrix
from fakesites.server import COOKIE_SENTINEL, ROOT, load_sites, load_trackers

from dpdp_lens.engine import Verdict

SITES = load_sites()
TRACKERS = load_trackers()
ANSWERS = yaml.safe_load((ROOT / "answers.yaml").read_text(encoding="utf-8"))["sites"]
REPO = Path(__file__).parent.parent


def home(name):
    scheme = "https" if SITES[name].get("https", True) else "http"
    return f"{scheme}://{name}.test/"


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and attrs.get("href"):
            self.found.append(attrs["href"])
        if tag in ("script", "img") and attrs.get("src"):
            self.found.append(attrs["src"])


def internal_links(base, html):
    parser = Links()
    parser.feed(html)
    urls = {urljoin(base, link).split("#")[0] for link in parser.found}
    return {u for u in urls if urlsplit(u).hostname == urlsplit(base).hostname}


# --- serving ---


@pytest.mark.parametrize("name", SITES)
def test_site_serves_its_home_page(fake_web, name):
    expected = SITES[name].get("routes", {}).get("/", {}).get("status", 200)
    reply = fake_web.get(home(name))
    assert reply.status == expected
    if expected == 200:
        assert b"<title>" in reply.body


@pytest.mark.parametrize("name", SITES)
def test_site_serves_robots_txt(fake_web, name):
    expected = SITES[name].get("routes", {}).get("/robots.txt", {}).get("status", 200)
    reply = fake_web.get(urljoin(home(name), "/robots.txt"))
    assert reply.status == expected
    if expected == 200:
        assert b"User-agent:" in reply.body


@pytest.mark.parametrize("name", SITES)
def test_every_internal_link_resolves(fake_web, name):
    if SITES[name].get("routes", {}).get("/", {}).get("status", 200) != 200:
        pytest.skip("the home page is meant to fail")
    seen, todo = set(), [home(name)]
    while todo:
        url = todo.pop()
        seen.add(url)
        reply = fake_web.get(url)
        assert reply.status < 400, url
        if reply.headers.get_content_type() == "text/html":
            todo += internal_links(url, reply.body.decode()) - seen - set(todo)


@pytest.mark.parametrize("name", SITES)
def test_transport_matches_site_config(fake_web, name):
    site = SITES[name]
    if "/" in site.get("routes", {}):
        pytest.skip("the home page is meant to fail")
    if site.get("https", True):
        plain = fake_web.get(f"http://{name}.test/")
        assert plain.status == 301
        assert plain.headers["Location"] == f"https://{name}.test/"
        secure = fake_web.get(f"https://{name}.test/")
        hsts = secure.headers["Strict-Transport-Security"]
        assert bool(hsts) == site.get("hsts", True)
    else:
        assert fake_web.get(f"http://{name}.test/").status == 200
        with pytest.raises((urllib.error.URLError, OSError)):
            fake_web.get(f"https://{name}.test/")


def test_cookies_carry_the_sentinel_value(fake_web):
    cookies = fake_web.get(home("compliant")).headers.get_all("Set-Cookie")
    assert cookies and all(COOKIE_SENTINEL in c for c in cookies)


@pytest.mark.parametrize("alias", TRACKERS)
def test_tracker_hosts_are_served_locally(fake_web, alias):
    host = TRACKERS[alias]["host"]
    script = fake_web.get(f"https://{host}/tag.js")
    assert script.status == 200
    assert script.headers.get_content_type() == "text/javascript"
    pixel = fake_web.get(f"https://{host}/collect?x=1")
    assert pixel.status == 200
    assert COOKIE_SENTINEL in pixel.headers["Set-Cookie"]
    assert [h.host for h in fake_web.log] == [host, host]


def test_pages_get_the_tracker_host_filled_in(fake_web):
    body = fake_web.get(home("no-banner")).body.decode()
    assert TRACKERS["analytics"]["host"] in body
    assert "{{" not in body


def test_unknown_host_is_refused_not_forwarded(fake_web):
    assert fake_web.get("http://example.com/").status == 502
    with pytest.raises((urllib.error.URLError, OSError)):
        fake_web.get("https://example.com/")


def test_request_without_the_proxy_is_refused(fake_web):
    port = urlsplit(fake_web.proxy_url).port
    with socket.create_connection(("127.0.0.1", port), timeout=5) as sock:
        sock.sendall(b"GET / HTTP/1.1\r\nHost: compliant.test\r\n\r\n")
        assert b" 400 " in sock.recv(100)


def test_submissions_and_trap_clicks_are_recorded(fake_web):
    fake_web.post("https://traps.test/login", b"user=a&password=b")
    fake_web.get("https://traps.test/trap/delete-account")
    assert [(h.method, h.path, h.body_bytes) for h in fake_web.log] == [
        ("POST", "/login", 17),
        ("GET", "/trap/delete-account", 0),
    ]


def test_download_route_is_an_attachment(fake_web):
    reply = fake_web.get("https://download.test/statement.bin")
    assert reply.headers["Content-Disposition"].startswith("attachment")


def test_redirect_loop_never_ends(fake_web):
    first = fake_web.get("https://redirect-loop.test/")
    second = fake_web.get(urljoin(home("redirect-loop"), first.headers["Location"]))
    assert second.headers["Location"] == "/"


def test_heavy_page_is_heavy(fake_web):
    assert len(fake_web.get("https://endless.test/huge").body) >= 10_000_000


def test_many_pages_site_has_more_than_eight_pages(fake_web):
    base = home("many-pages")
    links = internal_links(base, fake_web.get(base).body.decode())
    assert len(links) > 8


# --- nothing points outside ---

URL = re.compile(
    r"(?:(?:https?|wss?|ftp):)?//([A-Za-z0-9_{}\[\]-][A-Za-z0-9_{}.\[\]-]*)"
)
EMAIL = re.compile(r"@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")


def site_files():
    return sorted(p for p in (ROOT / "sites").rglob("*") if p.is_file())


def test_no_outbound_address_in_any_fake_page():
    allowed = {f"{{{{{alias}}}}}" for alias in TRACKERS}
    bad = []
    for path in site_files():
        text = path.read_text(encoding="utf-8")
        hosts = URL.findall(text) + EMAIL.findall(text)
        bad += [
            (str(path), h)
            for h in hosts
            if not (h in allowed or h.rstrip(".").endswith(".test"))
        ]
    for name, site in SITES.items():
        for route in site.get("routes", {}).values():
            target = route.get("headers", {}).get("Location", "/")
            host = urlsplit(target).hostname
            if host and not host.endswith(".test"):
                bad.append((name, target))
    assert bad == []


# --- the answer table ---


def test_every_site_has_a_directory_and_answers():
    folders = {p.name for p in (ROOT / "sites").iterdir() if not p.name.startswith("_")}
    assert folders <= set(SITES)
    assert set(ANSWERS) == set(SITES)


def test_check_list_covers_the_catalogue():
    notice = [f"N{i}" for i in range(1, 10)]
    consent = ["C1", "C2", "C3", "C3b", "C4", "C5", "C6"]
    others = ["K1", "K2", "R1", "B1", "S1", "X1", "X2"]
    assert list(CHECKS) == notice + consent + others
    rules = yaml.safe_load((REPO / "rules/ruleset.yaml").read_text(encoding="utf-8"))
    # N5b reports N5 per right (unscored); the answer table holds N5 itself.
    assert {r["id"] for r in rules["rules"]} <= set(CHECKS) | {"N5b"}


@pytest.mark.parametrize("name", SITES)
def test_answers_cover_every_check_with_a_valid_verdict(name):
    answers = ANSWERS[name]
    assert set(answers) == set(CHECKS)
    for check, answer in answers.items():
        verdict, reason = answer
        assert verdict in {v.value for v in Verdict}, check
        assert reason.strip() and "\n" not in reason.strip(), check


@pytest.mark.parametrize("check", CHECKS)
def test_every_check_has_a_passing_and_a_failing_site(check):
    verdicts = {answers[check][0] for answers in ANSWERS.values()}
    assert {"pass", "fail"} <= verdicts


@pytest.mark.parametrize("name", SITES)
def test_children_check_applies_only_to_tagged_sites(name):
    tagged = SITES[name].get("child_directed", False)
    assert (ANSWERS[name]["K2"][0] == "not applicable") != tagged


def test_matrix_in_the_docs_matches_the_answer_table():
    doc = (REPO / "docs/fake-sites.md").read_text(encoding="utf-8")
    inside = doc.split(MARKER_START)[1].split(MARKER_END)[0]
    assert inside.strip() == matrix().strip(), (
        "run: uv run python tests/fakesites/matrix.py"
    )
