# DPDP-Lens Masterplan

Version 1.3 · Sun 29 Nov 2026 · status: **approved by you on Sun 29 Nov 2026**. Since approval, sections 2, 4 and 7 were corrected from the Phase 0 research; the scope and the tasks did not change.

This is the one plan from today to the final day. Work through the tasks in order and tick them off.
The scope is locked in section 3. New ideas go into `PARKED.md`, not into this file.

Owners used below: **You** (Sanjey), **Team** (the other three members), **Claude** (a worker session, with the suggested model and effort).

---

## Where things stand

Updated Mon 30 Nov 2026 by the Phase 3 orchestrator. The orchestrator chat keeps this block current (see `ORCHESTRATOR.md`).

- **On `main`, not pushed:** all of Phase 0 except 0.6 (You), all of Phase 1 and Phase 2, and Phase 3 tasks 3.1-3.7 (3.6 done by you). 1,377 tests pass locally (about 9 minutes; the sandbox and database tests need Docker); ruff clean. CI passed on GitHub for the Phase 2 push (Sun 29 Nov).
- **What works:** everything from Phase 2, plus: web pages on `uv run dpdp serve` (sign-in, invite sign-up, submit a URL, progress, report, my scans, scan again and compare, labelling in blind and assisted mode); a public study dashboard and method page at `/dashboard/` and `dpdp export-static <dir>` for GitHub Pages (no site names, no group under 5 sites); policy checks in four modes (`patterns`, `llm`, `llm+entail`, `combined`) with Groq `qwen/qwen3.8-27b` pinned, Ollama `qwen3:1.7b` as offline fallback, an entailment gate on CPU, stored replies and a daily token budget. Notes in `docs/how-it-works/` (web-app, dashboard, labelling, rescan-compare, entailment-gate, llm-modes).
- **Phase 3 checkpoint pack** (decisions made on your behalf, open items, plan gaps): `docs/checkpoints.md`, section "Phase 3 checkpoint pack".
- **Checkpoint 1 (Thu 3 Dec) is ready.** Items, decisions and plan gaps are in `docs/checkpoints.md`.
- **Built and merged, unticked until your check at Checkpoint 1:** 0.7 site list, 1.2 answer table, 1.3 real-site evidence, 1.7 policy spot-check, 1.8 codebook test.
- **Kept out of git (local only):** `data/sites.csv`, `data/sampling/`, `data/policies/`, `data/deny-list.txt`, `evidence/`, `results/raw/` (labels, model replies, the model trial), `.cache/models/` (NLI and embedding weights; fetch with `uv run python -m dpdp_lens.policy.models`), `.env`.
- **Next:** Checkpoint 2 (Tue 8 Dec, You). Phase 4 from 4.1 in a new orchestrator chat. 3.8 starts only once 4.5 is under way; 3.9 is yours.
- **Waiting on you:** 0.6; Checkpoint 1; Checkpoint 2; 3.9 APKs by Mon 14 Dec.
- **Worker branches:** all merged (`task-3-*`, `worktree-agent-*`). Leftover branches and agent worktrees under `.claude/worktrees/` can be deleted once you have pushed.

---

## 1. What we are building

A tool that takes a website address, watches what the site really does, reads its privacy policy, and checks both against India's DPDP Act and Rules. It returns a readiness score, what the site already does well, what to fix, and proof for every line. We then run it on about 150 Indian sites (plus a few Android apps) and show the overall picture on a dashboard.

**The final demo is "done" when it shows these six things:**

1. Type a URL and get a report in a few minutes: score, "doing well", "to fix", and proof for each finding (a screenshot, a captured network request, or a quoted policy passage).
2. A dashboard over about 150 sites: which obligations are missed most, how sectors compare. Aggregate only, no site names.
3. An accuracy table against hand labels: precision and recall per check, fused evidence against single sources, and the language model with and without the entailment check.
4. A live security moment: the tool refuses to scan an internal address, and the refusal appears in the audit log.
5. A public link: the aggregate dashboard always online, and the live scanner behind sign-in.
6. A public repository, a threat model and a report whose numbers all come from scripts.

---

## 2. What already exists, and what this project can honestly claim

From the survey in `docs/literature.md` (task 0.3, done 29 Nov). Each source there is tagged with how much of it was read.

| Existing work | What it does |
|---|---|
| ZTrust DPDPA Readiness Scanner | The closest tool. Captures cookies and requests before and after a simulated consent action, checks whether required policy language is present, maps findings to sections, and reads APK permissions and SDKs. Its own method page says the policy checks test whether language is "present", not whether it is correct. No accuracy figures, no published rule files or code. The free tier gives a score and grade; the full report is by quote. |
| Captain Compliance cookie scanner | Paid. Runs six consent phases including "reject all" and names each tracker. Not specific to India. |
| ComplyZero | Paid Indian suite with a free homepage cookie scanner. Also ran the largest Indian study: 6,000+ sites, cookies on first page load only, no validation, sampling not stated. |
| APLiance (arXiv 2604.10832, preprint, Apr 2026) | Research tool. Checks policy text only against DPDP sections 1 to 7 with a hosted language model. Reports accuracy 0.95 on 25 policies; who labelled them is not described. Claims to be the first DPDP compliance checker. |
| ASCI (top 50 sites), PwC (100 organisations) | Industry snapshots. Methods not stated. |
| Research under GDPR and US law | Banner against behaviour (Matte et al. 2020; Bouhoula et al. 2024, with precision and recall per check on 500 hand-labelled sites). Policy against app or site behaviour (PoliCheck, MAPS, 3PDroid, Libert 2018). |
| Peer-reviewed, validated measurement of Indian sites against DPDP | None found. The search did not cover IEEE Xplore or the ACM library in depth. |

**What DPDP-Lens must not claim:** that it is the first DPDP scanner or checker; that combining runtime, policy and app evidence is new; that it is the largest study; that no other tool publishes accuracy; or that its accuracy matches published results from large models.

**What it can claim, if it delivers it:**

| # | Claim | Why it stands |
|---|---|---|
| 1 | Open, versioned rule files that quote the official text, plus a published list of what a machine cannot check | No tool read publishes its rule files. |
| 2 | Precision and recall per check against blind hand labels, on a documented Indian sample | Standard in peer-reviewed GDPR work; not on any DPDP vendor page read. |
| 3 | The policy's claim and the observed behaviour shown side by side | A known research technique, applied to DPDP. The closest DPDP tool checks presence only. |
| 4 | A measured answer to whether combining evidence sources beats one source on the same checks (RQ2) | No such comparison was found in the sources read. |
| 5 | The measured effect of an entailment check on wrong "present" verdicts (RQ3) | Builds on Silva et al.; not done for DPDP. |
| 6 | Proof or silence: evidence behind every line, and "cannot determine" instead of a guess | Not seen stated as a rule elsewhere. |
| 7 | Public method, sample, failures and limits, independent of any vendor | The largest Indian study was run by a company that sells the fix. |

