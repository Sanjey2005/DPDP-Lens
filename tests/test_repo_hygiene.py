import subprocess
from pathlib import PurePosixPath

FORBIDDEN_DIRS = ("evidence", "results/raw", "data/apks", "data/policies", ".cache")


def forbidden(paths):
    """Return the paths that must never be committed (CLAUDE.md rule 6)."""
    bad = []
    for p in paths:
        pp = PurePosixPath(p)
        s = pp.as_posix()
        if (
            s == "data/sites.csv"
            or any(s == d or s.startswith(d + "/") for d in FORBIDDEN_DIRS)
            or (pp.name.startswith(".env") and pp.name != ".env.example")
            or pp.name == "groq_keys.txt"
            or pp.suffix in (".apk", ".onnx")
            or (len(pp.parts) == 1 and pp.suffix == ".pdf")
        ):
            bad.append(p)
    return bad


def test_forbidden_flags_bad_paths():
    bad = [
        "data/sites.csv",
        "evidence/a/b.json",
        "results/raw/x.json",
        "data/apks/app.apk",
        "data/policies/P1.txt",
        ".env",
        ".env.local",
        "sub/app.apk",
        ".cache/models/x/tokenizer.json",
        "dpdp_lens/model.onnx",
        "proposal.pdf",
        "groq_keys.txt",
    ]
    assert forbidden(bad) == bad


def test_forbidden_allows_good_paths():
    good = [
        ".env.example",
        "README.md",
        "docs/paper.pdf",
        "results/summary.json",
        "data/rules.yaml",
        "dpdp_lens/cli.py",
    ]
    assert forbidden(good) == []


def test_no_forbidden_file_is_tracked():
    out = subprocess.run(
        ["git", "ls-files"], capture_output=True, text=True, check=True
    ).stdout.splitlines()
    assert forbidden(out) == []
