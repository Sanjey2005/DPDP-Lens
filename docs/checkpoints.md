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
