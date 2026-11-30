# Scalability run (task 4.4)

Files: `scripts/scale/` (`run.py`, `origin.py`, `compose.scale.yaml`, `local.conf`), `tests/test_scale.py`. Results: [`results/scale/scale.json`](../../results/scale/scale.json) and the chart [`results/scale/scale.svg`](../../results/scale/scale.svg), both written by the script. This note holds no figures: read them there.

![Pages per hour, failure rate and retry rate for each worker count](../../results/scale/scale.svg)

## What it does

It scans the same set of jobs with 1, 2, 4 and 8 workers and measures how much faster more workers are, and whether more of them break anything.

```bash
uv run python scripts/scale/run.py
```

`--chart` redraws the chart from the result file. `--workers`, `--limit` and `--out` are for a short trial run that leaves the committed result alone.

## Method

- **Real system, fake internet.** The unchanged worker, queue, collector, browser sandbox and Squid proxy from `compose.yaml`, layered with the sandbox tests' override (no route out, no published port, a test DNS server) and `compose.scale.yaml`. No real website can be reached.
- **Jobs.** One job for every site in `tests/fakesites/sites.yaml`, faulty and hostile ones included. Tracker hosts are answered by the same fake server.
- **Distinct hosts.** The queue allows one running scan per registrable domain and leaves the site gap between two. Each site is `<name>.test`, so each is a domain of its own and the queue never holds one job back for another. The 3 s gap and 8-page limit still apply inside every scan.
- **Same start every time.** The stack and database are removed and rebuilt for each worker count; jobs are queued before the workers start, in the same order. The number of browser containers is the same for every count (enough for the largest), so only the workers change.
- **Production defaults** for time limit, attempts and back-off.
- The throwaway database password is random; `.env` is not read.

## What the numbers mean

| Number (field in `runs`) | Meaning |
|---|---|
| `pages_per_hour` | Page rows stored (redirect hops count), divided by the time from the first claim to the last job's end. |
| `failure_rate` | Jobs that ended `failed`, out of all jobs. |
| `retry_rate` | Jobs that needed more than one attempt, out of all jobs. `attempts` is the total. |
| `host_load` | The machine's 1-minute load before and after the run. |

`jobs` in the result file lists every job with its site, status, attempts, pages, start, end and last error, so each failure has its reason. Hostile fake sites are meant to fail or to end with "cannot determine"; a failure rate above zero is not by itself a defect. What matters is whether it changes with the worker count: compare the `error` fields.

A site that robots.txt or a block page closes counts as `done` (see `queue.md`). A failed job stores no pages, so the pages it did load are not counted.

## Limits

- **The 3 s delay dominates a scan.** Most of a scan's time is waiting between page loads and for pages to settle, not computing. That is why extra workers raise throughput on one machine (see the chart for how far below proportional it falls), and why one worker cannot go faster however fast the machine is.
- **The slowest job sets the tail.** The run ends when the last job ends. With many workers and few jobs, one slow or retried job (and its back-off wait) leaves other workers idle, so the speed-up falls below the worker count. A larger set of jobs would shrink this effect.
- **Retries are hardly exercised.** The fake sites behave the same on every attempt, and the collector's own verdicts (redirect loop, memory) are not retried. A retry rate of zero in the result means no worker or scan process crashed or ran out of time, not that retrying was tested here; `tests/test_worker.py` tests that.
- **Throughput applies per distinct site.** Many jobs on one site run one at a time whatever the worker count.
- Fake sites are tiny, local, plain HTTP and instant. Real sites are slower, heavier and fail in more ways, so these figures show how the queue and workers scale, not how long the study run will take.
- One machine, one run per worker count, no repeats or intervals. Other work on the machine (see `host_load`) can shift the timings.
- Workers, browsers, proxy and database share that machine. Nothing here shows scaling across machines.

## How to explain it

"We gave the same pile of scans to one, two, four and eight workers, against our own fake websites. Each worker handles one site at a time and must pause between pages, so more workers means more sites in progress at once. We count pages per hour, how many scans failed and how many had to be tried again."
