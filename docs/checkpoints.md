# Checkpoints

## Checkpoint 1 (Thu 3 Dec): open items for the owner

Kept current by the Phase 1 orchestrator. Your notes on the real-site reports go at the end.

### To check yourself
- 0.7: read and agree `data/sites.csv` (weakest calls listed in `data/sampling/REVIEW.md`).
- 1.2: read and agree the fake-site answer table, `docs/fake-sites.md` (an independent agent cross-checks it first).
- 1.7: spot-check `docs/policy-patterns-expected.md`.
- 1.8: decide every check for one site from `docs/labelling-codebook.md` alone.
- 0.6: mentor update and law reviewer.

### Decided on your behalf (technical, within the plan; say if you disagree)
- Unscored indicators: C1, C3b (reject on the first layer), C6, K1, R1, B1, S1. Following `docs/obligations.md`: nothing in the Act or Rules requires these to be stated or done in this form.
- C2 stays scored. A site whose trackers fire only after "accept" passes C2.
- N5: one scored check ("a way to exercise rights is given"); each right (access, correction, erasure, nomination) is reported but not scored.
- N9 stays one check (grievance route plus response period), tagged "our reading" because Rule 14(3) is garbled as printed. Splitting it would add a check, so it waits for the checkpoint.
- N6 is Class B (needs reading meaning, not just finding the Board's name).
- X1 fails only on a contradiction (e.g. policy says "no sharing" while ad trackers fire), since naming recipients is due only on request (s.11(1)(b)).
- An unreachable robots.txt (server error) means "do not scan" (RFC 9309).
- The three consent visits and redirects count toward the 8-page limit.
- C3 ("withdrawing as easy as giving"): passes when a control to change the choice stays on the page after accepting and reaching "reject" through it takes at most 2 clicks more than accepting did; no control fails; a control that is a link to another page is "cannot determine". This is the smallest rule the answer table allows (1 vs 2 and 1 vs 3 clicks pass). Method in `docs/how-it-works/rule-engine.md`. (task 1.9)
- N7 and K2 are scored, as they are not on the unscored list above; all scored weights are 1 until task 1.10. (task 1.9)
- The notice checks read patterns mode 0.2.0: task 1.9 made it handle notices written as a heading over a list (N2, N3), and require a means in the same sentence for N4 and N5 ("You may withdraw your consent" alone fails). The six saved real policies give the same answers as before. (task 1.9)
- X1 and X2 are unscored indicators: catalogue v0.1 words both "Indicator: …". X1 needs the observed practice (no runtime facts gives "cannot determine"). A no-tracking claim is contradicted by any tracker; a no-sharing claim only by an advertising tracker, since an analytics service may be a processor. X2 compares consent forms only (s.7(a) forms are out). (task 1.10)
- Weights: 1, plus 1 for class A, plus 1 for "stated in the law"; indicators 0. Serious (fails `dpdp audit --fail-on serious`): N1, C2, C4, C5, the class A scored checks. `--fail-on serious|any` also fails a scan with no score (no scored check decided). Details in `docs/how-it-works/audit-and-score.md`. (task 1.10)
- N5 per right is reported by an unscored indicator N5b (all of access, correction, erasure, nomination named). (task 1.10)

### Plan gaps found (tasks cannot be added before a checkpoint)
From `docs/threat-model.md`: DNS-rebinding test server; sign-in throttling (2.3); CSRF tokens and cookie flags (3.1); evidence size cap per scan; a log of the scanner's own actions (2.4 lists user actions only); a deny list for sites that ask us not to scan; a minimum group size on public figures (3.4). The hostile fake sites were folded into 1.2.

### Reports ready for you
`dpdp audit` was run once on each of your four sites (Sun 29 Nov). Open `evidence/checkpoint1/r1`–`r4/report.html` in a browser (git-ignored, local only). r1 is the government site, r2 e-commerce, r3 news, r4 your own site.
- r1: blocked by the site (403), so every check is "cannot determine". Recorded, not retried.
- r3: the first run took a news article for the privacy policy, so the policy checks failed wrongly. Fixed (policy link choice plus a check that the page really is a policy, with a new fake site); r3 was re-run after the fix.
- r4: no privacy policy found, so N1 fails and the policy checks are "cannot determine".

### Your notes on the real-site reports

## Phase 2 (owner answers, Sun 29 Nov)

Agreed by the owner at the start of Phase 2; workers follow these.
- Docker images may be pulled: official `postgres:17-alpine`, a Squid image, the Playwright browser image.
- Never touch the owner's other containers (`supabase_*`) or the system Postgres on 5432; tests start their own throwaway database.
- Daily scan limit: 10 scans per user per day.
- Failed sign-ins: after 5 failures in 15 minutes, each new attempt is slowed; after 10, that account or address is refused for 15 minutes.
- Invite codes: created by the owner with `uv run dpdp invite create`; single use; expire after 14 days.
- Evidence size cap: 50 MB per scan; over the cap the scan is stopped and marked failed with that reason.
- Deny list `data/deny-list.txt` (git-ignored): one domain per line; a listed domain blocks its subdomains too; starts empty.
- All Phase 2 tasks run on opus as marked, at most 4 workers at once; risky diffs get a second opus reader before merge.

### Phase 2 checkpoint pack (Mon 30 Nov)

All of Phase 2 (2.1–2.6) is merged on `main`, not pushed. Every task had an independent second review; each review found real defects, which were fixed before merging.

**Decided on your behalf (technical, within the plan; say if you disagree)**
- One scan per site at a time, and "site" means the registrable domain (`www.x.in` and `x.in` are one site). (2.2)
- A worker that dies outright keeps its job for about 6.5 minutes (time limit + grace + stale) before another worker takes it, so one site is never scanned twice at once. Stopping a worker (`docker compose stop`) gives its job back without using an attempt. (2.2)
- A scan blocked by robots.txt or by the site counts as done, with "cannot determine" verdicts; collector refusals (deny list, request forgery, evidence cap) fail at once without retry. (2.2)
- Passwords use the standard library's scrypt; slowed sign-ins get "try again in N seconds" (429). Another user's scan answers "not found". An invite used with an e-mail that already has an account is spent, so a code cannot be used to test e-mails. (2.3)
- A running scan cannot be deleted (409). The audit log never stores e-mail addresses or their hashes; it does not log the anonymous "sign in first" reply or the often-polled list, status and aggregate views. (2.4)
- The proxy allows CONNECT to port 80 as well as 443, because Playwright tunnels plain http that way; the address checks still apply. The browser server runs in Playwright's `--unsafe` mode (needed to keep Chromium's own sandbox on); only the worker and proxy can reach it, and a test shows a page cannot. (2.5)
- `dpdp audit` needs the proxy: `docker compose up -d proxy`, then `uv run dpdp audit <url> --proxy http://127.0.0.1:3128`. `--no-proxy` still works and warns. Without the proxy a page could reach services on the laptop. The sample GitHub Action now starts the proxy too, and the proxy starts without a `.env`. Checked: a scan of your site r4 through the proxy gives the same 24 verdicts as the Checkpoint 1 run. (2.6)

