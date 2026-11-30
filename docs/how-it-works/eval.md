# Evaluation: `dpdp eval` (task 4.1)

Files: `dpdp_lens/evaluation.py`, the `eval` subcommand in `dpdp_lens/cli.py`. Tests: `tests/test_eval.py`, with the hand-worked labels in `tests/eval_labels/` (made-up `.test` domains).

## What it does

```bash
uv run dpdp eval --set test   # or --set dev
    [--labels results/raw/labels] [--scans evidence/scans] [--out results/eval]
```

It compares the tool's verdicts with people's labels and writes:

| File (in `results/eval/<set>/`) | What |
|---|---|
| `metrics.json` | per check: coverage, precision, recall, accuracy with 95% intervals, the confusion counts, labellers' disagreements |
| `agreement.json` | per pair of labellers and per check: sites both labelled, raw agreement, Cohen's kappa |
| `rq2.json` | N1, N8, X1, X2: each evidence source alone against fused, accuracy and coverage |
| `rq3.json` | N2–N6, N9, K1, R1, B1: the four policy modes, wrong "present" verdicts, precision, recall, coverage |
| `precision-recall.svg`, `rq2-accuracy.svg`, `rq2-coverage.svg`, `rq3-wrong-present.svg` | the figures |
| `results/eval/checks.json` | **test set only**: the file the dashboard reads (format in `dashboard.md`) |

Every file says which label set it came from (`label_set`), the label modes used, the pipeline and rule set versions, how many sites were labelled and how many had a saved scan. No file holds a site name or a labeller's name (labellers are numbered in alphabetical order). A test checks the names are absent.

## Inputs

- **Labels**: every `*.csv` in the labels folder, in the codebook's columns (`docs/labelling-codebook.md` section 2). Only rows of the asked `label_set` are read, so **dev and test never mix** in one file or figure. Answers map one to one: yes = pass, no = fail, unclear = cannot determine, na = not applicable. An empty answer (assisted "wrong" with no correction) is no label; any other unknown answer stops the run.
- **Tool verdicts**: every `facts.json` under the scans folder (the scan folders `dpdp audit` writes). A scan counts for a labelled domain when its host is that domain or a subdomain of it; with several, the latest `scan_date` wins. The rule engine is run again on these saved facts. **Nothing is fetched and no model is asked.**

## Definitions

**The truth for a site and check.** One labeller's answer per site and check: if the same labeller has a blind and an assisted row, the blind one counts (the tool did not shape it). If two labellers disagree, that site and check is **left out** of the figures and counted as `disputed`; nothing is decided for them. Agreement is measured separately.

**A gap (fail) is the positive class**, because the tool's job is to flag gaps.

| Figure | Formula | Over |
|---|---|---|
| coverage | tool decided (pass or fail) ÷ applicable | applicable = label is not `na` (yes, no or unclear) |
| precision | tool fail and label fail ÷ tool fail | pairs where both tool and label are pass or fail |
| recall | tool fail and label fail ÷ label fail | the same pairs |
| accuracy | tool equals label ÷ pairs | the same pairs (RQ2) |
| wrong "present" | tool pass while label fail | the same pairs (RQ3) |

So "cannot determine" lowers coverage, never precision or recall. A label of `unclear` is no truth to compare with: it counts in coverage's denominator (the check applied) but in no precision or recall pair. Tool decided while the label says `na` (or the reverse) is shown in `tool_by_label`, the full table of tool verdict against label, but not in precision or recall. `n` (in `checks.json`) is the number of pairs precision and recall rest on. A figure with a denominator of 0 is `null` ("not measured yet" on the dashboard).

**Intervals: Wilson score, 95%**, the dashboard's own `wilson()`, so the two cannot drift. Why Wilson: per check we have at most 50 sites and many rates near 0 or 1; the plain normal interval leaves 0–1 there and is zero-width at 0 of n, while Wilson stays inside 0–1 and holds near 95% coverage for small n (Brown, Cai and DasGupta 2001; see `dashboard.md`).

