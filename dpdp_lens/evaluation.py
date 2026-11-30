"""``dpdp eval`` (task 4.1): the tool's verdicts against people's labels.

Reads label CSVs (``docs/labelling-codebook.md`` section 2) and saved scan folders
(``facts.json``, the saved policy text); re-runs the rule engine on them, never a new
fetch and never a new model call. Writes JSON result files, SVG figures and, for the test
set only, the ``checks.json`` the dashboard reads. Docs: docs/how-it-works/eval.md.
"""

import csv
import html
import json
import os
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from urllib.parse import urlsplit

from dpdp_lens import __version__
from dpdp_lens.dashboard import EvalResults, wilson
from dpdp_lens.engine import audit
from dpdp_lens.facts import Facts, Source
from dpdp_lens.policy import llm, modes
from dpdp_lens.rules import RuleSet, load_rules

LABELS = Path("results/raw/labels")
SCANS = Path("evidence/scans")
OUT = Path("results/eval")
# Codebook 1.1: the four answers, one to one with the tool's verdicts.
ANSWER = {
    "yes": "pass",
    "no": "fail",
    "unclear": "cannot determine",
    "na": "not applicable",
}
DECIDED = ("pass", "fail")
NA = "not applicable"
RQ2_CHECKS = ("N1", "N8", "X1", "X2")  # masterplan 7: two sources bear on one question
RQ3_CHECKS = ("N2", "N3", "N4", "N5", "N6", "N9", "K1", "R1", "B1")
DEV_NOTE = "dev, tuning only: not accuracy"
TEST_NOTE = "blind test labels"


# --- labels ---


def _domain(s: str) -> str:
    return s.strip().lower().rstrip(".")


def load_labels(folder: Path, label_set: str) -> list[dict]:
    """Rows of every ``*.csv`` in ``folder`` with this ``label_set``. An empty answer (an
    assisted "wrong" with no correction) is no label; any other unknown answer stops."""
    rows = []
    for path in sorted(Path(folder).glob("*.csv")):
        with path.open(encoding="utf-8", newline="") as f:
            for i, r in enumerate(csv.DictReader(f), 2):
                if r["label_set"].strip() != label_set or not r["answer"].strip():
                    continue
                if r["answer"].strip() not in ANSWER:
                    raise ValueError(f"{path.name} line {i}: answer {r['answer']!r}")
                rows.append(r)
    return rows


def answers(rows: list[dict]) -> dict[tuple, str]:
    """{(labeller, domain, check): verdict}. A blind row wins over an assisted one for the
    same site and check: it was not shaped by the tool's answer."""
    out, mode = {}, {}
    for r in rows:
        k = (r["labeller"].strip(), _domain(r["domain"]), r["check_id"].strip())
        if mode.get(k) == "blind" and r["mode"].strip() != "blind":
            continue
        out[k], mode[k] = ANSWER[r["answer"].strip()], r["mode"].strip()
    return out


def gold(ans: dict) -> tuple[dict, Counter]:
    """{(domain, check): verdict} where every labeller of that site agrees; the sites
    where they disagree are left out (counted per check), never decided for them."""
    by = defaultdict(set)
    for (_, d, c), v in ans.items():
        by[d, c].add(v)
    agreed = {k: next(iter(vs)) for k, vs in by.items() if len(vs) == 1}
    return agreed, Counter(c for (_, c), vs in by.items() if len(vs) > 1)


def kappa(pairs: list[tuple]) -> tuple[float | None, float | None]:
    """Raw agreement and Cohen's kappa over the four answers. Kappa is None when chance
    agreement is 1 (both labellers gave one same answer throughout): 0/0."""
    if not pairs:
        return None, None
    n = len(pairs)
    po = sum(a == b for a, b in pairs) / n
    ca, cb = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    pe = sum(ca[c] * cb[c] for c in ca) / (n * n)
    return po, None if pe == 1 else (po - pe) / (1 - pe)


def agreement(ans: dict) -> list[dict]:
    """Per pair of labellers and per check: the sites both answered, raw agreement and
    kappa. Labellers are numbered in alphabetical order; their names are not written."""
    names = sorted({who for who, _, _ in ans})
    out = []
    for a, b in combinations(names, 2):
        per = defaultdict(list)
        for (who, d, c), v in ans.items():
            if who == a and (b, d, c) in ans:
                per[c].append((v, ans[b, d, c]))
        for c in sorted(per):
            po, k = kappa(per[c])
            out.append(
                {
                    "labellers": [names.index(a) + 1, names.index(b) + 1],
                    "check": c,
                    "sites": len(per[c]),
                    "raw_agreement": po,
                    "kappa": k,
                }
            )
    return out


