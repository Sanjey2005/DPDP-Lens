# API, sign-in and per-user isolation

Files: `dpdp_lens/api/__init__.py` (app and scan routes), `dpdp_lens/api/auth.py` (accounts, sessions, anti-forgery, sign-in limits), `dpdp_lens/denylist.py`, migration `dpdp_lens/db/migrations/versions/0002_sessions_sign_in.py`, `dpdp serve` and `dpdp invite create` in `dpdp_lens/cli.py`. Tests: `tests/test_api.py`, plus the deny-list test in `tests/test_collector.py`.

## What it does

| Method and path | What | Needs |
|---|---|---|
| `GET /api/session` | who is signed in, and the anti-forgery token for the next POST | nothing |
| `POST /api/sign-up` | invite code, e-mail, password (12 to 256 characters); signs in | token |
| `POST /api/sign-in` | e-mail and password | token |
| `POST /api/sign-out` | ends the session | token |
| `POST /api/scans` | `{"url": ...}`: queues a private scan (a `scans` row and a `jobs` row) | signed in, token |
| `GET /api/scans` | my scans, newest first (100) | signed in |
| `GET /api/scans/{id}` | status, score, coverage, failure reason, times | signed in, owner |
| `GET /api/scans/{id}/report` | the stored `report.json` | signed in, owner |
| `GET /api/scans/{id}/evidence/{name}` | one evidence file of that scan | signed in, owner |
| `DELETE /api/scans/{id}` | purge my scan; 409 while it is running (task 2.4; evidence files go with `dpdp purge`) | signed in, owner, token |
| `GET /api/aggregates` | verdict counts per check over the study sites (one finished study scan per site), as on the dashboard | signed in |

Run it: `uv run alembic upgrade head`, then `uv run dpdp serve` (127.0.0.1:8000; database from `DPDP_DATABASE_URL`, evidence from `DPDP_EVIDENCE_ROOT`, default `evidence`), or `docker compose up -d db api` (run `touch data/deny-list.txt data/sites.csv` first: compose mounts only those files and will not create them; the `migrate` service applies the migrations first). The owner makes an invite with `uv run dpdp invite create`; it prints the code once.

## Why it is built this way

