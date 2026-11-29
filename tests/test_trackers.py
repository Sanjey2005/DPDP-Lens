"""Tracker identification (task 1.4): the pinned list, our additions and the party rule."""

import hashlib
import json
from pathlib import Path

import pytest
import yaml

from dpdp_lens.facts import EvidenceRef
from dpdp_lens.trackers import (
    LIST_CATEGORIES,
    TRACKER_CATEGORIES,
    classify,
    runtime_facts,
    site_of,
    third_parties,
    tracking_cookies,
)

DATA = Path(__file__).parents[1] / "data"

# 30+ real domains. The ones marked "ours" come from data/trackers_india.yaml or
# data/trackers/extra.yaml; the rest come from the pinned Disconnect list.
KNOWN = [
    ("www.google-analytics.com", "Google", "analytics"),
    ("region1.google-analytics.com", "Google", "analytics"),
    ("stats.g.doubleclick.net", "Google", "advertising"),
    ("DoubleClick.net.", "Google", "advertising"),
    ("pagead2.googlesyndication.com", "Google", "advertising"),
    ("www.googleadservices.com", "Google", "advertising"),
    ("connect.facebook.net", "Meta", "advertising"),  # ours
    ("www.facebook.com", "Meta", "social"),
    ("static.hotjar.com", "ContentSquare", "analytics"),
    ("www.clarity.ms", "Microsoft", "analytics"),
    ("static.criteo.net", "Criteo", "advertising"),
    ("cdn.taboola.com", "Taboola", "advertising"),
    ("c.amazon-adsystem.com", "Amazon", "advertising"),
    ("sb.scorecardresearch.com", "comScore", "analytics"),
    ("ib.adnxs.com", "Microsoft", "advertising"),
    ("snap.licdn.com", "Microsoft", "social"),
    ("analytics.tiktok.com", "Bytedance", "advertising"),
    ("mc.yandex.ru", "Yandex", "advertising"),
    ("api.mixpanel.com", "Mixpanel", "analytics"),
    ("static.cloudflareinsights.com", "Cloudflare", "analytics"),
    # Indian services
    ("cdn.moengage.com", "MoEngage", "marketing"),
    ("api.clevertap-prod.com", "CleverTap", "analytics"),
    ("cdn.izooto.com", "iZooto", "advertising"),
    ("cdn.pagesense.io", "Zoho", "analytics"),
    ("sync.inmobi.com", "InMobi", "advertising"),
    ("cdn.vizury.com", "Affle", "advertising"),
    ("ads.clmbtech.com", "TimesInternet", "advertising"),
    ("www.visualwebsiteoptimizer.com", "Wingify", "analytics"),
    ("eu1.wzrkt.com", "CleverTap", "analytics"),  # ours
    ("ssl.widgets.webengage.com", "WebEngage", "marketing"),  # ours
    ("widgets.in.webengage.com", "WebEngage", "marketing"),  # ours
    ("cdnt.netcoresmartech.com", "Netcore", "marketing"),  # ours
    ("static-cdn.trackier.com", "Trackier", "advertising"),  # ours
    ("ortb.vdo.ai", "VDO.AI", "advertising"),  # ours
]

NOT_TRACKERS = [  # CDNs, infrastructure, anti-fraud and consent tools
    ("cdnjs.cloudflare.com", "content"),
    ("cdn.jsdelivr.net", "content"),
    ("fonts.gstatic.com", "content"),
    ("fonts.googleapis.com", "content"),
    ("d111111abcdef8.cloudfront.net", "content"),
    ("www.youtube.com", "content"),
    ("www.recaptcha.net", "anti-fraud"),
    ("cdn.cookielaw.org", "consent-manager"),
    # The list's own narrower entry wins over its tracker parent (fullstory.com).
    ("edge.fullstory.com", "fingerprinting-general"),
]

UNKNOWN = [
    "static.thirdparty-cdn.test",
    "checkout.razorpay.com",
    "notgoogle-analytics.com",  # a suffix match is on whole labels only
    "google-analytics.com.evil.test",
    "api.webengage.com.evil.test",
    "127.0.0.1",
]


def request(host, n=1, party="third", phase="before_action"):
    return {"id": f"v1-r{n}", "host": host, "party": party, "phase": phase}


def cookie(name, domain):
    return {
        "name": name,
        "domain": domain,
        "path": "/",
        "secure": True,
        "http_only": False,
        "same_site": "Lax",
        "expires": None,
    }


def test_there_are_at_least_30_known_domains():
    assert len(KNOWN) >= 30


@pytest.mark.parametrize("host, owner, category", KNOWN)
def test_known_domains(host, owner, category):
    assert classify(host) == (owner, category)
    assert category in TRACKER_CATEGORIES


@pytest.mark.parametrize("host, category", NOT_TRACKERS)
def test_infrastructure_is_not_a_tracker(host, category):
    assert classify(host).category == category
    assert category not in TRACKER_CATEGORIES
    trackers, others = third_parties([request(host)])
    assert trackers == [] and [o.category for o in others] == [category]


@pytest.mark.parametrize("host", UNKNOWN)
def test_unknown_is_unclassified_never_a_tracker(host):
    assert classify(host) == (None, "unclassified")
    trackers, others = third_parties([request(host)])
    assert trackers == []
    assert [(o.host, o.owner, o.category) for o in others] == [
        (host, None, "unclassified")
    ]


def test_third_parties_one_entry_per_host_with_evidence():
    requests = [request("www.google-analytics.com", n) for n in range(1, 9)]
    requests.append(request("shop.example.in", 9, party="first"))
    trackers, others = third_parties(requests)
    assert others == []
    assert [t.host for t in trackers] == ["www.google-analytics.com"]
    assert trackers[0].evidence[0] == EvidenceRef(
        file="runtime.json", request_id="v1-r1"
    )
    assert len(trackers[0].evidence) == 5  # enough proof, not every request