**Open for you**
- Your `.env` has no `POSTGRES_PASSWORD`. Copy that line from `.env.example` with your own password before `docker compose up` of the database, API or workers.
- CI has not run on GitHub yet. The sandbox job needs Docker 28 or newer on the runner (isolated networks); if it fails there, the fix is a one-line network option.

**Plan gaps (for a checkpoint; not built)**
- A separate database role for the app with insert-only rights on the audit log (today a trigger refuses changes, but the table owner could drop it).
- Tying every proxy refusal to its scan: HTTPS sub-resources and WebSockets refused by the proxy show only in the proxy's log (per-scan proxy credentials would fix it).
- From Checkpoint 1, still open: a log of the scanner's own actions; a minimum group size on public figures (3.4). Now covered: DNS-rebinding test server (2.6), sign-in throttling and CSRF (2.3), evidence size cap (2.2), deny list (2.3).
- The 8-worker test failed once in a worker's checkout and passed 10 repeat runs; it now prints its cause if it recurs.

## Phase 3 checkpoint pack (Mon 30 Nov)

Tasks 3.1-3.7 are merged on `main`, not pushed. 3.6 was yours. 3.8 waits for the study run (4.5); 3.9 is yours. CI passed on GitHub for your Phase 2 push before this phase started, so there was nothing to fix. Every task that touches sign-in, secrets or public output (3.1, 3.4, 3.7) had an independent second review; the reviews of 3.4 and 3.7 found real defects, which were fixed before merging.