**For a small business, the practical difference** is a full evidence-backed report that is free and open, where the closest tool gives a score for free and the full report by quote.

These stay in the product as useful features, but are not claims of being first: fixes that name the exact tracker or form field, re-scan and compare, the build-failing command, and a published list of Indian tracking services.

**Where it will not win, and we do not try:** scale (thousands of sites), a consent-management product, or legal sign-off.

Every task must protect these five quality bars:

| # | Quality bar | What it means in practice |
|---|---|---|
| Q1 | Open, versioned rule set | Every rule quotes the legal text it comes from and has a version. We also publish the list of obligations a machine cannot check. |
| Q2 | Measured accuracy | Precision and recall against hand labels made blind to the tool's output. No accuracy claim without a measurement. |
| Q3 | Fused evidence | Runtime, policy and (for apps) static evidence combined, including "the policy says X but the site does Y". |
| Q4 | Proof or silence | Every verdict links to evidence. If the tool cannot tell, it says "cannot determine". It never guesses. |
| Q5 | Reproducible and honest | Pinned versions, a documented site sample, failures reported, limitations written down. Not legal advice, never "certified". |

---

## 3. Scope lock

The scope matches the 7-page proposal your mentor already has, so the lock is final when you approve this plan.

**In (core)**

- Website audit: runtime behaviour, consent banner, forms, privacy-policy text.
- Versioned rule engine, score, per-site report with specific fixes.
- Re-scan and compare. A command-line mode that can fail a build.
- Job queue with parallel workers, API, sign-in, per-user data isolation, daily scan limit, audit log.
- Sandboxed browser with request-forgery protection, security tests.
- Dashboard, plus a static aggregate export that is always online.
- The live scanner online behind sign-in.
- Policy analysis in four modes: patterns, language model, language model with an entailment check, and combined.
- Evaluation scripts, the 150-site study, the report, a study guide.

**In, but capped (Android add-on)**

- Static only: permissions and tracker libraries read from APK files, checked against the policy. Five or more apps. Two build tasks (3.8, 4.7). It does not grow.
- Second priority. Nothing Android is built until the website study run (4.5) is under way.

