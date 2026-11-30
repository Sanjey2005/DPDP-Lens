"""Task 3.2: the labelling page. Blind shows no verdict anywhere; assisted shows the tool's
answer; labels go to a CSV; the mode follows the site's split.

Same setup as the web app tests: FastAPI's test client on a throwaway database, no real site.
"""

import csv
import json
import re
from datetime import datetime
from uuid import uuid4

import pytest
from conftest import as_owner
from test_report_page import Page, check, report
from test_web_app import assert_strict_headers, browser, sign_up, sql, submit, token

from dpdp_lens import site
from dpdp_lens.api import create_app, labelling

POLICY = "We collect your name and email address. Write to the officer to erase it."
PLANTED = {  # strings only the tool's report has; a blind page must not show any of them
    "title": "PLANTED-TITLE-ZX81",
    "fix": "PLANTED-FIX-QW42",
    "reason": "PLANTED-REASON-LM07",
    "basis": "PLANTED-BASIS-RT55",
    "file": "evidence/planted-evidence-9k.html",
}
# Words and values of a tool result (the report's verdict values and wording, score and
# coverage). Whole words, so "password" in a codebook line is not a hit.
VERDICT_WORDS = re.compile(
    r"\b(pass|passes|passed|fail|verdict|verdicts|score|scored|unscored|coverage|gap|gaps)\b"
    r"|cannot determine|not applicable|done well|gap found|likely gap|serious gap|readiness",
    re.IGNORECASE,
)
VERDICTS = ["pass", "fail", "cannot determine", "not applicable"]


@pytest.fixture
def app(
    postgres_url, app_db_url, tmp_path, monkeypatch
):  # as in test_web_app: a throwaway database
    monkeypatch.setenv("DPDP_DENY_LIST", str(tmp_path / "deny-list.txt"))  # empty
    app = create_app(app_db_url, evidence_root=str(tmp_path / "evidence"))
    as_owner(postgres_url, "TRUNCATE users, evidence, sign_in_failures RESTART IDENTITY CASCADE")
    yield app
    app.state.engine.dispose()


@pytest.fixture
def labels(tmp_path, monkeypatch):
    """A site sample (dev.test is dev, test.test is test) and an empty labels folder."""
    sample = tmp_path / "sites.csv"
    sample.write_text("domain,name,sector,child_directed,split\n"
                      "dev.test,D,s,false,dev\ntest.test,T,s,false,test\nstudy.test,S,s,false,study\n")  # fmt: skip
    monkeypatch.setattr(site, "SITES_CSV", sample)
    monkeypatch.setenv("DPDP_LABELS_DIR", str(tmp_path / "labels"))
    return tmp_path / "labels"


def rows(labels_dir, labeller="a") -> list[dict]:
    path = labels_dir / f"{labeller}.csv"
    return (
        list(csv.DictReader(path.open(encoding="utf-8", newline="")))
        if path.exists()
        else []
    )


def finished_scan(app, c, url, policy=POLICY):
    """A finished scan: a policy page with its text, a screenshot, and a report in which every
    codebook check has one of the four verdicts, with strings the page must not show blind."""
    scan = submit(c, url)
    root = app.state.evidence_root
    (root / "evidence").mkdir(parents=True, exist_ok=True)
    (root / "evidence" / f"{scan}.txt").write_text(policy, encoding="utf-8")
    (root / "evidence" / f"{scan}.png").write_bytes(b"\x89PNG fake")
    for pos, kind, name in (
        (1, "no-action", f"evidence/{scan}.png"),
        (2, "page:policy", f"evidence/{scan}.txt"),
    ):
        page = sql(app, "INSERT INTO pages (scan_id, position, url, kind, http_status)"
                   " VALUES (:s, :p, :u, :k, 200) RETURNING id",
                   s=scan, p=pos, u=f"{url}page{pos}", k=kind)[0][0]  # fmt: skip
        sha = scan.replace("-", "") + f"{pos:032x}"  # unique per scan
        sql(app, "INSERT INTO evidence (sha256, size_bytes, media_type, path)"
            " VALUES (:h, 1, 'text/plain', :p)", h=sha, p=f"evidence/{scan}.{name.rsplit('.')[-1]}")  # fmt: skip
        sql(app, "INSERT INTO scan_evidence (scan_id, name, sha256, page_id) VALUES (:s, :n, :h, :g)",
            s=scan, n=name, h=sha, g=page)  # fmt: skip
    checks = []
    for i, cid in enumerate(
        reversed(list(labelling.codebook()[1]))
    ):  # not the codebook's order
        verdict = VERDICTS[i % 4]
        extra = {"fix": PLANTED["fix"]} if verdict == "fail" else {}
        if verdict == "cannot determine":
            extra = {"reason": PLANTED["reason"]}
        checks.append(check(cid, verdict, cls="B", title=PLANTED["title"] + cid,
                            basis=PLANTED["basis"], evidence=[{"file": PLANTED["file"]}], **extra))  # fmt: skip
    sql(app, "UPDATE scans SET status = 'done', report = CAST(:r AS jsonb) WHERE id = :s",
        r=json.dumps(report(checks, target="x.test", score=0.5)), s=scan)  # fmt: skip
    return scan


