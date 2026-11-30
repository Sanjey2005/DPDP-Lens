"""Task 3.4: dashboard, method page and static export.

A throwaway database (``postgres_url``) is seeded with fake study scans of the sites in
``tests/dashboard_sites.csv``: 6 ecommerce sites, 5 travel sites, 4 news sites (a group
under the minimum of 5) and one finance site whose scan failed. Nothing here touches a
real website.

SEC-NAMES-01 on the real data (tasks 4.6, 4.7, 5.1):
    DPDP_NAMES_EXPORT=<export dir> DPDP_NAMES_SITES=data/sites.csv \\
        uv run pytest tests/test_dashboard.py -k no_listed_site
"""

import json
import os
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest
from conftest import as_owner
from fastapi.testclient import TestClient
from sqlalchemy import text

from dpdp_lens.api import create_app
from dpdp_lens.api.auth import CSRF_HEADER, create_invite
from dpdp_lens.cli import main
from dpdp_lens.dashboard import find_site_names, hide_small, wilson

SITES = Path(__file__).parent / "dashboard_sites.csv"
HIDDEN = "fewer than 5 sites, not shown"
# (host scanned, score, N1 verdict). www. and m. forms: a site is its registrable domain.
ECOMMERCE = [
    ("www.alpha-bazaar.test", 0.9, "pass"),
    ("bravo-cart.test", 0.8, "pass"),
    ("m.charlie-mart.test", 0.7, "pass"),
    ("delta-shop.test", 0.6, "pass"),
    ("echo-store.test", 0.3, "fail"),
    ("foxtrot-deals.test", 0.2, "fail"),
]
NEWS = [
    ("www.golf-times.test", 0.11, "fail"),
    ("hotel-herald.test", 0.12, "fail"),
    ("juliet-post.test", 0.13, "fail"),
    ("kilo-gazette.test", 0.14, "pass"),
]
TRAVEL = [(f"{h}.test", 0.5, "pass") for h in
          ("mike-tours", "november-trips", "oscar-air", "papa-rail", "quebec-bus")]  # fmt: skip


def sql(app, statement, **params):
    with app.state.engine.begin() as c:
        result = c.execute(text(statement), params)
        return result.all() if result.returns_rows else None


def scan(app, host, kind="study", status="done", score=None, reason=None):
    return sql(app, "INSERT INTO scans (user_id, kind, target_url, status, score,"
               " failure_reason, ruleset_version, pipeline_version, finished_at)"
               " SELECT id, :k, :u, :st, :sc, :r, '0.3.0', '0.1.0', now() FROM users"
               " RETURNING id", k=kind, u=f"https://{host}/", st=status, sc=score,
               r=reason)[0][0]  # fmt: skip


def verdict(app, scan_id, check, value, cls="A", basis="our reading", scored=True):
    sql(app, "INSERT INTO verdicts (scan_id, check_id, rule_version, ruleset_version,"
        " check_class, basis, verdict, scored, weight, reason, fix) VALUES (:s, :c, 1,"
        " '0.3.0', :cl, :b, :v, :sc, 1, (SELECT target_url FROM scans WHERE id = :s),"
        " 'Golf Times: remove the tracker')", s=scan_id, c=check, cl=cls, b=basis,
        v=value, sc=scored)  # fmt: skip


@pytest.fixture
def app(postgres_url, app_db_url, tmp_path, monkeypatch):
    monkeypatch.setenv("DPDP_DENY_LIST", str(tmp_path / "deny-list.txt"))
    monkeypatch.setenv("DPDP_SITES_CSV", str(SITES))
    monkeypatch.setenv("DPDP_EVAL_RESULTS", str(tmp_path / "no-eval-yet.json"))
    app = create_app(app_db_url, evidence_root=str(tmp_path / "evidence"))
    as_owner(postgres_url, "TRUNCATE users, evidence, sign_in_failures RESTART IDENTITY CASCADE")
    with app.state.engine.begin() as c:
        create_invite(c)
    sql(app, "INSERT INTO users (email, password_hash) VALUES ('o@example.test', 'x')")
    yield app
    app.state.engine.dispose()


