# Security status report (task 4.8)

Files: `Makefile` (`make security-report`), `scripts/security_report.py`, the generated `docs/security-status.md`, the threat model `docs/threat-model.md`. Test of the builder itself: `tests/test_status_report.py`.

## What it does

`make security-report` runs every security test and builds the status table of the threat model from that run:

1. `pytest -k "test_sec_ or test_the_real_threat_model_parses" --junitxml=results/raw/security-junit.xml`: every test whose name carries a test ID, the Docker sandbox tests included (the database and sandbox tests start their own throwaway containers, as always), plus the check that the threat model parses into T1..T68. The old XML is deleted first, so a table never comes from an earlier run; no XML afterwards, or a failing pytest, fails the report. `DPDP_SUPPLY_CHAIN_TESTS=1` is set, so the real secret scan (gitleaks, pinned image) and dependency audit (`uv audit`, OSV) run as SEC-SECRET-02 and -05; a plain `uv run pytest` skips those two and stays offline.
2. It reads the 68 threat rows (T1 to T68) from section 2 of the threat model, and each row's test IDs (`SEC-SSRF-04`) from its Test column.
3. It reads which IDs each test proves **from the test's name only**, as section 1.3 of the threat model says: `test_sec_ssrf_04_...` is SEC-SSRF-04; `test_sec_scan_05_06_and_07_...` is three IDs; `test_sec_ssrf_01_to_09_...` is a range; `test_sec_queue_01_and_sec_abuse_01_...` names two areas.
4. A row is **pass** when every one of its IDs has at least one test and all of them passed. A failed test makes it FAILED, a skipped one SKIPPED (a skip is not a pass), an ID with no test MISSING. An ID listed in the threat model's table "Test IDs without a test of their own" (section 5) shows as **leftover risk** with the reason written there. A row whose Test column names no ID at all is NO TEST ID (a failure), unless that table lists the row number itself.
5. It writes `docs/security-status.md` and exits 1 unless every row is pass or a written-down leftover. A test that names an ID the threat model does not have also fails the report (a typo would otherwise prove nothing).

Nothing in the table is typed by hand (masterplan rule 8.6): rerun the command and the table follows the tests.

## Why it is built this way

- **IDs in test names, not a separate list.** A list kept beside the tests drifts; a name cannot. The JUnit XML that pytest writes already has every test's name and result, so the builder needs only the standard library.
- **Leftovers are in the threat model, not in the script.** The reason a row cannot be tested yet is part of the security argument, so it sits next to the residual risks, where an examiner reads it. When the missing test arrives (task 4.9's purge, secret scan and dependency audit), the row turns to pass by itself.

## What task 4.8 added

- Tests for the rows that had none: a fresh browser and no carried cookie per scan (SEC-BRW-02), oversized text and unknown fields refused (BRW-03), a prompt injection that the entailment gate refuses (LLM-01), the scanner's action log (AUDIT-03), no secret in the audit log (AUDIT-04), the URL length limit (QUEUE-02), two users and one site (QUEUE-06), scanning needs a session (ABUSE-03), CI actions pinned by hash and read-only (SECRET-04; `ci.yml` now pins `actions/checkout` by commit and sets `permissions: contents: read`). Existing tests were renamed to carry their IDs.
- The app's own database account, insert-only on the audit log (`database.md`).
- Every proxy refusal tied to its scan (`sandbox.md`, `request-forgery.md`).
- A security review of the pages that show scanned content (below).

## Review of the report page (before Phase 5 puts it online)

An independent read of the report templates, the web pages, the evidence route and the labelling export, with hostile values rendered to confirm each finding. Nothing high or medium. Fixed:

| Finding | Fix | Test |
|---|---|---|
| A saved page (`evidence/<sha>.html`) is the site's own HTML, scripts included. The web route sent it as a download named `.html`; opened from disk it would run the site's script. The file report linked it. | The route sends it as `text/plain`, named `.html.txt`; the file report names it without a link. | `test_sec_xss_04_saved_pages_are_served_as_downloads_not_html`, `test_sec_xss_01_a_saved_page_is_named_not_linked_in_the_file_report` |
| Bidi controls (U+202E) and zero-width characters in policy text, quotes or URLs reorder or hide words, so a reviewer or blind labeller could read "NO PARTNERS" where the text says the opposite. | A Jinja `finalize` hook (`report.visible_controls`) prints them as `[U+202E]` in every value of the report and the web pages. ZWJ/ZWNJ stay: Indic scripts need them. | `test_sec_xss_01_text_that_reorders_or_hides_itself_is_shown` |
| Evidence responses carried their own CSP without `frame-ancestors`. | `frame-ancestors 'none'` added. | `test_sec_xss_04_...` |
| The threat model said images are served inline; every evidence file is in fact an attachment. | Wording fixed (T22). | — |

Written down instead (threat model section 5): no HSTS header yet (5.3 adds it at the HTTPS front); a submitted URL may still hold bidi characters (only its owner sees it); the 500 page from the server's own error handler has no CSP (its body is fixed text); the labelling CSV's domain cell is not guarded (a host name cannot start a formula). Checked and sound: autoescape and `StrictUndefined` in every environment, no `|safe` on site data, quoted attributes, evidence links only from plain hash paths of the scan's own rows, `tojson` for chart data, strict CSPs, owner checks and path checks on evidence, no open redirect, `no-referrer`, clickjacking blocked.

## How to run it

`make security-report` (about four minutes; needs Docker). To rebuild the table from an earlier run without running the tests: `uv run python scripts/security_report.py --junit results/raw/security-junit.xml`.

## How to explain it

"Every threat in our threat model names a test, and the test carries that name in its function name. One command runs all of them and builds the status table from the results, so the table can never claim more than the tests prove. Where a test cannot exist yet, the threat model says why, and the table shows it as a leftover risk."