# --- the figures for one check ---


def prop(k: int, n: int) -> tuple[float | None, list[float] | None]:
    """k of n with its 95% Wilson interval (the dashboard's), or None for 0 of 0."""
    return (k / n, list(wilson(k, n))) if n else (None, None)


def score(truth: dict, tool: dict, check: str) -> dict:
    """One check's figures. ``truth`` and ``tool`` map (domain, check) to a verdict; only
    sites in both count. A gap (fail) is the positive class.

    coverage = tool decided (pass or fail) / applicable (label not na)
    precision = tool fail and label fail / tool fail, over pairs both decided
    recall = tool fail and label fail / label fail, over pairs both decided
    accuracy = tool equals label / pairs both decided
    wrong_present = tool pass while label fail (RQ3: the notice "has it" and does not)
    """
    pairs = [(tool[k], v) for k, v in truth.items() if k[1] == check and k in tool]
    m = Counter(pairs)
    tp, fp, fn, tn = m["fail", "fail"], m["fail", "pass"], m["pass", "fail"], m["pass", "pass"]  # fmt: skip
    applicable = [t for t, v in pairs if v != NA]
    decided = sum(t in DECIDED for t in applicable)
    n = tp + fp + fn + tn
    out = {"labelled": len(pairs), "applicable": len(applicable), "decided": decided}
    out["n"], out["tp"], out["fp"], out["fn"], out["tn"] = n, tp, fp, fn, tn
    out["wrong_present"] = fn
    for name, k, d in (
        ("coverage", decided, len(applicable)),
        ("precision", tp, tp + fp),
        ("recall", tp, tp + fn),
        ("accuracy", tp + tn, n),
    ):
        out[name], out[name + "_ci"] = prop(k, d)
    out["tool_by_label"] = {f"{t} / {v}": c for (t, v), c in sorted(m.items())}
    return out


# --- tool verdicts from saved scans ---


def scans_for(root: Path, domains: set[str]) -> dict[str, tuple[Facts, Path]]:
    """The latest saved scan (``facts.json`` under ``root``) for each labelled domain; a
    subdomain counts for its domain, as in ``dpdp_lens.site``."""
    longest = sorted(domains, key=len, reverse=True)
    found = {}
    for path in sorted(Path(root).rglob("facts.json")):
        facts = Facts.model_validate_json(path.read_text("utf-8"))
        host = _domain(urlsplit(facts.target).hostname or facts.target)
        d = next((d for d in longest if host == d or host.endswith("." + d)), None)
        if d and (d not in found or facts.scan_date >= found[d][0].scan_date):
            found[d] = (facts, path.parent)
    return found


def verdicts(facts: Facts, rules: RuleSet, disabled=()) -> dict[str, str]:
    return {c.id: c.verdict.value for c in audit(facts, rules, disabled).checks}


def variants(rules: RuleSet, check: str) -> dict[str, list[Source]]:
    """RQ2: each source the rule reads alone (every other source switched off), and
    fused (none off). Named "<source> alone" and "fused"."""
    rule = next(r for r in rules.rules if r.id == check)
    out = {f"{s.value} alone": [x for x in Source if x != s] for s in rule.sources}
    return out | {"fused": []}


class StoredOnly(llm.Client):
    """Reads stored replies only. ``dpdp eval`` never asks the model or spends budget:
    a text with no stored reply falls back, and that site is left out of RQ3."""

    def spend(self, estimate=0, used=None):
        pass

    def chat(self, prompt):
        raise llm.Unavailable("no stored reply: run dpdp policy --mode all first")


def stored_client() -> StoredOnly:
    """Same model, address and store as the live client, so the same store keys."""
    return StoredOnly(
        os.environ.get("DPDP_LLM_PROVIDER", "groq"),
        model=os.environ.get("DPDP_LLM_MODEL") or None,
        url=os.environ.get("DPDP_LLM_URL") or None,
        store=os.environ.get("DPDP_LLM_STORE") or None,
    )