@pytest.fixture
def seeded(app):
    # bravo-cart had a failed attempt before its finished one: it counts once, as done.
    scan(app, "bravo-cart.test", status="failed", reason="time limit: bravo-cart.test")
    for host, score, n1 in ECOMMERCE + NEWS + TRAVEL:
        s = scan(app, host, score=score)
        verdict(app, s, "N1", n1)
        verdict(app, s, "N2", "fail" if score < 0.5 else "pass", cls="B",
                basis="stated in the law")  # fmt: skip
        verdict(app, s, "X1", "fail" if host.startswith("echo") else "pass", cls="B",
                scored=False)  # fmt: skip
    # The failure text names the site; only a fixed reason may be published.
    scan(app, "www.lima-bank.test", status="failed",
         reason="scan stopped: denied: https://www.lima-bank.test/ Lima Bank")  # fmt: skip
    # A private scan must leave every figure unchanged.
    private = scan(app, "www.alpha-bazaar.test", kind="private", score=0.0)
    verdict(app, private, "PRIVATEONLY", "fail")
    verdict(app, private, "N1", "fail")
    return app


def export(tmp_path, monkeypatch, postgres_url, *extra, sites=SITES):
    out = tmp_path / "site"
    monkeypatch.setenv("DPDP_DATABASE_URL", postgres_url)
    assert main(["export-static", str(out), "--sites", str(sites), *extra]) == 0
    return out


def api(app):
    """A signed-in API client."""
    web = TestClient(app, base_url="https://testserver")
    web.headers[CSRF_HEADER] = web.get("/api/session").json()["csrf_token"]
    with app.state.engine.begin() as c:
        code = create_invite(c)[0]
    r = web.post("/api/sign-up", json={"invite_code": code, "email": "a@example.test",
                                       "password": "x" * 12})  # fmt: skip
    assert r.status_code == 201
    web.headers[CSRF_HEADER] = r.json()["csrf_token"]
    return web


def section(page: str, sid: str) -> str:
    return re.search(
        rf'<section id="{sid}"[^>]*>(.*?)</section>', page, re.DOTALL
    ).group(1)


class Tags(HTMLParser):
    def __init__(self, page):
        super().__init__()
        self.found = []
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        self.found.append((tag, dict(attrs)))


# --- rendering ---


def test_pages_render_from_seeded_study_scans(seeded):
    web = TestClient(seeded, base_url="https://testserver")
    index = web.get("/dashboard/")
    method = web.get("/dashboard/method.html")
    assert index.status_code == method.status_code == 200
    assert web.get("/dashboard/index.html").text == index.text
    assert web.get("/dashboard/static/chart.umd.min.js").status_code == 200
    csp = index.headers["content-security-policy"]
    assert "script-src 'self'" in csp and "unsafe" not in csp
    page = index.text
    # 15 finished sites; bravo-cart's failed attempt does not count twice.
    assert "15 sites; median score 50%" in page
    # N1 fails on 5 of 15 sites (2 ecommerce, 3 news); the private scan's fail is absent.
    lo, hi = wilson(5, 15)
    assert f'33% <span class="ci">({lo:.0%}–{hi:.0%})</span>' in section(page, "checks")
    assert "PRIVATEONLY" not in page
    assert "likely gap, check by hand" in page  # class B wording (section 7)
    assert "stated in the law" in page and "our reading" in page
    assert "not measured yet" in page  # no 4.1 result file
    assert "X1" in section(page, "contradictions")
    # ecommerce: 6 sites, median of 0.9..0.2 is 65%
    assert "<td>6</td><td>65%</td>" in section(page, "sectors").replace("\n", "")
    assert "Readiness, not violations" in page and "Not legal advice" in page
    m = method.text
    assert "Wilson" in m and "not legal advice" in m.lower()
    # One failed site, under its fixed reason, never the raw text.
    assert "refused by the collector (deny list or request forgery)" in m
    assert "time limit" not in section(m, "failures")
    # The live pages are rebuilt at most once a minute: a new scan is not seen yet.
    verdict(seeded, scan(seeded, "late.test", score=1.0), "N1", "fail")
    assert web.get("/dashboard/").text == page


