# Rule engine (facts, rules, verdicts, report)

Files: `dpdp_lens/facts.py`, `dpdp_lens/rules.py`, `dpdp_lens/engine.py`, `rules/ruleset.yaml`. Tests: `tests/test_facts_and_rules.py`, `tests/test_engine.py`.

## What it does

Collectors look at a site and write **facts**. The engine reads **rules** from a YAML file and, for each rule, turns the facts into a **verdict**: pass, fail, not applicable, or cannot determine. Each verdict comes with the evidence it rests on and, for a fail, a fix text. The verdicts, a score and a coverage figure go into `report.json`.

```
collectors ──► Facts (typed, versioned) ──┐
                                          ├─► engine.audit() ──► Report (report.json)
rules/ruleset.yaml ──► load_rules() ──────┘
```

## Facts (`facts.py`, schema version 1.0)

One block per evidence source: `runtime`, `consent`, `page`, `transport`, `policy`, `apk` (placeholder). Three conventions hold everywhere:

- **`None` means "could not tell"; an empty list means "looked, found none".** The engine relies on this to tell a fail from a cannot-determine.
- **Every fact carries evidence**: a file in the evidence folder, plus a request id or a text span (`start`, `end`) when that applies. Each source block also has evidence of its own (the HAR file, the screenshot, the saved page); that is what a fail points to when the thing looked for is absent.
- **No cookie values.** A cookie has a name, domain and flags. The models refuse unknown fields, so a collector that tries to store `value` fails at once.

Changing a model means bumping `FACTS_SCHEMA_VERSION`; facts with another version are refused.

## Rules (`rules.py`, `rules/ruleset.yaml`)

A rule has: `id`, `version`, `title`, `legal` (reference, verbatim quote, source and page), `basis` ("stated in the law" or "our reading"), `class` (A or B), `scored` (indicators are unscored), `weight`, `sources` (the evidence it reads), an optional `applies_if`, a `pass_if`, and a `fix` text.

Conditions are a small fixed language, not code. There is no `eval()`:

```yaml
{all: [cond, ...]}   {any: [cond, ...]}   {not: cond}
{path: runtime.trackers_before_action, op: empty}      # or not_empty: lists only
{path: consent.banner_found, op: eq, value: true}      # eq: single values only
```

A path is dotted and starts with a source. It maps over lists: `runtime.trackers_before_action.host` is the list of tracker hosts. The fix text can name things from the evidence with the same paths in braces, e.g. `{runtime.trackers_before_action.host}` becomes `ads.test, px.test`.

The loader checks everything before any site is scored, and stops with the rule id in the message: unknown fields, a path the facts do not have, a path into a source the rule does not list, `empty` on a single value or `eq` on a list, a scored rule with zero weight, a duplicate id. A test also checks that every quote appears word for word in `docs/obligations*.md`, so no quote can be made up. The rule set has its own `version`; each rule has one too.

## Verdicts (`engine.py`)

Conditions use three-valued logic: true, false, or unknown. A path that reaches `None`, or a source that is missing or switched off, is unknown.

- `all` is false if any part is false, otherwise unknown if any part is unknown, otherwise true.
- `any` is true if any part is true, otherwise unknown if any part is unknown, otherwise false.

Then: `applies_if` false gives **not applicable**; unknown at any step gives **cannot determine** with a reason (which source is missing, or which fact the collector could not decide); otherwise `pass_if` gives **pass** or **fail**. The engine never guesses. The evidence attached is that of every fact the rule touched.

**Switching a source off** (`audit(facts, rules, disabled=["consent"])`) blanks that block before evaluation. This is what research question 2 needs: run each source alone, then together. A rule that reads two sources can still be decided from one if the logic allows (an `any` with one true part), which is what fusion rules X1 and X2 will use.

## `report.json` (schema version 1.0)

Produced by `Report.model_dump_json()`:

| Field | Meaning |
|---|---|
| `report_schema_version`, `pipeline_version`, `facts_schema_version`, `ruleset_version` | what produced this report |
| `target`, `scan_date` | from the facts |
| `disabled_sources` | sources switched off for this run |
| `checks[]` | per rule: `id`, `rule_version`, `title`, `class`, `basis`, `scored`, `weight`, `verdict`, `reason` (only for cannot determine), `evidence[]`, `fix` (only for fail) |
| `score` | weighted share of the **scored, applicable, determined** checks that pass; `null` if there are none |
| `coverage` | `determined` (checks not "cannot determine", all checks counted), `total`, `share` |

Wording for people ("likely gap, check by hand" for a class B fail) belongs to the HTML report (task 1.11), not here.

## The three rules encoded so far

| Rule | Evidence style | Pass when | Scored |
|---|---|---|---|
| N1 | site structure (`page`) | the home page links to a privacy notice | yes, weight 2 |
| C1 | runtime | no tracker request and no tracking cookie before any consent action | no (indicator) |
| C2 | runtime + consent | trackers present → a banner exists and needs a clear action; no trackers → not applicable | yes, weight 2 |

All three are "our reading" of the law; the reasons are in `docs/obligations-part1.md`.

## How to explain it

"Collectors write down what they saw, with proof. Rules are data, not code: each one says which facts it needs and what counts as a pass, quoting the law it rests on. The engine applies the rules with true/false/unknown logic, so if a fact is missing the answer is 'cannot determine', never a guess. Switching a source off is just blanking its facts, which is how we compare single-source and fused results."