def mode_verdicts(facts: Facts, folder: Path, rules: RuleSet, client) -> dict | None:
    """{mode: verdicts} with the policy block read again from the saved text in each of
    the four modes; None if any mode fell back (no stored reply, no gate weights)."""
    if facts.policy is None:  # no notice text: every mode sees the same nothing
        same = verdicts(facts, rules)
        return dict.fromkeys(modes.MODES, same)
    file = facts.policy.evidence[0].file
    text = (folder / file).read_text("utf-8")
    out = {}
    for mode in modes.MODES:
        run = modes.analyse(text, file, mode, client=client)
        if run.mode != mode:
            return None
        out[mode] = verdicts(facts.model_copy(update={"policy": run.facts}), rules)
    return out


def _keyed(per_site: dict[str, dict], check: str) -> dict:
    return {(d, check): v[check] for d, v in per_site.items() if check in v}


def evaluate(
    labels: Path, scans: Path, label_set: str, rules=None, client=None
) -> dict:
    """Every result for one label set, as the files ``write`` puts on disk."""
    rules = rules or load_rules()
    rows = load_labels(labels, label_set)
    ans = answers(rows)
    truth, disputed = gold(ans)
    domains = {d for d, _ in truth}
    found = scans_for(scans, domains)
    head = {
        "label_set": label_set,
        "note": TEST_NOTE if label_set == "test" else DEV_NOTE,
        "pipeline_version": __version__,
        "ruleset_version": rules.version,
        "label_modes": dict(Counter(r["mode"].strip() for r in rows)),
        "sites_labelled": len(domains),
        "sites_scanned": len(found),
    }
    ids = [r.id for r in rules.rules if any(c == r.id for _, c in truth)]
    tool = {d: verdicts(f, rules) for d, (f, _) in found.items()}
    checks = {}
    for c in ids:
        checks[c] = score(truth, _keyed(tool, c), c) | {"disputed": disputed[c]}

    rq2 = {}
    for c in RQ2_CHECKS:
        if c not in ids:
            continue
        rq2[c] = {}
        for name, off in variants(rules, c).items():
            per = {d: verdicts(f, rules, off) for d, (f, _) in found.items()}
            rq2[c][name] = score(truth, _keyed(per, c), c)

    client = client or stored_client()
    by_mode = {d: mode_verdicts(f, p, rules, client) for d, (f, p) in found.items()}
    ran = {d: v for d, v in by_mode.items() if v is not None}
    rq3 = {"sites_all_modes": len(ran), "sites_left_out": len(by_mode) - len(ran)}
    rq3["checks"] = {
        c: {m: score(truth, _keyed({d: v[m] for d, v in ran.items()}, c), c)
            for m in modes.MODES}
        for c in RQ3_CHECKS if c in ids
    }  # fmt: skip
    rq3["wrong_present_total"] = {
        m: sum(rq3["checks"][c][m]["wrong_present"] for c in rq3["checks"])
        for m in modes.MODES
    }
    return {
        "metrics": head | {"checks": checks},
        "agreement": head | {"pairs": agreement(ans)},
        "rq2": head | {"checks": rq2},
        "rq3": head | rq3,
    }


def dashboard_file(metrics: dict) -> dict:
    """``checks.json`` in the format the dashboard reads, checked by its own model."""
    data = {
        "label_set": metrics["label_set"],
        "pipeline_version": metrics["pipeline_version"],
        "checks": {
            c: {k: m[k] for k in ("precision", "precision_ci", "recall", "recall_ci",
                                  "n", "coverage", "coverage_ci")}
            for c, m in metrics["checks"].items()
        },
    }  # fmt: skip
    EvalResults.model_validate(data)  # the dashboard refuses a file that does not match
    return data


# --- figures: plain SVG, no plotting library ---

COLORS = ("#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300")


