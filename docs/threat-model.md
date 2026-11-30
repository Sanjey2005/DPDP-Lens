# Threat model and responsible-scanning policy

Task 0.8, completed by task 4.8. Each row names the control, where it lives, the test that proves it, and the task in `masterplan.md` section 9 that built it. **The status of every row is generated, never written by hand:** `make security-report` runs every test whose name carries a test ID and writes `docs/security-status.md` from that run (`docs/how-it-works/security-report.md`). Rows whose test cannot run yet, and the risks that are left, are in section 5.

## 1. Method

We use **STRIDE**, Microsoft's checklist of six threat kinds ([Microsoft Threat Modeling Tool: threats](https://learn.microsoft.com/en-us/azure/security/develop/threat-modeling-tool-threats)):

| Letter | Threat kind | The question we ask |
|---|---|---|
| S | Spoofing | Can someone pretend to be another user or component? |
| T | Tampering | Can someone change data or code they should not? |
| R | Repudiation | Can someone do something and deny it, because nothing recorded it? |
| I | Information disclosure | Can someone read data they should not? |
| D | Denial of service | Can someone make the system unusable or exhaust it? |
| E | Elevation of privilege | Can someone gain powers they were not given? |

Steps: list the assets, draw the trust boundaries, walk each boundary with the six questions, and write one row per threat with a control and a test. A row is only "done" when its test passes (task 4.8).

Two OWASP cheat sheets shape the request-forgery and injection rows: [SSRF prevention](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html) and [XSS prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html). Others are linked where they are used.

### 1.1 Assets

| ID | Asset | Why it matters |
|---|---|---|
| A1 | User accounts, passwords (hashed), sessions, invite codes | Sign-in is the gate to the live scanner. |
| A2 | Each user's private scans, reports and evidence | Users must never see each other's work (task 2.3). |
| A3 | Study data: `data/sites.csv`, raw results, evidence | Public outputs must contain no site names (rule 8.2). |
| A4 | Secrets: Groq key, database password, session signing key | In `.env` only; never in the public repository. |
| A5 | Audit log | Our record of who did what, including what the scanner itself did. |
| A6 | Internal network: database, API, egress proxy, cloud metadata address, the laptop's home network | The scanner must never become a way into these. |
| A7 | Scanned third-party sites | We must not overload them, log in, or get past their wishes. |
| A8 | Integrity of verdicts and of the frozen pipeline | The study results depend on it (rule 8.4). |
| A9 | Host capacity: CPU, memory, disk | One hostile page must not take the service down. |
| A10 | The Groq account and its free quota | One key, one account; misuse could get it banned. |

### 1.2 Trust boundaries

```
                         B1 (HTTPS, sign-in)
  user's browser ─────────────────────────────► API + web app ─────► Postgres
        ▲                                         │   ▲              (users, jobs,
        │ B2: report pages show content           │   │               verdicts,
        │     that came from hostile sites        ▼   │               audit log)
        └──────────────────────────────────── worker(s) ─────────────────┘
                                                  │      │
                         B3: worker drives the    │      │ B6: public policy
                         browser remotely; data   │      │     text only
                         coming back is untrusted ▼      ▼
                 ┌──────────────────────────┐        Groq API (or local Ollama)
                 │ browser container        │
                 │ no secrets, no DB route, │
                 │ not root, read-only FS   │
                 └────────────┬─────────────┘
                              │ B4: only route out
                              ▼
                        egress proxy (Squid): refuses private,
                        loopback, link-local, metadata addresses
                              │ B5
                              ▼
                      the internet: scanned sites (untrusted)

  B7: developer laptop ─► GitHub repo (public) ─► Actions (CI) ─► Pages (public static export)
```

| Boundary | What crosses it | Who is untrusted on the far side |
|---|---|---|
| B1 | Requests from users to the API | Any internet user, invited or not |
| B2 | Stored site content rendered back into our pages | The scanned site's authors |
| B3 | Commands to the browser; facts and files coming back | A browser that a hostile page may have taken over |
| B4 | Every network request the browser makes | Same |
| B5 | Proxy to the internet | Scanned sites, DNS answers |
| B6 | Policy text to the hosted model; replies back | The model provider; the policy text (it may contain instructions) |
| B7 | Code, CI runs, the public export | Anyone reading the public repo, CI logs and Pages site |

### 1.3 How the test IDs work

Test IDs look like `SEC-<AREA>-NN`. The test function carries the ID in its name, for example `test_sec_ssrf_01_localhost_refused`, so the status report in task 4.8 can find it with a simple search. Areas:

