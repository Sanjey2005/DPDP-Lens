"""Validator for the site sample, run on made-up data only (CI never sees the real file)."""

import csv
import importlib.util
import io
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "sample_sites.py"
spec = importlib.util.spec_from_file_location("sample_sites", SCRIPT)
sample_sites = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sample_sites)


def made_up_rows():
    rows = [
        {
            "domain": f"site{i}.sector{s}.example",
            "name": f"Made Up {s}-{i}",
            "sector": f"sector{s}",
            "child_directed": "false",
            "split": "",
        }
        for s in range(10)
        for i in range(15)
    ]
    sample_sites.assign_split(rows)
    return rows


def validate(rows):
    """Round-trip through CSV text, so the test covers the parsing too."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    buf.seek(0)
    return sample_sites.validate(buf)


def test_good_file_passes():
    assert validate(made_up_rows()) == []


def test_split_counts_and_is_independent_of_row_order():
    rows = made_up_rows()
    for s in range(10):
        splits = [r["split"] for r in rows if r["sector"] == f"sector{s}"]
        counts = (splits.count("dev"), splits.count("test"), splits.count("study"))
        assert counts == (1, 5, 9)
    shuffled = [dict(r, split="") for r in reversed(rows)]
    sample_sites.assign_split(shuffled)
    assert {r["domain"]: r["split"] for r in shuffled} == {
        r["domain"]: r["split"] for r in rows
    }


@pytest.mark.parametrize(
    ("column", "value", "message"),
    [
        ("domain", "site1.sector0.example", "duplicate domain"),
        ("domain", "Site0.sector0.example", "bad domain"),
        ("domain", "https://site0.example", "bad domain"),
        ("domain", "www.site0.example", "bad domain"),
        ("domain", "site0.example/home", "bad domain"),
        ("name", " ", "empty name"),
        ("child_directed", "yes", "child_directed"),
        ("sector", "sector1", "sites, expected 15"),
        ("split", "train", "split"),
    ],
)
def test_one_bad_value_fails(column, value, message):
    rows = made_up_rows()
    rows[0][column] = value
    assert any(message in e for e in validate(rows))


def test_hand_edited_split_fails():
    rows = made_up_rows()
    dev = next(r for r in rows if r["split"] == "dev")
    study = next(
        r for r in rows if r["sector"] == dev["sector"] and r["split"] == "study"
    )
    dev["split"], study["split"] = "study", "dev"  # counts stay right, draw does not
    assert any("seeded draw" in e for e in validate(rows))


def test_missing_row_fails():
    assert any("150" in e for e in validate(made_up_rows()[1:]))


def test_wrong_columns_fail():
    assert any("columns" in e for e in sample_sites.validate(io.StringIO("domain\n")))


def test_main_exit_codes(tmp_path):
    path = tmp_path / "sites.csv"
    rows = [dict(r, split="") for r in made_up_rows()]
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    assert sample_sites.main([str(path)]) == 1  # no split yet
    assert sample_sites.main([str(path), "--assign"]) == 0
    assert sample_sites.main([str(path)]) == 0
    assert sample_sites.main([str(tmp_path / "missing.csv")]) == 1
