# Labelling page (task 3.2)

Files: `dpdp_lens/api/labelling.py` (routes, CSV, codebook reader), `dpdp_lens/api/templates/label_*.html`, `dpdp_lens/api/static/label.css`. Tests: `tests/test_labelling.py`. The questions come from `docs/labelling-codebook.md` (task 1.8).

## What it does

People label a site's checks in the browser instead of editing a CSV by hand. Signed-in users only; the scan must be theirs and finished.

| Page | What |
|---|---|
| `GET /label` | my finished scans: site, set (dev, test, study, unlisted), which modes are open, how many labels I saved. No score, no report link |
| `GET/POST /label/{scan}/blind` | **blind**: the saved policy text, the screenshots, and the 23 website checks of the codebook (its title and its Yes / No / Unclear / Does-not-apply rules), each with an answer, "found in", a page, a short quote and a note |
| `GET/POST /label/{scan}/assisted` | **assisted**: the report's own check cards (verdict, evidence, fix), each with "the tool is right / wrong", an optional corrected answer and a note |

**Which mode a site gets.** The mode follows the site's split in `data/sites.csv` (the file task 0.7 draws). A `dev` site may be labelled assisted or blind. A `test` site, a `study` site, a site not in the file, and every site when the file is missing, can be labelled **blind only**; asking for assisted gives 403 and writes nothing. Not knowing the split is treated like a test site, the safe way to be wrong (masterplan 8.3: test labels are blind and stay apart from dev labels). `label_set` in the CSV is the split, so dev and test rows never mix.

**Where labels go.** `results/raw/labels/<labeller>.csv`, where the codebook says (folder from `DPDP_LABELS_DIR`; under `results/raw/`, so git-ignored and docker-ignored, and `tests/test_repo_hygiene.py` fails if anything under it is tracked). The labeller is the part of the signed-in e-mail before the `@`, made safe as a file name. One row per site x check x labeller x mode: saving again replaces the row. Columns are the codebook's (`label_set, mode, labeller, date, domain, check_id, answer, evidence_url, evidence, found_in, notes`) and then `tool_verdict, tool_correct` (assisted only), `scan_id`, `saved_at` (UTC, with time) and `codebook_version` (the first 12 characters of the SHA-256 of the codebook file, so a changed codebook shows up in the data). Checks left unanswered write no row. In assisted mode a right mark stores the tool's verdict as the answer (pass = yes, fail = no, cannot determine = unclear, not applicable = na); a wrong mark stores the corrected answer, or leaves it empty if none was given: nothing is guessed. A cell starting with `=`, `+`, `-` or `@` gets a `'` in front (codebook section 2), and every cell is one line of at most 1000 characters. The file is written whole to a temporary file and moved into place.

## Why it is built this way: blind must be blind

- **The blind code path never reads the report.** Its scan query asks only for `id, target_url, status`; the verdicts, score and coverage are never in memory, so nothing can leak by a template slip. A test replaces the report with junk and the page still renders, and no `report-viewed` audit row is written.
- **The blind page links no result.** Its navigation (`label_nav.html`) has only "labelling" and sign out; it links no `/scans`, report or `report.json`. It loads only `label.css`, a stylesheet with no class or colour named after a verdict (`report.css` has `.verdict-pass` and the like, `app.css` has status colours). `base.html` got three blocks (`styles`, `nav`, `disclaimer`) so a page can swap them; the usual disclaimer says "gaps", so the blind pages have their own.
- **Order and wording come from the codebook, not the tool.** The checks are the codebook's headings, in the codebook's order, all 23 of them, whatever the report holds. The words about scoring in the codebook ("unscored", "not scored") are removed from what is shown.
- **Only policy text and screenshots.** The `.png` files of the scan, and the `.txt` text of the page that was found as the policy page, are shown. Screenshots are the API's own owner-checked evidence route; the text is read on the server, escaped, in a `<pre>`.
- **The assisted page reuses the report.** It imports the `card` macro from `report_body.html.j2`, so a card looks as in the report page, and uses the API's `scan_report` handler (owner check and `report-viewed` row). The tool's verdict on save is read from our database, never from the form.
- **Same defences as the other pages.** Every POST carries `csrf_token` (checked app-wide); someone else's scan is a 404 and a `not-found` audit row; all text is autoescaped; no script, no inline style; the strict headers are on every response.

## Tests (`tests/test_labelling.py`)

| Test | Shows |
|---|---|
| `test_blind_mode_shows_no_verdict_in_the_html_or_any_linked_resource` | strings planted in the report (title, fix, reason, basis, an evidence name) are absent from the blind HTML; no verdict word or value (pass, fail, cannot determine, not applicable, score, coverage, gap, "done well"...), no data attribute, handler or style; no link to a scan or report; every linked stylesheet and image is fetched and checked too; the same scan in assisted mode shows every planted string |
| `test_the_blind_page_is_built_without_the_report` | a junk report does not matter, no report audit row |
| `test_sec_xss_01_blind_text_is_escaped_and_there_is_no_script` | a hostile policy text is shown as text |
| `test_sec_xss_05_a_site_is_labelled_blind_and_the_csv_has_one_row_per_check` | answers saved and read back from the CSV: columns, time, codebook version, `na` empty, spreadsheet guard, replace on re-save, prefilled form, bad answers refused |
| `test_a_dev_site_is_labelled_assisted_right_or_wrong` | right, wrong with a correction, wrong without; the verdict comes from the database; blind and assisted rows sit side by side |
| `test_the_mode_is_tied_to_the_sites_split` | test, study, unlisted, a subdomain, a missing sample file: assisted refused and nothing written |
| `test_labelling_is_for_signed_in_owners_with_the_csrf_token` | signed out, someone else's scan, no or wrong token, unfinished scan |
| `test_the_pages_work_with_the_real_codebook` | 23 checks, no scoring words in what is shown, labeller and spreadsheet-guard helpers |

## How to explain it

"Blind mode is a page that is built from a different query: it never loads the tool's answer, shows the saved text and screenshots, and asks the codebook's questions in the codebook's order. A test plants strings only the tool's report knows and shows they are absent in blind mode and present in assisted mode. Which mode a site may use follows its dev or test label in the site list, and when we do not know, it is blind. Labels are one row per site and check in a private file, with the time and the version of the codebook."

## Limits (known, not hidden)

- Blind mode cannot show that the policy page was found only because the tool found it: the policy text and the page address are inputs, not verdicts, but a missing policy text hints that the tool found none. Unavoidable if the page is to show the saved text.
- The labeller identity is the e-mail's local part; two accounts with the same local part share a file (rows carry `labeller` and `saved_at`, but one would replace the other's row for the same site). Invite-only sign-up keeps this small.
- The codebook file is read from `docs/` next to the package; the Docker image does not copy `docs/` or `data/sites.csv`, so labelling is meant to run from a checkout (`uv run dpdp serve`). Without the codebook the pages say so.
- One process writes the CSV (a lock, no file locking); not a concern for one server.
- No audit row for a saved label: the audit log's fixed vocabulary was left alone (out of scope).
- Dev labels are never accuracy; only blind test labels will be (task 4.1).
