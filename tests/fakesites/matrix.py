"""Writes the answer matrix in docs/fake-sites.md from answers.yaml and sites.yaml.

Run after changing either file:  uv run python tests/fakesites/matrix.py
"""

from pathlib import Path

import yaml

ROOT = Path(__file__).parent
DOC = ROOT.parent.parent / "docs/fake-sites.md"
MARKER_START = "<!-- generated: start -->"
MARKER_END = "<!-- generated: end -->"

CHECKS = {
    "N1": "privacy notice reachable from the home page",
    "N2": "notice itemises the personal data",
    "N3": "notice states the purposes",
    "N4": "notice says how to withdraw consent",
    "N5": "notice says how to use rights",
    "N6": "notice says how to complain to the Board",
    "N7": "notice also in an Indian language",
    "N8": "contact for data questions published",
    "N9": "grievance route and response time published",
    "C1": "no trackers before a consent action (indicator)",
    "C2": "consent mechanism when trackers are present",
    "C3": "withdrawing consent as easy as giving it",
    "C3b": "reject on the first layer (unscored indicator)",
    "C4": "refusal respected",
    "C5": "no pre-ticked consent boxes",
    "C6": "consent forms show a notice or policy link",
    "K1": "notice covers children and parental consent",
    "K2": "no advertising trackers on child-directed sites",
    "R1": "notice gives retention or erasure rule",
    "B1": "notice promises to tell users of breaches",
    "S1": "transport security signals",
    "X1": "policy and practice agree on tracking and sharing",
    "X2": "form data is listed in the notice",
}
SHORT = {"pass": "P", "fail": "**F**", "not applicable": "–", "cannot determine": "?"}


def read(name):
    return yaml.safe_load((ROOT / name).read_text(encoding="utf-8"))["sites"]


def matrix() -> str:
    sites, answers = read("sites.yaml"), read("answers.yaml")
    lines = ["| ID | Check |", "|---|---|"]
    lines += [f"| {check} | {title} |" for check, title in CHECKS.items()]
    lines += ["", "P pass · **F** fail · – not applicable · ? cannot determine", ""]
    lines += ["| Site | " + " | ".join(CHECKS) + " |", "|---" * (len(CHECKS) + 1) + "|"]
    for site in sites:
        cells = " | ".join(SHORT[answers[site][check][0]] for check in CHECKS)
        lines.append(f"| {site} | {cells} |")
    lines += ["", "### What decides each site"]
    for site, config in sites.items():
        lines += ["", f"**{site}** (`{site}.test`): {config['about']}"]
        grouped = {}
        for check in CHECKS:
            verdict, reason = answers[site][check]
            if verdict in ("fail", "cannot determine"):
                grouped.setdefault((verdict, reason), []).append(check)
        if grouped:
            lines.append("")
        for (verdict, reason), checks in grouped.items():
            lines.append(f"- {', '.join(checks)} {verdict}: {reason}")
    return "\n".join(lines)


if __name__ == "__main__":
    doc = DOC.read_text(encoding="utf-8")
    head, rest = doc.split(MARKER_START)
    tail = rest.split(MARKER_END)[1]
    new = f"{head}{MARKER_START}\n\n{matrix()}\n\n{MARKER_END}{tail}"
    DOC.write_text(new, encoding="utf-8")
