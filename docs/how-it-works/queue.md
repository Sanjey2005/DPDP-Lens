# Job queue and scan workers

Files: `dpdp_lens/worker.py`, `dpdp worker` in `dpdp_lens/cli.py`, `Dockerfile`, `.dockerignore`, `compose.yaml`. Tests: `tests/test_worker.py` (stand-in scans in `tests/worker_stubs.py`).

## What it does

A scan request becomes a row in `jobs` (schema: `database.md`). Workers take jobs one at a time, run the same pipeline as `dpdp audit` (`dpdp_lens/audit.py`, unchanged), and store the result: the scan's pages, every evidence file (sha256 row, once, plus a `scan_evidence` link), the verdicts and their proof (`verdict_evidence`), and the report JSON in `scans.report`. Evidence files go to `DPDP_EVIDENCE_ROOT` (default `evidence/store`, a volume in Docker), each named `<sha256>.<ext>`.

`enqueue(conn, scan_id, url)` queues a job inside the caller's transaction (task 2.3's API uses it). `cancel(conn, scan_id)` cancels a scan.

## The life of a job

1. **Claim.** One SQL statement picks the oldest ready job (`status = 'queued'`, `run_after` passed, scan not cancelled) with `FOR UPDATE SKIP LOCKED`. Rows another worker is claiming are skipped, not waited for, so eight workers never take the same row. The job becomes `running` with the worker's name, `attempts + 1` and a heartbeat.
2. **Per-site rate limit.** The claim skips a site (`site_host`, the registrable domain) that already has a running job, or that finished one less than 3 seconds ago (the collector's gap between page loads, kept across scans). Two workers can still pick two jobs of one site at the same instant; the unique index `jobs_running_host` then refuses the second, and that worker simply tries again later.
3. **Run.** The scan runs in a child process in its own process group. The worker watches it: every `poll_s` it counts the evidence bytes written so far; every `heartbeat_s` it updates `heartbeat_at` and `evidence_bytes` and reads the scan's status.
4. **Stop early** when: the evidence passes the cap, the time limit passes, the scan is cancelled, or another worker has taken the job back. Stopping kills the whole process group, browser included.
5. **Store.** The worker locks its job row, checks it still owns it, and writes pages, evidence, verdicts and the report in one transaction, then marks job and scan `done`. Either all of a scan is stored or none of it.

## Failures, retries, time limits

| What happened | Result |
|---|---|
| The scan process crashed or raised an error | Retried. `run_after = now + backoff × 2^(attempts − 1)` (30 s, 60 s, ...). After `max_attempts` (3) the job and scan are `failed` with the last reason. |
| Attempt over its time limit | `time_limit_seconds` (at most 300, the 5-minute rule) is also given to the collector as its site deadline; the worker kills the attempt at the limit plus 30 s grace. Retried as above. |
| Evidence over the cap (50 MB per scan) | Stopped at once, not retried. Job and scan `failed` with reason `evidence size cap: the scan stored N bytes, over the cap of 50000000 bytes, so it was stopped`. `jobs.evidence_bytes` records the overshoot. The collector has its own 50 MB cap too; hitting either gives the same reason. |
| The collector ended the scan as `denied` or `failed: ...` (redirect loop, memory, its own deadline) | Not retried: the site gave this answer, so a new attempt gives it again. Failed with `scan stopped: <status>: <detail>`. |
| `robots` or `blocked` | Not a failure: the scan is `done` and the report says "cannot determine", as `dpdp audit` does. |
| The worker died (killed, machine lost) | Its heartbeats stop. Any worker's sweep finds `running` jobs whose heartbeat is older than `stale_s` (60 s) and puts them back in the queue with back-off, or fails them once attempts are used up. The reason names the dead worker. The scan child notices its parent is gone and kills itself, so the site is never scanned twice at once. |
| Cancelled | `cancel()` marks the scan `cancelled`. A queued job is dropped at the next sweep; a running one is stopped at its next heartbeat. |

Every failed job and scan carries its reason (`jobs.last_error`, `scans.failure_reason`); the database refuses a failed row without one.

## Responsible scanning stays as it was

The worker only runs `run_audit`: every fetch still goes through the one collector with all its limits (robots.txt, 8 pages, 3 s gap, 5 minutes, no typing, no forms). The deny list `data/deny-list.txt` and the sample's tags `data/sites.csv` are read as `dpdp audit` reads them. One change: a scan's site tags are written into the scan as `site.json` and cited from there, because a scan's evidence is served to its owner and `data/sites.csv` lists every site in the study.

The browser is started in one function, `open_browser` in `dpdp_lens/collect/collector.py`. Task 2.5 replaces it with a remote connection to the sandboxed browser container.

## Run it

- One worker on this machine: `uv run dpdp worker` (reads `DPDP_DATABASE_URL`; `--evidence-root`, `--proxy`).
- Docker: `docker compose up -d --scale worker=4`. `migrate` applies the migrations once, then the workers start. Each worker container runs one scan at a time; the image is Microsoft's Playwright image (its version matches `uv.lock`), runs as the unprivileged `pwuser`, and contains no private data (`.dockerignore`). `./data` is mounted read-only for the deny list and sample file.
- Tests: `uv run pytest tests/test_worker.py`. Eight workers share 28 jobs (one site has four) and the test checks that no job ran twice and the busy site never had two scans at once. Another test starts a worker process, `SIGKILL`s it mid-scan, and shows a second worker picks the job up (attempt 2) and that the orphaned scan stopped. Two tests run the real browser on the fake sites: one stores a full scan; one sets a 50 kB cap and shows the scan is stopped part way and failed with the cap reason.

## How to explain it

"The database is also the queue. A worker grabs a job with a row lock that other workers skip instead of waiting on, so a job can only be taken once. While a scan runs, the worker keeps saying 'I am alive'; if it goes quiet, another worker takes the job back. Each scan runs in its own process that we can kill completely, so time limits, the evidence size cap and cancellation are enforced from outside the browser. A failed attempt waits twice as long each time before it is tried again, and after three tries the scan is marked failed with the reason. Only one scan per site runs at a time."

## Known limits

- A file copied into the evidence store for a transaction that then rolls back stays on disk without a row (same bytes, same name, so harmless). A clean-up sweep can delete unreferenced files later.
- `docker compose stop` kills a busy worker after Docker's grace period; its job comes back after `stale_s` and costs one attempt.
- A failed scan keeps no evidence or report, only its reason.
