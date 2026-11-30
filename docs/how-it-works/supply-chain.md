# Supply-chain and data checks

Files: `Makefile`, `scripts/supply_chain.py` (dependency audit, secret scan), `scripts/audit-exceptions.txt`, `.gitleaks.toml`, `dpdp_lens/evidence_check.py` and `dpdp check-evidence` / `dpdp purge --older-than` in `dpdp_lens/cli.py`. Tests: `tests/test_evidence_check.py`, `tests/test_supply_chain.py`, the purge tests in `tests/test_audit_log.py`. CI: the `supply-chain` job in `.github/workflows/ci.yml`.

## What it does

`make checks` runs four checks and fails if any fails (`make -k checks` runs all four even after a failure). `DPDP_DATABASE_URL` and `DPDP_EVIDENCE_ROOT` are read from `.env` when it exists.

| Target | What it checks | Fails when |
|---|---|---|
| `deps-audit` | every package in `uv.lock` (with the dev group), with `uv audit --locked`, against the OSV vulnerability database | a known vulnerability, unless its id is in `scripts/audit-exceptions.txt` with a reason of at least three words; a line without a reason fails too |
| `secret-scan` | gitleaks over the whole git history (all branches) and over a copy of the files git would commit (tracked and new, not ignored) | gitleaks finds a secret, or `.env*` (other than `.env.example`) or `groq_keys.txt` is tracked |
| `evidence-check` | `dpdp check-evidence`: every file under the evidence root and every row of the scan-data tables | a cookie value or personal data where none should be (below) |
| `retention-check` | `dpdp purge --older-than 90d --dry-run` (`RETAIN=30d make checks` changes the age) | never: it is a report of what `make purge-old` would delete. It is read only (a read-only transaction, no evidence lock, no row locks), so it never holds up a running worker |

`make purge-old` really deletes (audited); it is not part of `checks`, so a check never removes data. After it, an old scan's report still lists its evidence files and opening one gives 404 ("not found"); the scan's verdicts, score and report stay.

**Why `make` and not a `dpdp` command.** Two of the four are outside tools (uv's audit, gitleaks in Docker) about the repository, not the product; the deployed image needs neither. The two that read the product's data are `dpdp` commands, and `make checks` runs all four in one line. Task 4.8 adds `make security-report` to the same Makefile.

### Evidence check: what counts as a finding

The collector keeps cookie names and flags, never values, and no headers (`runtime-collector.md`). The check looks for anything that breaks that, and for personal data:

| Kind | Pattern | Where it is allowed |
|---|---|---|
| `cookie-value` | a JSON object with a `value` and a `domain`, or any object in a `cookies` list with a `value` | nowhere |
| `cookie-header` | a JSON key `Cookie` or `Set-Cookie` | nowhere |
| `aadhaar` | 12 digits printed 4-4-4 with one separator (space or hyphen), first digit 2-9, and a valid Verhoeff check digit (as UIDAI's numbers have) | nowhere |
| `pan` | a PAN whose fourth letter is P, which marks an individual (a company's, C, is not personal) | nowhere |
| `email` | an address, except file names like `logo@2x.png` | in text copied from public pages |
| `phone` | an Indian mobile number: optional +91 or 0, then 10 digits starting 6-9, with or without one space or hyphen after five | in text copied from public pages |

"Text copied from public pages" is saved HTML and text files (`.html`, `.htm`, `.txt`) and the `quotes` and `text` fields of the JSON facts and reports. A business publishes its grievance e-mail and phone number there, and DPDP asks it to. Everywhere else (the network record, banner record, reports outside quotes, and every database row) none should be.

Files: every file under the root is read as text except images (`.png`, `.jpg`, `.jpeg`, `.webp`, `.gif`, `.avif`, `.ico`, `.bmp`). `.json` is read as JSON and `.jsonl` (`blocked.jsonl`) line by line as JSON; a file that does not parse, and any other file, is checked as plain text with no contact details allowed.

Database rows: every table in the schema except the account tables (`users`, whose e-mail is the account itself, `sessions`, `invite_codes`, `sign_in_failures`, which hold only hashes) and `alembic_version`. Each row is read as JSON (`to_jsonb`) and checked like a JSON file, so a new table is checked without a code change. Without `DPDP_DATABASE_URL` the files are checked and the output says the database was not.

A finding names the file (or table and row id), the JSON path and the kind, never the value.

## Why it is built this way

- **`uv audit`, not pip-audit.** The project already uses uv; `uv audit --locked` reads `uv.lock` as it is (it fails if the lock is stale) and needs no new dependency. It is marked experimental in uv 0.11, so the preview flag is passed; pip-audit (via `uvx`) is the fallback if it changes.
- **gitleaks in a pinned image.** It is free and widely used, and the Docker image is pinned by digest, so a moved tag cannot change what runs. It runs with `--network none` and the repository read-only. A `gitleaks` on `PATH` is used instead only if its version is the pinned one (8.30.1).
- **uv pinned in CI.** `uv audit` is a preview feature, so the `supply-chain` job pins uv (0.11.21, the version it was built with); a uv release cannot change the audit under us.
- **Ignored files are never read.** The working-tree scan copies only what `git ls-files --cached --others --exclude-standard` lists, so `.env`, `groq_keys.txt` and the evidence folder (all git-ignored) are not opened. A tracked `.env` or `groq_keys.txt` is flagged by name. `tests/test_repo_hygiene.py` checks the same list on every test run.
- **No secret value in the output.** gitleaks runs with `--redact` and only its rule, file, line and commit are printed.
- **Exceptions are written down.** gitleaks' exceptions are in `.gitleaks.toml`, each with a description: the sha256 pins of public model files in `dpdp_lens/policy/models.py` look like keys and are not. Accepted vulnerabilities go in `scripts/audit-exceptions.txt` with a reason.
- **Strict patterns, allowed places.** A check that fails on every real site is ignored. So Aadhaar needs its printed form and check digit, PAN needs the individual's P, and contact details are allowed where a business publishes them.

## How to explain it

"`make checks` asks four questions before we trust a build or a data set: are any of our libraries known to be vulnerable; did anyone commit a secret, now or in the past; does the evidence we stored hold anything we promised not to keep, like cookie values or someone's Aadhaar number; and how much old evidence would the retention rule remove. It prints where a problem is, never the secret or the personal data itself."

## Limits (known, not hidden)

- **The evidence check cannot see:** text inside screenshots (images are counted as not read); cookie values in saved pages, because the values are never stored, so nothing is left to compare against (the collector replaces the ones it knows, 8 characters or more, when it saves a page); an Aadhaar number written as 12 digits with no spaces (too often an ordinary id); landline numbers, names, addresses or dates of birth; personal data that a business publishes on its own pages (an individual's e-mail on a contact page passes, as a business contact would).
- **False alarms are possible:** a 10-digit id starting 6-9 in a URL path reads as a phone number; any `[A-Z]{3}P[A-Z]0000[A-Z]` token reads as a PAN. A finding is for a person to look at; there is no allow-list for evidence yet.
- **The dependency audit needs the network** (OSV) and knows only published advisories.
- **gitleaks finds known secret shapes** (its rules plus a generic high-entropy rule), not every secret; a short password in plain words can pass.
- **Retention is a dry run in `checks`.** Old evidence is reported, not refused; the owner runs `make purge-old` when the study no longer needs it. The dry run takes no locks, so it can count a scan that the real purge then skips because a worker holds it.
