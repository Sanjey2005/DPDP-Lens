# Audit, fusion checks and score (`dpdp audit`)

Files: `dpdp_lens/audit.py`, `dpdp_lens/cli.py` (`audit`), `rules/ruleset.yaml` (0.3.0), `dpdp_lens/policy/patterns.yaml` (0.3.0), `examples/github-action-audit.yml`. Tests: `tests/test_rules_fakesites.py` (end to end on all 29 fake sites), `tests/test_engine.py`, `tests/test_facts_and_rules.py`, `tests/test_policy_patterns.py`.

## What it does

```
dpdp audit <url> [--out DIR] [--fail-on serious|any|none] [--policy-mode MODE]
```

`--policy-mode` (patterns by default) is how the notice text is read; see `llm-modes.md`.

1. Scans the site with every collector (`scan_site`, the same scan as `dpdp collect`), so all responsible-scanning limits apply.
2. Applies the rule set (`engine.audit`).
3. Adds, for every evidence item that is a recorded request, its method and URL from `runtime.json`. The URL has its query values dropped, as the collector stores it (`scrub_url`).
4. Writes `report.json` and `report.html` into the scan folder, next to the evidence.
5. Prints the score, coverage, the scored checks to fix, the serious gaps and the report path. It then exits with the build-mode code.

## Fusion checks (RQ2)

Both are **unscored indicators**. Catalogue v0.1 words them "Indicator: …" (`docs/obligations.md` section 3), and indicators are unscored.

**X1: the notice does not deny the tracking or sharing the site does** (policy + runtime + consent). It fails only on a contradiction (`docs/checkpoints.md`):

- The notice says, with no qualifier, that the site uses no cookies, trackers or analytics (`policy.no_tracking_claim`), while **any** tracker loads. "Loads" means before any choice, or after "accept" when a banner was found.
- Or the notice says, with no qualifier, that it shares data with no one (`policy.no_sharing_claim`), while an **advertising** tracker loads. An analytics service can be a processor, so "no sharing" alongside analytics alone is not counted.

A sentence with "except", "unless", "only", "other than", "partners", "law" and the like is a qualified claim and is ignored. "We do not sell your data" is not a no-sharing claim. Silence is not a gap: naming recipients is due only on request (s.11(1)(b)). X1 needs the observed practice. With no runtime facts it is "cannot determine", even when the notice makes no claim.

**X2: every kind of personal data a consent form asks for is listed in the notice** (policy + page). The form fields (`page.consent_forms.personal_fields`: name, email, phone, aadhaar, pan, date_of_birth, address, password) must be a subset of the kinds the notice lists (`policy.data_items`). With no consent form, X2 is not applicable. With no notice, or a notice not in English, it is cannot determine. Forms that rest on s.7(a) are out (catalogue X2), so only consent forms count.

`policy.data_items` comes from patterns mode in two ways:

- the sentences that prove N2's first part (a collecting verb, a data item and a data word in one sentence);
- short list lines (at most 8 words, no full stop) such as "your account password, stored only as a hash".

Known limit: a short contact line such as "Email: dpo@x" also counts as listing email.

**Each source alone.** `audit(facts, rules, disabled=[...])` blanks a source. The end-to-end test runs every fake site three ways for X1 and X2: both sides, then each side alone. With both sides the verdict must match the answer table. A side alone may only agree with the table or say "cannot determine". It never gives a different decided verdict.

| | notice alone | runtime alone (X1) / pages alone (X2) |
|---|---|---|
| X1 | always cannot determine (no practice observed) | pass when no tracker loads; cannot determine when one does |
| X2 | cannot determine (no form seen) | not applicable with no consent form; cannot determine otherwise |

**N5b** (unscored) reports N5 per right: `policy.rights_named` lists which of access, correction, erasure and nomination the rights passages name. N5 stays the one scored rights check.

## Weights, score, coverage

Every scored rule has `weight = 1 + 1 if class A + 1 if stated in the law`. It also carries a one-line `weight_reason`. A test checks every rule against the formula.

- Class A (observed directly) weighs more than class B (read from text or a judgement). It is less likely to be wrong.
- "Stated in the law" weighs more than "our reading". The obligation is explicit.

| weight | rules (rule set 0.3.0) |
|---|---|
| 2 | N1, C2, C4, C5 (class A, our reading); N2, N3, N4, N5, N6, N8, C3 (stated in the law, class B) |
| 1 | N7, N9, K2 (class B, our reading) |
| 0, unscored | C1, C3b, C6, K1, R1, B1, S1 and X1, X2, N5b (indicators) |

**Score** = the weighted share of the scored checks that apply, could be decided and pass. It is `null` when there are none (masterplan section 7). **Coverage** = how many of all checks could be decided (not "cannot determine"), out of all checks. Both are always shown together.

## Build mode (`--fail-on`)

`serious: true` in the rule set marks the class A scored checks whose fail is a clear, observed gap:

- N1: no reachable notice;
- C2: trackers with no real consent request;
- C4: "reject" not respected;
- C5: a pre-ticked consent box.

| `--fail-on` | exit 1 when |
|---|---|
| `none` (default) | never |
| `serious` | a serious rule fails, **or** the report has no score |
| `any` | any scored rule fails, **or** the report has no score |

The "no score" case (no scored check applied and could be decided) stops a blocked or broken scan (robots, CAPTCHA, error) from passing a pipeline silently. `examples/github-action-audit.yml` runs `--fail-on serious` against a staging URL after each successful deployment. It keeps the scan folder as an artifact.

## report.json 1.1

New per check: `legal` (references such as "Act s.5(1)") and `serious`. New per evidence item: `kind` and `request`.

- `kind` is one of screenshot, saved page, saved text, network request, network record, consent visits record, scanner action log or site list. It comes from the file name.
- `request` is `{method, url}` for recorded requests, with query values dropped.

## How to explain it

"`dpdp audit` is collect, then rules, then report, in one command. The two fusion checks compare what the notice says with what we saw: X1 flags a notice that denies tracking or sharing while trackers fire; X2 flags form fields the notice never lists. Both can run with either source switched off, which is how we measure what fusion adds. Weights are a published formula, not opinions per rule, and a CI option turns serious gaps into a failing build."
