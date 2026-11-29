"""Task 3.3: re-scan and compare.

The comparison is a pure function, tested on its own. The page is tested against two real
scans of one fake address whose pages change between the scans (tests/fakesites/versions);
no test touches a real website.
"""

import copy
import json
import re
from uuid import uuid4

import yaml
from fakesites.server import ROOT, FakeWeb
from test_report_page import PAYLOADS, check, report
from test_web_app import app as _app
from test_web_app import (
    assert_strict_headers,
    browser,
    sign_up,
    sql,
    submit,
    token,
)
from test_worker import FAST, real_worker_options

from dpdp_lens.cli import main
from dpdp_lens.compare import as_text, compare
from dpdp_lens.worker import Worker

app = _app  # the fixture of test_web_app: a throwaway database and the app on it
ANSWERS = yaml.safe_load((ROOT / "answers.yaml").read_text("utf-8"))["sites"]


def ids(items):
    return [i["id"] for i in items]


# --- the pure function ---


def test_fixed_still_open_and_new():
    old = report([
        check("A", "fail"), check("B", "fail"), check("C", "pass"), check("D", "pass"),
    ])  # fmt: skip
    new = report([
        check("A", "pass"), check("B", "fail"), check("C", "fail"), check("D", "pass"),
    ])  # fmt: skip
    got = compare(old, new)
    assert ids(got["fixed"]) == ["A"]
    assert ids(got["still_open"]) == ["B"]
    assert ids(got["new"]) == ["C"]
    assert got["changed"] == [] and got["unchanged"] == 1  # D, pass twice
    assert got["same_ruleset"] and got["score"] == (0.5, 0.5)
    # The new scan's fix text is what a failing item carries; before/after are named.
    assert got["new"][0]["fix"] == "Fix C" and got["new"][0]["before"] == "pass"
    assert got["fixed"][0]["after"] == "pass" and got["fixed"][0]["fix"] is None


def test_cannot_determine_and_not_applicable_are_never_called_fixed_or_new():
    # Every other pair of verdicts: not claimed as fixed, still open or new.
    undecided = ("cannot determine", "not applicable")
    old = report([
        check("F1", "fail"), check("F2", "fail"),  # fail -> undecided
        check("U1", undecided[0]), check("U2", undecided[1]),  # undecided -> fail
        check("P1", "pass"), check("P2", "pass"),  # pass -> undecided
        check("U3", undecided[0]), check("U4", undecided[1]),  # undecided -> pass
        check("U5", undecided[0]),  # undecided -> the other undecided
        check("S1", undecided[0]), check("S2", undecided[1]),  # same twice
    ])  # fmt: skip
    new = report([
        check("F1", undecided[0]), check("F2", undecided[1]),
        check("U1", "fail"), check("U2", "fail"),
        check("P1", undecided[0]), check("P2", undecided[1]),
        check("U3", "pass"), check("U4", "pass"),
        check("U5", undecided[1]),
        check("S1", undecided[0]), check("S2", undecided[1]),
    ])  # fmt: skip
    got = compare(old, new)
    assert got["fixed"] == got["still_open"] == got["new"] == []
    assert sorted(ids(got["changed"])) == sorted(
        ["F1", "F2", "U1", "U2", "P1", "P2", "U3", "U4", "U5"]
    )
    assert got["unchanged"] == 2
    by_id = {i["id"]: i for i in got["changed"]}
    assert (by_id["F1"]["before"], by_id["F1"]["after"]) == ("fail", "cannot determine")
    assert (
        by_id["F1"]["reason"] == "no facts from source: policy"
    )  # why, from the new scan


