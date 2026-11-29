# Policy text analysis, patterns mode

Files: `dpdp_lens/policy/text.py`, `dpdp_lens/policy/patterns.py`, `dpdp_lens/policy/patterns.yaml`. Tests: `tests/test_policy_patterns.py` (synthetic, run in CI), `tests/test_policy_real.py` with `tests/policy_expected.yaml` (saved real policies, skipped when `data/policies/` is absent). Spot-check table: `docs/policy-patterns-expected.md`.

## What it does

It reads a saved privacy policy and fills the `policy` block of the facts (`facts.PolicyFacts`, see `rule-engine.md`): for each policy check, either "present" with the quoted passages and their positions, "absent", or `None` ("cannot determine"). It is the patterns mode of the four policy modes, and the fallback when no language model is available. It has no network code. It only reads text that something else saved.

```
saved page ──► clean() ──► saved text (.txt) ──► passages() ──► match each check ──► PolicyFacts
                                    └──► language() ── not English? ──► every check None
```

1. **Clean** (`text.clean`). HTML to plain text with Python's own `html.parser`: scripts, styles and other non-text parts are dropped, each block element (paragraph, heading, list item, table cell) becomes one line, and spaces are collapsed. Emails hidden by Cloudflare's email protection (`data-cfemail`) are decoded, because otherwise the contact address reads "[email protected]". This runs **once, before saving**. After that the saved text is never changed, so every position points into the saved file.
2. **Passages** (`text.passages`). The saved text is split into sentences, never across a line break. Each passage keeps its start and end, so `text[start:end]` is the quote, word for word.
3. **Language** (`text.language`). A small heuristic, no library: if more than 30% of letters are in an Indian script (or Arabic), the answer is `und-<script>`, for example `und-Deva`. Otherwise it counts common English words; under 15% gives `und-Latn`. `und` is the standard code for "undetermined": we know it is not English, not which language it is. Anything but `en` makes every check `None`.
4. **Match** (`patterns.analyse`). Each check in `patterns.yaml` has one or more parts. A part is found when one passage matches one of its items; an item is a regular expression, or a list of them that must all match the same passage. The check is present when every part is found. Up to three passages per part are kept as quotes.

## The patterns file

The patterns are data, versioned with the pipeline (`version` at the top; change a pattern, bump it). Example:

```yaml
N4:
  field: withdrawal
  parts:
    - name: withdrawing consent
      match:
        - - \b(?:withdraw\w*|revok\w*|revocation)\b   # these two must be
          - \bconsent\w*\b                            # in the same sentence
```

| Check | Fact field | Present when a sentence ... |
|---|---|---|
| N2 | `personal_data` | names concrete data items (email, phone number, IP address, date of birth, ...) next to a word like "collect" or "such as" |
| N3 | `purposes` | says data is used or processed *to* or *for* something, or names "the purposes for which" |
| N4 | `withdrawal` | mentions withdrawing or revoking consent |
| N5 | `rights` | says the user may access, correct, update or erase their data, or names a right to do so |
| N6 | `board_complaint` | names the Data Protection Board |
| N8 | `contact` | names a grievance, privacy or data protection officer, or gives an email next to a privacy word |
| N9 | `grievance` | two parts: a grievance route, **and** a period such as "within 30 days" next to a grievance or response word |
| K1 | `children` | mentions children, minors or an age under 18, next to parent, guardian, age or consent |
| R1 | `retention` | says data is retained or kept for a period, as long as something lasts, or until something |
| B1 | `breach` | mentions a data or security breach next to notify, inform or intimate |

## Real policies used for testing

Six pages were fetched once, by hand, on 29 Nov 2026 (not by product code): the policy page of each site the owner named, after checking its robots.txt. They are saved under `data/policies/P1.txt` .. `P6.txt` with `manifest.csv` (URL, date, sha256 of the raw and the cleaned text, notes) and the raw HTML in `data/policies/raw/`. That folder is git-ignored; committed files use only the P-ids. Three pages needed care: one loads its text by script (rendered in a browser, the main part saved), one loads it from a fragment URL (that fragment was fetched), and one site has no privacy policy, so its terms of use page stands in, a useful "all absent" case.

The expected answers were read by hand and written to `tests/policy_expected.yaml`. Patterns mode agrees with every answer but one. That known disagreement is marked in the YAML (`tool:`) and the test treats it as an expected failure, so a later fix shows up.

## Known limits

- **It finds words, not meaning.** "We do not collect your name or email address" counts as naming data items (N2). A heading like "Data Breach Notification" counts for B1 if the next sentence says "notify". This is what the `llm+entail` mode (task 3.5) is for, and RQ3 measures the difference.
- **One sentence at a time**, with one exception added in 0.2.0 (task 1.9): a heading such as "Personal data we collect" or "Why we use it" with list items under it ("your email address", "to send you the newsletter") counts for N2 and N3, because both parts are found, each in its own line. The heading and an item must both be there; neither alone is enough.
- **A means, not a mention (0.2.0).** N4 and the plain-wording form of N5 need the means in the same sentence (an email address, "write", "button", "settings", a link...). "You may withdraw your consent" alone is absent.
- **N9's period in days.** `policy.grievance_days` is the longest "within N days/weeks/months/hours" in the N9 quotes, in days (a month is 30, business days count as days); rule N9 needs it to be at most 90.
- **N3 is the loosest check**: talk of "the purpose for which you provided it" reads as a stated purpose (the known disagreement).
- **N9 is untested on real text in the "present" direction**: none of the six pages states a grievance response period. Only the synthetic test covers it.
- **N6 and B1 have one real "present" each.**
- **Language**: the heuristic does not detect Hindi written in Latin letters as anything but `und-Latn`, and a page that mixes English with another language is judged as a whole.

## How to explain it

"We turn the page into plain text once and save it. From then on, every quote is a slice of that saved file, so anyone can check it. Each policy check is a small set of patterns kept in a YAML file; a check is 'present' only when a sentence matches, and we keep that sentence as proof. If nothing matches, the answer is 'absent', which points to the whole text. If the text is not English, we do not guess: every check is 'cannot determine'."
