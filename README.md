# DPDP-Lens

DPDP-Lens audits Indian websites, and a few Android apps, against India's Digital Personal Data Protection (DPDP) Act 2023 and Rules 2025. It collects runtime behaviour, privacy-policy text and app contents, and checks them against versioned rules. Each verdict comes with proof, and the study measures how ready real Indian sites are.

**Status:** plan approved, build starting.

**This is not legal advice.** It measures readiness rather than violations: the main obligations apply from about May 2027.

## Quick start

```
uv sync
uv run pytest
```

## Plan

See [`masterplan.md`](masterplan.md). Project rules are in [`CLAUDE.md`](CLAUDE.md).

## Licence

MIT, see [`LICENSE`](LICENSE).
