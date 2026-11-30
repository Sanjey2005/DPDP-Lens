"""Task 4.9: an accepted vulnerability needs a written reason (scripts/supply_chain.py).

The audit and the secret scan themselves run in `make checks` and CI (they need the
network or docker). Here they run only when DPDP_SUPPLY_CHAIN_TESTS=1, which
`make security-report` sets (task 4.8): there a skip counts as a failure, so the status
table shows a real run. A plain `uv run pytest` stays offline and skips them.
"""

import importlib.util
import os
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


needs_run = pytest.mark.skipif(
    os.environ.get("DPDP_SUPPLY_CHAIN_TESTS") != "1",
    reason="network or docker: set DPDP_SUPPLY_CHAIN_TESTS=1 (make security-report does)",
)


@needs_run
def test_sec_secret_02_secret_scan_of_history_and_tree_finds_nothing():
    """T50: gitleaks (pinned) over every commit and every file git would commit."""
    assert supply_chain.secrets() == 0


@needs_run
def test_sec_secret_05_dependency_audit_finds_no_known_vulnerability():
    """T53: uv audit of uv.lock against OSV; only written-down exceptions pass."""
    assert supply_chain.deps() == 0
