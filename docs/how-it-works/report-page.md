# Report page (per-site HTML report)

Files: `dpdp_lens/report/__init__.py`, `dpdp_lens/report/report.html.j2` (the page) with `report_body.html.j2` (the report itself, shared with the web app's report page, see `web-app.md`), `dpdp_lens/report/report.css`. Tests: `tests/test_report_page.py`.

## What it does

`render_report(report, out_dir)` takes a `report.json` (the engine's `Report`, or the same thing as a dict) and writes `out_dir/report.html`. `out_dir` is the scan folder: evidence paths in the report are relative to it, so screenshots and files link to the files next to the page.

The page shows, in order:

- the site, the **readiness-not-violation** line and the **not-legal-advice** line;
- the **score** with **coverage** ("3 of 4 checks could be decided"), or "No score" when nothing scored could be decided;
- **To fix**: failed checks, highest weight first, class A before class B at equal weight;
- **Doing well**, **Could not determine** (with the reason), **Not applicable**;
- a footer with scan date, pipeline, rule set, report and facts schema versions.

Each check shows its verdict in report wording (masterplan section 7): a pass reads "Done well", a class A fail "Gap found", a class B fail **"Likely gap, check by hand"**. It also shows the basis tag ("stated in the law" / "our reading"), the class, the weight (or "Indicator, not scored"), the fix text and the evidence. Evidence is shown as a screenshot (`.png`, `.jpg`, `.jpeg`, `.webp`), as a link to the file plus the request id, or, for a text span, as the quoted passage read from the saved text (capped at 2000 characters).

Since report schema 1.1 (task 1.10), each check also shows its legal references and a "Serious gap" tag (a fail of a rule marked `serious`). Each evidence item shows its kind (screenshot, saved page, network request, …), and a recorded request shows its method and URL with query values dropped, as text and never as a link (T20). A file is linked only when it exists inside the scan folder, so the fake sites' `tests/fakesites/sites.yaml` and a real scan's `data/sites.csv` are shown as text.

Printing from the browser gives a clean PDF: print CSS removes backgrounds and avoids page breaks inside a check.

## Why it is built this way: the report shows hostile content

Titles, URLs, cookie names, policy text and file names all come from the scanned site (threat model T19, T20). The defences are layered, so one mistake does not become script running in a reader's browser:

1. **Autoescaping on for every template** (`autoescape=True`, not by file extension). Nothing from the report is ever marked `|safe`. The only `Markup` is our own CSS file.
2. **Content-Security-Policy meta tag**, first thing in `<head>`: `default-src 'none'; script-src 'none'`, styles allowed only by the SHA-256 hash of our CSS, images only from the same origin, no `<base>`, no form posts. Even if markup got through, no script could run and nothing could load from outside.
3. **Evidence links only for plain relative paths**: letters, digits, `_ . -` and `/`, with no `.` or `..` part. That rules out absolute paths, `..`, every scheme (`javascript:`, `data:`, `https:`), backslashes, spaces and quotes. Evidence files are named by content hash (T36), so real files always pass. Any other path is shown as text with "not linked". SVG is never shown as an image.
4. **Quotes are read only from files inside `out_dir`**. The resolved path must stay inside the folder, so a symlink pointing out is refused.

`StrictUndefined` makes a template typo fail loudly instead of printing nothing.

## Tests

- Each verdict type renders, with the section 7 wording, basis tags, score, coverage, both lines and the fix order.
- `test_sec_xss_01_hostile_report_cannot_run_script` (SEC-XSS-01): a report whose every string field carries payloads (`<script>`, `</script>`, `</style>`, `</title>`, `onerror=`, `<svg onload>`, `javascript:` iframes, a 200 000-character string) and whose evidence paths are `javascript:`, `data:` (including SVG), traversal and attribute-breaking strings. The output is parsed with Python's `HTMLParser`. The test asserts: no `<script>` element; only the tags the template itself uses; no `on*` attribute; no `href`/`src` with a scheme, a leading `/` or `..`; a CSP that forbids script with no `unsafe-inline`; and the payload visible as escaped text.
- `test_sec_xss_02_scanned_urls_never_clickable` (SEC-XSS-02): hostile evidence paths produce no link at all.

`tests/test_rules_fakesites.py` renders the report of every fake site from a real scan. For the injection site, whose title, links, form labels and policy text carry script payloads, it asserts no script element, no `on*` attribute, no `javascript:` or other scheme in a link, only template tags, a CSP, and the payloads visible as escaped text.

## How to explain it

"The report treats everything from the scanned site as hostile text. The template engine escapes all of it, so a `<script>` in a page title shows up as the words `<script>`. On top of that, the page tells the browser it may run no script at all and load nothing from outside, and evidence links are made only for plain file names inside the scan folder. The test feeds in a report stuffed with attack strings and checks the output has no script, no event handlers and no dangerous links."