def test_export_refuses_without_a_sites_list(app, tmp_path, monkeypatch, postgres_url,
                                             capsys):  # fmt: skip
    monkeypatch.delenv("DPDP_SITES_CSV")
    monkeypatch.chdir(tmp_path)  # no data/sites.csv here
    monkeypatch.setenv("DPDP_DATABASE_URL", postgres_url)
    assert main(["export-static", "site"]) == 1
    assert "no sites list, cannot run the no-names check" in capsys.readouterr().err
    assert not (tmp_path / "site").exists()


def test_export_writes_a_static_site_under_a_strict_csp(seeded, tmp_path, monkeypatch,
                                                         postgres_url):  # fmt: skip
    results = tmp_path / "checks.json"
    results.write_text(json.dumps({
        "label_set": "test",
        "checks": {"N1": {"precision": 0.91, "recall": 0.83, "n": 50,
                          "precision_ci": [0.8, 0.96]}},
    }))  # fmt: skip
    out = export(tmp_path, monkeypatch, postgres_url, "--eval", str(results))
    assert {p.name for p in out.iterdir()} == {"index.html", "method.html", "static"}
    assert (out / "static" / "chart.umd.min.js").is_file()
    page = (out / "index.html").read_text()
    row = re.search(r'<tr id="check-N1">(.*?)</tr>', page, re.DOTALL).group(1)
    assert "0.91" in row and "(0.80–0.96)" in row and "0.83" in row
    assert "not measured yet" in re.search(r'<tr id="check-N2">(.*?)</tr>', page,
                                           re.DOTALL).group(1)  # fmt: skip
    for name in ("index.html", "method.html"):
        for tag, attrs in Tags((out / name).read_text()).found:
            assert "style" not in attrs and not any(a.startswith("on") for a in attrs)
            if tag == "script":
                assert attrs["src"].startswith("static/")  # no inline script
            if tag in ("a", "link"):
                assert "//" not in attrs["href"]  # nothing from another origin
    (csp,) = [a["content"] for t, a in Tags(page).found if t == "meta"
              and a.get("http-equiv") == "Content-Security-Policy"]  # fmt: skip
    assert "script-src 'self'" in csp and "unsafe" not in csp


def test_a_broken_precision_file_stops_the_export(seeded, tmp_path, monkeypatch,
                                                  postgres_url):  # fmt: skip
    bad = tmp_path / "checks.json"
    bad.write_text('{"label_set": "test", "checks": {"N1": {"precision": 1.5}}}')
    monkeypatch.setenv("DPDP_DATABASE_URL", postgres_url)
    with pytest.raises(ValueError):
        main(["export-static", str(tmp_path / "x"), "--eval", str(bad)])


# --- no site names (SEC-NAMES-01) ---


def test_sec_names_01_no_listed_site_name_or_domain_in_the_export(request, tmp_path):
    """On the seeded export; or on a real one when DPDP_NAMES_EXPORT is set."""
    root = os.environ.get("DPDP_NAMES_EXPORT")
    if root:
        sites = Path(os.environ.get("DPDP_NAMES_SITES", "data/sites.csv"))
        assert sites.is_file(), f"sites list not found: {sites}"
        assert find_site_names(Path(root), sites) == []
        return
    request.getfixturevalue("seeded")
    out = export(tmp_path, request.getfixturevalue("monkeypatch"),
                 request.getfixturevalue("postgres_url"))  # fmt: skip
    assert find_site_names(out, SITES) == []
    # ... and the live pages say no more than the export.
    web = TestClient(request.getfixturevalue("app"), base_url="https://testserver")
    for page in ("index.html", "method.html"):
        live = tmp_path / "live" / page
        live.parent.mkdir(exist_ok=True)
        live.write_text(web.get(f"/dashboard/{page}").text)
    assert find_site_names(tmp_path / "live", SITES) == []


