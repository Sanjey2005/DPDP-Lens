# Audit log and purge

Files: `dpdp_lens/audit_log.py` (the writer and the list of actions), the calls in `dpdp_lens/api/auth.py` and `dpdp_lens/api/__init__.py`, `DELETE /api/scans/{id}` and `dpdp purge` in `dpdp_lens/cli.py`. The table and its trigger are in migration `0001_initial.py`. Tests: `tests/test_audit_log.py`.

## What it does

Every action on the platform adds one row to `audit_log`: when, who (`actor_user_id`, empty when nobody is signed in), what (`action`), on what (`target`, a scan id), a small `detail` (JSON) and the connecting address. Rows can be added and read, never changed or removed.

| Action | Written when | Target and detail |
|---|---|---|
| `sign-up` | an account is made with an invite | actor: the new user |
| `sign-up-refused` | a bad, used or expired invite, or a taken e-mail | `reason`: `invite` or `email-taken` |
| `sign-in` | a correct sign-in | actor: the user |
| `sign-in-failed` | a wrong e-mail or password | actor: the account, if the e-mail has one; else empty |
| `sign-in-refused` | slowed or locked after repeated failures | actor as above; `wait` (seconds) |
| `sign-out` | sign-out with a session cookie | actor: the session's user, if it still existed |
| `csrf-refused` | a state-changing request without the right anti-forgery token | `method`, `route` (the template, e.g. `/api/scans/{scan_id}`, never the raw path) |
| `scan-submitted` | a scan is queued | target: the scan id |
| `scan-refused` | a bad URL, request forgery (task 2.6), a site on the deny list, over the daily limit | `reason`: `bad-url`, `bad-port`, `internal-name`, `private-address`, `no-address`, `deny-list`, `daily-limit`; `address_type` (`loopback`, `link-local`, `private`, ...) when an address was seen |
| `request-blocked` | a scan's request refused as request forgery, by the collector or the proxy (task 2.6, `request-forgery.md`); written by the worker | actor: the scan's owner; target: the scan id; `reason` as above, `stage` (`collector`, `proxy`), `kind` (`navigation`, `redirect`, `websocket`, `subresource`, `robots`, `tunnel`: an HTTPS request or WebSocket refused at the tunnel, known from the proxy's log), `address_type`; never a URL |
| `proxy-log-incomplete` | a scan's proxy refusals may be partial: the proxy's refusal log was full, or emptied during the scan (task 4.8, `sandbox.md`); written by the worker | actor: the scan's owner; target: the scan id; `reason`: `full` or `rotated` |
| `not-found` | a scan that is not the user's (or does not exist), or an evidence file that is not there | target: the scan id asked for; `route`: `status`, `report`, `evidence`, `delete` |
| `report-viewed` | a report is sent | target: the scan id |
| `report-refused` | the report is not ready yet (404) | target: the scan id; `reason`: `not-ready` |
| `evidence-viewed` | an evidence file is sent | target: the scan id; `name`: the file name, e.g. `runtime.json` |
| `purge` | a scan is deleted by its owner, or `dpdp purge` runs (not `--dry-run`) | `scope`: `scan` (target: its id) or `evidence` (`rows`, `files`; with `--older-than` also `older_than_days` and `scans`, how many old scans had evidence unlinked; a second row with `files_failed`, the paths, when files could not be deleted) |
| `purge-refused` | the owner tries to delete a scan whose scan or job is running (409) | target: the scan id; `reason`: `running` |

A new action means adding it to `ACTIONS` in `audit_log.py` and to this table; `record` refuses any other word.

**Purge.** The owner deletes a scan with `DELETE /api/scans/{id}` (signed in, anti-forgery token). Its pages, verdicts, job and evidence links go with it in the same transaction; another user's scan is "not found" (404) and stays. A scan that is running, or whose job is running (a cancelled scan can be, until its worker stops), is refused (409) and kept. The job row and then the scan row are locked (`FOR UPDATE`), the same order as the worker's, so there is no deadlock and a worker cannot start the scan between the check and the delete; a scan with no job row works too. A queued, finished or failed scan can be deleted. The evidence files are shared by sha256 between scans, so they are not deleted then. `uv run dpdp purge` (database from `DPDP_DATABASE_URL`, files from `--evidence-root`, else `DPDP_EVIDENCE_ROOT`, else `evidence`) deletes the evidence rows no scan links any more, then their files.

**Purge by age (task 4.9).** `dpdp purge --older-than 90d` first unlinks the evidence of every scan that finished (or, never finished, was created) more than 90 days ago: its `scan_evidence` links and its verdicts' proof rows (`verdict_evidence`) go; the scan, its verdicts, score and report stay, because the study's figures are built from them. Then the usual purge runs, so a file goes only when no remaining scan links it: a file an old scan shares with a newer one stays. A scan that is running, or whose job is running, is never touched; nor is a scan or job row another transaction holds (a worker, an owner's delete): those are skipped (`FOR UPDATE SKIP LOCKED`), not waited for, because the purge holds the evidence lock and a worker storing evidence wants it, so waiting could deadlock. One `purge` row records the run. If a file cannot be deleted after the commit (permissions, a read-only disk), a second `purge` row lists it (`files_failed`: the paths inside the evidence root, sha256 names), the command prints it and exits 1; the printed count is of files really deleted. `--dry-run` only counts, read only: no evidence lock, no row locks, no delete, no audit row. `make purge-old` runs it with `RETAIN` (default `90d`); `make checks` runs only the dry run (`supply-chain.md`).

## Why it is built this way

- **Append-only in the database.** A trigger refuses `UPDATE`, `DELETE` and `TRUNCATE` on `audit_log`, for every client, not only for our code. The tests try all three.
- **One function, one call per action.** `record(conn, action, ...)` takes the caller's connection, so the row is in the same transaction as the action it records: a scan and its `scan-submitted` row commit together, or neither does. A refusal (bad token, bad URL, deny list) writes its row in its own small transaction that commits before the error is sent, so the row stays though the request fails. Refusals decided inside a transaction (daily limit, throttled sign-in, bad invite) are written there, and the handler raises its error only after that transaction has committed.
- **Nothing secret, little personal.** No password, invite code, session or anti-forgery token or cookie value is written. A failed or refused sign-in names the account (`actor_user_id`) when the e-mail has one, and nothing when it has not; never the e-mail, not even hashed, because the log is never pruned and a hash of an e-mail can be reversed with a list of e-mails. The account is looked up on every attempt, so the reply and the time are the same either way. Refusals store the route template, never the raw path. No scanned site's name or URL is written: the scan id is enough, and the private log stays minimal. The address column is `inet`; anything that is not an IP address is stored as empty.
- **`actor_user_id` has no foreign key** (migration 0001): the log outlives the accounts it names.
- **Purge cannot reach the wrong data.** The scan delete has `user_id = :me` in its SQL. `dpdp purge` deletes only evidence rows with no `scan_evidence` link, and the foreign key from `scan_evidence` (`ON DELETE RESTRICT`) makes the whole purge fail if a link appears meanwhile. Files are removed only after the commit, and only inside the evidence root; a symlink is removed itself, never followed.

## How to explain it

"Every sign-in, scan, report view, refusal and deletion is written to a log that the database itself will not let anyone change or delete, so what happened can always be checked afterwards. The log row is written in the same transaction as the action, so the log cannot claim something that did not happen, and a refused request still leaves its row. The log holds ids and reasons, not passwords, tokens or the sites people scanned. A user can delete their own scan; a separate command then removes evidence files that no scan uses any more, and never one another scan still needs."

## Limits (known, not hidden)

- Since task 4.8 the app connects as `dpdp_app`, which has only `INSERT` and `SELECT` on `audit_log` and owns no table, so it cannot drop or disable the trigger either (`database.md`). The owner account, used only by migrations, still could.
- The scanner's own actions (pages loaded, banner clicks, robots decisions) are not rows here: the collector writes them to the scan's `actions.json`, which the worker stores as the scan's evidence (SEC-AUDIT-03).
- `dpdp purge` and a worker storing the same file cannot interleave. A Postgres advisory lock (key `EVIDENCE_LOCK` in `dpdp_lens/db/__init__.py`) is held shared by every worker while it stores evidence, until its transaction commits, and exclusive by `dpdp purge` for the whole purge: row delete, commit and file removal. So purge waits for running stores to finish, and stores wait for a purge (`tests/test_worker.py` shows purge waiting).
- After `--older-than`, an old scan's report still lists its evidence files; opening one gives 404 ("not found"). The scan's verdicts, score and report stay; the verdicts keep their reasons but lose their proof, which is the point of retention.
- Rows are not throttled: a client sending forged requests or wrong passwords adds one row each (refused sign-ins are cheap, the 15-minute lock does not stop the rows). The log is never pruned, so a flood grows the table; a rate limit in front of the API (when a tunnel is added) is the fix.
- The anonymous 401 ("sign in first") is not logged.
- `GET /api/scans` (the list), `GET /api/scans/{id}` when found, and aggregates are not logged: they are polled often and show nothing beyond the user's own list.