def links(html: str) -> list[str]:
    return [v for n, v in Page(html).attrs if n in ("href", "src", "action") and v]


# --- blind: no verdict anywhere ---


def test_blind_mode_shows_no_verdict_in_the_html_or_any_linked_resource(app, labels):
    a = sign_up(app, "a@example.test")
    scan = finished_scan(app, a, "https://test.test/")
    r = a.get(f"/label/{scan}/blind")
    assert r.status_code == 200
    assert_strict_headers(r)
    assert (
        POLICY in r.text and f"/api/scans/{scan}/evidence/evidence/{scan}.png" in r.text
    )

    # 1. None of the planted tool strings, no verdict word or value, no score.
    assert not [p for p in PLANTED.values() if p in r.text]
    assert not VERDICT_WORDS.findall(r.text), VERDICT_WORDS.findall(r.text)
    for cid in labelling.codebook()[
        1
    ]:  # every codebook check is asked, in codebook order
        assert f">{cid}</span>" in r.text
    assert (
        r.text.index(">N1</span>")
        < r.text.index(">C1</span>")
        < r.text.index(">S1</span>")
    )
    assert "X3" not in r.text  # the app-only check

    # 2. Nothing in the markup carries one: no script, no handler, no style, no data attribute.
    page = Page(r.text)
    assert "script" not in page.tags
    names = {n for n, _ in page.attrs}
    assert not [n for n in names if n.startswith(("on", "data-")) or n == "style"]
    classes = {c for n, v in page.attrs if n == "class" for c in v.split()}
    assert not [c for c in classes if VERDICT_WORDS.search(c) or "verdict" in c]
    assert "<title>Blind labelling" in r.text and not VERDICT_WORDS.search(
        r.text.split("</title>")[0]
    )

    # 3. No link to a page that shows a result, and every linked resource is free of them too.
    targets = links(r.text) + [v for n, v in page.attrs if n == "href"]
    for url in set(targets):
        assert url.startswith("/") and ".json" not in url and "report" not in url, url
        assert url == "/label" or not url.startswith(
            ("/scans", "/api/scans/" + str(scan) + "/report")
        ), url
    fetched = 0
    for url in {u for u in targets if u.startswith(("/static/", "/api/"))}:
        res = a.get(url)
        assert res.status_code == 200, url
        if res.headers["content-type"].startswith(("text/", "application/json")):
            assert not VERDICT_WORDS.search(res.text) and not [
                p for p in PLANTED.values() if p in res.text
            ], url
        fetched += 1
    assert fetched >= 2  # the stylesheet and a screenshot
    assert "/static/report.css" not in targets  # its class names are verdict names

    # 4. The same scan in assisted mode is the foil: there the planted strings are shown.
    sql(app, "UPDATE scans SET target_url = 'https://dev.test/' WHERE id = :s", s=scan)
    assisted = a.get(f"/label/{scan}/assisted")
    assert assisted.status_code == 200
    assert all(p in assisted.text for p in PLANTED.values())
    assert VERDICT_WORDS.search(assisted.text)