`BRW` untrusted pages · `SSRF` request forgery · `XSS` hostile content in our pages · `QUEUE` job queue · `ISO` user isolation · `AUTH` sign-in · `EVID` evidence store · `AUDIT` audit log · `ABUSE` public instance · `SECRET` secrets and CI · `LLM` hosted model · `SCAN` responsible scanning · `NAMES` no site names in public outputs.

Every test runs against our own fake sites or a local test server (rule 8.1). No test touches a real website.

## 2. Threats

Columns: **STRIDE** letter, **asset** and **boundary** from the tables above, the **control**, **where** it is enforced, the **test** that proves it, and the **task** that builds it. "1.2 fixture" means the test needs a hostile fake site added to the task 1.2 set.

### 2.1 Untrusted pages (the browser)

| ID | Threat | STRIDE | Asset | Bnd | Control | Where | Test | Task |
|---|---|---|---|---|---|---|---|---|
| T1 | A page exploits a browser bug and runs code inside the browser | E | A4, A6 | B3 | Browser in its own container: not root, no extra privileges, read-only file system, holds no secrets, no route to the database or API. Pinned, current Playwright browser. | browser container (compose file) | SEC-BRW-01: from inside the container, reading `.env`, writing to `/`, and connecting to the database and API each fail | 2.5 |
| T2 | A taken-over browser stays alive and watches later scans (other users' targets) | I | A2 | B3 | A fresh browser process and profile for every job; the browser container is restarted on a schedule | collector, compose | SEC-BRW-02: two jobs in a row get different profile folders and browser process IDs; no cookie from job 1 exists in job 2 | 1.3, 2.5 |
| T3 | A taken-over browser sends malformed or huge data back to the worker | T, D | A8, A9 | B3 | The worker treats all browser output as untrusted: schema-checked facts, size limits on every field and file | collector, facts contract | SEC-BRW-03: an oversized title, an over-limit file and a fact with an unknown field are each rejected with a stored reason | 1.1, 1.3 |
| T4 | Page exhausts memory or CPU (huge DOM, crypto-miner, endless script) | D | A9 | B3 | Memory and CPU limits on the container; per-page load timeout; 5-minute hard limit per site | compose, collector | SEC-BRW-04: the "memory hog" fake page ends the job as `failed: resource` within the limit, and the next job runs | 1.2 fixture, 1.3, 2.5 |
| T5 | Page is endless: infinite scroll, endless subrequests, a giant response | D | A9 | B4 | Proxy caps response size; collector caps recorded requests per page; 5-minute limit | proxy config, collector | SEC-BRW-05: the "endless" fake page stops at the caps and the scan records a truncation note | 1.2 fixture, 2.5 |
| T6 | Redirect loop or long redirect chain | D | A7, A9 | B4 | Maximum number of redirects; every hop counts toward the 8-page limit and is checked again for request forgery (T10) | collector | SEC-BRW-06: the "redirect loop" fake site ends as `failed: redirects` | 1.2 fixture, 1.3 |
| T7 | Page starts a file download (malware, disk fill) | T, D | A9 | B3 | Downloads refused in the browser context; refused downloads are recorded, nothing is saved | collector | SEC-BRW-07: the "download" fake page leaves no file anywhere and the scan records "download refused" | 1.2 fixture, 1.3 |
| T8 | Page opens popups, dialogs (`alert`, `prompt`), or asks for permissions (location, camera, notifications) | D, E | A7, A9 | B3 | Popups closed and recorded, never followed; dialogs dismissed (never typed into); every permission denied; service workers blocked | collector | SEC-BRW-08: the "popup and dialog" fake page finishes normally with one popup and one dialog recorded, and no permission granted | 1.2 fixture, 1.3 |
| T9 | Browser traffic escapes the proxy (WebRTC, QUIC/UDP, direct sockets) | I | A6 | B4 | WebRTC off; the container sits on an internal network whose only reachable host is the proxy | compose network, browser launch flags | SEC-BRW-09: from inside the container, a direct TCP and UDP connection to a public address fails, and a WebRTC test page finds no candidate address | 2.5 |

### 2.2 Request forgery (making our scanner fetch internal things)

| ID | Threat | STRIDE | Asset | Bnd | Control | Where | Test | Task |
|---|---|---|---|---|---|---|---|---|
| T10 | User submits `http://localhost`, `127.0.0.1`, a private range (10/8, 172.16/12, 192.168/16, the laptop's home network), `0.0.0.0` | I, E | A6 | B1, B5 | URL check at the API (http/https only, resolve the host, refuse non-public addresses) and the same refusal again in the proxy for every request the browser makes | API URL validator; proxy ACL | SEC-SSRF-01: each address is refused at the API and, when sent from inside the browser, by the proxy; both write an audit row | 2.6 |
| T11 | Cloud metadata address (`169.254.169.254`, link-local range) | I, E | A4, A6 | B5 | Link-local range refused by name in both checks | API validator; proxy ACL | SEC-SSRF-02 | 2.5, 2.6 |
| T12 | Internal service names (`db`, `api`, `proxy`, `host.docker.internal`) | I, E | A6 | B5 | The proxy resolves names itself and refuses any private answer; the browser has no DNS of its own | proxy | SEC-SSRF-03 | 2.6 |
| T13 | Encoded or unusual IP forms: decimal (`2130706433`), octal, hex, short forms (`127.1`), IPv6 loopback `[::1]`, IPv4-mapped IPv6 (`[::ffff:127.0.0.1]`), unique-local `fc00::/7`, link-local `fe80::/10` | I, E | A6 | B1, B5 | Parse with Python's `ipaddress` after normal URL parsing, compare the resolved address, never the text; refuse every non-global address in both IPv4 and IPv6 | API validator; proxy ACL | SEC-SSRF-04: one case per form | 2.6 |
| T14 | Public page redirects (HTTP 30x, meta refresh, script) to an internal address | I, E | A6 | B5 | Every hop goes through the proxy, which checks the address it actually connects to | proxy; collector | SEC-SSRF-05: fake site redirecting to `127.0.0.1` is blocked and audited | 2.6 |
| T15 | Hostname resolves to a private address | I, E | A6 | B5 | Proxy checks the resolved address, not the name | proxy | SEC-SSRF-06: test resolver maps a name to `127.0.0.1`; blocked | 2.6 |
| T16 | DNS rebinding: first answer public (passes the API check), later answer private | I, E | A6 | B5 | The API check is advisory; the binding decision is made by the proxy at connect time, on the address it connects to. The API check alone is never trusted. | proxy | SEC-SSRF-07: test resolver that answers public then private; the second connection is refused (**needs a small test DNS server; not listed in 2.6**) | 2.6 |
| T17 | Page opens a WebSocket or fetch to a private address from script | I, E | A6 | B4 | Same proxy rule; the browser has no other route. Every request carries its scan's proxy user name, so a refusal the browser never shows (an HTTPS sub-resource, a WebSocket tunnel) is still tied to its scan and audited (4.8) | proxy, worker | SEC-SSRF-08 | 2.6 |
| T18 | Non-web ports or schemes (`file:`, `ftp:`, `gopher:`, port 22, 5432, 6379) | I, E | A6 | B1, B4 | API accepts only `http`/`https` on ports 80 and 443; proxy allows only ports 80 and 443 | API validator; proxy ACL | SEC-SSRF-09 | 2.6 |

### 2.3 Hostile page content reaching our pages

The scanned site controls its title, cookie names, URLs, script names, policy text and form labels. All of it is stored and later shown in reports, the dashboard and the labelling page.

| ID | Threat | STRIDE | Asset | Bnd | Control | Where | Test | Task |
|---|---|---|---|---|---|---|---|---|
| T19 | Script in a page title, cookie name, form label or tracker URL runs in a viewer's browser (stored XSS) | E, I | A1, A2 | B2 | Jinja autoescaping on in every template, never the `safe` filter on site data; a strict content security policy with no inline script | report templates, web app | SEC-XSS-01: the "injection" fake site's payloads appear as text in the report; a browser test sees no script run | 1.2 fixture, 1.11, 3.1 |
| T20 | A `javascript:` or `data:` URL from the page becomes a clickable link in the report | E | A1 | B2 | Site URLs shown as text; made clickable only if the scheme is `http`/`https` | report templates | SEC-XSS-02 | 1.11 |
| T21 | Policy text breaks out of a `<script>` block that carries chart data (`</script>`) | E | A1 | B2 | Data passed to charts with Jinja's `tojson` filter, never string-joined | dashboard templates | SEC-XSS-03 | 3.4 |
| T22 | A stored file (saved page text, screenshot) is opened in our origin and runs as HTML | E | A1, A2 | B2 | Every evidence file is sent as a download (`attachment`; an `<img>` still shows a screenshot) with a fixed type, `X-Content-Type-Options: nosniff` and a `sandbox` CSP; a saved HTML page goes out as its source, `text/plain`, named `.txt` (4.8 review), and the file report names it without linking it | API evidence route | SEC-XSS-04: saved text containing HTML is served as `text/plain` | 2.3, 3.1 |
| T23 | Policy text starting with `=`, `+`, `-` or `@` runs as a formula when the label CSV is opened in a spreadsheet ([CSV injection](https://owasp.org/www-community/attacks/CSV_Injection)) | T | A8 | B2 | Cells starting with those characters are prefixed with `'` when the CSV is written | labelling page export | SEC-XSS-05 | 3.2 |
| T24 | Text in the policy tells the language model to answer "present" for everything (prompt injection) | T | A8 | B6 | The model's answer is data, parsed into a fixed shape; a "present" is accepted only if its quote exists verbatim in the text and the NLI check finds it supports the claim (entailment gate) | policy module, gate | SEC-LLM-01: fake policy containing an instruction to the model; the gate refuses the unsupported "present" | 3.5, 3.7 |

### 2.4 Job queue

| ID | Threat | STRIDE | Asset | Bnd | Control | Where | Test | Task |
|---|---|---|---|---|---|---|---|---|
| T25 | A user floods the queue with jobs | D | A9, A7 | B1 | Daily scan limit per user; a cap on queued jobs per user; over-limit requests refused and audited | API | SEC-QUEUE-01: request over the limit is refused with an audit row | 2.3 |
| T26 | Oversized job: a very long URL, or a site that would take hours | D | A9 | B1 | One URL per job, URL length limit; the 8-page and 5-minute limits bound every job | API validator, collector | SEC-QUEUE-02 | 2.2, 2.3 |
| T27 | Stuck job: a worker dies holding a job | D | A9 | — | Jobs claimed with a lease (`FOR UPDATE SKIP LOCKED` plus a lease expiry); expired leases go back to the queue | queue | SEC-QUEUE-03: killed worker's job is picked up again (the 2.2 "done when") | 2.2 |
| T28 | Poison job: a job that always crashes is retried forever | D | A9 | — | Retries with back-off up to a fixed count, then `failed` with the stored reason | queue | SEC-QUEUE-04 | 2.2 |
| T29 | Two workers run the same job | T | A7, A8 | — | Safe claim as above | queue | SEC-QUEUE-05: 8 workers, no job taken twice (the 2.2 "done when") | 2.2 |
| T30 | Duplicate scans of one site (by many users, or many workers) break the 3-second rule for that site | D | A7 | B5 | Per-site rate limit held in the database, shared by all workers; repeat submissions by the same user within a short window return the existing job. Never reuse another user's scan (that would leak T33). | queue | SEC-QUEUE-06: two users submit the same fake site; page loads on it are at least 3 s apart and each user sees only their own job | 2.2 |

### 2.5 Data isolation and sign-in

| ID | Threat | STRIDE | Asset | Bnd | Control | Where | Test | Task |
|---|---|---|---|---|---|---|---|---|
| T31 | User B reads user A's scan, report or evidence by changing an ID in the URL | I | A2 | B1 | Every query filters by owner; IDs are random, but the owner check is what protects, not the ID | API data layer | SEC-ISO-01: B gets "not found" for each of A's scans, reports and evidence files | 2.3 |
| T32 | User B lists or searches and sees A's scans | I | A2 | B1 | List queries are owner-scoped | API | SEC-ISO-02 | 2.3 |
| T33 | Aggregates or the dashboard reveal another user's private scan | I | A2 | B1, B7 | Aggregates are built only from the study data set | API, export | SEC-ISO-03: a private scan of a fake site leaves the aggregates unchanged | 2.3, 3.4 |
| T34 | Password guessing or stolen password database | S | A1 | B1 | Passwords stored with a slow salted hash; sign-up needs a single-use invite code; repeated failed sign-ins slowed down and audited (**throttling not in the 2.3 "done when"**) | API auth | SEC-AUTH-01: stored password is a hash; SEC-AUTH-02: an invite code works once; SEC-AUTH-03: the sixth failed sign-in in a minute is refused | 2.3 |
| T35 | Session theft or a forged request from another site (CSRF) | S | A1 | B1 | Session cookie `HttpOnly`, `Secure`, `SameSite=Lax`; a CSRF token on every form that changes state (**not in the 3.1 "done when"**) | web app | SEC-AUTH-04: a state-changing request without the token is refused; cookie flags checked | 3.1 |

### 2.6 Evidence store

| ID | Threat | STRIDE | Asset | Bnd | Control | Where | Test | Task |
|---|---|---|---|---|---|---|---|---|
| T36 | Path traversal: a page title like `../../etc/x` becomes a file name, or a request asks for `../` ([path traversal](https://owasp.org/www-community/attacks/Path_Traversal)) | T, I | A2, A4 | B2, B3 | Evidence files are named by content hash only, never by page data; the API finds files by database ID and owner, never by a path from the request | evidence store, API | SEC-EVID-01: a hostile title produces a hash-named file; a request with `../` gets "not found" | 1.3, 2.1, 2.3 |
| T37 | Evidence fills the disk | D | A9 | B3 | Size cap per file and per scan; scans over the cap stop with a reason (**an explicit cap is not yet in any "done when"**) | collector | SEC-EVID-02 | 1.3 |
| T38 | Cookie values, or other personal data, stored in evidence | I | A3, A7 | B3 | The collector keeps cookie names and flags and drops values before anything is written; query-string values in recorded URLs dropped unless a rule needs them (decide in 1.3); no request bodies stored | collector | SEC-EVID-03: after a fake-site scan, no stored file contains the fake site's cookie value; 4.9's evidence check runs the same search on real evidence | 1.3, 4.9 |
| T39 | Evidence kept forever | I | A3 | — | `dpdp purge` deletes evidence older than the retention period (set in 4.9) and writes an audit row | CLI | SEC-EVID-04 | 4.9 |
| T40 | Stored evidence altered after the scan, changing verdicts | T | A8 | — | Files referenced by hash; the hash is checked when evidence is read; the frozen verdict snapshot (rule 8.4) catches any change | evidence store | SEC-EVID-05: an edited file is reported as "evidence changed" and the verdict becomes "cannot determine" | 2.1, 4.3 |

### 2.7 Audit log

| ID | Threat | STRIDE | Asset | Bnd | Control | Where | Test | Task |
|---|---|---|---|---|---|---|---|---|
| T41 | A row in the audit log is changed or deleted | T, R | A5 | — | The application's own database account `dpdp_app` (migration 0003) may only insert into and read the audit table and owns no table, so it cannot drop the trigger either; a trigger refuses update, delete and truncate even for the owner ([OWASP logging](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)) | database schema | SEC-AUDIT-01: update and delete on an audit row each fail (the 2.4 "done when") | 2.1, 2.4 |
| T42 | A user action happens with no record (sign-in, scan, report viewed, refusal, purge) | R | A5 | B1 | Each action writes its row in the same transaction as the action | API | SEC-AUDIT-02: one test per action | 2.4 |
| T43 | The scanner's own actions are not recorded (each page load, each click, robots decision, refusal) | R | A5, A7 | B3 | The collector writes a per-scan action log (time, URL, action, reason) as evidence; the audit row for the scan points to it (**2.4 lists user actions only; this needs adding**) | collector, audit log | SEC-AUDIT-03: a fake-site scan's action log lists every page load and click, and nothing else happened | 1.3, 2.4 |
| T44 | Audit log holds more personal data than needed | I | A1 | — | Rows hold user ID, action, time and target; no passwords, no session tokens, no cookie values | API | SEC-AUDIT-04: a test signs in and searches the audit table for the password and session token | 2.4 |

### 2.8 Abuse of the public instance

| ID | Threat | STRIDE | Asset | Bnd | Control | Where | Test | Task |
|---|---|---|---|---|---|---|---|---|
| T45 | Someone scans third-party sites at scale through our instance | D | A7 | B1 | Invite-only sign-up, daily limit per user, per-site rate limit across all users, every scan tied to a user in the audit log | API, queue | SEC-ABUSE-01: an over-limit user is refused and logged on the online instance (the 5.3 "done when") | 2.3, 5.3 |
| T46 | Our instance used as an open proxy or to fetch arbitrary pages anonymously | E, I | A6, A7 | B1, B4 | The proxy's port is not published outside the compose network and accepts only the browser container; users get reports, not raw page bodies | compose, proxy ACL | SEC-ABUSE-02: a connection to the proxy port from outside the compose network fails | 2.5, 5.3 |
| T47 | Scanning without signing in | S | A7, A9 | B1 | Every scan route requires a session | API | SEC-ABUSE-03 | 2.3 |
| T48 | The API itself flooded (huge request bodies, many requests) | D | A9 | B1 | Request body size limit; per-account request rate limit | API | SEC-ABUSE-04 | 2.3 |

### 2.9 Secrets and CI

| ID | Threat | STRIDE | Asset | Bnd | Control | Where | Test | Task |
|---|---|---|---|---|---|---|---|---|
| T49 | `.env`, the site list, evidence or raw results committed to the public repository | I | A3, A4 | B7 | `.gitignore` plus a CI test that fails on forbidden paths (already built) | `tests/test_repo_hygiene.py`, CI | SEC-SECRET-01: exists today in 0.2; rename to carry the ID in 4.8 | 0.2 |
| T50 | A key pasted into code or a commit message | I | A4 | B7 | Secret scan (gitleaks) over the whole history | CI | SEC-SECRET-02 | 4.9 |
| T51 | The Groq key reaches the browser container, logs, or error pages | I | A4, A10 | B3, B7 | Key read from `.env` by the worker only; not passed to the browser container; redacted in logs | compose env, model client | SEC-SECRET-03: the browser container's environment has no key; a forced error page and the logs do not contain the test key | 2.5, 3.7 |
| T52 | CI has a secret or too many rights; a tampered third-party action runs in CI | E, T | A4 | B7 | CI holds no Groq key (tests use a fake server); `permissions: contents: read` by default; actions pinned by commit hash (today `actions/checkout@v4` is pinned by tag only) | CI workflow | SEC-SECRET-04: a check that every `uses:` is pinned by hash and no workflow sets write permissions except the Pages job | 4.9, 5.1 |
| T53 | A dependency with a known vulnerability | T, E | A9 | B7 | Locked dependencies (`uv.lock`), `uv audit` against the OSV database in `make checks` and CI; an accepted finding needs a written reason | CI | SEC-SECRET-05 | 4.9 |
| T54 | More than public policy text is sent to the hosted model | I | A3, A7 | B6 | The model client accepts only a policy-text object, never evidence or cookies; every reply stored with the model name | model client | SEC-LLM-02: a test with a fake server records exactly what was sent and finds only policy text | 3.7 |
| T55 | Groq quota exhausted or several keys used to get past limits | D | A10 | B6 | One key; daily token budget; on rate limit the run pauses, and a live scan falls back to patterns mode and says so | model client | SEC-LLM-03: the 3.7 fake-server test (pause and resume; fallback) | 3.7 |

### 2.10 Responsible-scanning rules as controls (rule 8.2)

Each rule is code, not a promise, and each has its own test on the fake sites.

| ID | Threat | STRIDE | Asset | Bnd | Control | Where | Test | Task |
|---|---|---|---|---|---|---|---|---|
| T56 | Scanning paths the site's `robots.txt` disallows | — (ethics) | A7 | B5 | `robots.txt` fetched first and obeyed for our token and `*`; if it cannot be reached (server error), assume everything is disallowed, as [RFC 9309](https://www.rfc-editor.org/rfc/rfc9309) section 2.3.1.4 requires; record the result as "robots" | collector | SEC-SCAN-01: "disallow" fake site gets no page load beyond `robots.txt`; a 500 on `robots.txt` also stops the scan | 1.3 |
| T57 | More than 8 pages loaded on one site | D | A7 | B5 | A page counter in the collector; every load counts, including the three consent visits and redirect hops | collector | SEC-SCAN-02: a fake site with 20 links gets exactly 8 loads | 1.3, 1.5 |
| T58 | Page loads on one site less than 3 seconds apart | D | A7 | B5 | Per-site timer held in the database so it holds across workers (T30) | collector, queue | SEC-SCAN-03: recorded load times on a fake site are at least 3 s apart, with one and with 8 workers | 1.3, 2.2 |
| T59 | A scan runs longer than 5 minutes | D | A7, A9 | B5 | Hard deadline; the job stops and stores `failed: time` | collector, queue | SEC-SCAN-04 | 1.3, 2.2 |
| T60 | The scanner types into a field or submits a form | T | A7 | B5 | The collector exposes no type, fill or submit call; forms are read from the page structure only | collector | SEC-SCAN-05: a fake site that counts form submissions and key presses records zero after a scan | 1.2 fixture, 1.6 |
| T61 | The scanner clicks something other than a consent button or an ordinary link | T | A7 | B5 | One click function that accepts only a matched banner button or an `<a href>` link to an `http(s)` page | collector | SEC-SCAN-06: a fake page with a "buy" button and a "delete account" button records zero clicks on them | 1.5, 1.6 |
| T62 | The scanner tries to log in | S | A7 | B5 | Login pages are found and recorded (1.6) but never filled; follows from T60 | collector | SEC-SCAN-07: the fake login page receives no request with a body | 1.6 |
| T63 | Code outside the collector fetches pages and so skips all the limits | — (ethics) | A7 | B4 | Only the collector module imports Playwright or an HTTP client; the model client is the one other exception, and talks only to its configured address; the browser can only reach the proxy anyway | code structure | SEC-SCAN-08: a test reads the import graph and fails on any other module that imports a browser or HTTP library | 1.3 |
| T64 | The scanner disguises itself or gets past blocks (fake user agent, stealth plugins, CAPTCHA solving, IP rotation) | S | A7 | B5 | An honest user agent (section 4); no stealth plugin in the dependencies; a block or CAPTCHA page is recorded as "blocked" and the scan stops; the retry pass in 4.5 retries only timeouts, never blocks or robots | collector, study runner | SEC-SCAN-09: every request to a fake site carries our user agent token; the "CAPTCHA" fake page ends as `blocked` with no retry | 1.2 fixture, 1.3, 4.5 |
| T65 | A site that asked not to be scanned is scanned again | — (ethics) | A7 | B5 | `robots.txt` (T56), plus a deny list of domains that asked us directly, checked at the API and in the collector (**no task holds the deny list yet**) | API, collector | SEC-SCAN-10: a domain on the deny list is refused at submit time and audited | 1.3, 2.3 |

### 2.11 Public outputs contain no site names

| ID | Threat | STRIDE | Asset | Bnd | Control | Where | Test | Task |
|---|---|---|---|---|---|---|---|---|
| T66 | A domain or site name appears in the static export, dashboard or findings | I | A3 | B7 | Export built from aggregates only; a test searches every exported file for every domain (with `www.` and subdomain forms) and name in `sites.csv` | export, test | SEC-NAMES-01: runs in 3.4, and again on the real export in 4.6, 4.7 and inside the 5.1 publishing job | 3.4, 4.6, 4.7, 5.1 |
| T67 | A very small group identifies a site even without its name (for example, a sector with one child-directed site) | I | A3 | B7 | Groups smaller than a minimum size are merged or hidden in public figures (**the size is not set in 3.4 yet**) | export | SEC-NAMES-02: a seeded data set with a one-site group shows no figure for that group | 3.4 |
| T68 | Site names leak through public CI logs, sample reports or error messages | I | A3 | B7 | Sample reports are made from the fake sites only; the publishing job prints counts only, never URLs | CI, export | SEC-NAMES-03: the 5.1 job's log is searched by SEC-NAMES-01's matcher | 5.1 |

## 3. Summary

68 rows (T1 to T68). Every row has a control and a planned test ID. Test IDs that need something the plan does not list yet are marked **in bold** in the rows above and collected here:

| Test | Needs | Suggested home |
|---|---|---|
| SEC-BRW-04 to 09, SEC-XSS-01, SEC-SCAN-05, 06, 09 | Hostile fake sites (memory hog, endless page, redirect loop, download, popup and dialog, injection, form-submit counter, dangerous buttons, CAPTCHA page); 1.2 lists only the four examples in rule 8.1 | widen 1.2 |
| SEC-SSRF-07 | A small test DNS server that changes its answer | 2.6 |
| SEC-AUTH-03 | Sign-in throttling | 2.3 |
| SEC-AUTH-04 | CSRF tokens and cookie flags | 3.1 |
| SEC-EVID-02 | A per-scan evidence size cap | 1.3 |
| SEC-AUDIT-03 | The scanner's own action log, linked from the audit log | 1.3 and 2.4 |
| SEC-SCAN-10 | A deny list for sites that asked not to be scanned | 1.3 and 2.3 |
| SEC-NAMES-02 | A minimum group size for public figures | 3.4 |

## 4. Responsible-scanning policy

This is what DPDP-Lens does when it visits a website, written so a site owner, an examiner or a teammate can check it against the code.

### 4.1 What the scanner does

- Visits public pages, the way a person with a fresh browser would, and records what the browser does: which addresses it contacts, which cookies are set (names and flags), what the consent banner offers, and what the privacy policy says.
- Reads `robots.txt` first and obeys it.
- Loads at most **8 pages** per site, waits at least **3 seconds** between page loads on one site, and stops after **5 minutes**. Every load counts, including the three visits of the consent check (no action, reject, accept) and redirects.
- Clicks only consent-banner buttons and ordinary links.
- Takes a screenshot as proof of what it saw.
- Says who it is (section 4.3).

### 4.2 What the scanner never does

- Never types into a field, never submits a form, never logs in, never creates an account.
- Never clicks buttons other than consent-banner buttons.
- Never downloads files, never follows popups, never grants a page any permission.
- Never hides what it is: no fake user agent, no stealth tools, no CAPTCHA solving, no changing IP addresses. If a site blocks it, that is recorded as "blocked" and the scan stops.
- Never retries a site that blocked it or disallowed it in `robots.txt`.
- Never fetches anything except through the one collector, so no part of the tool can skip these limits.
- Never reaches private or internal addresses; the egress proxy refuses them.

### 4.3 Honest user agent

The browser keeps its real user-agent string and adds our token and a link to the project, for example:

```
Mozilla/5.0 (...) Chrome/<version> ... DPDP-Lens/<tool version> (+https://github.com/Sanjey2005/DPDP-Lens; academic research)
```

The token `DPDP-Lens` is what a site names in `robots.txt`. The exact string is fixed in task 1.3 and tested by SEC-SCAN-09.

### 4.4 How a site can opt out

1. Add to `robots.txt`:
   ```
   User-agent: DPDP-Lens
   Disallow: /
   ```
   The scanner reads this before loading any page, and records the site as "robots" without loading anything else.
2. Contact the project through the link in the user agent. The domain then goes on the deny list (T65) and its stored evidence is purged with `dpdp purge`, which writes an audit row.

### 4.5 What is stored

| Stored | Not stored |
|---|---|
| Addresses the page contacted (domain and path; query values dropped unless a rule needs them) | Cookie values |
| Cookie names and flags (`Secure`, `HttpOnly`, `SameSite`, expiry) | Request or form bodies (there are none: we never type) |
| Consent banner text and buttons, and a screenshot | Passwords, tokens, anything behind a login |
| Privacy policy text, with passage positions | Full copies of other pages |
| Form structure: field types, pre-ticked boxes, nearby links | Anything a page offers for download |
| The scanner's own action log for the scan | |

Evidence is private to the user who asked for the scan (or to the study), named by hash, size-capped, and deleted by `dpdp purge` after the retention period. Public outputs are aggregates and never name a site. The only thing sent to the hosted language model is public policy text.

### 4.6 What a result means

A verdict measures readiness against obligations that mostly apply from about May 2027. It is a gap for a person to review, not a finding of a violation and not legal advice.

## 5. Residual risks

Threats where the control in scope reduces the risk but does not remove it. Task 4.8 added the rows below the first six, and the table of test IDs that have no test of their own.

| Risk | What is left | Why we accept it |
|---|---|---|
| T1, T3: an unknown browser bug | Containment only. A taken-over browser could also try to attack the worker's Playwright client through B3. | No patch exists for an unknown bug. The container holds nothing of value and the browser is replaced every job. |
| T41: someone with database owner rights | The owner account (`POSTGRES_USER`, used only by migrations) can still disable the trigger and rewrite the audit table. The app's own account cannot (4.8). | Only the owner has that password, and nothing but `migrate` uses it. A hash chain over rows would make changes detectable; it is not in scope. |
| T45: an invited user scans a site that has not opted out | The site gets up to 8 page loads at the limits above. | That is close to one visitor's traffic, it is logged against the user, and invites are given only to people we know. |
| Hostile or illegal content | A user could point the scanner at a page with illegal content, and a screenshot would be stored. | Invite-only, every scan tied to a user, screenshots never public, evidence purged. |
| Free tunnel (if 5.3 runs on the laptop) | Some tunnel services end HTTPS on their own servers, so they can see sign-in traffic. | Stated in the report. The cloud server (5.2), if obtained, removes it. |
| Groq | Policy text leaves our machine. | It is public text. The local Ollama path avoids it entirely. |
| T17, T10: proxy refusals and their scan (4.8) | The proxy user name is a label, not a secret: it is `scan-` plus the scan's id, so a taken-over browser that learns another running scan's name could add refusal rows to that scan (our fixed reasons only, never a URL). Refusal lines written after a worker has read the log (a request still in flight at the scan's end) are not imported. If one scan floods refusals faster than the log is emptied, the 64 MB in-memory volume fills and Squid drops new lines. | Being derived from the id is harmless: the name grants nothing (any well-formed name is accepted, and it reaches no data), scan ids are random UUIDs that only their owner and the scan's own browser see, and a forged row can only say "refused". A full log is never silent: every scan that may have lost lines gets a `proxy-log-incomplete` audit row (reason `full`, or `rotated` if the log was emptied under it), and the worker that finishes when no scan is reading empties the log once it passes 4 MB, so it recovers by itself. The proxy keeps working (`on-error=drop`). |
| T5, T37: the proxy's standard output log | Docker keeps it with no size limit, so a page that makes many requests grows it on the host's disk. | The same scan limits bound it; set a size limit on Docker's log driver when the stack goes online (5.3). |
| T19: text that reorders itself (4.8 review) | Bidi and zero-width characters are now shown as `[U+202E]` and so on in every page we render; a submitted URL with them is still accepted (only its owner sees it). | It can only confuse its own submitter; no script can run. |
| T35 (4.8 review) | No `Strict-Transport-Security` header yet; a first visit over plain HTTP could be downgraded once online. | The app is not online before 5.3, which must add HSTS at its HTTPS front. |
| Minor review items (4.8) | The 500 page from the server's own error handler carries no CSP or `nosniff`; the labelling CSV's domain cell is not passed through the spreadsheet guard. | The 500 body is fixed text; a host name cannot start with `=`, `+` or `@`, so no formula can form. |

### Test IDs without a test of their own

`make security-report` reads this table: an ID listed here and with no test shows as "leftover risk" with the reason; once a test with the ID in its name exists and passes, the row shows "pass" and the line here can go. A row whose Test column names no ID at all fails the report unless its row number (`T12`) is listed here.

<!-- leftover-tests -->
| Test | Why there is no test yet |
|---|---|
| SEC-EVID-05 | the check is not built: evidence hashes are checked when a file is stored, not when it is read, and re-running verdicts on saved evidence is task 4.3 |
| SEC-ABUSE-04 | not built: no request body size limit or per-account request rate limit in the API; needed before 5.3 puts it online (at the HTTPS front or in the app) |
| SEC-NAMES-03 | the publishing job of task 5.1 does not exist yet |
<!-- leftover-tests -->
