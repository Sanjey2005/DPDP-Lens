"""Build the security status table from a test run (task 4.8): ``make security-report``.

1. Runs every security test (``pytest -k test_sec_``) with a JUnit XML report, or reads
   one given with ``--junit``.
2. Reads the threat rows (T1, T2, ...) and their test IDs (``SEC-<AREA>-NN``) from
   ``docs/threat-model.md`` section 2, and the "rows without a test of their own" table
   in its section 5.
3. A test's IDs come from its name only (threat model section 1.3):
   ``test_sec_ssrf_05_06_and_07_...``, ``test_sec_ssrf_01_to_09_...``, and a second area
   as ``..._and_sec_abuse_01_...``.
4. Writes ``docs/security-status.md`` and exits 1 unless every row has a passing test or
   is a written-down leftover risk. A skipped test does not count as passing.

Nothing in the table is typed by hand. Docs: docs/how-it-works/security-report.md.
"""

import argparse
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / "docs" / "threat-model.md"
OUT = ROOT / "docs" / "security-status.md"
JUNIT = ROOT / "results" / "raw" / "security-junit.xml"  # git-ignored, like all raw results

SEC_ID = re.compile(r"SEC-([A-Z]+)-(\d\d)")
ROW = re.compile(r"^\|\s*(T\d+)\s*\|(.*)$")
ROW_ID = re.compile(r"T\d+")
NAME_IDS = re.compile(r"sec_([a-z]+)((?:_(?:and_|to_)?\d\d)+)")


def ids_in_name(name: str) -> set[str]:
    """The test IDs a test function's name carries."""
    found = set()
    for area, numbers in NAME_IDS.findall(name.split("[")[0]):
        parts = re.findall(r"(to_)?(\d\d)", numbers)
        nums: list[int] = []
        for to, n in parts:
            if to and nums:
                nums += range(nums[-1] + 1, int(n) + 1)
            else:
                nums.append(int(n))
        found |= {f"SEC-{area.upper()}-{n:02d}" for n in nums}
    return found


def threat_rows(text: str) -> list[dict]:
    """Section 2's rows: id, threat, test IDs (from the Test column, the 8th)."""
    rows = []
    for line in text.splitlines():
        if m := ROW.match(line):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) < 9:  # a T-number in another table (section 5's), not a row
                continue
            rows.append({"id": m.group(1), "threat": cells[1],
                         "tests": sorted({f"SEC-{a}-{n}" for a, n in SEC_ID.findall(cells[7])})})  # fmt: skip
    return rows


def leftovers(text: str) -> dict[str, str]:
    """Section 5's table of test IDs with no test of their own: ID -> why. A row number
    (``T12``) there excuses a row whose Test column names no ID."""
    part = text.split("<!-- leftover-tests -->")
    if len(part) < 3:
        return {}
    out = {}
    for line in part[1].splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and (SEC_ID.fullmatch(cells[0]) or ROW_ID.fullmatch(cells[0])):
            out[cells[0]] = cells[1]
    return out


def results(junit: Path) -> dict[str, list[tuple[str, str]]]:
    """Test ID -> [(test, outcome)], outcome one of passed, failed, skipped."""
    by_id = defaultdict(list)
    for case in ET.parse(junit).iter("testcase"):
        name = case.get("name", "")
        if case.find("failure") is not None or case.find("error") is not None:
            outcome = "failed"
        elif case.find("skipped") is not None:
            outcome = "skipped"
        else:
            outcome = "passed"
        test = f"{case.get('classname', '').rsplit('.', 1)[-1]}::{name}"
        for sec in ids_in_name(name):
            by_id[sec].append((test, outcome))
    return by_id