- **Isolation in SQL.** Every scan, report and evidence query has `user_id = :me` in its `WHERE`. Someone else's scan is "not found" (404), the same answer as a scan that does not exist, so ids cannot be probed. Scan ids are random UUIDs as well.
- **Evidence is shared by hash, so its row is never shown.** One file can belong to several users' scans (same sha256). `evidence.path` and `evidence.created_at` are never sent: they would show that someone else scanned the site. A file is served only through the owner-checked route. The resolved path must stay inside the evidence root (symlinks included). Only images, JSON and plain text keep their type; anything else, for example a saved HTML page, goes out as `application/octet-stream`. Every file is sent with `nosniff`, `Content-Disposition: attachment` and `Content-Security-Policy: sandbox`, so a scanned site's page can never run as our site.
- **Aggregates read only the `study_verdicts` view** (finished study scans). A private scan cannot reach them. The test puts a check that exists only in a private scan into the database and shows it is absent. They are the dashboard's own figures (`dashboard.cached_build`), so a check decided on fewer than 5 sites is withheld (`dashboard.md`).
- **Daily limit**: `users.daily_scan_limit`, default 10, counted over the calendar day in Asia/Kolkata in SQL. The user row is locked (`FOR UPDATE`) while counting, so two parallel submissions cannot both take the last place.
- **Passwords**: standard-library `hashlib.scrypt` (n=2^14, r=8, p=1, about 16 MB and 50 ms), a random 16-byte salt for each password, compared in constant time (`hmac.compare_digest`). Stored as `scrypt$n$r$p$salt$hash`, so the cost can be raised later. No new dependency was needed, so argon2 was not used.
- **Invite codes and session tokens** are long random values (`secrets`), so a plain sha256 is enough to store them; only the hash is kept. An invite is used inside one transaction with a row lock, so it works once. It expires after 14 days.
- **Sessions**: a random token in the cookie `__Host-dpdp_session`, which is HttpOnly, Secure, SameSite=Lax and Path=/. The `__Host-` prefix means no subdomain can plant it. The server keeps only its sha256 and an expiry (12 hours). Sign-in always issues a new token. Sign-out deletes the row. A disabled user's sessions stop working at once.
- **Anti-forgery (CSRF)** (with a session cookie, only the session's token counts): one app-wide dependency (`csrf_protect`) checks every request that is not GET, HEAD or OPTIONS. That includes sign-in and sign-up, so another site cannot sign you in to its own account. The token is HMAC-SHA256 keyed with the session cookie, or before sign-in with a separate `__Host-dpdp_pre` cookie that `GET /api/session` sets. Another site can make the browser send the cookie but cannot read the token. The token comes back in the `X-CSRF-Token` header or a `csrf_token` form field (for Phase 3 pages) and is compared in constant time. Reads never change state.
- **Failed sign-ins** are counted per account and per address (`sign_in_failures`). After 5 failures in 15 minutes, the next attempt must wait 1, 2, 4, 8, then 16 seconds after the last failure. After the 10th failure in 15 minutes, that account or address is refused for 15 minutes. A refused attempt gets 429 with `Retry-After`. No server thread is held while it waits, and the refused attempt is not counted. An advisory lock serialises attempts on one account and one address, so parallel guesses cannot slip past the count. A missing e-mail gets the same answer, the same timing (a dummy scrypt) and the same counting as a wrong password. Failures store the sha256 of the e-mail, not the e-mail, and rows older than a day are deleted. A correct sign-in clears that account's failures.
- **Deny list** (`data/deny-list.txt`, not in git; `DPDP_DENY_LIST` overrides the path). One domain per line, `#` comments, and a domain also covers its subdomains. Names are compared lower-case, without a trailing dot and in `xn--` form. The API refuses a listed site at submission (403). The collector checks again before every page load. When no list is passed it reads the file itself, so a worker cannot forget it.
- **URL checks**: http or https, and a plain host name. A URL with whitespace or control characters is refused. So is a host part with `\` or `%`, because Python and Chromium read those differently (`http://a.test\@b.test/`, `http://exa%6dple.com/`). The host is normalised (lower case, `xn--` form, no trailing dot) and must match `[a-z0-9.-]+`. The canonical URL (no user name, password, fragment or default port) is what is stored and scanned, and the deny list is checked against that host. Then the request-forgery checks of task 2.6 (`dpdp_lens/collect/urlcheck.py`, see `request-forgery.md`): port 80 or 443, no internal name, an IP address in any form must be public, and every address the name resolves to must be public. Each refusal is a 400 with a plain message and a `scan-refused` row (`bad-url`, `bad-port`, `internal-name`, `private-address` or `no-address`, plus the kind of address). A site on the deny list, or a user over the daily limit, is refused before any DNS question; the lookup gets 4 seconds, and a slower one counts as `no-address`.
- **Web pages (task 3.1)** sit on this app and call these handlers; the security headers (CSP and others) on every response are described in `web-app.md`. `/docs` and `/redoc` are off.
- **Audit log (task 2.4)**: each handler does its work in one `with engine.begin()` block and raises its refusal right after it; one `log(...)` call in the block, or `log_refusal(...)` before a refusal, writes the audit row. See `audit-log.md`.

## How to explain it

"Each user sees only their own scans because every query includes 'and the owner is me'. Another user's scan looks exactly like one that does not exist. Passwords are stored as scrypt hashes with a salt each, and sessions as hashes of random tokens, so a copy of the database cannot be used to sign in. Every request that changes something must carry a secret token that another website cannot read, so a forged form on another site is refused. Guessing passwords is slowed after 5 failures and refused for 15 minutes after 10. The public figures come only from the study data set, never from anyone's private scans. Sites that asked not to be scanned are refused twice: at the API and again in the collector."

## Limits (known, not hidden)

- The address is the connecting address. Behind a tunnel or Docker's port forwarding, many users can appear as one address. They would then share the address lock. `dpdp serve` ignores `X-Forwarded-For` (`proxy_headers=False`), so a client cannot fake its address. Trusted proxy headers can be turned on when a tunnel is added.
- A sign-up with a valid invite and a taken e-mail gets the same message as a bad code, and the invite is spent anyway. So one code can test at most one e-mail.
- The compose `api` service uses the app image from the repository `Dockerfile` (Microsoft's Playwright image, shared with the workers), runs as the unprivileged `pwuser` with a read-only file system, and reads evidence from the workers' `evidence` volume, mounted read-only.

## New dependencies and their licences

| Package | Licence | Used for |
|---|---|---|
| FastAPI | MIT | the API |
| Starlette (with FastAPI) | BSD-3-Clause | requests, responses, test client |
| uvicorn | BSD-3-Clause | `dpdp serve` |
| python-multipart | Apache-2.0 | reading the token from a form field |
| httpx2 (dev only, with httpcore2, truststore) | BSD-3-Clause; truststore MIT | the test client (Starlette's recommended client) |
