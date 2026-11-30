import subprocess
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent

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


def test_sec_secret_01_forbidden_flags_bad_paths():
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


def test_sec_secret_01_no_forbidden_file_is_tracked():
    out = subprocess.run(
        ["git", "ls-files"], capture_output=True, text=True, check=True
    ).stdout.splitlines()
    assert forbidden(out) == []


def test_sec_secret_04_ci_actions_pinned_by_hash_and_read_only():
    """T52: every third-party action is pinned by its full commit hash (a tag can be
    moved to other code), the workflow default is read-only, and no job asks for write
    rights except a GitHub Pages job (task 5.1)."""
    import re

    import yaml

    workflows = sorted((ROOT / ".github" / "workflows").glob("*.y*ml"))
    assert workflows
    for path in workflows:
        flow = yaml.safe_load(path.read_text())
        assert flow.get("permissions") == {"contents": "read"}, path.name
        for name, job in flow["jobs"].items():
            for step in job.get("steps", []):
                uses = step.get("uses")
                if uses and not uses.startswith("./"):
                    assert re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", uses), uses
            rights = job.get("permissions") or {}
            if isinstance(rights, str):
                rights = {"all": rights}
            if "write" in rights.values():
                assert "pages" in name, (path.name, name)