def status(row: dict, by_id: dict, left: dict) -> tuple[str, list[str]]:
    if not row["tests"]:  # a row with nothing to prove it is never a pass
        if row["id"] in left:
            return "leftover risk", [f"no test ID: leftover risk ({left[row['id']]})"]
        return "NO TEST ID", ["the Test column names no SEC- ID"]
    notes, states = [], []
    for sec in row["tests"]:
        runs = by_id.get(sec, [])
        if runs:
            outcomes = {o for _, o in runs}
            states.append("failed" if "failed" in outcomes else
                          "skipped" if "skipped" in outcomes else "passed")  # fmt: skip
            notes.append(f"{sec}: {len(runs)} {'test' if len(runs) == 1 else 'tests'}"
                         + ("" if states[-1] == "passed" else f" ({states[-1]})"))  # fmt: skip
        elif sec in left:
            states.append("leftover")
            notes.append(f"{sec}: leftover risk ({left[sec]})")
        else:
            states.append("missing")
            notes.append(f"{sec}: no test")
    for word in ("failed", "missing", "skipped"):
        if word in states:
            return word.upper(), notes
    return ("pass" if "leftover" not in states else
            "pass, with leftover" if "passed" in states else "leftover risk"), notes  # fmt: skip


def build(junit: Path, model_text: str) -> tuple[str, bool]:
    rows, left, by_id = threat_rows(model_text), leftovers(model_text), results(junit)
    known = {s for r in rows for s in r["tests"]}
    unknown = sorted(set(by_id) - known)
    lines, ok, counts = [], not unknown, defaultdict(int)
    for row in rows:
        state, notes = status(row, by_id, left)
        counts[state] += 1
        ok &= state in ("pass", "pass, with leftover", "leftover risk")
        lines.append(f"| {row['id']} | {row['threat'][:90]} | {state} | {'; '.join(notes)} |")
    total = sum(1 for runs in by_id.values() for _ in runs)
    passed = sum(1 for runs in by_id.values() for _, o in runs if o == "passed")
    when = datetime.fromtimestamp(junit.stat().st_mtime, UTC).strftime("%Y-%m-%d %H:%M UTC")
    head = [
        "# Security status",
        "",
        ("Generated by `make security-report` (scripts/security_report.py) from the test run "
        f"of {when}; do not edit by hand. Rows and test IDs come from "
        "`docs/threat-model.md`; a test's IDs come from its name; leftover risks are in "
        "section 5 of the threat model."),
        "",
        f"Rows: {len(rows)}. " + ", ".join(f"{k}: {v}" for k, v in sorted(counts.items()))
        + f". Test results carrying an ID: {total}, passed: {passed}.",
        "",
    ]
    if unknown:
        head += [f"**Tests name IDs the threat model does not have:** {', '.join(unknown)}", ""]
    head += ["| Row | Threat | Status | Tests |", "|---|---|---|---|"]
    return "\n".join(head + lines) + "\n", ok


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--junit", type=Path, help="read this JUnit XML instead of running")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    junit, run_ok = args.junit, True
    if junit is None:
        junit = JUNIT
        junit.parent.mkdir(parents=True, exist_ok=True)
        junit.unlink(missing_ok=True)  # never a table from an older run
        # The security tests, the check that the threat model parses, and the supply-chain
        # runs (network and docker) that a plain pytest skips.
        env = {**os.environ, "DPDP_SUPPLY_CHAIN_TESTS": "1"}
        run = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                              "-k", "test_sec_ or test_the_real_threat_model_parses",
                              f"--junitxml={junit}"], cwd=ROOT, env=env, check=False)  # fmt: skip
        run_ok = run.returncode == 0
        if not junit.is_file():
            print(f"pytest wrote no {junit.name} (exit {run.returncode})", file=sys.stderr)
            return 1
    table, ok = build(junit, MODEL.read_text("utf-8"))
    args.out.write_text(table, "utf-8")
    print(table.split("| Row |")[0].strip())
    print(f"written: {args.out.relative_to(ROOT) if args.out.is_relative_to(ROOT) else args.out}")
    if not run_ok:
        print("pytest failed: see its output above", file=sys.stderr)
    return 0 if ok and run_ok else 1


if __name__ == "__main__":
    sys.exit(main())
