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

### Plan gaps found (tasks cannot be added before a checkpoint)
From `docs/threat-model.md`: DNS-rebinding test server; sign-in throttling (2.3); CSRF tokens and cookie flags (3.1); evidence size cap per scan; a log of the scanner's own actions (2.4 lists user actions only); a deny list for sites that ask us not to scan; a minimum group size on public figures (3.4). The hostile fake sites were folded into 1.2.

### Your notes on the real-site reports