def test_a_check_one_scan_did_not_have_and_a_different_ruleset():
    old = report([check("A", "fail"), check("B", "pass"), check("GONE", "fail")],
                 ruleset_version="0.2.0")  # fmt: skip
    new = report(
        [
            check("A", "pass", rule_version=2),  # the rule itself changed too
            check("B", "fail"),
            check("ADDED_FAIL", "fail"),  # not there before, fails now: new
            check("ADDED_PASS", "pass"),  # not there before, passes: not "fixed"
        ],
        ruleset_version="0.3.0",
    )
    got = compare(old, new)
    assert not got["same_ruleset"] and got["ruleset"] == ("0.2.0", "0.3.0")
    assert ids(got["fixed"]) == ["A"] and got["fixed"][0]["rule_changed"]
    assert ids(got["new"]) == ["B", "ADDED_FAIL"]
    assert not got["new"][0]["rule_changed"]
    # A failing check that is no longer there is not "fixed"; a new passing one is not news.
    assert sorted(ids(got["changed"])) == ["ADDED_PASS", "GONE"]
    assert {i["id"]: i["before"] for i in got["changed"]} == {
        "ADDED_PASS": "not checked", "GONE": "fail"
    }  # fmt: skip
    assert "rule set 0.2.0 against 0.3.0" in as_text(got)


def test_heaviest_first_and_inputs_untouched():
    old = report([check("L", "fail", weight=1.0), check("H", "fail", weight=3.0),
                  check("I", "fail", weight=0)])  # fmt: skip
    new = copy.deepcopy(old)
    before = copy.deepcopy(old)
    got = compare(old, new)
    assert ids(got["still_open"]) == ["H", "L", "I"]
    assert not got["still_open"][2]["scored"]  # an indicator
    assert old == before and new == before


def test_the_command_line_compares_two_report_files(tmp_path, capsys):
    a, b = tmp_path / "old.json", tmp_path / "new.json"
    a.write_text(json.dumps(report([check("A", "fail"), check("B", "fail")])))
    b.write_text(json.dumps(report([check("A", "pass"), check("B", "fail")])))
    assert main(["compare", str(a), str(b)]) == 0
    out = capsys.readouterr().out
    assert "Fixed (failed before, passes now): 1" in out and "A  Check A" in out
    assert "Still open (failed both times): 1" in out and "B  Check B" in out
    assert "New (passed or was not checked before, fails now): 0" in out
    # Not a report: a plain message and exit code 2, never a traceback.
    (tmp_path / "bad.json").write_text("{}")
    assert main(["compare", str(a), str(tmp_path / "bad.json")]) == 2
    assert main(["compare", str(a), str(tmp_path / "missing.json")]) == 2
    assert "cannot compare" in capsys.readouterr().err


# --- the pages ---

URL = "https://bare-policy.test/"
# The second version of the address (tests/fakesites/versions/bare-policy-v2): the notice
# now itemises name and email, gives a purpose, and says how to withdraw consent; the
# sign-up form's consent box is now pre-ticked. The withdrawal line names a privacy@
# address, which also makes N8 (a contact for data questions) pass: my first guess left
# N8 out, the first run showed it, and on reading the page it is right.
FIXED = {"N2", "N3", "N4", "N8", "X2"}
NEW = {"C5"}


def sections(page: str) -> dict[str, list[str]]:
    """Check ids in each list of the compare page."""
    found = {}
    for kind, body in re.findall(
        r'<section id="(\w+)">(.*?)</section>', page, re.DOTALL
    ):
        found[kind] = re.findall(r"<strong>(\w+)</strong>", body)
    return found


def run_all(worker):
    while worker.run_once():
        pass


