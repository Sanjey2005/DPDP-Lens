# Audit log and purge

Files: `dpdp_lens/audit_log.py` (the writer and the list of actions), the calls in `dpdp_lens/api/auth.py` and `dpdp_lens/api/__init__.py`, `DELETE /api/scans/{id}` and `dpdp purge` in `dpdp_lens/cli.py`. The table and its trigger are in migration `0001_initial.py`. Tests: `tests/test_audit_log.py`.

## What it does

Every action on the platform adds one row to `audit_log`: when, who (`actor_user_id`, empty when nobody is signed in), what (`action`), on what (`target`, a scan id), a small `detail` (JSON) and the connecting address. Rows can be added and read, never changed or removed.

| Action | Written when | Target and detail |
|---|---|---|
| `sign-up` | an account is made with an invite | actor: the new user |
| `sign-up-refused` | a bad, used or expired invite, or a taken e-mail | `reason`: `invite` or `email-taken` |
| `sign-in` | a correct sign-in | actor: the user |
| `sign-in-failed` | a wrong e-mail or password | `email_hash` (sha256 of the lower-case e-mail) |
| `sign-in-refused` | slowed or locked after repeated failures | `email_hash`, `wait` (seconds) |
| `sign-out` | sign-out with a session cookie | actor: the session's user, if it still existed |
| `csrf-refused` | a state-changing request without the right anti-forgery token | `method`, `path` |
| `scan-submitted` | a scan is queued | target: the scan id |
| `scan-refused` | a bad URL, a site on the deny list, over the daily limit | `reason`: `bad-url`, `deny-list`, `daily-limit` |
| `not-found` | a scan that is not the user's (or does not exist), or an evidence file that is not there | target: the scan id asked for; `route`: `status`, `report`, `evidence`, `delete` |
| `report-viewed` | a report is sent | target: the scan id |
| `evidence-viewed` | an evidence file is sent | target: the scan id; `name`: the file name, e.g. `runtime.json` |
| `purge` | a scan is deleted by its owner, or `dpdp purge` runs | `scope`: `scan` (target: its id) or `evidence` (`rows`, `files`) |
| `purge-refused` | the owner tries to delete a running scan (409) | target: the scan id; `reason`: `running` |

A new action means adding it to `ACTIONS` in `audit_log.py` and to this table; `record` refuses any other word.

**Purge.** The owner deletes a scan with `DELETE /api/scans/{id}` (signed in, anti-forgery token). Its pages, verdicts, job and evidence links go with it in the same transaction; another user's scan is "not found" (404) and stays. A running scan is refused (409) and kept: the scan row is locked (`FOR UPDATE`) while its status is checked, so a worker cannot start it between the check and the delete. A queued, finished or failed scan can be deleted. The evidence files are shared by sha256 between scans, so they are not deleted then. `uv run dpdp purge` (database from `DPDP_DATABASE_URL`, files from `--evidence-root`, else `DPDP_EVIDENCE_ROOT`, else `evidence`) deletes the evidence rows no scan links any more, then their files.

## Why it is built this way

- **Append-only in the database.** A trigger refuses `UPDATE`, `DELETE` and `TRUNCATE` on `audit_log`, for every client, not only for our code. The tests try all three.
- **One function, one call per action.** `record(conn, action, ...)` takes the caller's connection, so the row is in the same transaction as the action it records: a scan and its `scan-submitted` row commit together, or neither does. A refusal (bad token, bad URL, deny list) writes its row in its own small transaction that commits before the error is sent, so the row stays though the request fails. Refusals decided inside a transaction (daily limit, throttled sign-in, bad invite) are written there, and the handler raises its error only after that transaction has committed.
- **Nothing secret, little personal.** No password, invite code, session or anti-forgery token or cookie value is written. A failed sign-in stores only the sha256 of the e-mail, the same as `sign_in_failures`, never the e-mail. No scanned site's name or URL is written: the scan id is enough, and the private log stays minimal. The address column is `inet`; anything that is not an IP address is stored as empty.
- **`actor_user_id` has no foreign key** (migration 0001): the log outlives the accounts it names.
- **Purge cannot reach the wrong data.** The scan delete has `user_id = :me` in its SQL. `dpdp purge` deletes only evidence rows with no `scan_evidence` link, and the foreign key from `scan_evidence` (`ON DELETE RESTRICT`) makes the whole purge fail if a link appears meanwhile. Files are removed only after the commit, and only inside the evidence root; a symlink is removed itself, never followed.

## How to explain it

"Every sign-in, scan, report view, refusal and deletion is written to a log that the database itself will not let anyone change or delete, so what happened can always be checked afterwards. The log row is written in the same transaction as the action, so the log cannot claim something that did not happen, and a refused request still leaves its row. The log holds ids and reasons, not passwords, tokens or the sites people scanned. A user can delete their own scan; a separate command then removes evidence files that no scan uses any more, and never one another scan still needs."

## Limits (known, not hidden)

- The app connects as the table's owner, who could drop the trigger (`ALTER TABLE ... DISABLE TRIGGER`). A separate database role with only `INSERT` and `SELECT` on `audit_log` would close that; it needs a second login in `compose.yaml` and `.env`, so it is not done here.
- The scanner's own actions (pages loaded, banner clicks) are not in this log yet; that is a parked gap for the workers (task 2.2).
- `dpdp purge` while a worker is storing the same file: the database stays consistent (the foreign key above), but if a worker writes a file, `purge` removes it, and the worker then adds its row, that row points to a missing file (served as 404). Run `dpdp purge` when no scan is running.
- `GET /api/scans` (the list), `GET /api/scans/{id}` when found, and aggregates are not logged: they are polled often and show nothing beyond the user's own list.
