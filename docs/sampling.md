# Site sample (task 0.7)

Drafted Sun 29 Nov 2026. **Status: draft until the owner has read and agreed the list.**

The list is `data/sites.csv`. It is never committed (`CLAUDE.md` rule 6), and this page names no site.

## What the sample is

150 Indian websites: 10 sectors, 15 sites each. "Indian" means the site is run for people in India by an India-registered company or an Indian public body.

It is a **purposive sample of well-known sites**, picked by popularity inside each sector. It is not a random sample of the Indian web, so results describe these sites only. The one random step is the dev/test/study split.

Columns: `domain`, `name`, `sector`, `child_directed`, `split`.

## Sectors

| Sector (`sector` value) | What counts | Why it is in |
|---|---|---|
| `ecommerce` | Online shops and marketplaces for goods | Accounts, addresses, payments, heavy advertising |
| `finance` | Banks, lenders, payments, investing apps | Identity documents and financial data |
| `insurance` | Insurers and insurance marketplaces | Health and financial data |
| `health` | Online pharmacy, diagnostics, hospitals, doctor booking | Health data |
| `education` | Learning services and children's content (not universities or exam bodies) | Children's data; where check K2 is measured |
| `travel` | Airlines, rail and bus booking, travel agents, hotels, ride hailing | Identity, location and travel history |
| `news` | News publishers | Usually carry many third-party trackers |
| `telecom` | Mobile, broadband, cable and satellite TV | Identity checks and usage data at very large scale |
| `food_grocery` | Food delivery, restaurant ordering and booking, online grocery | Address, location and purchase habits |
| `government` | Central citizen portals where a person registers, applies, files or pays | The State handles data on everyone |

## Source

[Tranco list PY4VJ](https://tranco-list.eu/list/PY4VJ), generated 28 Nov 2026, downloaded 29 Nov 2026. SHA-256 of `top-1m.csv.zip`: `b2318720a646e6715beffde0b4c95d5e836de9f489c38fe36dfbf4e539789201`. It combines the CrUX, Farsight, Majestic, Radar and Umbrella rankings over 30 Oct to 28 Nov 2026 and lists pay-level domains. Cite: Le Pochat, Van Goethem, Tajalizadehkhoob, Korczyński and Joosen (2019), "Tranco: A Research-Oriented Top Sites Ranking Hardened Against Manipulation".

No candidate site was opened or crawled. Used besides the list: DNS lookups, and web searches to confirm a few official domains and one company's insolvency status.

## Selection

1. **Candidate pool.** The drafter reviewed the `.in` domains in the top 100,000 and added Indian sites known to belong to each sector, including `.com` and other endings. For each candidate they wrote down sector, parent group and child-directed flag.
2. **Order.** Within a sector, candidates are sorted by Tranco rank (ranks are unique, so there are no ties).
3. **Take** the first 15 that pass the rules below.

A candidate is left out if:

- it is an adult, gambling, betting, lottery or real-money gaming site;
- a member of the public cannot sign up, shop, book, apply or pay there (information-only pages, business-only services, state "umbrella" portals);
- it is a foreign global service's India domain with no India-registered operator;
- it is the broker arm of a bank already in the pool (the bank stands for the group);
- the company is in insolvency proceedings;
- it is not in the list;
- another site of the same parent group already has a place **in that sector** (the higher rank wins);
- the same operating company already has a place **in any sector**. Separate legal companies of one business group may appear in different sectors, because each answers for its own data.

**Domains that moved.** Where an organisation uses a new official domain, the file lists the new one and takes the rank of the former or parent domain. This applies mainly to banks, which the Reserve Bank of India told to move to `.bank.in`: the list counts all of those as one entry. All 150 domains had a DNS address on 29 Nov 2026 (bare or `www` form).

**Child-directed** (`true` or `false`) uses the Act's definition of a child, under 18 (s.2(f); `docs/obligations-part1.md`, K2). `true` means the main audience is school students (up to class 12, including entrance coaching for them) or children. Services aimed at parents or adults are `false`. To make K2 measurable, the education sector takes the 10 highest-ranked child-directed candidates and the 5 highest-ranked others.

## Split

| Split | Per sector | Total | Use |
|---|---|---|---|
| `dev` | 1 | 10 | Tuning only; never reported as accuracy |
| `test` | 5 | 50 | Labelled blind, used once after the freeze |
| `study` | 9 | 90 | Study run only |

All 150 sites are scanned in the study run; the split only decides who gets labelled and when.

**How it is drawn.** Seed `20261129`. Within each sector, sites are ordered by SHA-256 of `seed:domain`; the first is dev, the next five test. The result does not depend on row order or Python version. The seed is never changed to get a different draw.

```bash
uv run python scripts/sample_sites.py data/sites.csv --assign
```

```bash
uv run python scripts/sample_sites.py data/sites.csv
```

The first command draws the split. The second checks the file (150 rows, unique bare domains, 15 per sector, 1 dev and 5 test per sector, boolean flag, split equal to the seeded draw), prints counts only, and exits non-zero on any failure.

**Changing the list.** Before agreement: replace a site with the next one in rank order, then draw again; only that sector's split can change. After agreement the list is fixed. A site that blocks us or fails is recorded as such and is not replaced.

## Child-directed sites

| Split | Child-directed sites |
|---|---|
| dev | 1 |
| test | 3 |
| study | 6 |
| **All** | **10** (all in education) |

These counts are printed by the check command. The split is not balanced on this flag.

## Known biases and limits

- **Judgement calls are unverified.** Candidate pool, sector, parent group, operator and child-directed flag rest on the drafter's (an AI model's) knowledge. The owner checks them. A site missing from the pool cannot be picked.
- **Popular sites only.** Large organisations are likely better prepared than small businesses, which are absent.
- **Rank is worldwide, not Indian.** Sites with readers abroad rank higher. Subdomain traffic counts toward the parent domain.
- **Banks** are ordered by former domains, which may understate banks that moved early.
- **Thin sectors reach further down.** The lowest rank taken differs a lot between sectors (under 10,000 in some, over 100,000 in one).
- **Small groups.** With 15 sites, a sector rate has a 95% margin of roughly 25 points at worst, before any failed scans. Sector comparisons (RQ4) can show only large differences.
- **K2 is weakly measured:** 10 sites in the study and 3 in the test set. Its test precision and recall will mean little on their own.
- **Government** sites are central portals only. The State has other legal grounds and possible exemptions under the Act, so their results need separate reading. Public bus corporations sit in travel.
- **Not checked:** whether each site loads, allows crawling, has an English privacy policy, or still runs the service. A DNS address does not prove any of these.
- **Rankings change.** The pinned list ID fixes the order used here.

## Reproducing it

The candidate file, the short selection script and the log of every candidate's rank and outcome contain site names, so they are kept outside the repository with the owner. With them and list PY4VJ, the same 150 sites come out. Keep them with `data/sites.csv`.