def test_sec_names_01_the_name_matcher_finds_every_form(tmp_path):
    (tmp_path / "a.html").write_text("see WWW.Alpha-Bazaar.test/x")
    (tmp_path / "b.js").write_text('"https://m.bravo-cart.test"')
    (tmp_path / "c.html").write_text("<p>Golf&nbsp;\n  TIMES</p>")
    (tmp_path / "d.html").write_text(
        "xalpha-bazaar.test, Golf Timesheet, xlima-bank.tester, Hotel Heraldry"
    )
    (tmp_path / "e.json").write_text(r'{"x": "\u0063harlie-mart.test"}')  # JSON escape
    (tmp_path / "f.html").write_text("https://delta%2Dshop.test/")  # percent-encoded
    (tmp_path / "g.html").write_text("ECHO-STORE.TEST.")  # trailing dot, capitals
    (tmp_path / "h.html").write_text("Juliet-Post")  # hyphen between the words
    (tmp_path / "i.html").write_text("KiloGazette")  # no space between the words
    puny = "bäckerei-shop.test".encode("idna").decode()  # listed in Unicode form
    (tmp_path / "j.html").write_text(f"www.{puny}")
    expected = [("a.html", 2, "domain"), ("b.js", 3, "domain"), ("c.html", 8, "name"),
                ("e.json", 4, "domain"), ("f.html", 5, "domain"), ("g.html", 6, "domain"),
                ("h.html", 10, "name"), ("i.html", 11, "name"), ("j.html", 18, "domain")]  # fmt: skip
    found = find_site_names(tmp_path, SITES)
    assert set(expected) <= set(found)  # each form is found ...
    # ... and nothing else: no other row, nothing in d.html. A domain such as
    # alpha-bazaar.test also matches its name with a hyphen, which is fine.
    assert {(f, r) for f, r, _ in found} == {(f, r) for f, r, _ in expected}


# --- groups under 5 sites (SEC-NAMES-02) ---


def test_sec_names_02_a_group_of_four_is_suppressed_in_pages_and_export(seeded, tmp_path, monkeypatch,
                                                           postgres_url):  # fmt: skip
    out = export(tmp_path, monkeypatch, postgres_url)
    live = TestClient(seeded, base_url="https://testserver").get("/dashboard/").text
    for page in (live, (out / "index.html").read_text()):
        news = section(page, "sector-news")
        assert HIDDEN in news and "%" not in news and "<table" not in news
        row = re.search(
            r'#sector-news">news</a></th>(.*?)</tr>', page, re.DOTALL
        ).group(1)
        assert HIDDEN in row and "%" not in row
        assert "news" not in json.dumps(re.findall(r"data-chart='([^']*)'", page))
        # travel (5) is hidden as well, or news would be 15 - 6 - 5 (complementary).
        assert HIDDEN in section(page, "sector-travel")
        assert "<table" in section(page, "sector-ecommerce")
    method = (out / "method.html").read_text()
    assert re.search(rf'<th scope="row">news</th><td><span class="suppressed">{HIDDEN}',
                     method)  # fmt: skip


def test_sec_names_02_a_study_of_four_sites_shows_no_figure(
    app, tmp_path, monkeypatch, postgres_url
):
    for host, score, n1 in NEWS:
        verdict(app, scan(app, host, score=score), "N1", n1)
    out = export(tmp_path, monkeypatch, postgres_url)
    page = (out / "index.html").read_text()
    assert "no figure is shown yet" in page and "data-chart" not in page
    assert "%" not in section(page, "checks").replace("% interval", "")
    # The API groups too: 4 study sites, nothing shown.
    assert api(app).get("/api/aggregates").json() == {
        "study_sites": None, "min_group": 5, "checks": {}, "suppressed": ["N1"]
    }  # fmt: skip


