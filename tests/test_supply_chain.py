"""Task 4.9: an accepted vulnerability needs a written reason (scripts/supply_chain.py).

The audit and the secret scan themselves run in `make checks` and CI (they need the
network or docker); this tests only the exceptions file.
"""

import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "supply_chain", Path(__file__).parent.parent / "scripts" / "supply_chain.py"
)
supply_chain = importlib.util.module_from_spec(spec)
spec.loader.exec_module(supply_chain)


def test_exceptions_need_a_reason(tmp_path):
    f = tmp_path / "exceptions.txt"
    f.write_text("# comment\n\nGHSA-aaaa-bbbb-cccc no fix yet, not reachable from our code\n")
    assert supply_chain.exceptions(f) == ["GHSA-aaaa-bbbb-cccc"]
    f.write_text("GHSA-aaaa-bbbb-cccc  # only a comment\n")
    with pytest.raises(SystemExit, match="needs a written reason"):
        supply_chain.exceptions(f)


def test_the_repository_exceptions_file_is_valid():
    supply_chain.exceptions()
