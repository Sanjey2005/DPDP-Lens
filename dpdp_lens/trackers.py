"""Which third parties are trackers (task 1.4). No network: it reads committed files only.

Sources, narrowest host first: ``data/trackers_india.yaml`` and ``data/trackers/extra.yaml``
(ours, each entry with a source link), then the pinned Disconnect list. A host on none of
them is "unclassified" and is never counted as a tracker.

Docs: docs/how-it-works/trackers.md.
"""

import ipaddress
import json
from fnmatch import fnmatchcase
from functools import cache
from pathlib import Path
from typing import NamedTuple

import yaml
from publicsuffixlist import PublicSuffixList

from dpdp_lens.facts import Cookie, EvidenceRef, RuntimeFacts, TrackerHit

DATA = Path(__file__).resolve().parent.parent / "data"
OURS = (DATA / "trackers_india.yaml", DATA / "trackers/extra.yaml")

TRACKER_CATEGORIES = (
    "advertising",
    "analytics",
    "social",
    "marketing",
    "fingerprinting",
)
# Disconnect's category names -> ours. A domain listed under several gets the first here.
# Everything after "fingerprinting" is known but not counted as a tracker.
LIST_CATEGORIES = {
    "Advertising": "advertising",
    "Analytics": "analytics",
    "Social": "social",
    "Email": "marketing",
    "EmailAggressive": "marketing",
    "FingerprintingInvasive": "fingerprinting",
    "Cryptomining": "cryptomining",
    "FingerprintingGeneral": "fingerprinting-general",
    "Anti-fraud": "anti-fraud",
    "ConsentManagers": "consent-manager",
    "Content": "content",
}
# Visit notes (collector) that mean the request log or the page is incomplete.
CUT_OFF = ("requests truncated", "network never went idle", "load timed out")
MAX_EVIDENCE = 5  # requests quoted per host

_psl = PublicSuffixList()  # the snapshot bundled with the pinned package version


class Match(NamedTuple):
    owner: str | None
    category: str


UNCLASSIFIED = Match(None, "unclassified")


def _clean(host: str) -> str:
    return (host or "").lower().strip(".")


def site_of(host: str) -> str:
    """The registrable domain by the Public Suffix List: ``www.india.gov.in`` ->
    ``india.gov.in``. An IP address or a bare name is its own site."""
    host = _clean(host)
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return _psl.privatesuffix(host) or host
    return host


def _yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text("utf-8"))


@cache
def _domains() -> dict[str, Match]:
    listed = json.loads((DATA / "trackers/disconnect-services.json").read_bytes())
    index = {}
    # Reverse order, so that the preferred category is written last and wins.
    for theirs, category in reversed(LIST_CATEGORIES.items()):
        for entry in listed["categories"][theirs]:
            for owner, sites in entry.items():
                for domains in sites.values():
                    if isinstance(domains, list):  # other keys are flags
                        index |= {d: Match(owner, category) for d in domains}
    for path in OURS:
        for entry in _yaml(path).get("domains", []):
            match = Match(entry["owner"], entry["category"])
            index |= {host: match for host in entry["hosts"]}
    return index


@cache
def _cookie_names() -> list[tuple[str, Match]]:
    return [
        (name, Match(entry["owner"], entry["category"]))
        for path in OURS
        for entry in _yaml(path).get("cookies", [])
        for name in entry["names"]
    ]


def classify(host: str) -> Match:
    """Owner and category of a host: the narrowest listed domain that covers it."""
    labels = _clean(host).split(".")
    for i in range(len(labels)):
        if match := _domains().get(".".join(labels[i:])):
            return match
    return UNCLASSIFIED


def third_parties(
    requests: list[dict], file: str = "runtime.json"
) -> tuple[list[TrackerHit], list[TrackerHit]]:
    """``(trackers, other third parties)``, one entry per host, from request records of
    ``runtime.json``. The caller picks the visit and phase."""
    seen: dict[str, list[EvidenceRef]] = {}
    for r in requests:
        if r["party"] == "third" and r["host"]:  # blob:, data: have none
            seen.setdefault(r["host"], []).append(
                EvidenceRef(file=file, request_id=r["id"])
            )
    trackers, others = [], []
    for host, refs in seen.items():
        owner, category = classify(host)
        hit = TrackerHit(
            host=host, owner=owner, category=category, evidence=refs[:MAX_EVIDENCE]
        )
        (trackers if category in TRACKER_CATEGORIES else others).append(hit)
    return trackers, others


def tracking_cookies(
    cookies: list[dict], target_host: str, file: str = "runtime.json"
) -> list[Cookie]:
    """The cookies that track: a known name, or set by a third-party tracker domain."""
    found = {}
    for c in cookies:
        domain = _clean(c["domain"])
        match = next(
            (m for pattern, m in _cookie_names() if fnmatchcase(c["name"], pattern)),
            None,
        )
        if match is None and site_of(domain) != site_of(target_host):
            match = classify(domain)
        if match is None or match.category not in TRACKER_CATEGORIES:
            continue
        found[c["name"], c["domain"]] = Cookie(
            name=c["name"],
            domain=c["domain"],
            secure=c["secure"],
            http_only=c["http_only"],
            same_site=c["same_site"],
            owner=match.owner,
            category=match.category,
            evidence=[EvidenceRef(file=file)],
        )
    return list(found.values())


def runtime_facts(
    visit: dict, target_host: str, evidence: list[EvidenceRef]
) -> RuntimeFacts:
    """The runtime block, from a visit record: only what happened before any action."""
    cut_off = any(note.startswith(CUT_OFF) for note in visit["notes"])

    def sure(found):  # an empty answer from an incomplete visit is not "none"
        return None if cut_off and not found else found

    trackers, others = third_parties(
        [r for r in visit["requests"] if r["phase"] == "before_action"]
    )
    snapshots = [
        s["cookies"]
        for s in visit["snapshots"]
        if s["after"] is None and "cookies" in s
    ]
    cookies = None
    if snapshots:
        cookies = sure(
            tracking_cookies([c for jar in snapshots for c in jar], target_host)
        )
    return RuntimeFacts(
        evidence=evidence,
        trackers_before_action=sure(trackers),
        tracking_cookies_before_action=cookies,
        other_third_parties=sure(others),
    )