def test_sec_names_02_a_small_sector_cannot_be_worked_out_by_subtraction(app, tmp_path, monkeypatch,
                                                            postgres_url):  # fmt: skip
    """Sectors of 10, 10 and 3 sites: hiding only the 3 would leave it as the total
    minus the two shown sectors, so one of the 10s is hidden too."""
    sizes, fails = (
        {"alpha": 10, "beta": 10, "gamma": 3},
        {"alpha": 3, "beta": 5, "gamma": 2},
    )
    sites = tmp_path / "sites.csv"
    rows = [
        f"{g}{i}.test,Site {g} {i},{g},false,study"
        for g in sizes
        for i in range(sizes[g])
    ]
    sites.write_text(
        "domain,name,sector,child_directed,split\n" + "\n".join(rows) + "\n"
    )
    monkeypatch.setenv("DPDP_SITES_CSV", str(sites))
    for g, n in sizes.items():
        for i in range(n):
            s = scan(app, f"{g}{i}.test", score=i / 10)
            verdict(app, s, "N1", "fail" if i < fails[g] else "pass")
    out = export(tmp_path, monkeypatch, postgres_url, sites=sites)
    live = TestClient(app, base_url="https://testserver").get("/dashboard/").text
    for page in (
        live,
        (out / "index.html").read_text(),
        (out / "method.html").read_text(),
    ):
        cells = re.findall(r'(?:#sector-|<th scope="row">)(\w+)(?:">\w+</a>)?</th>'
                           r"<td>(\d+)</td>", page)  # fmt: skip
        shown = {g: n for g, n in cells if g in sizes}
        assert len(shown) == 1 and "gamma" not in shown  # 2 sectors hidden
        assert 23 - int(*shown.values()) == 13  # what subtraction gives: 3 + 10, not 3
    page = live
    assert "23 sites;" in page
    n1 = re.search(r'<tr id="check-N1">.*?(\d+) of (\d+)', page, re.DOTALL).groups()
    assert n1 == ("10", "23")
    (g,) = shown
    cell = re.search(r"N1 .*?(\d+) of (\d+)", section(page, f"sector-{g}"), re.DOTALL)
    assert int(n1[1]) - int(cell[2]) == 13  # again 3 + 10, never the 3 alone
    # The API has no sector breakdown: it gives only the overall figures above.
    assert api(app).get("/api/aggregates").json() == {
        "study_sites": 23, "min_group": 5, "suppressed": [],
        "checks": {"N1": {"pass": 13, "fail": 10, "not applicable": 0,
                          "cannot determine": 0}},
    }  # fmt: skip


def seed_sectors(app, tmp_path, monkeypatch, sizes, n2):
    """Study sites per sector, with N1 on every site and N2 where ``n2(g, i)`` says."""
    sites = tmp_path / "sites.csv"
    rows = [f"{g}{i}.test,Site {g} {i},{g},false,study" for g in sizes
            for i in range(sizes[g])]  # fmt: skip
    sites.write_text("domain,name,sector,child_directed,split\n" + "\n".join(rows))
    monkeypatch.setenv("DPDP_SITES_CSV", str(sites))
    for g, n in sizes.items():
        for i in range(n):
            s = scan(app, f"{g}{i}.test", score=i / 10)
            verdict(app, s, "N1", "fail" if i % 3 == 0 else "pass")
            verdict(app, s, "N2", n2(g, i) or "not applicable", cls="B")
    return sites


def remainders(page, sizes, check):
    """What subtraction gives: total sites minus the shown sectors, and the check's
    decided sites minus its shown sector cells."""
    shown = {g: int(n) for g, n in re.findall(r'#sector-(\w+)">\w+</a></th><td>(\d+)</td>',
                                              page)}  # fmt: skip
    out = [sum(sizes.values()) - sum(shown.values())]
    total = re.search(rf'<tr id="check-{check}">.*?</td>\s*<td>.*?</td>\s*<td>.*?</td>\s*<td>(.*?)</td>',
                      page, re.DOTALL)[1]  # fmt: skip
    if m := re.search(r"(\d+) of (\d+)", total):
        cells = 0
        for g in shown:
            row = re.search(rf'<th scope="row">{check} .*?</th><td>.*?</td><td>(.*?)</td>',
                            section(page, f"sector-{g}"), re.DOTALL)[1]  # fmt: skip
            if c := re.search(r"(\d+) of (\d+)", row):
                cells += int(c[2])
        out.append(int(m[2]) - cells)
    return out


