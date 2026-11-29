import argparse
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from dpdp_lens import __version__

DENY_FILE = Path(
    "data/deny-list.txt"
)  # domains that asked not to be scanned; not in git


def collect_command(args):
    import json

    # Imported here: Playwright loads only when a scan is asked for.
    from dpdp_lens.collect.consent import scan_site

    host = urlsplit(args.url).hostname or "site"
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out = Path(args.out or f"evidence/scans/{stamp}-{host}")
    deny = DENY_FILE.read_text("utf-8").split() if DENY_FILE.is_file() else []
    from dpdp_lens.site import site_facts

    site = site_facts(host)
    facts = scan_site(args.url, out, proxy=args.proxy, deny=deny, site=site)
    record = json.loads((out / "runtime.json").read_text("utf-8"))
    requests = [r for v in record["visits"] for r in v["requests"]]
    shots = [s for v in record["visits"] for s in v["snapshots"]]
    print(f"status: {record['status']} {record['detail']}".rstrip())
    print(
        f"page loads: {record['page_loads']}  requests: {len(requests)}  "
        f"third-party: {sum(r['party'] == 'third' for r in requests)}  "
        f"cookies: {len(shots[0]['cookies']) if shots else 0}  "
        f"screenshot: {'yes' if shots and shots[0].get('screenshot') else 'no'}"
    )
    found = facts.consent.banner_found if facts.consent else None
    print(f"consent banner: {'could not tell' if found is None else found}")
    print(f"folder: {out}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="dpdp")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command")
    collect = commands.add_parser(
        "collect",
        help="scan a site: home page, consent visits, notice and form pages; keep the evidence",
    )
    collect.add_argument("url")
    collect.add_argument(
        "--out", help="scan folder (default: evidence/scans/<time>-<host>)"
    )
    collect.add_argument(
        "--proxy", help="send every browser request through this proxy"
    )
    args = parser.parse_args(argv)
    if args.command == "collect":
        collect_command(args)
