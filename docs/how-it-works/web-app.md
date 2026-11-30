# Web app pages (task 3.1)

Files: `dpdp_lens/api/pages.py` (routes and security headers), `dpdp_lens/api/templates/*.html`, `dpdp_lens/api/static/app.css`; the report itself is `dpdp_lens/report/report_body.html.j2` (task 1.11). Tests: `tests/test_web_app.py`.

## What it does

Server-rendered pages on the same FastAPI app as the API (`uv run dpdp serve`, then open http://127.0.0.1:8000/).

| Page | What |
|---|---|
| `GET /` | to "my scans" if signed in, else to sign-in |
| `GET/POST /sign-in`, `GET/POST /sign-up`, `POST /sign-out` | the forms; sign-up needs an invite code (`uv run dpdp invite create`) |
| `GET /scans` | my scans, newest first, with status, score and links |
| `GET /scans/new`, `POST /scans` | submit a URL; on success, to its progress page |
| `GET /scans/{id}` | progress: status, times, score, why it failed; reloads every 3 seconds while queued or running |
| `GET /scans/{id}/report` | the report, the same one `dpdp audit` writes, inside the site layout |
| `GET /static/app.css`, `/static/report.css`, `/static/label.css` | our style sheets, by name (nothing else is served from there) |
| `/label...` | the labelling pages, see `labelling.md` (task 3.2) |

A refusal (bad URL, deny list, daily limit, wrong password, bad invite, too many sign-ins) shows the form again with the API's own message and status. Someone else's scan, or one that does not exist, gives a "Not found" page (404). A signed-out visitor to any scan page is sent to sign-in (303).

## Why it is built this way

- **No second copy of any rule.** Each page calls the API's handler: `auth.sign_in`, `auth.sign_up`, `auth.sign_out`, and `submit_scan`, `list_scans`, `scan_status`, `scan_report` (passed in from `create_app`). So the throttled sign-in, invite rules, URL and request-forgery checks, deny list, daily limit, owner-only SQL and audit rows are exactly the API's. The only new query is the list of the scan's evidence files for the report, and it has `user_id = :me` too.
- **Anti-forgery tokens in forms.** Every form has a hidden `csrf_token` field, which the app-wide `csrf_protect` already reads. The token comes from `auth.session` (the session's, or before sign-in the pre-session cookie's). A post without it, or with a wrong one, is refused (403) and logged as `csrf-refused`. A stale session cookie (expired, or its session deleted) is now removed when a signed-out page or `GET /api/session` is shown, because it would otherwise spoil the token and lock the person out of signing in.
- **Post, then redirect** (303), so reloading a page never resubmits a form.
- **No script anywhere.** Progress uses `<meta http-equiv="refresh">`, which needs no script. Masterplan section 5: server-rendered pages, no React, no second toolchain.
- **Security headers on every response** (one middleware, API included): `Content-Security-Policy: default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`. So no script runs, nothing loads from another origin, forms post only to us, and no other site can frame a page (clickjacking). Evidence files keep their own stricter policy (`sandbox`). FastAPI's `/docs` and `/redoc` are turned off: they load script from a CDN, which this policy refuses.
- **Scanned content is always escaped.** One Jinja environment with `autoescape=True` for every template and `StrictUndefined`; nothing from a report is marked `|safe`. The report page includes the very same `report_body.html.j2` as the file report, so the task 1.11 defences hold: evidence becomes a link only when its path is a plain name (`safe_evidence_path`) and is one of this scan's evidence files; links point to the API's owner-checked route `/api/scans/{id}/evidence/{name}`; quotes are read only from those files. In the file report, `report.html.j2` keeps its own CSP meta tag and inline CSS (by hash), since a file has no headers.

## Tests (`tests/test_web_app.py`)

| Test | Shows |
|---|---|
| `test_sec_abuse_03_a_signed_out_visitor_is_sent_to_sign_in` | every scan page redirects to sign-in; a signed-out form post queues nothing |
| `test_sign_up_sign_out_and_sign_in_through_the_forms` | the forms work; wrong password, bad invite and short password show the error |
| `test_sec_iso_01_another_users_scan_page_is_not_found` | user B gets 404 on A's progress and report pages, the same page as a made-up id, audited as `not-found` |
| `test_sec_auth_04_a_form_post_without_the_csrf_token_is_refused` | no token or a wrong token: 403, no scan, a `csrf-refused` row; sign-in and sign-out too |
| `test_submission_refusals_come_back_as_the_form_with_the_apis_message` | request forgery and the daily limit reach the page with the API's message and audit rows |
| `test_sec_xss_03_hostile_report_through_the_report_page` | a report full of script payloads and hostile evidence paths: no script, no `on*` or `style` attribute, links only to our own paths and this scan's two files, payloads shown as text |
| `test_sec_xss_01_every_page_carries_the_strict_headers_and_no_script` | the headers on each page, the CSS, the API, a 404 and a refused post; `/docs` is gone |
| `test_a_full_scan_is_started_and_read_in_the_browser` | end to end in Chromium: sign up with an invite, sign out, sign in, submit the hostile fake site `injection.test`, watch progress reload until done, open the report, find it in my scans. A real worker scans through the fake web. A hook (`window.__xss`) would notice if the site's script ever ran; no dialog, no script element, no `on*` attribute; every response from the app has the CSP |

The end-to-end test runs uvicorn in a thread on a free local port, one real worker in another thread, and the throwaway database; the user's browser talks only to the app, the worker's browser only to the fake web.

## How to explain it

"The web pages are a thin layer over the API: each form calls the same function the API calls, so every check, limit and log entry is the same. Each form carries a secret token another site cannot read, so a forged form is refused. Everything a scanned site wrote is shown as text, never as markup, and every page tells the browser to run no script at all and load nothing from elsewhere, so even a hostile site cannot run code in our pages. The test drives a real browser through sign-up, a scan of our own hostile fake site and its report."

## Limits (known, not hidden)

- A refused anti-forgery check answers with the API's JSON message, not a page; it only happens to forged or very old forms.
- After sign-in you always land on "my scans", not the page you first asked for.
- No delete button yet; `DELETE /api/scans/{id}` exists. Re-scan and compare: see `rescan-compare.md`.
- Times are shown in UTC.
