"""The security status builder (task 4.8): names to IDs, and a row's status."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("security_report", ROOT / "scripts" / "security_report.py")
report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report)

MODEL = """
| T1 | A | E | A4 | B3 | c | w | SEC-BRW-01: something | 2.5 |
| T2 | B | I | A2 | B3 | c | w | SEC-SSRF-03 and SEC-SSRF-04 | 1.3 |
| T3 | C | T | A8 | B3 | c | w | SEC-QUEUE-01 | 1.1 |
| T4 | D | D | A9 | B3 | c | w | SEC-EVID-04 | 4.9 |
| T5 | E | D | A9 | B3 | c | w | SEC-SCAN-01 | 1.3 |
| T6 | F | D | A9 | B3 | c | w | a test still to be named | 1.3 |
| T7 | G | D | A9 | B3 | c | w | none possible | 1.3 |
<!-- leftover-tests -->
| Test | Why |
|---|---|
| SEC-EVID-04 | built by task 4.9 |
| T7 | not testable |
<!-- leftover-tests -->
"""
JUNIT = """<testsuites><testsuite>
<testcase classname="tests.test_a" name="test_sec_brw_01_and_sec_ssrf_03_to_04_x[p1]"/>
<testcase classname="tests.test_a" name="test_sec_queue_01_y"><failure/></testcase>
<testcase classname="tests.test_a" name="test_sec_scan_01_z"><skipped/></testcase>
</testsuite></testsuites>"""


def test_ids_in_name():
    assert report.ids_in_name("test_sec_scan_05_06_and_07_no_typing") == {
        "SEC-SCAN-05", "SEC-SCAN-06", "SEC-SCAN-07"}  # fmt: skip
    assert report.ids_in_name("test_sec_ssrf_01_to_04_api[x]") == {
        f"SEC-SSRF-0{n}" for n in range(1, 5)}  # fmt: skip
    assert report.ids_in_name("test_sec_queue_01_and_sec_abuse_01_limit") == {
        "SEC-QUEUE-01", "SEC-ABUSE-01"}  # fmt: skip
    assert report.ids_in_name("test_security_words_are_not_ids") == set()


def test_status_from_a_run(tmp_path):
    junit = tmp_path / "j.xml"
    junit.write_text(JUNIT)
    table, ok = report.build(junit, MODEL)
    status = {line.split("|")[1].strip(): line.split("|")[3].strip()
              for line in table.splitlines() if line.startswith("| T")}  # fmt: skip
    assert status == {"T1": "pass", "T2": "pass", "T3": "FAILED", "T4": "leftover risk",
                      "T5": "SKIPPED", "T6": "NO TEST ID", "T7": "leftover risk"}  # fmt: skip
    assert not ok


def test_the_real_threat_model_parses():
    text = (ROOT / "docs" / "threat-model.md").read_text("utf-8")
    rows = report.threat_rows(text)
    assert [r["id"] for r in rows] == [f"T{n}" for n in range(1, len(rows) + 1)]
    assert len(rows) >= 68 and all(r["tests"] for r in rows)
    named = {s for r in rows for s in r["tests"]} | {r["id"] for r in rows}
    assert set(report.leftovers(text)) <= named