def svg_bars(title: str, groups: list, series: list[str], top=1.0, fmt="{:.2f}") -> str:
    """Horizontal grouped bars with 95% interval whiskers. ``groups``: [(label, [value per
    series])], a value being (number or None, interval or None), or None when that series
    does not exist for the group (no bar). None as the number: "no data"."""
    esc, bar, left, width = html.escape, 12, 150, 360
    legend = "".join(  # three to a row
        f'<rect x="{left + i % 3 * 120}" y="{30 + i // 3 * 14}" width="10" height="10" '
        f'rx="2" fill="{c}"/><text x="{left + i % 3 * 120 + 14}" y="{39 + i // 3 * 14}">'
        f"{esc(s)}</text>"
        for i, (s, c) in enumerate(zip(series, COLORS))
    )
    y, marks = 56 + (len(series) - 1) // 3 * 14, []
    for label, values in groups:
        shown = [(s, c, v) for s, c, v in zip(series, COLORS, values) if v is not None]
        mid = y + len(shown) * (bar + 2) / 2 + 4
        marks.append(f'<text x="{left - 8}" y="{mid:.0f}" text-anchor="end">{esc(label)}</text>')  # fmt: skip
        for s, c, (v, ci) in shown:
            if v is None:
                marks.append(
                    f'<text x="{left + 4}" y="{y + 10}" class="m">no data</text>'
                )
            else:
                w = max(width * v / top, 1) if top else 1
                tip = esc(f"{label}, {s}: {fmt.format(v)}" + (
                    f" (95% {fmt.format(ci[0])} to {fmt.format(ci[1])})" if ci else ""))  # fmt: skip
                marks.append(f'<rect x="{left}" y="{y}" width="{w:.1f}" height="{bar}" rx="2" fill="{c}"><title>{tip}</title></rect>')  # fmt: skip
                end = w
                if ci:
                    a, b = (left + width * x / top for x in ci)
                    marks.append(f'<line x1="{a:.1f}" x2="{b:.1f}" y1="{y + bar / 2}" y2="{y + bar / 2}" class="ci"/>')  # fmt: skip
                    end = max(w, b - left)
                marks.append(f'<text x="{left + end + 4:.1f}" y="{y + 10}">{fmt.format(v)}</text>')  # fmt: skip
            y += bar + 2
        y += 12
    h, w = y + 10, left + width + 60
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" '
        f'height="{h}" font-family="sans-serif" font-size="11">'
        "<style>text{fill:#0b0b0b}.m{fill:#52514e}.ci{stroke:#0b0b0b;stroke-width:1.5}"
        "</style>"
        f'<rect width="{w}" height="{h}" fill="#fcfcfb"/>'
        f'<text x="8" y="18" font-size="13">{esc(title)}</text>{legend}{"".join(marks)}</svg>'
    )


def figures(results: dict) -> dict[str, str]:
    m = results["metrics"]
    tag = f"{m['label_set']} labels" + (
        "" if m["label_set"] == "test" else f" ({DEV_NOTE})"
    )
    pr = [(c, [(x["precision"], x["precision_ci"]), (x["recall"], x["recall_ci"])])
          for c, x in m["checks"].items()]  # fmt: skip
    out = {"precision-recall.svg": svg_bars(f"Precision and recall per check, {tag}", pr, ["precision", "recall"])}  # fmt: skip
    rq2 = results["rq2"]["checks"]
    names = list(dict.fromkeys(["fused"] + [n for v in rq2.values() for n in v]))
    for what in ("accuracy", "coverage"):
        groups = [(c, [(v[n][what], v[n][what + "_ci"]) if n in v else None for n in names])
                  for c, v in rq2.items()]  # fmt: skip
        out[f"rq2-{what}.svg"] = svg_bars(f"RQ2 {what}: one source against fused, {tag}", groups, names)  # fmt: skip
    rq3 = results["rq3"]["checks"]
    most = max([x["wrong_present"] for v in rq3.values() for x in v.values()] + [1])
    groups = [(c, [(v[md]["wrong_present"], None) for md in modes.MODES]) for c, v in rq3.items()]  # fmt: skip
    out["rq3-wrong-present.svg"] = svg_bars(
        f"RQ3 wrong \"present\" verdicts per policy mode, {tag}", groups,
        list(modes.MODES), top=most, fmt="{:.0f}",
    )  # fmt: skip
    return out


def write(results: dict, out: Path) -> list[Path]:
    """Results and figures into ``out/<label set>/``; ``out/checks.json`` for test only:
    dev numbers never reach the dashboard as accuracy."""
    label_set = results["metrics"]["label_set"]
    folder = Path(out) / label_set
    folder.mkdir(parents=True, exist_ok=True)
    files = {f"{k}.json": json.dumps(v, indent=1) for k, v in results.items()}
    files |= figures(results)
    written = []
    for name, body in files.items():
        (folder / name).write_text(body, "utf-8")
        written.append(folder / name)
    if label_set == "test":
        data = json.dumps(dashboard_file(results["metrics"]), indent=1)
        (Path(out) / "checks.json").write_text(data, "utf-8")
        written.append(Path(out) / "checks.json")
    return written
