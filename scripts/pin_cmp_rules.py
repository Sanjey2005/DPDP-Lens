"""Rebuild dpdp_lens/collect/cmp_rules.json from a local Consent-O-Matic checkout.

Consent-O-Matic (MIT, CAVI, Aarhus University) keeps one JSON rule file per consent
banner product. We keep only what detection needs: for each product, the CSS selectors
of its "showing" matcher (the banner is on screen), or of its "present" matcher if it has
none, with the matcher's parent and text filter. Matchers that need a child or iframe
filter are dropped rather than loosened. Clicking is not taken from the rules: our own button finder does it.

    git clone https://github.com/cavi-au/Consent-O-Matic && git -C Consent-O-Matic checkout <commit>
    uv run python -I scripts/pin_cmp_rules.py Consent-O-Matic <commit>

No network code here: the checkout is made by hand and read as data.
"""

import hashlib
import json
import sys
from pathlib import Path

OUT = Path(__file__).parent.parent / "dpdp_lens/collect/cmp_rules.json"


def matchers(found):
    """CSS matchers as {selector, parent?, text?}. Filters we cannot apply drop the matcher."""
    if isinstance(found, dict):
        found = [found]
    for m in found or []:
        if not isinstance(m, dict) or m.get("type") != "css":
            continue
        target = m.get("target", {})
        if not target.get("selector") or {"childFilter", "iframeFilter"} & set(target):
            continue
        entry = {"selector": target["selector"]}
        if parent := (m.get("parent") or {}).get("selector"):
            entry["parent"] = parent
        if text := target.get("textFilter"):
            entry["text"] = [text] if isinstance(text, str) else text
        yield entry


def main(checkout, commit):
    root = Path(checkout)
    files = sorted((root / "rules").glob("*.json"))
    digest = hashlib.sha256()
    cmps = {}
    for path in files:
        data = path.read_bytes()
        digest.update(path.name.encode() + b"\0" + data)
        for name, rule in json.loads(data).items():
            if name.startswith("$"):
                continue
            found = []
            for detector in rule.get("detectors", []):
                found += list(matchers(detector.get("showingMatcher"))) or list(
                    matchers(detector.get("presentMatcher"))
                )
            if found:
                cmps[name] = found
    OUT.write_text(
        json.dumps(
            {
                "source": "https://github.com/cavi-au/Consent-O-Matic",
                "commit": commit,
                "rules_sha256": digest.hexdigest(),
                "rule_files": len(files),
                "licence": "MIT",
                "licence_text": (root / "LICENSE").read_text("utf-8"),
                "cmps": dict(sorted(cmps.items())),
            },
            indent=1,
            ensure_ascii=False,
        )
        + "\n",
        "utf-8",
    )
    print(f"{len(cmps)} products from {len(files)} files -> {OUT}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
