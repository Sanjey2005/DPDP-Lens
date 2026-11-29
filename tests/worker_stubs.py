"""Stand-in scans for the queue tests. They run in the worker's child process, so they
live in a small module the child can import by name; none of them opens a browser."""

import json
import os
import time
from datetime import date

from dpdp_lens.engine import audit
from dpdp_lens.facts import Facts
from dpdp_lens.rules import load_rules


def quick_scan(url, out, options):
    """A finished scan with nothing seen: the real engine on empty facts."""
    (out / "runtime.json").write_text(
        json.dumps({"status": "ok", "detail": "", "visits": []})
    )
    report = audit(Facts(target=url, scan_date=date.today()), load_rules())
    (out / "report.json").write_text(report.model_dump_json())


def slow_scan(url, out, options):
    """Hangs. Leaves its process id so a test can see it was stopped."""
    (out / "pid").write_text(str(os.getpid()))
    if options.get("pid_file"):
        with open(options["pid_file"], "a") as f:
            f.write(f"{os.getpid()}\n")
    time.sleep(120)


def broken_scan(url, out, options):
    raise RuntimeError("the fake scan broke")


def serve(url, root, name):
    """A worker process for the kill test: takes jobs and hangs on them."""
    from dpdp_lens.worker import Worker

    Worker(
        url, root, name=name, scan=slow_scan, heartbeat_s=0.2, poll_s=0.1, site_gap_s=0
    ).run(idle_s=0.1)


def serve_until_stopped(url, root, name):
    """A worker process as ``dpdp worker`` runs it: stops on SIGTERM."""
    from dpdp_lens.worker import Worker

    Worker(
        url, root, name=name, scan=slow_scan, heartbeat_s=0.2, poll_s=0.1, site_gap_s=0
    ).serve()