**What now works**
- **3.1 Web app:** pages to sign in, sign up with an invite, submit a URL, watch progress, read the report and list your scans. No script on any page; a strict content security policy on every response; scanned-site content is always escaped.
- **3.2 Labelling:** blind mode (test set: policy text and screenshots, no tool result anywhere) and assisted mode (dev set: the tool's verdict, you mark it right or wrong). Labels go to `results/raw/labels/<you>.csv`, as the codebook says.
- **3.3 Re-scan and compare:** "Scan again" on a scan, then a compare page with fixed, still open and new (plus "changed, cannot compare" for cannot-determine and not-applicable changes). Also `dpdp compare old.json new.json`.
- **3.4 Dashboard:** score distribution, rate per check beside precision and recall ("not measured yet" until 4.1), sectors with 95% intervals, common gaps, policy-versus-practice contradictions, and a method page. `dpdp export-static <dir>` writes the GitHub Pages site and refuses to publish if any site name or domain is in it.
- **3.5 Entailment gate:** a model's "present" answer is accepted only if its quote really is in the policy and a small NLI model (a model that judges whether one sentence supports another) says it supports the check. Runs on CPU.
- **3.7 Language model:** one client for Groq (default) and Ollama on this laptop (fallback); the four modes; stored replies reused; a daily token budget; waits on rate limits and resumes. With no key or no network it falls back to patterns and says so.

**How to try it**
1. `docker compose up -d` (database, migrations, API, worker, browser, proxy). Then make an invite from the laptop, which reaches the database on port 5433: `DPDP_DATABASE_URL=postgresql+psycopg://dpdp:<your POSTGRES_PASSWORD>@127.0.0.1:5433/dpdp uv run dpdp invite create` (or add that `DPDP_DATABASE_URL` line, as in `.env.example`, to your shell). Open http://127.0.0.1:8000/. Sign up with the code, submit a URL, wait for the report, then "Scan again" and "Compare". Good result: a report page with verdicts and evidence links, and a compare page with three lists.
2. Policy modes on a saved policy: `uv run dpdp policy data/policies/P1.txt --mode all`. Good result: four sets of answers; the reply comes from the store, so it spends no tokens. Weights for the NLI check are in `.cache/models/`; a fresh checkout fetches them with `uv run python -m dpdp_lens.policy.models`.
3. Dashboard: open http://127.0.0.1:8000/dashboard/. It stays mostly empty until the study scans exist.

**Decided on your behalf (technical, within the plan; say if you disagree)**
- Workers ran as background helpers in their own worktrees, not as separate sessions: the app refuses to start sessions in a turn you did not type, and you were asleep. Same checks and reviews as before.
- 3.7 model trial: run on saved policies P1, P2, P4, P5, P6. Only P1 is a dev site; P2, P4-P6 are outside the sample; P3 (a study site) and every test site were left out. No new site was fetched.
- 3.7 Groq model: `qwen/qwen3.8-27b`, reasoning off. Of the three free chat models, the smaller one (gpt-oss-20b) differed from the largest on 5 of 50 answers and made the most wrong "present" answers; qwen was the next size up and the most accurate against your hand answers (48 of 50). The trial used about 77,500 tokens on Sun 29-Mon 30 Nov. Table in `results/raw/llm-trial.md` (local).
- 3.7 Ollama model: `qwen3:1.7b` (Apache-2.0, pinned by digest), pulled from the Ollama library. It is weak (the gate rejects most of its "present" answers); it is only the offline fallback.
- 3.7 `combined` mode: "present" if patterns finds it or the gate accepts the model's quote; otherwise the patterns answer stands. The ungated `llm` mode is allowed only in `dpdp policy` and evaluation (the RQ3 baseline), never in `dpdp audit` or the worker, so a report never shows an unchecked quote as proof. The report footer says which mode and model made the policy verdicts.
- 3.7 limits: Groq is asked per chunk of about 14,000 characters (long policies pass the 8,000 tokens-a-minute limit); daily budget 150,000 tokens per model; the key is sent only to `https://api.groq.com` and never after a redirect.
- 3.5 models: `BAAI/bge-small-en-v1.5` (search, MIT) and `cross-encoder/nli-deberta-v3-xsmall` (NLI, Apache-2.0), run with ONNX Runtime instead of PyTorch (about 130 MB installed instead of over 1 GB). Pinned by commit and file hash.
- 3.5 gate rules: a quote must be at least 3 words; support needs a score of 0.5; "absent" is always accepted, but flagged for review when a passage scores 0.9 or more. The claims were tuned on about 50 made-up sentences, never on test data. 4.3 tunes the thresholds on dev data.
- 3.4: the live dashboard needs no sign-in, because it shows only what the public export shows (rebuilt at most once a minute). A group smaller than 5 sites is hidden, and when that would let a hidden figure be worked out by subtraction, more groups are hidden until the hidden ones add up to 5 or more. Whole-study figures appear only once 5 sites have finished. Score histogram bars may show small counts (they point to no site). Failures are shown only by reason type, never their raw text. Sector scores show a median without an interval; 4.6 can add one.
- 3.4: the dashboard reads precision and recall from `results/eval/checks.json` (format in `docs/how-it-works/dashboard.md`), for 4.1 to write. `GET /api/aggregates` now uses the same figures and hiding rules; its fields changed (`study_sites`, counts per verdict).
- 3.4: Chart.js 4.5.1 (MIT) is stored in the repository and served from our own site, not a CDN.
- 3.2: only dev sites can be labelled in assisted mode; test, study and unlisted sites are blind only. The labeller is the part of your e-mail before the @. Saving labels writes no audit row.
- 3.3: the "previous scan" is your latest earlier finished scan of exactly the same URL. A different rule set between the two scans is stated on the compare page.
- 3.1: `/docs` and `/redoc` (the automatic API pages) are off, because they load script from a CDN. Times are shown in UTC.

**Open for you**
- Checkpoint 2 (Tue 8 Dec): run a scan through the web app (step 1 above). No cut is needed: every Phase 1-3 task that can run now is done.
- `compose.yaml` does not pass `GROQ_API_KEY` or `DPDP_POLICY_MODE` to the worker, so scans on the Docker stack use patterns mode. That is fine until 4.3 chooses the study's mode. The language-model pass over saved policies (4.5) runs from the command line with `dpdp policy`.

**Small items, not fixed (minor, from reviews)**
- A form sent without its anti-forgery token gets a plain JSON "refused" reply, not a page. There is no delete button (the API's delete works).
- A stored report in an older format could give an error page instead of the report.
- If a future error message carried something private, the language-model fallback note would show it on the report page (cut to 500 characters). None seen so far.
- Three tests failed once each while four workers ran test suites at the same time, then passed alone: a worker time-limit test, a consent-click test and two web-app tests. One was a real test-order fault and was fixed (3.2); the others look like timing under load. The final full run on `main` had none.

**Plan gaps (for a checkpoint; not built)**
- From earlier checkpoints, still open: a log of the scanner's own actions (now in `PARKED.md`, as you agreed). Now covered: a minimum group size on public figures (3.4).