def test_the_blind_page_is_built_without_the_report(app, labels):
    a = sign_up(app, "a@example.test")
    scan = finished_scan(app, a, "https://test.test/")
    sql(
        app,
        'UPDATE scans SET report = \'{"not": "a report"}\'::jsonb WHERE id = :s',
        s=scan,
    )
    assert (
        a.get(f"/label/{scan}/blind").status_code == 200
    )  # would raise if it parsed the report
    assert (
        sql(
            app,
            "SELECT count(*) FROM audit_log WHERE action = 'report-viewed' AND target = :s",
            s=scan,
        )[0][0]
        == 0
    )


def test_sec_xss_01_blind_text_is_escaped_and_there_is_no_script(app, labels):
    a = sign_up(app, "a@example.test")
    hostile = '<script>alert(1)</script><img src=x onerror=alert(2)> "quoted"'
    scan = finished_scan(app, a, "https://test.test/", policy=hostile)
    r = a.get(f"/label/{scan}/blind")
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in r.text
    page = Page(r.text)
    assert "script" not in page.tags
    assert not [n for n, _ in page.attrs if n.startswith("on")]


# --- saving labels, in each mode ---


def blind_form(c, scan, **fields):
    page = c.get(f"/label/{scan}/blind")
    return c.post(f"/label/{scan}/blind", data={"csrf_token": token(page), **fields})


def test_sec_xss_05_a_site_is_labelled_blind_and_the_csv_has_one_row_per_check(app, labels):
    a = sign_up(app, "asha@example.test")
    scan = finished_scan(app, a, "https://test.test/")
    r = blind_form(a, scan, answer_N1="yes", found_N1=["policy", "page"], evidence_url_N1="https://test.test/",
                   evidence_N1='Footer link "Privacy Policy"', notes_N1="=HYPERLINK(1)",
                   answer_C1="no", found_C1="runtime", evidence_C1="request to a tracker",
                   answer_K2="na", found_K2="policy", evidence_K2="x", answer_N2="")  # fmt: skip
    assert (
        r.status_code == 303 and r.headers["location"] == f"/label/{scan}/blind?saved=3"
    )
    got = {x["check_id"]: x for x in rows(labels, "asha")}
    assert sorted(got) == ["C1", "K2", "N1"]  # N2 was left empty: no row
    n1 = got["N1"]
    assert (n1["label_set"], n1["mode"], n1["labeller"], n1["domain"]) == (
        "test",
        "blind",
        "asha",
        "test.test",
    )
    assert (n1["answer"], n1["found_in"], n1["evidence"]) == (
        "yes",
        "policy+page",
        'Footer link "Privacy Policy"',
    )
    assert n1["notes"] == "'=HYPERLINK(1)"  # a spreadsheet will not run it
    assert (n1["tool_verdict"], n1["tool_correct"], n1["scan_id"]) == ("", "", scan)
    assert n1["codebook_version"] == labelling.codebook()[0] != "unknown"
    assert (
        datetime.fromisoformat(n1["saved_at"]).tzinfo
        and n1["date"] == n1["saved_at"][:10]
    )
    assert (got["K2"]["answer"], got["K2"]["found_in"], got["K2"]["evidence"]) == (
        "na",
        "",
        "",
    )  # empty for na

    # Saving again replaces the row for that site, check and mode; it never adds a second.
    blind_form(a, scan, answer_N1="no", evidence_N1="changed")
    again = rows(labels, "asha")
    assert len(again) == 3 and {x["check_id"]: x for x in again}["N1"]["answer"] == "no"
    # The page comes back with the saved answer chosen, and the text without the guard.
    page = a.get(f"/label/{scan}/blind").text
    assert 'name="answer_N1" value="no" checked' in page and 'role="status"' not in page
    assert "Saved 1 label." in a.get(f"/label/{scan}/blind?saved=1").text
    # Not an answer the codebook allows: refused, nothing written.
    assert blind_form(a, scan, answer_N3="maybe").status_code == 400
    assert blind_form(a, scan, answer_N3="yes", found_N3="elsewhere").status_code == 400
    assert len(rows(labels, "asha")) == 3
    # The labeller is the person: another account writes its own file.
    b = sign_up(app, "bo@example.test")
    assert b.get(f"/label/{scan}/blind").status_code == 404  # not b's scan
    assert (labels / "asha.csv").exists() and not (labels / "bo.csv").exists()


