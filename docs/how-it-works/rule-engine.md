# Rule engine (facts, rules, verdicts, report)

Files: `dpdp_lens/facts.py`, `dpdp_lens/rules.py`, `dpdp_lens/engine.py`, `rules/ruleset.yaml`. Tests: `tests/test_facts_and_rules.py`, `tests/test_engine.py`.

## What it does

Collectors look at a site and write **facts**. The engine reads **rules** from a YAML file and, for each rule, turns the facts into a **verdict**: pass, fail, not applicable, or cannot determine. Each verdict comes with the evidence it rests on and, for a fail, a fix text. The verdicts, a score and a coverage figure go into `report.json`.

```
collectors ──► Facts (typed, versioned) ──┐
                                          ├─► engine.audit() ──► Report (report.json)
rules/ruleset.yaml ──► load_rules() ──────┘
```

## Facts (`facts.py`, schema version 1.4)

One block per evidence source: `runtime`, `consent`, `page`, `transport`, `policy`, `apk` (placeholder), and `site`: our own tags from the site sample, not from scanning (only `child_directed` for K2; real sites read it from `data/sites.csv` through `dpdp_lens/site.py`, fake sites from `tests/fakesites/sites.yaml`). Three conventions hold everywhere:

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
{path: policy.grievance_days, op: le, value: 90}       # le: a number is at most the value
{path: policy.rights_named.right, op: contains, value: access}   # contains: a list holds the value
{path: page.consent_forms.personal_fields, op: subset, of: policy.data_items.kind}
                                                       # subset: every item of path is in `of` (two sources: X2)
```

A path is dotted and starts with a source. It maps over lists: `runtime.trackers_before_action.host` is the list of tracker hosts. The fix text can name things from the evidence with the same paths in braces, e.g. `{runtime.trackers_before_action.host}` becomes `ads.test, px.test`.

The loader checks everything before any site is scored, and stops with the rule id in the message: unknown fields, a path the facts do not have, a path into a source the rule does not list, `empty` on a single value or `eq`/`le` on a list, `le` with a value that is not a number, a scored rule with zero weight or no `weight_reason`, `serious` on an unscored rule, `of` without `subset`, a duplicate id. A test also checks that every quote appears word for word in `docs/obligations*.md`, so no quote can be made up. The rule set has its own `version`; each rule has one too.

## Verdicts (`engine.py`)

Conditions use three-valued logic: true, false, or unknown. A path that reaches `None`, or a source that is missing or switched off, is unknown.

- `all` is false if any part is false, otherwise unknown if any part is unknown, otherwise true.
- `any` is true if any part is true, otherwise unknown if any part is unknown, otherwise false.

Then: `applies_if` false gives **not applicable**; unknown at any step gives **cannot determine** with a reason (which source is missing, or which fact the collector could not decide); otherwise `pass_if` gives **pass** or **fail**. The engine never guesses. The evidence attached is that of every fact the rule touched.

**Switching a source off** (`audit(facts, rules, disabled=["consent"])`) blanks that block before evaluation. This is what research question 2 needs: run each source alone, then together. A rule that reads two sources can still be decided from one if the logic allows (an `any` with one true part), which is how the fusion rules X1 and X2 are built (`docs/how-it-works/audit-and-score.md`).

## `report.json` (schema version 1.1; 1.1 adds `legal`, `serious`, evidence `kind` and `request`, see `audit-and-score.md`)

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

## The rules (rule set 0.2.0, task 1.9)

The 21 single-source checks: N1–N9, C1–C6 with C3b, K1, K2, R1, B1, S1. Basis, class and wording follow catalogue v0.1 (`docs/obligations.md`); scoring follows `docs/checkpoints.md` (unscored: C1, C3b, C6, K1, R1, B1, S1). Weights, X1, X2 and N5b came with task 1.10 (rule set 0.3.0, `audit-and-score.md`). `tests/test_rules_fakesites.py` runs every collector and these rules on every fake site and compares each verdict with `tests/fakesites/answers.yaml`.

| Rule | Reads | Applies when | Pass when |
|---|---|---|---|
| N1 | page | always | the home page links to a notice |
| N2–N6 | policy | always | the notice has the finding (data items, purposes, a means to withdraw, a way to use rights, the Board) |
| N7 | page | always | a version of the notice in an Indian language was read |
| N8 | policy, page | always | the notice or another page publishes a data contact |
| N9 | policy | always | a grievance route and a response period of **at most 90 days** (`policy.grievance_days`) |
| C1 | runtime | always | no tracker request or tracking cookie before any choice |
| C2 | runtime, consent | trackers load before a choice, or after "accept" on a banner | a banner that needs a clear action |
| C3 | consent | a banner with a real choice | see below |
| C3b | consent | a banner | "reject" on its first layer |
| C4 | consent | a banner with a real choice | nothing new tracks after "reject" |
| C5, C6 | page | the site has forms / consent forms | none pre-ticked / every consent form has a notice link |
| K1, R1, B1 | policy | always | the notice covers children / retention / breach notice |
| K2 | site, runtime, consent | the site is tagged child-directed | no tracker, before a choice or after "accept" (s.9(3) has no consent exception) |
| S1 | transport | always | HTTPS enforced and no form over plain HTTP (HSTS reported alongside) |

A "banner with a real choice" is `banner_found` true and `affirmative_action` true. A notice-only bar ("by continuing you agree") has no consent to withdraw or refuse, so C3 and C4 do not apply to it; it fails C2 and C3b.

### C3: how "comparable ease" is counted (our method)

s.6(4) and Rule 3(c)(i) compare the ease of withdrawing with the ease of giving consent, but give no measure. Ours counts clicks in the accept visit: `steps_to_accept` is the clicks it took to accept; `steps_to_withdraw` is the clicks from the accepted page to a "reject" option, through a control that stays on the page ("Cookie settings"). C3 **passes** when such a control exists and `extra_steps = steps_to_withdraw - steps_to_accept` is **at most 2**: opening the control is one, and one more layer is allowed. It **fails** when no control stays (an email address alone is not comparable to one click) or when withdrawing takes more than 2 extra clicks. It is **cannot determine** when the control is a link to another page that the scanner did not follow.

This is the smallest threshold the answer table allows: the compliant site needs 1 click to accept and 2 to withdraw (1 extra), the reject-second-layer site 1 and 3 (2 extra), and both pass; the no-withdraw site has no control and fails.

## How to explain it

"Collectors write down what they saw, with proof. Rules are data, not code: each one says which facts it needs and what counts as a pass, quoting the law it rests on. The engine applies the rules with true/false/unknown logic, so if a fact is missing the answer is 'cannot determine', never a guess. Switching a source off is just blanking its facts, which is how we compare single-source and fused results."
