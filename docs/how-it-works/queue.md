# Job queue and scan workers

Files: `dpdp_lens/worker.py`, `dpdp worker` in `dpdp_lens/cli.py`, `Dockerfile`, `.dockerignore`, `compose.yaml`. Tests: `tests/test_worker.py` (stand-in scans in `tests/worker_stubs.py`).

## What it does

A scan request becomes a row in `jobs` (schema: `database.md`). Workers take jobs one at a time, run the same pipeline as `dpdp audit` (`dpdp_lens/audit.py`, unchanged), and store the result: the scan's pages, every evidence file (sha256 row, once, plus a `scan_evidence` link), the verdicts and their proof (`verdict_evidence`), and the report JSON in `scans.report`. Evidence files go to `DPDP_EVIDENCE_ROOT` (default `evidence`; in Docker the `evidence` volume, which the API mounts read-only), each named `<sha256>.<ext>`.

`enqueue(conn, scan_id, url)` queues a job inside the caller's transaction; the API's scan submission uses it, so API and workers compute `site_host` the same way. `cancel(conn, scan_id)` cancels a scan.

## The life of a job

1. **Claim.** One SQL statement picks the oldest ready job (`status = 'queued'`, `run_after` passed, scan not cancelled) with `FOR UPDATE OF job, scan SKIP LOCKED`. Rows another worker (or a cancel) holds are skipped, not waited for, so eight workers never take the same row, and a cancelled scan is never turned back into `running`. The job becomes `running` with the worker's name, `attempts + 1` and a heartbeat.
2. **Per-site rate limit.** The claim skips a site (`site_host`, the registrable domain: `www.x.in` and `x.in` are one site) that already has a running job, or that finished one less than 3 seconds ago (the collector's gap between page loads, kept across scans). Two workers can still pick two jobs of one site at the same instant; the unique index `jobs_running_host` then refuses the second, and that worker simply tries again later.
3. **Run.** The scan runs in a child process in its own process group. The worker watches it: every `poll_s` it counts the evidence bytes written so far; every `heartbeat_s` it updates `heartbeat_at` and `evidence_bytes` and reads the scan's status.
4. **Stop early** when: the evidence passes the cap, the time limit passes, the scan is cancelled, another worker has taken the job back, or the worker got SIGTERM. Stopping kills the whole process group, browser included.
5. **Store.** The worker locks its job row and the scan row, checks it still owns the job and the scan is not cancelled, and writes pages, evidence, verdicts and the report in one transaction, then marks job and scan `done`. Either all of a scan is stored or none of it. A cancel sent during the store waits for it, then finds the scan done; a cancel that came first means nothing is stored. Locks are always taken jobs row first, then scans row (store, `cancel()`, the reaper and the API's DELETE), and the claim never waits on a lock (`SKIP LOCKED`), so these paths cannot deadlock. Evidence rows (shared between scans) are inserted in sha256 order, so two workers never deadlock on them. Files are written to a unique temporary name (`mkstemp`) and renamed into place; a file whose bytes do not match its name is replaced. The store also holds the evidence advisory lock (`pg_advisory_xact_lock_shared(EVIDENCE_LOCK)`, key in `dpdp_lens/db/__init__.py`) until it commits; `dpdp purge` takes the same lock exclusively around its whole run, so purge can never delete a file that a store has just found on disk and is about to link. Workers share the lock with each other; a store that waits on a purge for more than 30 s (`statement_timeout`) gives its job back without using an attempt, like a SIGTERM.

## Failures, retries, time limits

| What happened | Result |
|---|---|
| The scan process crashed or raised an error | Retried. `run_after = now + backoff × 2^(attempts − 1)` (30 s, 60 s, ...). After `max_attempts` (3) the job and scan are `failed` with the last reason. |
| Attempt over its time limit | Retried as above. See "How the 5-minute limit is enforced". |
| Evidence over the cap (50 MB per scan) | Stopped at once, not retried. Job and scan `failed` with reason `evidence size cap: the scan stored N bytes, over the cap of 50000000 bytes, so it was stopped`. `jobs.evidence_bytes` records the overshoot. The collector has its own 50 MB cap too; hitting either gives the same reason. |
| The collector ended the scan as `denied` or `failed: ...` (redirect loop, memory, its own deadline) | Not retried: the site gave this answer, so a new attempt gives it again. Failed with `scan stopped: <status>: <detail>`. |
| `robots` or `blocked` | Not a failure: the scan is `done` and the report says "cannot determine", as `dpdp audit` does. |
| The worker died (killed, machine lost) | Its heartbeats stop. Any worker's sweep takes back a `running` job whose heartbeat is older than `stale_s` (60 s) **and** whose attempt started more than time limit + grace + `stale_s` ago (390 s by default), putting it back in the queue with back-off, or failing it once attempts are used up. The reason names the dead worker. The wait means the old scan cannot still be loading pages when the job is rescanned (see below), so one site is never scanned twice at once. |
| The worker was stopped (SIGTERM from `docker compose stop`, or Ctrl-C) | It claims nothing more, kills its running scan and gives the job back: `queued`, the attempt not counted, ready again after the 3 s site gap (the killed scan may just have loaded a page). It claims nothing once the signal has arrived, even mid-sweep. Then it exits. |
| Cancelled | `cancel()` marks the scan `cancelled`. A queued job is dropped at the next sweep; a running one is stopped at its next heartbeat. |

## How the 5-minute limit is enforced

Three independent stops, each enough on its own:

1. **The collector's watchdog.** The job's `time_limit_seconds` (at most 300) becomes the collector's site deadline. Before every page load it checks the time left, every browser timeout is cut to it, and a timer kills the Playwright driver and browser at the deadline whatever the page is doing (`runtime-collector.md`).
2. **The worker's hard kill.** The worker gives the attempt the limit plus 30 s grace (for the audit after the last page) and then kills the scan's whole process group.
3. **The scan dies with its worker.** The scan process checks twice a second that its worker is alive and kills its own group if not.

No database call can freeze the worker's supervision for long: connecting gives up after 10 s, any statement (lock waits included) after 30 s (`statement_timeout`), and TCP keepalives notice a dead connection. A failed heartbeat is logged and supervision carries on. Because the reaper waits for limit + grace + `stale_s` after the attempt started, by the time a job can be taken back each of these stops has had its chance.

Every failed job and scan carries its reason (`jobs.last_error`, `scans.failure_reason`); the database refuses a failed row without one.

## Responsible scanning stays as it was

The worker only runs `run_audit`: every fetch still goes through the one collector with all its limits (robots.txt, 8 pages, 3 s gap, 5 minutes, no typing, no forms). The deny list (`DPDP_DENY_LIST`, default `data/deny-list.txt`) is read by the collector itself, and the sample's tags `data/sites.csv` as `dpdp audit` reads them. One change: a scan's site tags are written into the scan as `site.json` and cited from there, because a scan's evidence is served to its owner and `data/sites.csv` lists every site in the study.

The browser is started in one function, `open_browser` in `dpdp_lens/collect/collector.py`. In compose the worker sets `DPDP_BROWSER_WS`, so each scan's Chromium runs in the sandboxed `browser` container and the worker drives it remotely; the worker has no route to the internet and sends its own fetches (robots.txt) through the egress proxy (`--proxy http://proxy:3128`). See [sandbox.md](sandbox.md). Stopping a scan kills the worker's Playwright driver, which closes the connection, and the browser server then closes that scan's Chromium.

## Run it

- One worker on this machine: `uv run dpdp worker` (reads `DPDP_DATABASE_URL`; `--evidence-root`, `--proxy`).
- Docker: `touch data/deny-list.txt data/sites.csv` once, then `docker compose up -d --scale worker=4`. `migrate` applies every migration once, then the API and the workers start. Each worker container runs one scan at a time; the image (also the API's and the browser's) is Microsoft's Playwright image (its version matches `uv.lock`), runs as the unprivileged `pwuser`, and contains no private data (`.dockerignore`). Only two host files are mounted, read-only: the deny list and `data/sites.csv`, with `create_host_path: false` so compose stops rather than invent a directory when one is missing. `stop_grace_period` (30 s) leaves time to give a job back.
- Tests: `uv run pytest tests/test_worker.py`. Eight workers share 28 jobs (one site has four) and the test checks that no job ran twice and the busy site never had two scans at once. Another test starts a worker process, `SIGKILL`s it mid-scan, and shows a second worker picks the job up (attempt 2) and that the orphaned scan stopped; another sends SIGTERM and shows the job is given back with no attempt used. Others show: a stale job is not taken back before limit + grace + stale; a cancel is never overwritten by a finished scan; `www.` and the bare domain are one site; two writers of one evidence file both succeed and a damaged file is replaced. Two tests run the real browser on the fake sites: one stores a full scan; one sets a 50 kB cap and shows the scan is stopped part way and failed with the cap reason.

## How to explain it

"The database is also the queue. A worker grabs a job with a row lock that other workers skip instead of waiting on, so a job can only be taken once. While a scan runs, the worker keeps saying 'I am alive'; if it goes quiet, another worker takes the job back. Each scan runs in its own process that we can kill completely, so time limits, the evidence size cap and cancellation are enforced from outside the browser. A failed attempt waits twice as long each time before it is tried again, and after three tries the scan is marked failed with the reason. Only one scan per site runs at a time."

## Known limits

- A file copied into the evidence store for a transaction that then rolls back stays on disk without a row (same bytes, same name, so harmless). A clean-up sweep can delete unreferenced files later.
- A worker killed outright (SIGKILL, power loss) leaves its job running for up to time limit + grace + `stale_s` (6.5 minutes by default) before another worker takes it back. That wait is the price of never scanning one site twice at once.
- A failed scan keeps no evidence or report, only its reason.
