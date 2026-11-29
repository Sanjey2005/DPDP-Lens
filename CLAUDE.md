# DPDP-Lens

Read this first. It is the shared context for every session in this repository.
The full plan, with every task and its "done when" check, is in `masterplan.md`. Read the task you were given there before you start.

## What this project is

A final-year MSc Software Systems capstone (PSG Tech, team of four). DPDP-Lens audits Indian websites, and a few Android apps, against India's Digital Personal Data Protection (DPDP) Act 2023 and Rules 2025, then measures how ready real Indian sites are.

It collects three kinds of evidence, checks them against versioned machine-checkable rules, and gives a verdict per obligation with proof:

1. **Runtime behaviour.** A headless browser loads a site, records network traffic and drives the consent banner.
2. **Policy meaning.** The privacy policy text is checked against DPDP obligations.
3. **App contents (second priority).** Permissions and tracker libraries read from APK files.

Outputs: an API, a per-site report (score, what is done well, what to fix, proof), and a dashboard over about 150 sites.

The capstone must show four components: research, data analysis, software development, and cybersecurity with responsible technology.

## Hard constraints

- **Free tools only.** Nothing paid in the product. The product never calls Claude.
- **CPU only.** No GPU. Small models. Any language model is optional and patterns mode is the fallback.
- **Not legal advice.** The tool flags gaps for a person to review. It never certifies compliance. Today it measures readiness, not violations: the main obligations apply from about May 2027.
- **Web first.** Nothing Android is built until the website study run is under way.
- **The scope is locked** in `masterplan.md` section 3. New ideas go into `PARKED.md`, not into code.

## Rules for every task

1. **Tests first, on our own fake sites.** Tests never hit a real website.
2. **Responsible scanning is enforced in code:** obey robots.txt; at most 8 pages per site; at least 3 seconds between page loads on one site; 5-minute limit per site; never type into a field, never submit a form, never log in; the only clicks are consent-banner buttons and ordinary links; every page fetch goes through the one collector; store only what a verdict needs (cookie names and flags, never values); public outputs contain no site names.
3. **Proof or silence.** Every verdict links to evidence. If the tool cannot tell, the verdict is "cannot determine". Never guess.
4. **No number typed by hand.** Tables and figures come from result files.
5. **Say what is verified and what is assumed.** No invented citations, results or legal quotes. Legal text is quoted only from official sources.
6. **The repository is public.** Never commit: `data/sites.csv`, evidence, raw results, APKs, `.env`, keys, or the two proposal PDFs.
7. **Hosted model (Groq free plan):** only public policy text is sent. One key from one account, read from `.env`. Every reply is stored with the model name.
8. **Leave a short note** in `docs/how-it-works/<module>.md` for anything you build: what it does, why, and how to explain it. The team must be able to explain every module.
9. **Check current documentation** before writing code against a library or service (`npx ctx7@latest library <name> "<question>"`, then `npx ctx7@latest docs <id> "<question>"`).

## Git

- One task, one branch. Add files by name; never `git add -A`.
- Commits carry the user's git identity only. No Claude or Anthropic attribution anywhere.
- Workers do not push, merge or open a pull request. The orchestrator merges checked work into `main` (see `ORCHESTRATOR.md`). Only the owner pushes.

## How to report back

Short and on point: branch; what changed (one line per file or area); the check you ran and whether it passed; open risks or questions, if any.

## Stack

Python 3.12 with `uv`. Playwright, FastAPI, PostgreSQL (database and job queue), Docker Compose, Jinja templates. Rules are YAML files evaluated by a small Python engine. Reasons for each choice are in `masterplan.md` section 5.

## Commands

- Setup: `uv sync`
- Lint: `uv run ruff check`
- Test: `uv run pytest`
- Run the CLI: `uv run dpdp --version`
