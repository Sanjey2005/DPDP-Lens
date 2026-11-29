# Re-scan and compare (task 3.3)

Files: `dpdp_lens/compare.py` (the comparison, a pure function), `dpdp_lens/api/compare_pages.py` (routes), `dpdp_lens/api/templates/compare.html`, `dpdp compare` in `dpdp_lens/cli.py`, a "Scan again" button in `scans.html` and `scan.html`. Tests: `tests/test_compare.py`. Second version of a fake site: `tests/fakesites/versions/bare-policy-v2/`.

## What it does

| Page | What |
|---|---|
| `POST /scans/{id}/rescan` | submits a new scan of the same address, then goes to its progress page |
| `GET /scans/{old}/compare/{new}` | the compare page for two of my finished scans |
| `GET /scans/{id}/compare` | goes to the compare page of my latest earlier finished scan of the same address and this one; "no earlier scan" if there is none |
| `dpdp compare old/report.json new/report.json` | the same four lists as text (exit 2 if a file is not a report) |

The compare page shows four lists, each check with its verdict before and now:

- **Fixed**: failed before, passes now.
- **Still open**: failed both times.
- **New**: passed before, or was not checked before, and fails now.
- **Changed, cannot compare**: every other change of verdict.

Checks with the same verdict twice (and not a fail) are only counted ("unchanged"). Every check counts, scored or not; indicators are marked "Indicator, not scored". Heaviest weight first.

## Decisions

- **"Cannot determine" and "not applicable" are never turned into fixed or new.** If a check failed before and is now "cannot determine", we do not know it was fixed; if it was "cannot determine" before and fails now, we do not know it is new. These go in the fourth list, with what each side said and the new scan's reason. Pass to "cannot determine" or "not applicable" is there too. (Proof or silence, `CLAUDE.md` rule 3.)
- **A different rule set is said on the page.** If the two reports carry different `ruleset_version`, the page says a difference can come from the rules and not from the site. Each check also carries its own `rule_version`; where it differs, the row says "the rule itself changed between the two scans". The lists are still shown.
- **A check only one report has**: a failing check that is new in the later rule set is "new" (the plan says "was not there before"); a failing one that is gone, or a passing one that was added, goes in the fourth list.
- **Different addresses** are allowed (both scans are the person's own) but the page warns.
- The fix text of a failing item and the reason of an undecided one come from the later scan.

## Why it is built this way

- **Re-scan goes through the API's `submit_scan`**, so the daily limit, deny list, URL and request-forgery checks and the `scan-submitted` audit row are the API's own. The stored address is submitted again, so it is checked again. The re-scan form carries the anti-forgery token like every form.
- **Owner only.** Both reports are read by `scan_report` (and the address by `scan_status`), which have `user_id = :me` in the SQL. Someone else's scan, or a made-up id, is the same "scan not found" (404), audited as `not-found`. The "previous scan" query also has `user_id = :me`, so another person's scan of the same address is never found. A scan with no report yet gives "the report is not ready".
- **Pure function.** `compare(old, new)` takes two report dicts and returns plain lists. It reads nothing and changes nothing, so it is tested on its own, and the page and the command line cannot differ.
- **Escaped.** The page uses the same Jinja environment (autoescape, no `|safe`, no script, strict headers). Report text (titles, reasons, targets) is shown as text; a test with script payloads checks it.
- **No schema change.** A re-scan is an ordinary scan; "previous" is found by address and time.

## Tests (`tests/test_compare.py`)

| Test | Shows |
|---|---|
| unit tests of `compare` | the three lists; every cannot-determine / not-applicable pair goes to "changed"; checks one report lacks; different rule sets; heaviest first; inputs untouched |
| `test_the_command_line_compares_two_report_files` | `dpdp compare` output and exit code 2 on a non-report |
| `test_two_versions_of_a_fake_site_give_the_right_three_lists` | two real scans (real worker, browser, fake web) of `https://bare-policy.test/`; the fake web serves version 2 of the pages between them. Fixed: N2, N3, N4, N8, X2. New: C5. Still open: the other failures. The expected sets are checked against `answers.yaml` for the first scan |
| `test_comparing_with_someone_elses_scan_is_not_found` | another user, a mixed pair, a made-up id, signed out and no token: 404, redirect or 403; nothing queued |
| `test_rescan_goes_through_the_submit_path_and_its_limits` | the new scan, its job and audit row; the daily limit and the deny list refuse |
| `test_compare_page_shows_hostile_content_as_text` | script payloads shown as text; the rule-set and address warnings |

## Fake site, second version

`FakeWeb.versions["bare-policy"] = "bare-policy-v2"` makes the fake web serve `tests/fakesites/versions/bare-policy-v2/` instead of `sites/bare-policy/`, so one address changes between two scans. Version 2 itemises name and email, states a purpose, says how to withdraw consent and gives a privacy address in the notice (fixes N2, N3, N4, N8 and X2), and pre-ticks the consent box (new C5 failure). It is not a site in `sites.yaml` and has no answers in `answers.yaml`; the existing sites and answers are unchanged.

## How to explain it

"A re-scan is an ordinary scan of the same address, so every limit applies. The compare page lines the two reports up check by check: failed then passes is fixed, failed twice is still open, passes then fails is new. When either side could not decide, we do not guess: it goes in a separate list. If the rule set changed between the scans, the page says so, because then a difference may come from our rules and not from the site."

## Limits (known, not hidden)

- Only two scans at a time; no history chart.
- The previous scan is the latest earlier finished one of the same stored address (exact text match, so `http://` and `https://` differ).
- Checks are matched by id, so a check that was split or renamed between rule sets shows up as gone and new.