def assisted_form(c, scan, **fields):
    page = c.get(f"/label/{scan}/assisted")
    return c.post(f"/label/{scan}/assisted", data={"csrf_token": token(page), **fields})


def test_a_dev_site_is_labelled_assisted_right_or_wrong(app, labels):
    a = sign_up(app, "asha@example.test")
    scan = finished_scan(app, a, "https://dev.test/")
    expect = {  # check -> its planted verdict, from the order the report was built in
        cid: VERDICTS[i % 4]
        for i, cid in enumerate(reversed(list(labelling.codebook()[1])))
    }
    page = a.get(f"/label/{scan}/assisted")
    assert (
        "Done well" in page.text and "Cannot determine" in page.text
    )  # the tool's answers
    assert page.text.index(">N1</span>") < page.text.index(
        ">S1</span>"
    )  # codebook order
    assert (
        sql(
            app,
            "SELECT count(*) FROM audit_log WHERE action = 'report-viewed' AND target = :s",
            s=scan,
        )[0][0]
        == 1
    )
    ids = list(expect)
    right, wrong, wrong_blank = ids[0], ids[1], ids[2]
    r = assisted_form(a, scan, **{f"right_{right}": "right", f"notes_{right}": "agree",
                                  f"right_{wrong}": "wrong", f"answer_{wrong}": "yes",
                                  f"right_{wrong_blank}": "wrong", f"notes_{wrong_blank}": "no idea"})  # fmt: skip
    assert r.status_code == 303 and r.headers["location"].endswith("?saved=3")
    got = {x["check_id"]: x for x in rows(labels, "asha")}
    assert (
        got[right]["tool_correct"] == "yes"
        and got[right]["tool_verdict"] == expect[right]
    )
    assert (
        got[right]["answer"] == labelling.TOOL_ANSWER[expect[right]]
        and got[right]["notes"] == "agree"
    )
    assert got[wrong]["tool_correct"] == "no" and got[wrong]["answer"] == "yes"
    assert got[wrong]["tool_verdict"] == expect[wrong]
    assert (
        got[wrong_blank]["answer"] == "" and got[wrong_blank]["tool_correct"] == "no"
    )  # nothing guessed
    assert {x["mode"] for x in got.values()} == {"assisted"} and {
        x["label_set"] for x in got.values()
    } == {"dev"}
    # A form cannot name the tool's verdict: it comes from our database.
    assisted_form(
        a, scan, **{f"right_{right}": "right", f"tool_verdict_{right}": "pass"}
    )
    assert {x["check_id"]: x for x in rows(labels, "asha")}[right][
        "tool_verdict"
    ] == expect[right]
    assert assisted_form(a, scan, **{f"right_{right}": "maybe"}).status_code == 400
    # Blind rows for the same dev site sit beside the assisted ones, never replacing them.
    blind_form(a, scan, **{f"answer_{right}": "yes"})
    assert sorted(
        x["mode"] for x in rows(labels, "asha") if x["check_id"] == right
    ) == ["assisted", "blind"]


# --- the mode follows the site's split ---