def test_a_request_with_no_host_is_not_a_third_party():
    assert third_parties([request("")]) == ([], [])  # blob: and data: addresses


@pytest.mark.parametrize(
    "host, site",
    [
        ("www.india.gov.in", "india.gov.in"),
        ("a.b.example.co.in", "example.co.in"),
        ("WWW.Example.COM.", "example.com"),
        ("foo.github.io", "foo.github.io"),  # private suffix: separate owners
        ("x.bank.bank.in", "bank.bank.in"),  # needs the real suffix list
        ("compliant.test", "compliant.test"),
        ("localhost", "localhost"),
        ("127.0.0.1", "127.0.0.1"),
        ("10.0.0.1", "10.0.0.1"),
        ("::1", "::1"),
        ("com", "com"),
        ("", ""),
    ],
)
def test_site_of(host, site):
    assert site_of(host) == site


@pytest.mark.parametrize(
    "name, domain, owner",
    [
        ("_ga", ".shop.example.in", "Google"),
        ("_ga_AB12CD", ".shop.example.in", "Google"),
        ("_gid", ".shop.example.in", "Google"),
        ("_gcl_au", ".shop.example.in", "Google"),
        ("_fbp", ".shop.example.in", "Meta"),
        ("_clck", ".shop.example.in", "Microsoft"),
        ("IDE", ".doubleclick.net", "Google"),  # by the third party that set it
        ("anything", "cdn.taboola.com", "Taboola"),
    ],
)
def test_tracking_cookies(name, domain, owner):
    found = tracking_cookies([cookie(name, domain)], "shop.example.in")
    assert [(c.name, c.owner) for c in found] == [(name, owner)]
    assert found[0].category in TRACKER_CATEGORIES


@pytest.mark.parametrize(
    "name, domain",
    [
        ("consent", "shop.example.in"),
        ("sessionid", "shop.example.in"),
        ("_gallery", "shop.example.in"),
        ("unknown_id", "static.thirdparty-cdn.test"),
        ("__cf_bm", ".cdnjs.cloudflare.com"),
    ],
)
def test_other_cookies_are_not_tracking(name, domain):
    assert tracking_cookies([cookie(name, domain)], "shop.example.in") == []


def test_a_listed_domain_is_not_tracking_on_its_own_site():
    found = tracking_cookies([cookie("sid", ".taboola.com")], "www.taboola.com")
    assert found == []


def visit(requests=(), cookies=(), notes=(), snapshot=True):
    shots = [{"label": "loaded", "after": None, "cookies": list(cookies)}]
    return {
        "requests": list(requests),
        "notes": list(notes),
        "snapshots": shots if snapshot else [],
    }


def facts_of(record):
    return runtime_facts(record, "shop.example.in", [EvidenceRef(file="runtime.json")])


def test_facts_looked_and_found_none():
    facts = facts_of(visit([request("static.thirdparty-cdn.test")]))
    assert facts.trackers_before_action == []
    assert facts.tracking_cookies_before_action == []
    assert [o.category for o in facts.other_third_parties] == ["unclassified"]


def test_facts_ignore_what_happened_after_a_consent_action():
    after = request("www.google-analytics.com", 2, phase="after_action")
    record = visit([after])
    record["snapshots"].append(
        {"label": "x", "after": "v1-a1", "cookies": [cookie("_ga", "shop.example.in")]}
    )
    facts = facts_of(record)
    assert facts.trackers_before_action == []
    assert facts.tracking_cookies_before_action == []


@pytest.mark.parametrize(
    "note",
    [
        "requests truncated at 1000",
        "network never went idle; cut off after 5 s",
        "load timed out: Timeout 30000ms exceeded",
    ],
)
def test_a_cut_off_visit_never_claims_there_are_none(note):
    facts = facts_of(visit(notes=[note]))
    assert facts.trackers_before_action is None
    assert facts.tracking_cookies_before_action is None
    # ...but what was seen is still proof
    seen = facts_of(
        visit(
            [request("www.google-analytics.com")],
            [cookie("_ga", "shop.example.in")],
            [note],
        )
    )
    assert len(seen.trackers_before_action) == 1
    assert len(seen.tracking_cookies_before_action) == 1


def test_no_cookie_snapshot_means_could_not_tell():
    assert facts_of(visit(snapshot=False)).tracking_cookies_before_action is None


def test_pinned_list_matches_its_record():
    record = yaml.safe_load((DATA / "trackers/disconnect-source.yaml").read_text())
    data = (DATA / "trackers" / record["file"]).read_bytes()
    assert hashlib.sha256(data).hexdigest() == record["sha256"]
    assert record["commit"] in record["url"]
    assert record["licence"] == "CC BY-NC-SA 4.0"
    assert (DATA / "trackers/disconnect-LICENSE").is_file()
    # A new upstream category must be mapped, not silently ignored.
    assert set(json.loads(data)["categories"]) == set(LIST_CATEGORIES)


@pytest.mark.parametrize("path", ["trackers_india.yaml", "trackers/extra.yaml"])
def test_every_entry_we_added_names_its_source(path):
    added = yaml.safe_load((DATA / path).read_text("utf-8"))
    entries = added.get("domains", []) + added.get("cookies", [])
    assert entries
    for entry in entries:
        assert entry["owner"] and entry["category"] in TRACKER_CATEGORIES
        assert entry["source"].startswith("https://")
        assert entry.get("hosts") or entry.get("names")