def test_two_versions_of_a_fake_site_give_the_right_three_lists(app, postgres_url):
    old_fails = {
        c for c, (verdict, _) in ANSWERS["bare-policy"].items() if verdict == "fail"
    }
    assert (
        FIXED <= old_fails and not NEW & old_fails
    )  # consistent with the answer table
    # N5b, the unscored per-right indicator, is not in the answer table; it fails both times.
    still_open = (old_fails - FIXED) | {"N5b"}

    me = sign_up(app, "a@example.test")
    with FakeWeb() as web:
        worker = Worker(postgres_url, app.state.evidence_root,
                        scan_options=real_worker_options(web), **FAST)  # fmt: skip
        first = submit(me, URL)
        run_all(worker)
        web.versions["bare-policy"] = "bare-policy-v2"
        r = me.post(
            f"/scans/{first}/rescan",
            data={"csrf_token": token(me.get(f"/scans/{first}"))},
        )
        assert r.status_code == 303, r.text
        second = r.headers["location"].rsplit("/", 1)[1]
        assert second != first
        run_all(worker)

    status = {
        r[0]: r[1:] for r in sql(app, "SELECT id::text, status, target_url FROM scans")
    }
    assert status == {first: ("done", URL), second: ("done", URL)}  # the same address
    for scan in (first, second):  # each submission, the re-scan too, has its audit row
        rows = sql(app, "SELECT 1 FROM audit_log WHERE action = 'scan-submitted'"
                   " AND target = :s", s=scan)  # fmt: skip
        assert len(rows) == 1

    # The compare page, with an explicit pair and as "against the previous scan".
    auto = me.get(f"/scans/{second}/compare")
    assert (
        auto.status_code == 303
        and auto.headers["location"] == f"/scans/{first}/compare/{second}"
    )
    page = me.get(auto.headers["location"])
    assert page.status_code == 200
    assert_strict_headers(page)
    got = sections(page.text)
    assert set(got["fixed"]) == FIXED
    assert set(got["still_open"]) == still_open
    assert set(got["new"]) == NEW
    assert not set(got["changed"]) & (FIXED | NEW | still_open)  # nothing double-listed
    assert "rule sets" not in page.text  # the same rule set both times: no warning
    # Reversed, the same lists swap roles.
    back = sections(me.get(f"/scans/{second}/compare/{first}").text)
    assert set(back["fixed"]) == NEW and set(back["new"]) == FIXED

    # The scans list and progress page offer the buttons.
    assert f"/scans/{first}/rescan" in me.get("/scans").text
    assert f"/scans/{second}/compare" in me.get(f"/scans/{second}").text


# --- owner only, and escaping ---


def add_done_scan(app, email, url, checks, **kw):
    [(user,)] = sql(app, "SELECT id FROM users WHERE email = :e", e=email)
    data = report(checks, **{"target": url, **kw})
    return str(sql(
        app,
        "INSERT INTO scans (user_id, target_url, status, report, ruleset_version)"
        " VALUES (:u, :url, 'done', CAST(:r AS jsonb), :v) RETURNING id",
        u=user, url=url, r=json.dumps(data), v=data["ruleset_version"],
    )[0][0])  # fmt: skip


def test_comparing_with_someone_elses_scan_is_not_found(app):
    a, b = sign_up(app, "a@example.test"), sign_up(app, "b@example.test")
    a1 = add_done_scan(app, "a@example.test", "https://a.test/", [check("X", "fail")])
    a2 = add_done_scan(app, "a@example.test", "https://a.test/", [check("X", "pass")])
    b1 = add_done_scan(app, "b@example.test", "https://a.test/", [check("X", "pass")])
    assert "Fixed" in a.get(f"/scans/{a1}/compare/{a2}").text  # the owner can

    gone = b.get(f"/scans/{uuid4()}/compare/{uuid4()}")
    for path in (f"/scans/{a1}/compare/{a2}", f"/scans/{a1}/compare/{b1}",
                 f"/scans/{b1}/compare/{a1}", f"/scans/{a1}/compare"):  # fmt: skip
        r = b.get(path)
        assert r.status_code == 404 and "scan not found" in r.text, path
        assert "a.test" not in r.text
    assert gone.status_code == 404
    # B's own scan has no earlier scan of its own: even though A scanned the same address.
    r = b.get(f"/scans/{b1}/compare")
    assert r.status_code == 404 and "no earlier finished scan" in r.text

    # B cannot re-scan A's scan: not found, nothing queued, and it is audited.
    before = sql(app, "SELECT count(*) FROM scans")[0][0]
    r = b.post(f"/scans/{a1}/rescan", data={"csrf_token": token(b.get("/scans"))})
    assert r.status_code == 404 and "scan not found" in r.text
    assert sql(app, "SELECT count(*) FROM scans")[0][0] == before
    assert sql(app, "SELECT count(*) FROM jobs")[0][0] == 0
    rows = sql(app, "SELECT detail->>'route' FROM audit_log WHERE action = 'not-found'"
               " AND target = :s", s=a1)  # fmt: skip
    assert "status" in [r[0] for r in rows] and "report" in [r[0] for r in rows]
    # Signed out: sent to sign-in, nothing queued.
    out = browser(app)
    for path in (f"/scans/{a1}/compare", f"/scans/{a1}/compare/{a2}"):
        assert out.get(path).headers["location"] == "/sign-in"
    r = out.post(f"/scans/{a1}/rescan", data={"csrf_token": token(out.get("/sign-in"))})
    assert (
        r.headers["location"] == "/sign-in"
        and sql(app, "SELECT count(*) FROM jobs")[0][0] == 0
    )
    # No token: refused, as for every post.
    assert a.post(f"/scans/{a1}/rescan", data={}).status_code == 403


