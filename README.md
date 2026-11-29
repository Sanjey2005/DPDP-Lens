# DPDP-Lens

DPDP-Lens audits Indian websites, and a few Android apps, against India's Digital Personal Data Protection (DPDP) Act 2023 and Rules 2025. It collects runtime behaviour, privacy-policy text and app contents, and checks them against versioned rules. Each verdict comes with proof, and the study measures how ready real Indian sites are.

**Status:** plan approved, build starting.

**This is not legal advice.** It measures readiness rather than violations: the main obligations apply from about May 2027.

## Quick start

```
uv sync
uv run pytest
docker compose up -d proxy   # the egress proxy, on 127.0.0.1:3128
uv run dpdp audit <url> --proxy http://127.0.0.1:3128
```

A scan needs the proxy, which refuses private and internal addresses; `--no-proxy` scans without it and warns that they are then not fully blocked.

## Plan

See [`masterplan.md`](masterplan.md). Project rules are in [`CLAUDE.md`](CLAUDE.md).

## Licence

MIT, see [`LICENSE`](LICENSE). It covers our code and our own data files, not the third-party data below.

## Data licences

| Data | Where | Licence |
|---|---|---|
| Disconnect tracking protection list, © Disconnect, Inc. Unmodified copy; commit, date and sha256 in [`data/trackers/disconnect-source.yaml`](data/trackers/disconnect-source.yaml) | `data/trackers/disconnect-services.json` | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): attribution, **non-commercial use only**, share alike. [Upstream](https://github.com/disconnectme/disconnect-tracking-protection) |
| [Public Suffix List](https://publicsuffix.org/), the snapshot bundled in the pinned [`publicsuffixlist`](https://github.com/ko-zu/psl) package | installed by `uv sync`, not in this repository | [MPL 2.0](https://www.mozilla.org/MPL/2.0/) |
