# Database (schema and migrations)

Files: `dpdp_lens/db/__init__.py`, `dpdp_lens/db/migrations/` (Alembic; the schema is `versions/0001_initial.py`, the app's own account `versions/0003_app_role.py`, its password in `env.py`), `compose.yaml`, `.env.example`. Tests: `tests/test_db.py`, fixture `postgres_url` in `tests/conftest.py`.

## What it does

One PostgreSQL database holds the platform's state: accounts, scans and their verdicts, the job queue and the audit log. Evidence files (screenshots, saved pages, network records) stay on disk, already named by the sha256 of their bytes by the collector (`evidence/<sha256>.<ext>`); the database stores only that hash, the size, the type and the relative path.

`dpdp audit` does not use the database. Task 2.2 (workers, `queue.md`) writes scans into it; task 2.3 (API) reads from it.

## Why it is built this way

- **Postgres for both storage and the queue** (masterplan section 5): one service, and `FOR UPDATE SKIP LOCKED` gives a safe multi-worker queue without Redis.
- **Alembic migrations**, so the schema has a version and can be moved up and down; the test proves both directions work.
- **Plain SQL in the migration.** Every constraint is visible in one file, which is what a reviewer reads. Enumerations (status, verdict, kind) are `CHECK` constraints; adding a value is a new migration.
- **The database enforces the rules it can**, so a bug in later code cannot store bad data: case-insensitive unique e-mail, verdict values, score between 0 and 1, evidence paths that cannot escape the evidence root, a failed scan or job must say why, a running job must name its worker.

## Two database accounts (task 4.8)

| Account | Used by | May do |
|---|---|---|
| the owner, `POSTGRES_USER` (`dpdp`) | compose's `migrate` only (and you, for `alembic upgrade` by hand) | everything: owns every table, the audit log's trigger included |
| `dpdp_app` (migration 0003) | the API, the workers, `dpdp invite create`, `dpdp purge` | `SELECT`, `INSERT`, `UPDATE`, `DELETE` on the app's tables; on `audit_log` only `SELECT` and `INSERT`; nothing on `alembic_version`; no `TRUNCATE`, no sequence rights, owns nothing, not a superuser, cannot create tables |

So a bug or a break-in in the app cannot change or delete an audit row: the database refuses (`permission denied`), and because `dpdp_app` does not own the table it cannot drop the trigger, alter the table or grant itself more. The trigger still refuses changes from the owner too. Tables a later migration adds get the four rights through `ALTER DEFAULT PRIVILEGES`; a test checks every table's rights, so an append-only table cannot slip in with `UPDATE`.

- **Password.** `DPDP_APP_DB_PASSWORD` in `.env`. Migration 0003 makes the account without one; `env.py` sets it after every `alembic upgrade` when that variable is set (compose's `migrate` passes it), hashed on our side (SCRAM, by libpq), so the server and its logs never see it. A changed password takes effect at the next `docker compose up`. If it is empty, `dpdp_app` cannot sign in and the API and workers fail at start: set it.
- **An account that already exists** is made a plain login again: no superuser or other attribute, and no membership in any other role (`NOINHERIT` alone would still let it `SET ROLE` to one).
- **Downgrade.** Roles belong to the whole server, not to one database. Below 0003, `DROP OWNED` takes away `dpdp_app`'s rights here (and on shared objects); the role is then dropped, unless something else on the server still refers to it (rights inside another database, a membership): then it is kept with `NOLOGIN` and a notice says so. A test shows both cases.
- **Existing databases.** 0003 only adds the account and its rights; no table is moved or rewritten, so the data stays. A test upgrades a 0002 database that holds rows and reads them back as `dpdp_app`.
- **On the laptop.** `.env.example`'s `DPDP_DATABASE_URL` is the `dpdp_app` URL (for `dpdp invite create`); migrations by hand need the owner's URL instead. The owner's old URL still works for the CLI, with the owner's rights.
- **Tests.** The fixture `app_db_url` (`tests/conftest.py`) gives the throwaway database at head as `dpdp_app`; the API, worker, web app and labelling tests run as it, so the whole suite shows the app works with these rights. Set-up the app may not do (`TRUNCATE`) runs as the owner (`as_owner`).

## The tables

| Table | One row is | Notes |
|---|---|---|
| `users` | an account | E-mail unique ignoring case (`lower(email)` index). `password_hash` is filled by task 2.3. `daily_scan_limit`, `disabled`. |
| `invite_codes` | an invite | Only the hash of the code is stored. `expires_at` (14 days by default), `used_by`, `used_at`: sign-up needs an unused, unexpired code. |
| `scans` | one scan of one URL | `id` is a random UUID, so ids in URLs reveal nothing about other scans (owner checks in 2.3 still apply). `user_id` owner; `kind` is `study` or `private`, and aggregates use `study` only (through the `study_verdicts` view). `status`, rule set and pipeline version, `score` (0–1, as in `report.json`), coverage counts, the full `report` as JSON, `failure_reason`, timestamps. Deleting a user deletes their scans. |
| `pages` | a page visited in a scan | URL, kind (home, policy, signup ...), HTTP status, `position` (visit order, 1 to 8: the page limit of CLAUDE.md rule 2). |
| `evidence` | one stored file | `sha256` is the key, so the same file is stored once. Size, media type, path relative to the evidence root. Cookie values are never stored (the facts models refuse them). |
| `scan_evidence` | "this scan has this file, under this name" | `name` is the file name the facts use (`EvidenceRef.file`, e.g. `runtime.json`). Optional page, which must be the same scan's (composite key); if the page goes, only `page_id` is cleared. An evidence row cannot be deleted while a scan still links to it. |
| `verdicts` | one check's result in one scan | Check id, rule version, rule set version, class (A/B), basis, verdict (pass, fail, not applicable, cannot determine), scored, weight, serious, reason, fix. One per check per scan. |
| `verdict_evidence` | one piece of proof for a verdict | The same fields as `EvidenceRef`: file name, request id, text span. Two composite foreign keys make it impossible for a verdict to cite another scan's file. A file still cited as proof cannot be unlinked on its own; this key is checked at commit, so deleting a whole scan (which removes verdicts and links together) still works. |
| `jobs` | queue work for one scan | `status` (queued, running, done, failed, cancelled), `attempts`/`max_attempts`, `run_after` (back-off), `locked_by`/`locked_at`/`heartbeat_at` (which worker, and is it alive), `time_limit_seconds` (at most 300, the 5-minute rule), `last_error`, `site_host` (per-site rate limit: a unique index allows only one running job per site), `evidence_bytes` (the size cap; no upper CHECK, so the worker can record the overshoot and fail the scan). The claim logic is task 2.2's (`queue.md`). |
| `study_verdicts` (view) | a verdict of a finished study scan | The only source for aggregates (task 3.4): verdicts joined to scans where `kind = 'study'` and `status = 'done'`. Private scans never reach it. |
| `audit_log` | one recorded action | Time, actor, action, target, detail (JSON), request address. `actor_user_id` has no foreign key on purpose: the log outlives the accounts it names. A trigger refuses `UPDATE`, `DELETE` and `TRUNCATE` (append-only; task 2.4 owns its tests), and the app's account has only `SELECT` and `INSERT` on it (0003). |
| `sessions` (0002, task 2.3) | a signed-in browser | Only the sha256 of the cookie token, the user, an expiry. See `api.md`. |
| `sign_in_failures` (0002) | one failed sign-in | Time, sha256 of the e-mail, address: for slowing and refusing guessing. |

Indexes follow the queries later tasks need: a user's scans newest first (also counts today's scans for the limit), study scans for aggregates, verdicts by check, the queue's ready jobs, running jobs by host and by heartbeat.

## How to run it

- Start the database: `docker compose up -d db` (copy `.env.example` to `.env` first and set a password). It listens on `127.0.0.1:5433`, not on the system Postgres port.
- Apply migrations: `uv run alembic upgrade head` (the URL comes from `DPDP_DATABASE_URL`), or from Python `dpdp_lens.db.upgrade()`. Undo: `uv run alembic downgrade base`.
- Tests: `uv run pytest tests/test_db.py`. With `DPDP_TEST_DATABASE_URL` set (as in CI) they use that database, which they wipe; otherwise they start a throwaway `postgres:17-alpine` container on a random local port and remove it afterwards. With neither, the tests fail; `DPDP_SKIP_DB_TESTS=1` skips them on purpose. They refuse to run if `DPDP_TEST_DATABASE_URL` equals `DPDP_DATABASE_URL`.

## How to explain it

"The database is the platform's memory; the evidence stays as files. Each file is named by its fingerprint (sha256), so the database points at it without copying it, and the same file is never stored twice. The schema is versioned with migrations and a test applies it, removes it and applies it again. Rules that must never be broken, such as a verdict only citing its own scan's evidence, are enforced by the database itself, not only by our code."

## New dependencies and their licences

| Package | Licence | Used for |
|---|---|---|
| alembic | MIT | migrations |
| SQLAlchemy | MIT | connections, used by Alembic |
| psycopg (with psycopg-binary) | LGPL-3.0 | the PostgreSQL driver; used unmodified as a library |
| Mako (pulled in by Alembic) | MIT | Alembic's template for new migration files |