def test_rescan_goes_through_the_submit_path_and_its_limits(app):
    a = sign_up(app, "a@example.test")
    scan = add_done_scan(app, "a@example.test", "https://a.test/", [check("X", "fail")])
    form = {"csrf_token": token(a.get(f"/scans/{scan}"))}
    r = a.post(f"/scans/{scan}/rescan", data=form)
    assert r.status_code == 303
    new = r.headers["location"].rsplit("/", 1)[1]
    [(url, kind, jobs)] = sql(
        app,
        "SELECT target_url, kind, (SELECT count(*) FROM jobs WHERE scan_id = s.id)"
        " FROM scans s WHERE id = :s",
        s=new,
    )  # fmt: skip
    assert (url, kind, jobs) == ("https://a.test/", "private", 1)
    rows = sql(app, "SELECT 1 FROM audit_log WHERE action = 'scan-submitted'"
               " AND target = :s", s=new)  # fmt: skip
    assert len(rows) == 1
    # The daily limit applies.
    sql(app, "UPDATE users SET daily_scan_limit = 1")
    r = a.post(f"/scans/{scan}/rescan", data=form)
    assert r.status_code == 429 and "daily scan limit" in r.text
    assert sql(app, "SELECT count(*) FROM scans")[0][0] == 2
    # The deny list applies.
    import os

    sql(app, "UPDATE users SET daily_scan_limit = 10")
    with open(os.environ["DPDP_DENY_LIST"], "w") as f:
        f.write("a.test\n")
    r = a.post(f"/scans/{scan}/rescan", data=form)
    assert r.status_code == 403 and "asked not to be scanned" in r.text
    assert sql(app, "SELECT count(*) FROM scans")[0][0] == 2


def test_compare_page_shows_hostile_content_as_text(app):
    a = sign_up(app, "a@example.test")
    hostile = PAYLOADS[0]
    old = [check("H1", "fail", title=hostile, fix=hostile, basis=hostile),
           check("H2", "fail", title=hostile)]  # fmt: skip
    new = [check("H1", "fail", title=hostile, fix=hostile, basis=hostile),
           check("H2", "cannot determine", title=hostile, reason=hostile)]  # fmt: skip
    one = add_done_scan(app, "a@example.test", "https://a.test/", old,
                        ruleset_version="0.1.0")  # fmt: skip
    two = add_done_scan(app, "a@example.test", "https://a.test/", new,
                        ruleset_version="0.2.0", target=hostile)  # fmt: skip
    page = a.get(f"/scans/{one}/compare/{two}")
    assert page.status_code == 200
    assert "<script" not in page.text.lower() and hostile not in page.text
    assert not re.search(r"<[^>]+\son\w+=", page.text)
    assert "&lt;" in page.text  # shown, as text
    # Different rule sets and different addresses are both said on the page.
    assert "different rule sets (0.1.0 and 0.2.0)" in page.text
    assert "different addresses" in page.text
    got = sections(page.text)
    assert got["still_open"] == ["H1"] and got["changed"] == ["H2"]
    assert got["fixed"] == got["new"] == []
    assert_strict_headers(page)


def test_a_scan_that_is_not_ready_cannot_be_compared(app):
    a = sign_up(app, "a@example.test")
    done = add_done_scan(app, "a@example.test", "https://a.test/", [check("X", "pass")])
    queued = submit(a)
    r = a.get(f"/scans/{done}/compare/{queued}")
    assert r.status_code == 404 and "not ready" in r.text