**Not planned** (the proposal's stretch goals; they stay in `PARKED.md`)

- Running Android apps in an emulator. Policies not in English (reported as "cannot determine").

**Never**

- Logging in to sites, creating accounts on them, typing into or submitting their forms. Evading bot detection. Anything paid in the product. An open scanner with no sign-in and no daily limit. A public list of named sites.

**Cut order if we are behind on Tue 8 Dec** (cut from the top, stop as soon as we are back on track):

1. Android goes down to permissions only.
2. The cloud server is dropped; the live scanner runs from this laptop.
3. Re-scan and compare is dropped.
4. Dashboard filters are dropped; fixed charts only.
5. The `combined` policy mode is dropped; the other three modes stay.

The four research questions, the security controls and the evaluation scripts are never dropped. A cut can shrink the sample behind a question, and the report then says so.

**Change rule.** Tasks may be reworded when we learn something. Tasks are not added. Anything new goes into `PARKED.md`. The plan itself can only change at the three checkpoints (Thu 3 Dec, Tue 8 Dec, and after the test evaluation).

---

## 4. Fixed dates

| Date | What |
|---|---|
| Sun 29 Nov 2026 | Today. Plan approved, repository connected. |
| Mon 30 Nov | Your last internship day. Evening work only. |
| Tue 1 – Mon 7 Dec | Holiday week. Full-time build. |
| Thu 3 Dec | Checkpoint 1. |
| Tue 8 Dec | Checkpoint 2 and the cut review. |
| Thu 17 Dec | Checkpoint 3. All Claude work is scheduled to finish here. |
| Fri 18 – Sat 19 Dec | Two spare days. Sat 19 Dec is your guess for the end of the Max plan. |
| 20 Dec – about 17 Jan 2027 | Human phase: blind labelling, mentor review, final evaluation, learning the code. |
| about 18 Jan – final day | Rehearsal and viva preparation. |
| February 2027, roughly | Final day. Not announced. |

Phase dates are the latest finish. A task may start as soon as everything under "needs" is done, so phases overlap.

Law timeline, confirmed from the Gazette in task 0.4 (`docs/obligations-part1.md`): the Rules and the commencement notification are in the Gazette dated 13 Nov 2025. The e-Gazette copies were uploaded on 14 Nov, which is why sources differ by a day, and the text does not settle which of the two is the legal date of publication. On the 13 Nov reading, the Consent Manager provisions took effect on 13 Nov 2026 and the main obligations (notice, consent, security, breach, children, rights) take effect on 13 May 2027. Two later instruments exist: a corrigendum of Dec 2025, and a Removal of Difficulties Order of Oct 2026 that adjusts the wording of s.9(1). So today we measure **readiness**, not violations. The report and dashboard must say that.

---

## 5. Decisions already made

These are my calls unless marked. Say so now if you disagree; after approval they stay fixed.

| Topic | Options looked at | Pick | Why |
|---|---|---|---|
| Build order | (a) one thin slice end to end, then widen; (b) layer by layer; (c) notebook prototype, then rewrite | (a) | Something runnable from day 3, and problems show up early. |
| Rule format | (a) YAML rules + small Python evaluator; (b) OPA/Rego; (c) plain Python functions | (a) | The brief already asks for "a small versioned schema". One language to learn and explain. (b) is the industry tool but adds a second language; (c) is not policy-as-code. |
| Policy analysis | (a) patterns + small NLI model + optional language model with entailment gate; (b) language model only; (c) train a classifier | (a) | No DPDP training data exists and we must not train on the test set. (a) also gives the ablation the research questions need. |
| Language model (yours) | (a) Groq's free plan; (b) a small model run locally with Ollama; (c) none | **(a), with (b) as a drop-in fallback** | Your choice. Fast, good models, and it works on a deployed site where a local model would not fit. One client talks to both, so switching is a settings change. See the limits below. |
| Database and queue | (a) Postgres for both; (b) SQLite; (c) Redis + Celery | (a) | One service does storage and a safe multi-worker queue. Already installed here. |
| Browser isolation | (a) browser in its own container that can reach only an egress proxy, driven remotely by the worker; (b) browser and worker in one container | (a) | The part that touches untrusted pages holds no passwords and has no route to the database. |
| Dashboard | (a) server-rendered pages + one chart library; (b) React app; (c) Streamlit | (a) | Python only, no second toolchain, easiest to understand before the viva. |
| Where it runs | (a) static dashboard on GitHub Pages, always on; live scanner on a free cloud server if you can get one, otherwise this laptop behind a free tunnel; (b) small free app hosts | (a) | The same Docker Compose stack runs in both places, so nothing is built twice. Small free app hosts have too little memory for a browser and go to sleep. |
| Repository | public from the first commit (you created it public) | public | The site list, evidence, raw results, APKs and keys are never committed (rule 8.9). |
| Dev labels | (a) blind, by the Team; (b) assisted, by you | (b) | The Team is on holiday. Dev labels only tune the tool and are never reported as accuracy, so seeing the tool's answer is acceptable. Test labels stay blind. |
| APK source | (a) pulled from your own phones; (b) third-party APK sites; (c) academic dataset | (a) | Clean and simple. |
| Android (yours) | web first with small add-on; web only; equal | **web first, small add-on** | Your choice. |
| Crawler identity | honest user agent naming the project; never evade blocks | honest | Required by the responsible-scanning rules. A blocked site is a recorded result. |
| Language | Python 3.12 everywhere, managed with `uv` | | One language for four people. |

**Groq's free limits, as its documentation lists them today:** 30 requests a minute, 1,000 requests a day, 8,000 tokens a minute and 200,000 tokens a day, per model. Your account's limits page shows the exact figures. Three consequences are built into the plan:

- At roughly 5,000 tokens per policy, that is about 40 policies a day. The language-model pass over the 150 study sites therefore runs as a background job over about four days, and resumes where it stopped.
- Free-plan models change. Two models that were free earlier now show as enterprise-only. So every reply is stored with the model name, and the fallback is tested.
- A live scan uses one or two requests, so the limit does not affect the demo. When the limit is reached the tool falls back to patterns mode and says so.

---

## 6. How it fits together

```
URL ─► API (FastAPI) ─► jobs table (Postgres) ─► worker(s): hold the database connection
                                                   │ drive the browser remotely
                                                   ▼
                                   browser container: no secrets, no database route,
                                   internet only through an egress proxy that refuses
                                   private and internal addresses
                                                   ▼
                        collectors: runtime · consent · forms · policy text · (APK)
                                                   ▼
                              facts (typed JSON) + evidence files
                                                   ▼
                     rule engine (versioned YAML rules) ─► verdicts + score
                                                   ▼
                    report page · dashboard · static public export
```

**Free tools only.** Playwright (browser), FastAPI, PostgreSQL, Docker Compose, Jinja templates, one open chart library, scikit-learn and small Hugging Face models on CPU, Groq's free plan with Ollama as fallback, androguard (APK reading), Squid (egress proxy), pytest, ruff, pip-audit, gitleaks, GitHub (repository, Actions, Pages), a free tunnel or an always-free cloud server. Open data lists: a tracker list, Exodus Privacy tracker signatures, known consent-banner rules, a top-sites list.

Two notes. Some data lists are licensed for non-commercial use, which suits an academic project but must be stated in the README. Each licence and each free limit is checked when the dependency is added; that check is part of the task's "done when".

This machine: 22 cores, 30 GB RAM, no GPU, Docker, Ollama and Postgres already installed. Enough for everything above.

---

## 7. What gets checked (catalogue v0)

Section and rule numbers are from memory and secondary sources. Tasks 0.4 and 0.5 confirm each against the official text and may reword checks. The **evidence each check needs does not change**, so the build scope is stable.

Class **A** = decided from facts the tool observes directly. Class **B** = depends on reading meaning from text, or on a judgement call, so the tool reports an indicator.

| ID | Check | Legal basis (to confirm) | Evidence | Class |
|---|---|---|---|---|
| N1 | Privacy notice exists and is reachable from the home page | Act s.5; Rule 3 | site structure + page text | A |
| N2 | Notice lists the personal data collected | s.5(1); Rule 3 | policy | B |
| N3 | Notice states the purposes | s.5(1); Rule 3 | policy | B |
| N4 | Notice explains how to withdraw consent | s.5(1), s.6(4) | policy | B |
| N5 | Notice explains how to use rights (access, correction, erasure, nomination) | s.11–14; Rule 14 | policy | B |
| N6 | Notice says how to complain to the Data Protection Board | s.5(1) | policy | A |
| N7 | Notice offered in an Indian language as well as English | s.5(3), s.6(3) | site structure | B |
| N8 | Contact for data questions is published | s.8(9); Rule 9 | policy + site pages | B |
| N9 | Grievance mechanism and response time are published | s.8(10), s.13; Rule 14 | policy | B |
| C1 | No tracker requests or tracking cookies before any consent action | s.4, s.6(1) | runtime | A (indicator) |
| C2 | A consent mechanism exists when trackers are present | s.6 | runtime | A |
| C3 | Refusing is as easy as accepting (reject on the first layer) | s.6(1), s.6(4) | runtime | B |
| C4 | Refusal is respected (no trackers after "reject") | s.6 | runtime | A |
| C5 | No pre-ticked consent boxes on forms | s.6(1) | page | A |
| C6 | Forms that ask for personal data show a notice or policy link there | s.5 | page | B |
| K1 | Notice covers children's data and parental consent | s.9; Rule 10 | policy | B |
| K2 | No advertising trackers on child-directed sites (sites tagged by hand) | s.9(3) | runtime | B |
| R1 | Notice gives a retention period or erasure rule | s.8(7); Rule 8 | policy | B |
| B1 | Notice commits to telling users about breaches (readiness signal; publishing this is not itself required) | s.8(6); Rule 7 | policy | B |
| S1 | Transport security signals: HTTPS enforced, forms post over HTTPS, HSTS | s.8(5); Rule 6 | runtime | A (signal) |
| X1 | Policy and practice agree on tracking and sharing | fusion | policy + runtime | B |
| X2 | Data asked for in forms is listed in the notice | fusion | policy + page | B |
| X3 | App permissions and tracker libraries are disclosed in the notice | fusion | policy + APK | B |

C1 is an indicator because DPDP is not a cookie law. What matters legally is whether a tracker processes personal data, and that needs a person's judgement.

**Result of the legal reading so far (task 0.4).** No section number above was wrong. Of the fourteen notice, consent and children checks, four are stated in the text (N2, N3, N4, N6) and ten are our reading of it. Three changes follow, and task 0.5 writes them into catalogue v0.1:

- Every check carries its basis, "stated in the law" or "our reading", in the report and on the dashboard.
- C3 as worded has no basis in the Act or Rules; "reject on the first layer" comes from European guidance. The scored check becomes "withdrawing consent is about as easy as giving it" (s.6(4), Rule 3(c)(i)). Reject-on-the-first-layer is still reported, as an unscored indicator.
- K1 and C6 are worded as indicators. The Act does not require a notice to mention children, and a form may rest on s.7(a) instead of consent.

**Not machine-checkable** (published as a list with reasons, as part of research question 1): whether data collected is really necessary, legitimate-use claims, data accuracy, contracts with processors, internal security controls and logs, whether breaches are actually reported in time, whether data is actually erased, duties of Significant Data Fiduciaries, whether parental consent really works, cross-border transfer limits.

**How results are worded.** Every result is a machine finding for a person to review. Internally a verdict is pass, fail, not applicable or cannot determine. In the report a Class B fail reads "likely gap, check by hand". In the study, each check's rate is shown beside its measured precision and recall from the test set, so a reader can see how far to trust it.

**Score** = weighted share of the applicable, determinable checks that pass, shown beside coverage (how many checks could be decided). Weights live in the rule set and are published.

### How each research question is measured

| Question | Measurement |
|---|---|
| RQ1: which obligations can be written as checkable rules | The catalogue with its classes and the not-checkable list, plus precision and recall per check on the test set. The bar for "precise enough" is agreed with the mentor before the test evaluation (my suggested default: precision of 0.8 or more). |
| RQ2: does fusing evidence beat one source | Measured on the checks where two sources bear on the same question: N1, N8, X1, X2, and X3 for apps. Labellers answer the question. The tool answers three ways: each source alone, then both. We compare accuracy and coverage. The rule engine can run with any evidence source switched off. |
| RQ3: how much does the entailment check help | On the policy checks (N2–N6, N9, K1, R1, B1): the `llm` mode against the `llm+entail` mode, counting wrong "present" verdicts, with `patterns` and `combined` alongside. |
| RQ4: which obligations are missed most, by sector | The 150-site study. |

"Fused" in this plan always means combining evidence sources (RQ2). The policy mode that joins patterns with the checked language-model output is called `combined`.

---

## 8. Rules that apply to every build task

1. **Tests first, on our own fake sites.** We build a small set of fake websites with known answers (one fires a tracker before consent, one ignores "reject", one has no banner, one tries to inject script into the report). Collectors and rules are tested against these, so tests are repeatable and hit no real site.
2. **Responsible scanning is enforced in code:** robots.txt is obeyed; at most 8 pages per site; at least 3 seconds between page loads on one site; a 5-minute limit per site; the collector never types into a field and never submits a form, and its only clicks are on consent-banner buttons and ordinary links; no login is attempted; every page fetch goes through the one collector, so nothing skips these limits; only what a verdict needs is stored (cookie names and flags, never values); public outputs contain no site names, and a test proves it.
3. **Dev and test labels stay apart.** The pipeline is tuned only on the dev sites. The 50 test sites are labelled blind and used once, after the freeze.
4. **The freeze covers the whole pipeline:** rules, collectors, tracker and signature lists, model name and prompts. After it, a change is allowed only if a re-run on saved evidence gives identical verdicts. A change that alters any verdict is version 1.1 and is reported separately.
5. **Each task leaves a short "how it works" note** in `docs/how-it-works/<module>.md`. Your college expects you to explain everything, so the learning material grows as we build.
6. **No number is typed by hand.** Tables and figures in the findings, the report and the security status are generated from result files.
7. **One worker session per task, on its own branch.** Its diff and test result are checked before the box is ticked. The orchestrator merges checked work into `main` itself. Nothing is pushed; you push at checkpoints. Commits carry your identity only.
8. **Library and service use is checked against current documentation** before code is written against it.
9. **The repository is public.** The site list, evidence, raw results, APKs and `.env` are never committed, and CI fails if they are.
10. **Hosted model:** only public policy text is sent to it. No evidence, no cookies, no personal data. The key lives in `.env`. Every reply is stored with the model name, so results can be reproduced if the model changes or disappears.

---

## 9. Tasks

At most 4 workers at once. A task can start when everything under "needs" is done.

### Phase 0 — Foundations (Sun 29 – Mon 30 Nov)

- [x] **0.1 Approve this masterplan** · You · done Sun 29 Nov
  Read sections 2, 3, 4, 5 and 12. Reply "approved" or list changes.
- [x] **0.2 Repository bootstrap** · Claude (sonnet · medium) · done and checked locally Sun 29 Nov; the CI run on GitHub happens at the first push
  The folder is already connected to `github.com/Sanjey2005/DPDP-Lens` with a first commit. Add: `masterplan.md`; `CLAUDE.md` from the project brief plus commands and the section 8 rules; README with the not-legal-advice line; MIT licence; `uv` project on Python 3.12; ruff; pytest; GitHub Actions CI; `PARKED.md`; `.gitignore` and the CI check for rule 8.9. The two proposal PDFs stay out of the public repository unless you say to add them.
  **Done when:** `uv run pytest` and `uv run ruff check` pass locally and in CI, and a test commit of a forbidden file is rejected by CI.
- [x] **0.3 Literature and prior-art check** · Claude (opus · high, read-only) · done and checked Sun 29 Nov
  `docs/literature.md`, with a feature table of existing DPDP scanners, ending with one page on what is and is not new here.
  **Done when:** it covers five areas (existing DPDP scanners; Indian readiness studies; banner-versus-behaviour measurement under GDPR; app-versus-policy consistency; language-model policy analysis, including the four papers in the brief). Each area has at least three sources read beyond the search result, or says none were found. Every entry has a link and a tag: read in full, abstract only, or search result only.
- [x] **0.4 Legal reading, part 1** · Claude (opus · xhigh, read-only) · done and checked Sun 29 Nov
  From the official Act and Rules text: commencement dates, and the clauses behind the notice, consent and children checks (N, C, K).
  **Done when:** each of those checks has a verbatim quote with source and page; the dates table names its source; anything not found in the official text is marked unverified.
- [x] **0.5 Legal reading, part 2, and catalogue v0.1** · Claude (opus · high, read-only) · needs 0.4
  The same for retention, breach, security and rights (R, B, S, and N5, N8, N9), the not-checkable list with reasons, and the assembled `docs/obligations.md`.
  **Done when:** every check in section 7 has a quote and source, or is marked unverified.
- [ ] **0.6 Mentor update and a law reviewer** · You · not blocking
  Send the mentor sections 1 to 3. Ask whether anyone can review our reading of the law (`docs/obligations.md`).
- [ ] **0.7 Site sample** · Claude (sonnet · high) drafts, You confirm
  `data/sites.csv` (kept out of git): 150 sites, 10 sectors × 15, with domain, name, sector and a child-directed flag. The selection method goes in `docs/sampling.md`. Flags 10 dev sites and 50 test sites, chosen at random within sector with a fixed seed.
  **Done when:** the file validates (unique domains, sector counts) and you have read and agreed the list.
- [x] **0.8 Threat model and responsible-scanning policy** · Claude (opus · high)
  `docs/threat-model.md`: untrusted pages, request forgery, hostile page content reaching the dashboard, queue abuse, data isolation, evidence store, audit-log tampering, and abuse of the public instance. Each threat gets a control and the ID of a test to be written later.
  **Done when:** every threat row has a control and a planned test ID.

### Phase 1 — Website auditor core (Mon 30 Nov – Thu 3 Dec)

- [x] **1.1 Facts contract, rule schema, rule engine** · Claude (opus · high)
  The typed "facts" that collectors produce; the YAML rule schema (ID, version, legal reference and quote, class, evidence needed, condition, weight, fix text); a loader that validates rules; an evaluator giving the four verdicts with evidence links; the option to switch any evidence source off; the `report.json` shape. Three rules encoded end to end on made-up facts.
  **Done when:** schema tests and one known-answer test per rule pass, including a run with a source switched off.
- [ ] **1.2 Fake-site set with an answer table** · Claude (sonnet · high) · needs 1.1
  The fake sites from rule 8.1, each with a written list of the correct verdict for every check.
  **Done when:** the sites serve locally in a test, and you have read and agreed the answer table. The answers are fixed here, before any rule is written.
- [ ] **1.3 Runtime collector** · Claude (opus · high) · needs 1.2
  A Playwright collector: fresh browser profile per visit; records requests, cookie names and flags, a screenshot; enforces rule 8.2. Command: `dpdp collect <url>`.
  **Done when:** tests pass on every fake site; a robots.txt "disallow" and the page limit are each obeyed in a test; you run it on 3 real sites and the evidence folder looks right.
- [x] **1.4 Tracker identification** · Claude (sonnet · high) · needs 1.3
  A pinned copy of an open tracker list plus `data/trackers_india.yaml` for Indian services the list misses. Classifies third-party requests by owner and category.
  **Done when:** tests pass on 30 known domains; an unknown third party is reported as "unclassified", never as a tracker.
- [x] **1.5 Consent flow** · Claude (opus · high) · needs 1.3
  Banner detection (known banner products plus a general heuristic) and the three-visit method: no action, reject, accept. Produces the facts for C1–C4, with a screenshot of the banner.
  **Done when:** all fake-site consent cases pass, including "reject ignored" and "no banner".
- [x] **1.6 Page discovery, forms, transport signals** · Claude (sonnet · high) · needs 1.3
  Finds the privacy policy, sign-up, login and contact pages, and saves the policy page text. Inspects forms without touching them: which personal-data fields, pre-ticked boxes, a notice or policy link nearby. HTTPS, HSTS and cookie flags.
  **Done when:** fake-site tests pass for N1, N7, N8, C5, C6, S1.
- [ ] **1.7 Policy text analysis, patterns mode** · Claude (opus · high) · needs 1.1
  Works only on saved text and contains no network code. Cleans the text, splits it into passages with positions, detects language (not English gives "cannot determine"), and matches each policy check with patterns. Each hit keeps the quoted passage.
  **Done when:** tests on 5 saved real policies cover both "present" and "absent" cases; every "present" carries a quote that exists in the text; you have spot-checked the expected answers.
- [ ] **1.8 Labelling codebook** · Claude (sonnet · high) · needs 0.5
  `docs/labelling-codebook.md`: for each check and each RQ2 question, exactly how a person decides yes, no or unclear, with examples.
  **Done when:** you can decide every check for one site from the codebook alone, without asking a question.
- [x] **1.9 Rules for the single-source checks** · Claude (opus · high) · needs 0.5, 1.4, 1.5, 1.6, 1.7
  The N, C, K, R, B and S checks as rules, each with its legal quote. Fix text names the exact tracker, page or form field taken from the evidence.
  **Done when:** verdicts on every fake site match the 1.2 answer table.
- [x] **1.10 Fusion rules, scoring, end-to-end audit, build mode** · Claude (opus · high) · needs 1.9
  X1 and X2, the weights, the score, and `dpdp audit <url>` writing `report.json`. An option makes the command exit with an error when a serious gap is found, with a sample GitHub Action that uses it.
  **Done when:** full reports for all fake sites match the answer table; every verdict has evidence or is "cannot determine"; the exit code is tested on a passing and a failing fake site.
- [x] **1.11 Per-site report page** · Claude (sonnet · high) · needs 1.1 to start, 1.10 to finish
  HTML report: score with coverage, doing well, to fix in priority order, evidence viewer, pipeline version, scan date, the section 7 wording, and the readiness-not-violation and not-legal-advice lines. Prints cleanly to PDF from the browser.
  **Done when:** it renders for every fake site, and the script-injection fake site cannot run script in it.
- [ ] **Checkpoint 1** · You · Thu 3 Dec
  Run `dpdp audit` on 3 real sites you pick. Read the reports. Write what looks wrong in `docs/checkpoints.md`.

### Phase 2 — Platform and security (Fri 4 – Sat 5 Dec)

- [x] **2.1 Database schema and migrations** · Claude (opus · high) · needs 1.1
  Users, scans, pages, evidence, verdicts, jobs, audit log. Evidence files on disk, referenced by hash.
  **Done when:** migrations run up and down cleanly in a test.
- [x] **2.2 Job queue and workers** · Claude (opus · high) · needs 2.1
  Jobs claimed safely by many workers, retries with back-off, per-site rate limit, time limits, failures stored with a reason. `docker compose up --scale worker=N`.
  **Done when:** a test with 8 workers shows no job taken twice, and a killed worker's job is picked up again. A scan whose stored evidence passes a fixed size cap is stopped and marked failed with that reason, shown by a test.
- [x] **2.3 API, sign-in, per-user isolation, scan limit** · Claude (opus · high) · needs 2.1
  Submit a scan, check status, fetch a report, fetch aggregates. Hashed passwords. Sign-up needs an invite code. Each user has a daily scan limit. Every query is limited to the owner. Aggregates are built only from the study data set, never from other users' private scans.
  **Done when:** tests show user B cannot read or list user A's scans, reports or evidence files; the aggregates contain nothing from a private scan; a user over the limit is refused. Also: repeated failed sign-ins for one account or address are slowed and then refused for a while; every state-changing request needs an anti-forgery (CSRF) token and a test shows a forged request is refused; a site on the deny list (`data/deny-list.txt`, kept out of git, for sites that ask not to be scanned) is refused at the API and again in the collector.
- [x] **2.4 Audit log** · Claude (opus · high) · needs 2.3
  Every action (sign-in, scan submitted, report viewed, refusal, purge) written to an append-only log.
  **Done when:** a test for each action finds its audit row, and an attempt to change or delete a row fails.
- [x] **2.5 Browser sandbox and egress proxy** · Claude (opus · xhigh) · needs 2.2
  The browser runs in its own container: not root, no extra privileges, read-only file system, memory and CPU limits, WebRTC off. Its only network path is the egress proxy, which refuses private, loopback, link-local and cloud-metadata addresses. The worker drives it remotely.
  **Done when:** tests run from inside the browser container show that a direct connection to a public address, to the database and to the API each fail, and that a normal public page still loads through the proxy.
- [x] **2.6 Request-forgery tests and URL validation** · Claude (opus · high) · needs 2.3, 2.4, 2.5
  URLs are validated at the API and again on every redirect.
  **Done when:** each of these is blocked and appears in the audit log: localhost, 169.254.169.254, an internal service name, IPv6 loopback and mapped forms, a redirect to a private address, a hostname that resolves to a private address, a WebSocket to a private address. DNS rebinding is covered by a local test DNS server that answers with a public address first and a private one second; the second connection is blocked.

### Phase 3 — Web app, model path, Android (Sun 6 – Tue 8 Dec)

- [x] **3.1 Web app pages** · Claude (opus · high) · needs 2.3, 1.11
  Sign-in, submit a URL, scan progress, report page, my scans. Content from scanned sites is always escaped, and a content security policy is set.
  **Done when:** a full scan can be started and read in the browser, and the script-injection test still passes.
- [x] **3.2 Labelling page** · Claude (sonnet · high) · needs 3.1, 1.8
  Two modes. Blind: shows the saved policy text and screenshots with no verdicts, for the test set. Assisted: shows the tool's verdict and evidence, and you mark it right or wrong, for the dev set. Saves labels to a CSV.
  **Done when:** one site can be labelled in each mode, and a test finds no verdict anywhere in blind mode.
- [x] **3.3 Re-scan and compare** · Claude (sonnet · high) · needs 3.1
  Scan a site again and see what is fixed, still open, or new.
  **Done when:** a test with two versions of a fake site shows the right three lists.
- [x] **3.4 Analytics dashboard, method page, static export** · Claude (opus · high) · needs 2.3
  Readiness distribution, rate per check beside its measured precision and recall, sector comparison with confidence intervals, most common gaps, policy-versus-practice contradictions. A method page: sample, failures, limits. `dpdp export-static` writes a site for GitHub Pages.
  **Done when:** it renders from seeded data, and a test finds no domain (including `www.` and subdomain forms) and no site name from `sites.csv` in the export. The same test runs again on the real export in 4.6, 4.7 and 5.1. No public figure is shown for a group of fewer than 5 sites; a test with a group of 4 shows it suppressed.
- [x] **3.5 Retrieval, NLI check and entailment gate** · Claude (opus · high) · needs 1.7
  Passage retrieval with a small embedding model and a small NLI model, both on CPU. The gate accepts a claim only if its quote exists in the text and supports the claim.
  **Done when:** tests reject an invented quote, reject a real quote that does not support the claim, and cover "absent" cases.
- [x] **3.6 Groq key** · You · due Sun 6 Dec (done: one key in `.env` as `GROQ_API_KEY`)
  Create a free Groq account and an API key, and put the key in `.env`. I cannot create accounts or handle keys for you. One key from one account: Groq's policy forbids getting past its limits by registering several accounts, so the tool does not rotate keys. One key is enough for this plan.
- [x] **3.7 Language model and the four modes** · Claude (opus · high) · needs 3.5, 3.6
  One client that talks to Groq by default and to local Ollama as fallback. The model answers present or absent with a verbatim quote. Modes: `patterns`, `llm`, `llm+entail`, `combined`. Replies are stored and reused. A daily token budget; the pass over saved policy text can stop and resume. The model is chosen from the free-plan models by a trial on 5 dev policies, then pinned. Pick the smallest model whose answers on those 5 policies match the best model's; a bigger model is used only if the trial shows it is needed.
  **Done when:** all four modes run on 5 dev policies; with no key or no network the tool falls back to patterns and says so; a test with a fake server shows it pausing at the rate limit and resuming; a stored reply is reused without a new call; the same run works against Ollama.
- [ ] **3.8 Android static module** · Claude (sonnet · high) · needs 1.1 · starts only once 4.5 is under way
  `dpdp audit-apk <file>`: permissions, tracker libraries from a pinned signature list, facts for X3.
  **Done when:** tests pass on 2 open-source APKs with known permissions and trackers.
- [ ] **3.9 Collect APKs** · You, Team welcome · due Mon 14 Dec
  Five or more, pulled from your own phones, for apps that match sites in the sample. Kept out of git.
- [ ] **Checkpoint 2 and cut review** · You · Tue 8 Dec
  Run a scan through the web app. If any Phase 1–3 task is still open, apply the cut order in section 3.

### Phase 4 — Tune, freeze, run the study (Wed 9 – Wed 16 Dec)

- [ ] **4.1 Evaluation scripts** · Claude (opus · high) · needs 1.1 · can start Sat 5 Dec
  `dpdp eval`: precision, recall and coverage per check with confidence intervals; agreement between two labellers; the RQ2 comparison (each source alone against fused); the RQ3 comparison (the four policy modes). Writes result files and figures.
  **Done when:** a tiny hand-worked label set gives exactly the expected numbers.
- [ ] **4.2 Assisted labelling of the 10 dev sites** · You, Team welcome · needs 1.10, 3.2 · Wed 9 – Thu 10 Dec
  About 15 minutes a site in assisted mode. These labels tune the tool and are never reported as accuracy.
- [ ] **4.3 Dev-set tuning and pipeline freeze v1.0** · Claude (opus · high) with You · needs 3.7, 4.1, 4.2 · Fri 11 Dec
  Go through every dev-set disagreement: fix it, or write it down as a limit. Choose the policy mode the study will report, from the dev results. Then tag pipeline v1.0 and save the verdict snapshot that rule 8.4 compares against.
  **Done when:** each disagreement has a decision in `docs/error-analysis.md`, the tag exists, and the snapshot test passes.
- [ ] **4.4 Controlled scalability run** · Claude (sonnet · medium) · needs 2.2
  The same set of jobs against the fake sites with 1, 2, 4 and 8 workers: pages per hour, failure rate, retry rate. No real site is touched.
  **Done when:** a result file and a chart exist for the four worker counts.
- [ ] **4.5 Study run** · Claude (sonnet · medium) with You · needs 4.3 · starts only on your go · from Sat 12 Dec
  Scan the 150 sites in random order with one fixed worker count, then one retry pass. Every failure keeps its reason (robots, blocked, timeout). Then the language-model pass runs in the background within the free daily limit, about four days.
  **Done when:** a summary file lists scanned, skipped and failed counts with reasons, and the language-model pass reports itself complete.
- [ ] **4.6 Readiness analysis** · Claude (opus · high) · needs 4.5 · Wed 16 Dec
  Most-missed checks, sector comparison with intervals, contradictions, score distribution, a check that the ranking does not flip when weights change, and the same figures with the dev sites left out. `docs/findings.md` built from result files.
  **Done when:** every number in the findings traces to a result file, and the no-site-names test passes on the real export.
- [ ] **4.7 Android run** · Claude (sonnet · medium) · needs 3.8, 3.9
  Run the module on the collected APKs and add an app section to the dashboard.
  **Done when:** app results appear in the dashboard, aggregate only, and the no-site-names test passes again.
- [ ] **4.8 Security tests complete, with a generated status report** · Claude (opus · high) · needs 2.6, 3.1
  A test for every threat-model row. `make security-report` builds the status table from the test run.
  **Done when:** the generated table shows a passing test on every row, and leftover risks are written into the threat model. Includes an opus security review of the report page (it shows content copied from scanned sites) before Phase 5 puts it online; its findings are fixed or written down.
  Also done when (added at the Phase 2 checkpoint, agreed by you on Mon 30 Nov): the app uses a separate database account that can only add rows to the audit log; and every refusal the proxy makes is linked to its scan.
- [ ] **4.9 Supply-chain and data checks** · Claude (opus · high)
  Dependency audit, secret scan, a check that stored evidence holds no cookie values or personal data, and `dpdp purge` for old evidence.
  **Done when:** all four run from one command and pass; purge is covered by a test and writes an audit row.

### Phase 5 — Put it online (Mon 14 – Tue 15 Dec)

- [ ] **5.1 Public dashboard** · Claude (sonnet · high) · needs 3.4
  A CI job publishes the static export to GitHub Pages: aggregate dashboard, method page, and sample reports made from the fake sites only. It republishes when results change.
  **Done when:** the public link loads on a phone, and the no-site-names test ran inside the publishing job.
- [ ] **5.2 Try for a free cloud server** · You · by Mon 14 Dec
  Sign up for an always-free virtual machine (for example Oracle Cloud's free tier; it may ask for a card to confirm identity, and its limits must be checked on the day). I cannot sign up or enter card details. If it does not work out, skip this; 5.3 uses the laptop.
- [ ] **5.3 Live scanner online** · Claude (opus · high) · needs 4.8
  The same Docker Compose stack on the free server, or on this laptop behind a free tunnel. HTTPS, sign-in with invite code, daily scan limit, secrets only in the environment.
  **Done when:** a scan works from a phone on mobile data; the request-forgery tests pass against the online instance; a user over the daily limit is refused and logged.

### Phase 6 — Handover pack (Wed 16 – Thu 17 Dec)

Everything you need once Claude is not available. Listed in priority order.

- [ ] **6.1 Study guide** · Claude (opus · high)
  `docs/study-guide.md`: the system in reading order, each module's what, why and how to explain it, each decision with its trade-off, 40 likely viva questions with answers, 6 hands-on exercises (add a rule, add a tracker, break a security test and watch it fail).
  **Done when:** you finish exercise 1 using only the guide.
- [ ] **6.2 Runbook and one-command targets** · Claude (sonnet · high)
  `make setup`, `test`, `demo`, `scan-study`, `scan-test`, `eval`, `security-report`, `export-static`. `docs/runbook.md` covers the final evaluation step by step and common faults.
  **Done when:** each target works from a clean clone. The scan targets are checked against the fake sites, not real ones.
- [ ] **6.3 Report, part 1** · Claude (opus · high) · needs 0.3, 0.5 · can start Fri 4 Dec
  Introduction, related work, comparison with existing tools, method, rule set.
  **Done when:** it builds, and every citation matches an entry in `docs/literature.md`.
- [ ] **6.4 Report, part 2** · Claude (opus · high) · needs 4.6, 4.8
  System, security, evaluation, findings, limits, ethics, and a short note on AI assistance like the one in the proposal. Tables pulled from result files. Test-set numbers are marked pending.
  **Done when:** it builds, and no number is typed by hand.
- [ ] **6.5 Final review and tag v1.0.0** · Claude (opus · high)
  Whole-repository review, then a clean-clone run of setup, tests and demo. The verdict snapshot must be unchanged.
  **Done when:** the clean-clone run passes and the tag exists.
- [ ] **6.6 Demo script, slide outline, final README** · Claude (sonnet · medium)
  **Done when:** someone else can run the demo by following the script.
- [ ] **6.7 Clean clone on another laptop** · You
- [ ] **Checkpoint 3** · You · Thu 17 Dec
  Everything in Phases 0–6 ticked, or its cut written down. Fri 18 and Sat 19 Dec are spare.

### Phase 7 — Human phase (20 Dec – about 17 Jan). No Claude needed.

- [ ] **7.1 Label the 50 test sites and the apps, blind** · Team
  In the labelling page's blind mode. Two people label at least 15 of the sites, to measure agreement. Label X3 for each collected app. Run `make scan-test` in the same week so the sites have not changed. My rough estimate is 30 to 45 person-hours in total. If the Team cannot, you label 30 alone and the report says so.
- [ ] **7.2 Mentor and legal review of the rule set** · Team
  Requested changes go into a v1.1 list. Pipeline v1.0 is not edited before 7.4. Agree the "precise enough" bar for RQ1 here, before anyone sees test results.
- [ ] **7.3 Side-by-side with existing scanners** · You
  Put 5 dev sites through one or two free existing scanners by hand, where their terms allow, and record what each reports beside ours. This goes in the report's comparison section.
- [ ] **7.4 Final evaluation** · You
  `make eval`. The numbers are whatever they are; the report fills in from the result files. Poor results are reported as findings, with causes. A crash may be fixed only under rule 8.4.
- [ ] **7.5 Usefulness review** · Team
  Mentors read 5 reports and answer a short form on clarity of evidence and fixes.
- [ ] **7.6 Learn the system** · everyone
  Work through the study guide and its exercises.
- [ ] **7.7 Finish the report** · Team

### Phase 8 — Final preparation (about 18 Jan – final day)

- [ ] **8.1 Rehearse the demo three times**, with an offline fallback (a recorded run and a pre-scanned site) · Team
- [ ] **8.2 Mock viva** from the study-guide questions · Team
- [ ] **8.3 Optional freshness re-scan**, one command, only if the Team agrees to replace the December data · You
- [ ] **8.4 Submit** report, slides and repository link · Team

**If the final day turns out to be much earlier:** Phases 0–6 do not change. Phase 7 shrinks to its minimum: 7.1 with 30 sites, 7.4, 7.6 and 7.7.

---

## 10. Where each capstone requirement is covered

| Requirement | Tasks |
|---|---|
| Theory and research | 0.3, 0.4, 0.5, 1.1, 6.3 |
| Data analysis | 0.7, 4.1, 4.5, 4.6, 3.4 |
| Software development | Phases 1–3 and 5, 6.2, 6.5 |
| Cybersecurity, privacy, responsible technology | 0.8, 2.3–2.6, 4.8, 4.9, 5.3, rules in section 8 |
| Research questions 1–4 | Table in section 7; scripts in 4.1; final numbers in 7.4 |
| Scalability measurement | 4.4, 4.5 |
| Mentor review of reports | 7.5 |

---

## 11. Risks and what we do about them

| Risk | Response |
|---|---|
| Nobody labels the test set | This is the one job only people can do, and without it there are no accuracy numbers. The labelling page makes it point-and-click, it is scheduled after the holidays, and the fallback is you labelling 30 sites. |
| Many sites block automated browsers or disallow crawling | We do not work around it. "Blocked" and "robots" are recorded results. 150 sites are sampled so that 100 or more complete. |
| Few Indian sites show a consent banner (prior reports suggest under 10%) | Expected. Then C1 and C2 fail widely and the policy, form and fusion checks carry the more interesting findings. C3 and C4 will have small samples and the report says so. |
| We misread the law | Verbatim quotes in every rule, an outside reviewer (0.6, 7.2), and wording that says "indicator" and "check by hand". |
| Groq's free plan changes, or the pinned model is withdrawn | Replies are stored, the model name is recorded, and the same code runs against local Ollama. If the model changes before the January test run, the report says which model was used. |
| The free cloud server cannot be obtained | The live scanner runs from this laptop behind a free tunnel. The public dashboard is unaffected. |
| Claude usage limits run out mid-week | Tasks are in priority order; mechanical tasks go to the cheaper model; the cut order is agreed in advance; rule 8.5 keeps learning notes current. |
| A fast build leaves code nobody can explain | Tests on fake sites, three checkpoints where you run things yourself, a note per module, the study guide, and four weeks of Phase 7 to learn it. |
| Test results are poor after Claude is gone | Dev-set tuning gives early warning. The team can fix and re-evaluate on fresh sites as v1.1, or report the limit. |
| A site changes between scan and labelling | Policy checks are labelled on the saved text. Runtime checks are labelled in the same week as `make scan-test`. |
| Only 10 dev sites, labelled with the tool's answer in view | Stated in the limits. The reported accuracy comes only from the blind test set. |

---

## 12. To confirm

Each has a default in the plan, so none of these blocks approval.

1. The final day is in February. Default: yes.
2. The Max plan ends Sat 19 Dec. Default: yes; all Claude work is scheduled to end Thu 17 Dec.
3. Whether you are willing to try signing up for a free cloud server (5.2). Default: laptop and tunnel.
4. Whether the two proposal PDFs go into the public repository. Default: no.
5. Whether the repository stays public from now. Default: yes, with rule 8.9.

---

## Sources

- Groq's rule on multiple accounts, search summary only: [Groq AI policy](https://console.groq.com/docs/legal/ai-policy).
- Read in full on 29 Nov 2026: [Groq rate limits](https://console.groq.com/docs/rate-limits) and [Groq models](https://console.groq.com/docs/models) (through a documentation index), [Captain Compliance DPDP page](https://captaincompliance.com/solutions/dpdp/), [ComplyZero study press release, via The Tribune](https://www.tribuneindia.com/news/business/96-of-indian-websites-collect-user-data-without-consent-reveals-largest-dpdp-compliance-study/).
- Search summaries only:
  - DPDP Rules timeline: [PIB note](https://static.pib.gov.in/WriteReadData/specificdocs/documents/2025/nov/doc20251117695301.pdf), [AZB & Partners via Mondaq](https://webiis10.mondaq.com/india/data-protection/1706878/indias-digital-personal-data-protection-act-phased-rollout-and-key-compliance-milestones), [SCC Online](https://www.scconline.com/blog/post/2025/12/26/digital-personal-data-protection-rules-2025-key-highlights/)
  - Readiness reports: [ASCI white paper, via ThePrint](https://theprint.in/india/only-3-of-indias-50-most-visited-sites-comply-with-user-consent-rules-finds-asci-white-paper/2466963), [PwC report, via The Hans India](https://www.thehansindia.com/technology/tech-news/just-9-of-indian-organisations-obtain-clear-data-consent-from-users-report-827502)
  - User survey: [Privacy perspectives of Indian internet users in light of DPDPA (arXiv 2508.17962)](https://arxiv.org/abs/2508.17962)
  - [ZTrust DPDPA Readiness Scanner](https://ztrust-dpdp-scanner.onrender.com/) (page did not load)

Project documents: `DPDP-Lens Project Proposal and Value of the Problem.pdf`, `DPDP-Lens My Project in Simple Terms.pdf`, and the project brief pasted on 29 Nov 2026.
