# Tracker identification (task 1.4)

Files: `dpdp_lens/trackers.py`, `data/trackers/`, `data/trackers_india.yaml`. Tests: `tests/test_trackers.py` and the end-to-end C1 test in `tests/test_collector.py`.

## What it does

The collector writes down every request and cookie. This module answers three questions about them and fills the runtime facts before the rules run:

1. **Is it a third party?** Two hosts are the same site if they share a *registrable domain*, worked out with the Public Suffix List: `static.shop.co.in` and `shop.co.in` are one site; `a.github.io` and `b.github.io` are two. An IP address is its own site.
2. **Is the third party a tracker, and whose?** Looked up in the data files below. A listed domain covers its subdomains, and the narrowest entry wins.
3. **Which cookies track?** A cookie is tracking if its name is one we have a source for (`_ga`, `_fbp`, `_clck` ...), even on the site's own domain, or if a third-party tracker domain set it. Only names and flags are used.

| Result | Meaning | Facts field |
|---|---|---|
| advertising, analytics, social, marketing, fingerprinting | counted as a tracker | `runtime.trackers_before_action` |
| content, anti-fraud, consent-manager, fingerprinting-general, cryptomining | known, **not** counted (CDNs, video embeds, CAPTCHAs, consent tools) | `runtime.other_third_parties` |
| unclassified | on none of our lists, **never** counted | `runtime.other_third_parties` |

Each entry keeps up to five request ids from `runtime.json` as proof.

## The data

| File | What | Pinned how |
|---|---|---|
| `data/trackers/disconnect-services.json` | the Disconnect list, about 4,500 domains with owner and category | unmodified copy; commit, date, URL and sha256 in `disconnect-source.yaml`; a test checks the hash |
| `data/trackers_india.yaml` | Indian services the list misses | every entry has a public source link |
| `data/trackers/extra.yaml` | one override (`connect.facebook.net`) and the tracking cookie names | every entry has a source link |
| Public Suffix List | bundled in `publicsuffixlist==1.1.2.20261128` | exact version in `pyproject.toml` and `uv.lock` |

Nothing is downloaded at run time.

**Why Disconnect.** Both it and DuckDuckGo's Tracker Radar are CC BY-NC-SA 4.0, so both may be redistributed in a public academic project with credit, non-commercially. Disconnect is one small file with plain categories; Tracker Radar is much larger. The licence is stated in the README.

**Changing a list changes verdicts.** After the freeze (masterplan rule 8.4) any update is version 1.1.

## "None" against "none"

If a visit was cut off (requests truncated, the network never went quiet, the load timed out) and no tracker was seen, the fact is `None` ("could not tell"), not an empty list. If trackers *were* seen, they are reported: that is proof either way.

## For the consent task (1.5)

`third_parties(requests)` returns `(trackers, others)` and `tracking_cookies(cookies, target_host)` returns the tracking ones. Pass the records of the reject or accept visit, filtered to `phase == "after_action"`, to fill `consent.trackers_after_reject` / `trackers_after_accept`. An incomplete visit with nothing seen should stay `None` there too.

## Limits

- **A list is never complete.** An unlisted tracker shows as unclassified, so C1 can pass a site that does track. The tool errs towards missing a tracker rather than accusing one.
- **Google Tag Manager** (`googletagmanager.com`) is not on the list. Tags it loads are caught by their own hosts.
- **The list's narrow exceptions are followed.** It files some script hosts as content although the parent domain is a tracker, for example `dev.visualwebsiteoptimizer.com`, `cdn.segment.com` and `edge.fullstory.com`. These are not counted.
- **Categories are per host, not per use.** `connect.facebook.net` counts as advertising even when a site loads it only for Facebook login.
- **The Indian file is short:** only entries whose source page we could read. Add more during dev-site tuning, each with a source.
- A tracker served from the site's own domain (CNAME cloaking) is seen as first-party.
- The data files are read from the repository, so a container must include `data/`.

## How to explain it

"We first split requests into the site's own and others, using the public list of domain endings so that `.co.in` is handled correctly. Each outside host is looked up in a published tracker list that we copied once and froze, plus a few Indian services we added with a link to proof. If a host is on no list we call it unclassified and never call it a tracker."