def test_two_small_sectors_cannot_be_worked_out_together(app, tmp_path, monkeypatch,
                                                         postgres_url):  # fmt: skip
    """Health 2 and travel 1 are both hidden, but together they are still 3 sites: the
    total minus the shown sectors would give their combined figures."""
    sizes = {"alpha": 10, "beta": 10, "health": 2, "travel": 1}
    sites = seed_sectors(app, tmp_path, monkeypatch, sizes, lambda g, i: "pass")
    out = export(tmp_path, monkeypatch, postgres_url, sites=sites)
    live = TestClient(app, base_url="https://testserver").get("/dashboard/").text
    for page in (live, (out / "index.html").read_text()):
        assert "health" not in re.findall(r'#sector-(\w+)">\w+</a></th><td>\d', page)
        for rest in remainders(page, sizes, "N1") + remainders(page, sizes, "N2"):
            assert rest == 0 or rest >= 5, rest  # here 13: 2 + 1 + 10


def test_small_cells_of_one_check_cannot_be_worked_out_together(app, tmp_path,
                                                                monkeypatch):  # fmt: skip
    """Alpha is hidden only to protect health (2 sites). N2 is decided on 2 alpha sites
    and the 2 health sites: those two hidden cells add up to 4, so a third is hidden."""
    sizes = {"alpha": 10, "beta": 10, "gamma": 10, "health": 2}
    seed_sectors(app, tmp_path, monkeypatch, sizes,
                 lambda g, i: "fail" if g != "alpha" or i < 2 else None)  # fmt: skip
    page = TestClient(app, base_url="https://testserver").get("/dashboard/").text
    sector_rest, n2_rest = remainders(page, sizes, "N2")
    assert sector_rest == 12  # health and alpha hidden
    assert n2_rest >= 5  # 2 + 2 + one more shown cell of 10, never the 4


def test_hide_small_keeps_every_hidden_sum_at_the_minimum():
    assert hide_small({"a": 10, "b": 10, "c": 3}) == {"c", "a"}
    assert hide_small({"a": 10, "b": 10, "h": 2, "t": 1}) == {"h", "t", "a"}
    assert hide_small({"a": 2, "b": 2, "c": 10, "d": 10}, forced={"a"}) == {
        "a",
        "b",
        "c",
    }
    assert hide_small({"a": 10, "b": 0}) == {"b"}  # an empty group hides nothing
    assert hide_small({"a": 10, "b": 10}, forced={"a"}) == {"a"}  # 10: no need


def test_the_api_counts_sites_not_scans(app):
    for _ in range(5):  # five scans of one site are one site
        verdict(app, scan(app, "www.one.test", score=0.5), "N1", "pass")
    assert api(app).get("/api/aggregates").json()["study_sites"] is None


def test_the_api_counts_decided_sites_only(app):
    for i in range(23):  # X1: 2 fail, 1 pass, 20 not applicable: decided on 3 sites
        s = scan(app, f"site{i}.test", score=0.5)
        verdict(app, s, "N1", "pass")
        verdict(
            app, s, "X1", ["fail", "fail", "pass"][i] if i < 3 else "not applicable"
        )
    body = api(app).get("/api/aggregates").json()
    assert body["suppressed"] == ["X1"] and list(body["checks"]) == ["N1"]


def test_wilson_interval_matches_a_hand_worked_value():
    # Worked by hand from the formula: 5 of 10 gives 0.2366 to 0.7634.
    lo, hi = wilson(5, 10)
    assert (round(lo, 3), round(hi, 3)) == (0.237, 0.763)
    assert wilson(0, 10)[0] == pytest.approx(0) and wilson(10, 10)[1] == 1.0
