"""Site metadata the scan cannot see: our own tags from the site sample (data/sites.csv).

Only the child-directed flag (K2) for now. The file is not in git (CLAUDE.md rule 6).
"""

import csv
from pathlib import Path

from dpdp_lens.facts import EvidenceRef, SiteFacts

SITES_CSV = Path("data/sites.csv")


def site_facts(host: str, sites_csv: Path = SITES_CSV) -> SiteFacts | None:
    """The sample's tags for ``host`` (a subdomain matches its domain). None if not listed."""
    host = (host or "").lower().rstrip(".")
    if not sites_csv.is_file():
        return None
    with sites_csv.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            domain = row["domain"].lower().strip()
            if host == domain or host.endswith("." + domain):
                return SiteFacts(
                    child_directed=row["child_directed"] == "true",
                    evidence=[EvidenceRef(file=str(sites_csv))],
                )
    return None