**Agreement: Cohen's kappa** over the four answers, on the sites both labellers answered: raw agreement p_o = share of equal answers; chance agreement p_e = Σ over answers of (share labeller A gave it × share labeller B gave it); kappa = (p_o − p_e) ÷ (1 − p_e). Kappa corrects for agreeing by chance: two people who both say "yes" to almost everything agree a lot by chance. When p_e = 1 (both gave one same answer throughout) kappa is 0 ÷ 0 and is written `null`; the raw agreement is still shown.

## RQ2: one source against fused

For each of N1, N8, X1 and X2, the engine runs once per source the rule reads, with **every other source switched off** (`engine.audit(..., disabled=...)`, which already existed: a switched-off source is blank and its paths are unknown), and once with nothing off ("fused"). Variants are named `<source> alone` and `fused`, from the rule's own `sources` list. Example from the test: N8 passes if the notice **or** a page gives a contact, so one source alone can confirm a contact but never rule one out: its coverage drops, fused decides all.

**Limit:** the N1 rule reads one source block (`page`: links from the home page; site structure and page text are both in it), so for N1 "page alone" equals fused. That is the rule as written, shown as it is.

## RQ3: the four policy modes

For each scanned site, the saved notice text (the file the policy facts point to) is read again in `patterns`, `llm`, `llm+entail` and `combined` (`llm-modes.md`), and the engine runs with that policy block. The model is reached only through **stored replies** (`StoredOnly`: its `chat` refuses and it spends no budget), so run `dpdp policy <texts> --mode all` first. A site where any mode fell back (no stored reply, gate weights not cached) is left out of RQ3 for **all** modes (`sites_left_out`), so the four modes are always compared on the same sites (`sites_all_modes`). A site with no notice text gets the same verdicts in every mode.

Wrong "present" = the tool says pass (the notice has it) while the label says no. That is the hallucination count RQ3 asks for; `llm` against `llm+entail` shows what the gate removes.

## Dev against test

`--set dev` writes `results/eval/dev/`, with `"note": "dev, tuning only: not accuracy"` in every file and in every figure title, and **never writes `checks.json`**, so dev numbers cannot reach the dashboard as accuracy. Only `--set test` writes it, built with the dashboard's own `EvalResults` model, so a file the dashboard would refuse is never written.

## Figures

Plain SVG written by `svg_bars` (standard library only): matplotlib is not a dependency, and a few grouped bars with interval whiskers did not justify adding it. Each bar has a tooltip with its value and interval; the numbers are also in the JSON files beside them. Colours follow a fixed order per series (fused or mode), never by rank.

## The hand-worked test

`test_hand_worked_label_set_gives_exactly_the_expected_numbers`: two labellers, eight made-up domains, checks N2 and C5. Its docstring works every number by hand (raw agreement 0.8, kappa 0.6875; precision and recall 2/3, accuracy 3/5, coverage 5/6, one wrong "present"; each Wilson interval step by step), and the test asserts the code gives exactly those. It also shows: a disputed site is left out, an undefined kappa is `null`, dev rows never reach test figures, blind beats assisted, an empty answer is no label.

## How to explain it

"We label sites by hand and compare the tool's verdict with ours, check by check. A 'gap' is the positive case: precision says how often a gap the tool reports is real, recall how many real gaps it finds, and coverage how often it dares to decide at all; 'cannot determine' only costs coverage. Every rate has a Wilson interval because our groups are small. Two people label some sites, and Cohen's kappa says how much they agree beyond chance. For RQ2 we rerun the rules on the saved evidence with sources switched off; for RQ3 we reread the saved policy text in each mode from stored model replies, so nothing is fetched or asked again. Dev labels tune the tool and are always marked 'tuning only'; only blind test labels become the accuracy the dashboard shows."

## Limits (known, not hidden)

- Scans are read from scan folders on disk. The worker stores evidence in the database by hash; to evaluate worker scans, their folders (`facts.json` and the policy text) must be written out first.
- `facts.json` holds the policy block of the mode the audit ran in; the main figures use that. RQ3 always rereads the text in all four modes.
- More than two labellers give one kappa per pair (Cohen's kappa is for two); no pooled figure (Fleiss) is computed.
