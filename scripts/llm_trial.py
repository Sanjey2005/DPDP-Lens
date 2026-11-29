"""Model trial for task 3.7: the Groq free-plan chat models on saved dev policies.

    uv run python scripts/llm_trial.py --best openai/gpt-oss-120b \
        openai/gpt-oss-20b qwen/qwen3.8-27b openai/gpt-oss-120b

Each model answers every check of each policy (``llm.ask``, replies stored and reused), and
each answer goes through the entailment gate. Per model it counts: agreement with the hand
answers in tests/policy_expected.yaml, raw and gated; agreement with the best model; quotes
not in the text; tokens. Writes results/raw/llm-trial.json and .md (git-ignored): P-ids
only, never a site name. Needs GROQ_API_KEY and the gate's cached weights.
"""

import argparse
import json
import sys
from pathlib import Path

import yaml

from dpdp_lens.policy import llm, modes
from dpdp_lens.policy.entail import gate

ROOT = Path(__file__).parents[1]
POLICIES = ROOT / "data" / "policies"
EXPECTED = yaml.safe_load((ROOT / "tests" / "policy_expected.yaml").read_text())
OUT = llm.STORE.parent


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("models", nargs="+")
    ap.add_argument("--best", required=True, help="the reference model")
    ap.add_argument("--policies", nargs="+", default=["P1", "P2", "P4", "P5", "P6"])
    ap.add_argument("--policy-dir", type=Path, default=POLICIES)
    ap.add_argument("--env-file", type=Path, default=llm.ENV_FILE)
    args = ap.parse_args(argv)
    llm.ENV_FILE = args.env_file
    key = llm.api_key()
    if not key:
        sys.exit("no GROQ_API_KEY")
    nli, embed = modes.real_scorers()
    clients = {m: llm.Client("groq", model=m, key=key) for m in args.models}
    tokens = dict.fromkeys(args.models, 0)
    rows = {m: {} for m in args.models}
    for pid in args.policies:
        text = (args.policy_dir / f"{pid}.txt").read_text("utf-8")
        for m, client in clients.items():  # models take turns: each has its own limits
            print(f"{pid} {m}", flush=True)
            answers = llm.ask(client, text)
            parts = llm.chunks(text)
            for i, part in enumerate(parts, 1):  # stored by ask(): no new request
                tokens[m] += llm.reply_for(client, part, i, len(parts))["tokens"]
            for cid, a in answers.items():
                g = (
                    None
                    if a is None
                    else gate(text, cid, a.present, a.quotes, nli=nli, embed=embed)
                )
                rows[m][f"{pid}-{cid}"] = {
                    "raw": None if a is None else a.present,
                    "gated": None if g is None or not g.accepted else a.present,
                    "reason": g and g.reason,
                    "expected": EXPECTED["policies"][pid][cid]["expected"] == "present",
                }
    best = rows[args.best]
    table = []
    for m in args.models:
        r = rows[m]
        n = len(r)
        table.append({
            "model": m,
            "answers": n,
            "unreadable": sum(v["raw"] is None for v in r.values()),
            "raw_vs_hand": sum(v["raw"] == v["expected"] for v in r.values()),
            "gated_vs_hand": sum(v["gated"] == v["expected"] for v in r.values()),
            "raw_vs_best": sum(v["raw"] == best[k]["raw"] for k, v in r.items()),
            "wrong_present_raw": sum(v["raw"] is True and not v["expected"] for v in r.values()),
            "wrong_present_gated": sum(v["gated"] is True and not v["expected"] for v in r.values()),
            "quote_not_in_text": sum(v["reason"] == "quote_not_in_text" for v in r.values()),
            "rejected_present": sum(
                v["raw"] is True and v["gated"] is None for v in r.values()
            ),
            "tokens": tokens[m],
        })  # fmt: skip
    OUT.mkdir(parents=True, exist_ok=True)
    record = {
        "policies": args.policies,
        "best": args.best,
        "table": table,
        "answers": rows,
    }
    (OUT / "llm-trial.json").write_text(json.dumps(record, indent=1))
    cols = list(table[0])
    md = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    md += ["| " + " | ".join(str(t[c]) for c in cols) + " |" for t in table]
    (OUT / "llm-trial.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
