"""The deny list: domains that asked not to be scanned (``data/deny-list.txt``, not in git).

One domain per line, ``#`` starts a comment, a missing file is an empty list. A listed
domain also blocks its subdomains. Checked by the API when a scan is submitted and again
by the collector before every page load. Docs: docs/how-it-works/api.md.
"""

import os
from pathlib import Path

DEFAULT = "data/deny-list.txt"


def normalize(host: str) -> str:
    """Lower case, no trailing dot, internationalised names in their xn-- form."""
    host = host.strip().rstrip(".").lower()
    try:
        return host.encode("idna").decode("ascii")
    except UnicodeError:
        return host


def load(path: str | Path | None = None) -> frozenset[str]:
    """The listed domains; the path defaults to ``DPDP_DENY_LIST`` or ``data/deny-list.txt``."""
    path = Path(path or os.environ.get("DPDP_DENY_LIST") or DEFAULT)
    if not path.is_file():
        return frozenset()
    lines = (
        line.split("#", 1)[0].strip() for line in path.read_text("utf-8").splitlines()
    )
    return frozenset(normalize(line) for line in lines if line)


def denied(host: str | None, domains) -> bool:
    host = normalize(host or "")
    return any(host == d or host.endswith("." + d) for d in domains)