def test_the_mode_is_tied_to_the_sites_split(app, labels, monkeypatch, tmp_path):
    a = sign_up(app, "asha@example.test")
    test_site = finished_scan(app, a, "https://www.test.test/")  # a subdomain counts
    dev_site = finished_scan(app, a, "https://dev.test/")
    study = finished_scan(app, a, "https://study.test/")
    unlisted = finished_scan(app, a, "https://elsewhere.test/")
    for scan in (
        test_site,
        study,
        unlisted,
    ):  # blind only: the tool's answer is never shown
        assert a.get(f"/label/{scan}/blind").status_code == 200
        r = a.get(f"/label/{scan}/assisted")
        assert r.status_code == 403 and "can only be labelled blind" in r.text
        assert "Done well" not in r.text and PLANTED["fix"] not in r.text
        denied = a.post(f"/label/{scan}/assisted", data={"csrf_token": token(a.get("/label")),
                                                         "right_N1": "right"})  # fmt: skip
        assert denied.status_code == 403
    assert rows(labels, "asha") == []  # a refused post wrote nothing
    assert a.get(f"/label/{dev_site}/assisted").status_code == 200
    assert a.get(f"/label/{dev_site}/blind").status_code == 200
    blind_form(a, test_site, answer_N1="yes")
    blind_form(a, study, answer_N1="yes")
    assert {x["domain"]: x["label_set"] for x in rows(labels, "asha")} == {
        "test.test": "test",
        "study.test": "study",
    }
    # Without the sample file nothing is known to be dev: every site is blind only.
    monkeypatch.setattr(site, "SITES_CSV", tmp_path / "missing.csv")
    assert a.get(f"/label/{dev_site}/assisted").status_code == 403
    assert a.get(f"/label/{dev_site}/blind").status_code == 200
    assert a.get(f"/label/{dev_site}/other").status_code == 404

    index = a.get("/label")
    assert index.status_code == 200 and "unlisted" in index.text
    assert not VERDICT_WORDS.search(
        index.text
    )  # the list shows no score and no report link
    assert not [u for u in links(index.text) if u.startswith(("/scans", "/api"))]


# --- who may do it ---


def test_labelling_is_for_signed_in_owners_with_the_csrf_token(app, labels):
    a, b = sign_up(app, "a@example.test"), sign_up(app, "b@example.test")
    scan = finished_scan(app, a, "https://dev.test/")
    out = browser(app)
    for path in ("/label", f"/label/{scan}/blind", f"/label/{scan}/assisted"):
        r = out.get(path)
        assert r.status_code == 303 and r.headers["location"] == "/sign-in", path
    r = out.post(
        f"/label/{scan}/blind",
        data={"csrf_token": token(out.get("/sign-in")), "answer_N1": "yes"},
    )
    assert r.status_code == 303 and r.headers["location"] == "/sign-in"
    for mode in ("blind", "assisted"):  # someone else's scan is not found, and audited
        assert b.get(f"/label/{scan}/{mode}").status_code == 404
        r = b.post(
            f"/label/{scan}/{mode}",
            data={"csrf_token": token(b.get("/label")), "answer_N1": "yes"},
        )
        assert r.status_code == 404
    assert "dev.test" not in b.get("/label").text
    assert (
        sql(
            app,
            "SELECT count(*) FROM audit_log WHERE action = 'not-found' AND target = :s",
            s=scan,
        )[0][0]
        == 4
    )
    # No token, or a wrong one: refused, nothing written.
    for data in ({"answer_N1": "yes"}, {"answer_N1": "yes", "csrf_token": "x" * 64}):
        assert a.post(f"/label/{scan}/blind", data=data).status_code == 403
    assert rows(labels) == [] and rows(labels, "b") == []
    # A scan that has not finished cannot be labelled; one that does not exist is not found.
    queued = submit(a)
    assert a.get(f"/label/{queued}/blind").status_code == 409
    assert a.get(f"/label/{uuid4()}/blind").status_code == 404
    assert a.get("/label/not-a-uuid/blind").status_code == 422


def test_the_pages_work_with_the_real_codebook(app, labels):
    version, checks = labelling.codebook()
    assert len(version) == 12 and len(checks) == 23 and "X3" not in checks
    assert list(checks)[:3] == ["N1", "N2", "N3"] and checks["N1"]["lines"]
    assert not VERDICT_WORDS.search(
        " ".join(l for c in checks.values() for l in [c["title"], *c["lines"]])
    )
    assert labelling.labeller_of({"email": "../Asha K@x.in", "id": 1}) == "asha_k"
    assert labelling.labeller_of({"email": "...@x.in", "id": 7}) == "user7"
    assert (
        labelling.guard("=1+1\n+x") == "'=1+1 +x" and labelling.unguard("'=1") == "=1"
    )
    assert labelling.allowed_modes("dev") == (
        "blind",
        "assisted",
    ) and labelling.allowed_modes("test") == ("blind",)
