"""Task 4.4: the controlled scalability run. Fake sites only; no real site is touched.

    uv run python scripts/scale/run.py             # 1, 2, 4, 8 workers, then the chart
    uv run python scripts/scale/run.py --chart     # redraw the chart from the result file

Each worker count gets the same jobs on an empty database, in a throwaway compose project
(dpdp-scale-<pid>) that publishes no port and is removed afterwards. Needs Docker.
Docs: docs/how-it-works/scalability.md.
"""

import argparse
import json
import os
import platform
import secrets
import subprocess
import sys
import time
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "results/scale"
WORKERS = (1, 2, 4, 8)
BROWSERS = 2  # 4 scans each (--max-clients 4); the same for every worker count
FILES = (
    "compose.yaml",
    "tests/sandbox/compose.test.yaml",
    "scripts/scale/compose.scale.yaml",
)

# Run inside the worker image, which holds the database URL.
ENQUEUE = """
import json, os
from sqlalchemy import create_engine, text
from dpdp_lens.db import database_url
from dpdp_lens.worker import enqueue
with create_engine(database_url()).begin() as c:
    user = c.execute(text("INSERT INTO users (email, password_hash) "
                          "VALUES ('scale@example.test', 'x') RETURNING id")).scalar_one()
    for url in json.loads(os.environ["URLS"]):
        scan = c.execute(text("INSERT INTO scans (user_id, target_url) VALUES (:u, :t) "
                              "RETURNING id"), {"u": user, "t": url}).scalar_one()
        enqueue(c, scan, url)
"""
READ = """
import json
from sqlalchemy import create_engine, text
from dpdp_lens.db import database_url
with create_engine(database_url()).connect() as c:
    rows = c.execute(text(
        "SELECT s.target_url AS url, j.status, j.attempts, j.last_error AS error, "
        "  extract(epoch FROM s.started_at)::float8 AS started, "
        "  extract(epoch FROM j.finished_at)::float8 AS finished, "
        "  (SELECT count(*) FROM pages p WHERE p.scan_id = s.id) AS pages "
        "FROM jobs j JOIN scans s ON s.id = j.scan_id ORDER BY j.id")).mappings().all()
    print(json.dumps([dict(r) for r in rows]))
"""


def summarize(workers, jobs):
    """One run's numbers from its finished jobs (the rows READ returns)."""
    seconds = max(j["finished"] for j in jobs) - min(j["started"] for j in jobs)
    pages = sum(j["pages"] for j in jobs)
    failed = [j for j in jobs if j["status"] != "done"]
    retried = sum(j["attempts"] > 1 for j in jobs)
    return {
        "workers": workers,
        "jobs": len(jobs),
        "done": len(jobs) - len(failed),
        "failed": len(failed),
        "retried_jobs": retried,
        "attempts": sum(j["attempts"] for j in jobs),
        "pages": pages,
        "seconds": round(seconds, 1),
        "pages_per_hour": round(pages * 3600 / seconds, 1),
        "failure_rate": round(len(failed) / len(jobs), 4),
        "retry_rate": round(retried / len(jobs), 4),
    }


def svg(result):
    """Three small bar charts, one measure each, from the result file's contents."""
    runs = result["runs"]
    panels = (
        ("Pages stored per hour", "pages_per_hour", lambda v: f"{v:,.0f}"),
        ("Failure rate (jobs failed)", "failure_rate", lambda v: f"{v:.1%}"),
        ("Retry rate (jobs retried)", "retry_rate", lambda v: f"{v:.1%}"),
    )
    w, h, base, top = 300, 280, 230, 60
    head = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w * 3}" height="{h}" '
        f'viewBox="0 0 {w * 3} {h}" font-family="system-ui, sans-serif" font-size="12">'
    )
    title = (
        '<text x="20" y="22" font-size="15" font-weight="600" fill="#0b0b0b">'
        f"Scan workers on {runs[0]['jobs']} fake-site jobs</text>"
    )
    out = [head, f'<rect width="{w * 3}" height="{h}" fill="#fcfcfb"/>', title]
    for i, (title, key, label) in enumerate(panels):
        x0 = i * w + 20
        # Rates share one scale (at least 0-10%), so a zero or a small rate looks small.
        peak = max(r[key] for r in runs)
        if key != "pages_per_hour":
            peak = max(
                0.1, *(r[k] for r in runs for k in ("failure_rate", "retry_rate"))
            )
        out.append(f'<text x="{x0}" y="44" fill="#52514e">{title}</text>')
        for n, run in enumerate(runs):
            x, height = x0 + 10 + n * 65, (base - top - 15) * run[key] / (peak or 1)
            y, r = base - height, min(4, height)
            out.append(
                f'<path d="M{x},{base}V{y + r:.1f}q0,{-r:.1f} {r:.1f},{-r:.1f}'
                f'h{40 - 2 * r:.1f}q{r:.1f},0 {r:.1f},{r:.1f}V{base}Z" fill="#2a78d6">'
                f"<title>{run['workers']} workers: {label(run[key])}</title></path>"
            )
            out.append(
                f'<text x="{x + 20}" y="{y - 6:.1f}" text-anchor="middle" '
                f'fill="#0b0b0b">{label(run[key])}</text>'
                f'<text x="{x + 20}" y="{base + 18}" text-anchor="middle" '
                f'fill="#52514e">{run["workers"]}</text>'
            )
        out.append(
            f'<line x1="{x0}" x2="{x0 + 260}" y1="{base}" y2="{base}" stroke="#c3c2b7"/>'
            f'<text x="{x0 + 130}" y="{base + 38}" text-anchor="middle" '
            'fill="#52514e">workers</text>'
        )
    return "\n".join([*out, "</svg>"]) + "\n"


