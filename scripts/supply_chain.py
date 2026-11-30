"""Supply-chain checks (task 4.9): `deps` audits uv.lock, `secrets` scans for secrets.

    uv run python scripts/supply_chain.py deps     # or: make deps-audit
    uv run python scripts/supply_chain.py secrets  # or: make secret-scan

deps: `uv audit` (OSV database) on the locked dependencies; a known vulnerability fails
it unless its id is in scripts/audit-exceptions.txt with a written reason.
secrets: gitleaks over the whole git history and over the files git would commit
(tracked and new, not ignored), so .env and groq_keys.txt are never read unless tracked,
and a tracked one fails by name. Values are redacted; only rule, file and line are shown.
Docs: docs/how-it-works/supply-chain.md.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXCEPTIONS = ROOT / "scripts" / "audit-exceptions.txt"
# Pinned by digest: the image is the tool, so a moved tag cannot change what runs. A
# gitleaks on PATH is used only if it is the same version.
GITLEAKS_VERSION = "8.30.1"
GITLEAKS_IMAGE = (
    f"ghcr.io/gitleaks/gitleaks:v{GITLEAKS_VERSION}@sha256:"
    "c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f"
)
NEVER_TRACKED = {"groq_keys.txt"}  # with .env*, see tests/test_repo_hygiene.py


def exceptions(path: Path = EXCEPTIONS) -> list[str]:
    """Vulnerability ids accepted on purpose: `ID  reason`, one per line, # comments."""
    ids = []
    for n, line in enumerate(path.read_text("utf-8").splitlines(), 1):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        vid, _, reason = line.partition(" ")
        if len(reason.split()) < 3:
            raise SystemExit(f"{path.name}:{n}: {vid} needs a written reason")
        ids.append(vid)
    return ids


def deps() -> int:
    ignore = [arg for vid in exceptions() for arg in ("--ignore", vid)]
    cmd = ["uv", "audit", "--locked", "--preview-features", "audit-command", *ignore]
    return subprocess.run(cmd, check=False, cwd=ROOT).returncode


def git(*args) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout


def local_gitleaks() -> bool:
    """A gitleaks on PATH of exactly the pinned version (else the image is used)."""
    if not shutil.which("gitleaks"):
        return False
    run = subprocess.run(["gitleaks", "version"], check=False, capture_output=True,
                         text=True)  # fmt: skip
    return run.stdout.strip().removeprefix("v") == GITLEAKS_VERSION


def gitleaks(args: list[str], mounts: list[Path], report: Path) -> list[dict]:
    """Run gitleaks (on PATH, else its pinned image) and return its redacted findings."""
    common = ["--redact", "--no-banner", "--exit-code", "0", "-f", "json"]
    config = ["-c", str(ROOT / ".gitleaks.toml")]
    if local_gitleaks():
        cmd = ["gitleaks", *args, *common, *config, "-r", str(report)]
    else:
        volumes = [a for m in {ROOT, *mounts} for a in ("-v", f"{m}:{m}:ro")]
        volumes += ["-v", f"{report.parent}:{report.parent}"]
        cmd = ["docker", "run", "--rm", "--network", "none", "--user",
               f"{os.getuid()}:{os.getgid()}", *volumes, "-w", str(ROOT),
               GITLEAKS_IMAGE, *args, *common, *config, "-r", str(report)]  # fmt: skip
    run = subprocess.run(cmd, check=False, capture_output=True, text=True)
    if run.returncode:  # an error, not a finding (--exit-code 0): gitleaks' own log
        raise SystemExit(f"gitleaks could not run:\n{run.stderr[-2000:]}")
    return json.loads(report.read_text("utf-8") or "[]")


def secrets() -> int:
    bad = []
    files = git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
    files = [f for f in files.split("\0") if f]
    for f in git("ls-files", "-z").split("\0"):  # tracked: never read, only named
        name = Path(f).name
        if name in NEVER_TRACKED or (name.startswith(".env") and name != ".env.example"):
            bad.append(f"tracked file {f}: must never be committed")
    git_dir = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir").strip())
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        tree = tmp / "tree"  # a copy of what git would commit, nothing ignored
        for f in files:
            src = ROOT / f
            if src.is_file() and not src.is_symlink():
                (tree / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, tree / f)
        (tmp / "out").mkdir()
        history = gitleaks(["git", "--log-opts=--all", str(ROOT)], [git_dir],
                           tmp / "out" / "history.json")  # fmt: skip
        current = gitleaks(["dir", str(tree)], [tree], tmp / "out" / "tree.json")
        for leak in history:
            bad.append(f"history {leak['Commit'][:10]} {leak['File']}:"
                       f"{leak['StartLine']} {leak['RuleID']}")  # fmt: skip
        for leak in current:
            where = Path(leak["File"]).relative_to(tree)
            bad.append(f"working tree {where}:{leak['StartLine']} {leak['RuleID']}")
    print(f"secret scan: git history (all branches) and {len(files)} files")
    for line in bad:
        print(f"found {line}")  # the value is redacted by gitleaks and never printed
    if bad:
        print("failing: remove the secret, rotate it, and rewrite history if committed")
        return 1
    print("no secrets found")
    return 0


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) == 2 else ""
    if which not in ("deps", "secrets"):
        raise SystemExit("usage: supply_chain.py deps|secrets")
    sys.exit(deps() if which == "deps" else secrets())
