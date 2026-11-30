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


def blocked_scan(url, out, options):
    """Refused two requests as request forgery, as the collector records them, then
    broke. One record carries a word the audit log does not know; one line is cut."""
    records = [
        {"stage": "collector", "kind": "redirect", "reason": "private-address",
         "address_type": "link-local", "url": "http://169.254.169.254/"},
        {"stage": "proxy", "kind": "robots", "reason": "private-address",
         "address_type": None, "url": "http://rebind.example.test/robots.txt"},
        {"stage": "proxy", "kind": "subresource", "reason": "<a site's words>"},
    ]  # fmt: skip
    lines = [json.dumps(r) for r in records] + ['{"stage": "coll']
    (out / "blocked.jsonl").write_text("\n".join(lines))
    raise RuntimeError("the fake scan broke")


def proxy_log_scan(url, out, options):
    """As the proxy would log while this scan ran (squid.conf, refused.jsonl): refusals
    under this scan's proxy user and another's; plus the collector's own record of one."""
    import os

    me = options["proxy_user"]
    other = "scan-" + "0" * 32
    lines = [
        {"user": me, "method": "CONNECT", "url": "inner.example.test:443",
         "refused": "private_address"},
        {"user": me, "method": "CONNECT", "url": "inner.example.test:443",
         "refused": "private_address"},  # asked again: still one row
        {"user": me, "method": "GET", "url": "http://rebind.example.test/robots.txt",
         "refused": "private_address"},  # the collector saw this one: not twice
        {"user": me, "method": "GET", "url": "http://img.example.test/a.png",
         "refused": "internal_name"},
        {"user": other, "method": "CONNECT", "url": "theirs.example.test:443",
         "refused": "port"},  # another scan's
        {"user": me, "method": "GET", "url": "http://ok.example.test/", "refused": "-"},
        {"user": me, "method": "GET", "url": "http://x.example.test/", "refused": "client"},
    ]  # fmt: skip
    with open(os.environ["DPDP_PROXY_REFUSALS"], "a") as f:
        f.write("".join(json.dumps(line) + "\n" for line in lines) + '{"user": "sc\n')
    (out / "blocked.jsonl").write_text(json.dumps(
        {"stage": "proxy", "kind": "robots", "reason": "private-address",
         "address_type": None, "url": "http://rebind.example.test/robots.txt"}
    ))  # fmt: skip


def serve(url, root, name):
    """A worker process for the kill test: takes jobs and hangs on them."""
    from dpdp_lens.worker import Worker

    Worker(
        url, root, name=name, scan=slow_scan, heartbeat_s=0.2, poll_s=0.1, site_gap_s=0
    ).run(idle_s=0.1)


def serve_until_stopped(url, root, name):
    """A worker process as ``dpdp worker`` runs it: stops on SIGTERM. Default site gap."""
    from dpdp_lens.worker import Worker

    Worker(url, root, name=name, scan=slow_scan, heartbeat_s=0.2, poll_s=0.1).serve()


def emptied_log_scan(url, out, options):
    """The proxy's refusal log is emptied while this scan runs (what the lock prevents)."""
    import os

    os.truncate(os.environ["DPDP_PROXY_REFUSALS"], 0)