class Stack:
    def __init__(self):
        pid = os.getpid()
        net = 16 * (pid % 16)
        sites = yaml.safe_load((REPO / "tests/fakesites/sites.yaml").read_text())[
            "sites"
        ]
        trackers = yaml.safe_load((REPO / "tests/fakesites/trackers.yaml").read_text())
        site_ip = f"203.0.113.{net + 10}"
        self.urls = [f"http://{name}.test/" for name in sites]
        hosts = [f"{n}.test" for n in sites]
        hosts += [t["host"] for t in trackers["trackers"].values()]
        self.project = f"dpdp-scale-{pid}"
        self.image = f"dpdp-lens:scale-{pid}"
        self.env = {
            **os.environ,
            "POSTGRES_PASSWORD": secrets.token_hex(16),
            "DPDP_SANDBOX_IMAGE": self.image,
            "DPDP_SANDBOX_SUBNET": f"203.0.113.{net}/28",
            "DPDP_SANDBOX_SITE_IP": site_ip,
            "DPDP_SANDBOX_DNS_IP": f"203.0.113.{net + 11}",
            "DPDP_SCALE_NAMES": " ".join(f"{h}={site_ip}" for h in hosts),
        }

    def compose(self, *args, stdin=None, check=True):
        # --env-file /dev/null: the repository's .env is never read.
        command = ["docker", "compose", "--env-file", "/dev/null", "-p", self.project]
        command += [a for f in FILES for a in ("-f", f)] + list(args)
        done = subprocess.run(
            command, cwd=REPO, env=self.env, input=stdin, capture_output=True,
            text=True, timeout=900, check=False,
        )  # fmt: skip
        if check and done.returncode:
            sys.exit(f"compose {args[0]} failed:\n{done.stdout}\n{done.stderr}")
        return done.stdout

    def python(self, code, *flags):
        # A one-off container from the migrate service: database access, no scanning.
        return self.compose(
            "run", "--rm", "-T", "--no-deps", *flags, "migrate", "python", "-",
            stdin=code,
        )  # fmt: skip

    def run(self, workers, urls):
        self.compose("down", "-v", "--remove-orphans")  # an empty database every time
        self.compose(
            "up", "-d", "--build", "--wait", "--wait-timeout", "300",
            "--scale", f"browser={BROWSERS}",
            "db", "browser", "proxy", "fakesite", "testdns",
        )  # fmt: skip
        self.compose("run", "--rm", "-T", "migrate")
        self.python(ENQUEUE, f"-eURLS={json.dumps(urls)}")
        self.compose(
            "up", "-d", "--no-recreate", "--scale", f"worker={workers}",
            "--scale", f"browser={BROWSERS}", "worker",
        )  # fmt: skip
        deadline = time.monotonic() + 3600
        while time.monotonic() < deadline:
            time.sleep(10)
            jobs = json.loads(self.python(READ).strip().splitlines()[-1])
            left = sum(j["status"] in ("queued", "running") for j in jobs)
            print(
                f"workers={workers}: {len(jobs) - left}/{len(jobs)} finished",
                flush=True,
            )
            if not left:
                return jobs
        sys.exit(f"workers={workers}: not finished after an hour")


def draw():
    result = json.loads((OUT / "scale.json").read_text())
    (OUT / "scale.svg").write_text(svg(result))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--chart", action="store_true", help="only redraw the chart")
    parser.add_argument("--workers", type=int, nargs="+", default=list(WORKERS))
    parser.add_argument("--limit", type=int, help="first N sites only (a trial run)")
    parser.add_argument("--out", type=Path, default=OUT / "scale.json")
    args = parser.parse_args()
    if args.chart:
        return draw()
    stack = Stack()
    urls = stack.urls[: args.limit]
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    result = {
        "task": "4.4",
        "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "code_commit": commit,
        "machine": {"cpus": os.cpu_count(), "kernel": platform.release()},
        "browser_containers": BROWSERS,
        "runs": [],
        "jobs": {},
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    try:
        for workers in args.workers:
            load_before = os.getloadavg()[0]
            jobs = stack.run(workers, urls)
            # The host's 1-minute load, before and after: shows other work on the machine.
            load = [round(load_before, 1), round(os.getloadavg()[0], 1)]
            result["runs"].append(summarize(workers, jobs) | {"host_load": load})
            began = min(j["started"] for j in jobs)
            result["jobs"][str(workers)] = [
                {
                    "site": j["url"].removeprefix("http://").removesuffix("/"),
                    "status": j["status"],
                    "attempts": j["attempts"],
                    "pages": j["pages"],
                    "start_s": round(j["started"] - began, 1),
                    "end_s": round(j["finished"] - began, 1),
                    "error": j["error"],
                }
                for j in jobs
            ]
            print(json.dumps(result["runs"][-1]), flush=True)
            args.out.write_text(json.dumps(result, indent=1) + "\n")
    finally:
        stack.compose("down", "-v", "--remove-orphans", check=False)
        subprocess.run(
            ["docker", "image", "rm", stack.image], capture_output=True, check=False
        )
    if args.out == OUT / "scale.json":
        draw()


if __name__ == "__main__":
    main()
