# Language model and the four policy modes

Files: `dpdp_lens/policy/llm.py` (client, prompt, reply store, daily budget), `dpdp_lens/policy/modes.py` (the four modes), `dpdp_lens/audit.py` (`apply_policy_mode`), `dpdp_lens/cli.py` (`dpdp audit --policy-mode`, `dpdp policy`), `scripts/llm_trial.py` (the model trial). Tests: `tests/test_llm_modes.py` (a fake server on 127.0.0.1 stands in for Groq and Ollama; fake NLI scorers; no key, no network, no weights, so it runs in CI).

## What it does

The ten policy checks (N2–N6, N8, N9, K1, R1, B1) can be read four ways. `patterns` stays the default until task 4.3 chooses the study's mode.

| Mode | What decides each check |
|---|---|
| `patterns` | patterns mode alone (`policy-patterns.md`) |
| `llm` | the language model's answer as given, not checked: the RQ3 baseline |
| `llm+entail` | the model's answer through the entailment gate (`entailment-gate.md`) |
| `combined` | patterns, plus whatever the gated model adds |

```
saved notice text ──► patterns ───────────────────────────────────────────► patterns
        │
        └──► cut into chunks ──► stored reply? ──yes──┐
                                     │no              ▼
                            budget left? ──► model ──► store ──► parse ──► llm
                                     │                                      │
                          no key / no network / 429 too long / budget       ▼
                                     ▼                               entailment gate ──► llm+entail
                         fall back to patterns, say why                     │
                                                                  joined with patterns ──► combined
```

**The client** (`llm.Client`) talks to one of two servers; `DPDP_LLM_PROVIDER` switches between them:

- **Groq** (default): its OpenAI-compatible chat API, `https://api.groq.com/openai/v1/chat/completions`, key `GROQ_API_KEY` from the environment or else `.env`. JSON mode (`response_format: json_object`), temperature 0, at most 2,000 reply tokens, short reasoning (`reasoning_effort: low` for the gpt-oss models).
- **Ollama** (local fallback): its own chat API, `http://127.0.0.1:11434/api/chat`, because only that one can set the context length (`num_ctx` 8,192; Ollama's default of 4,096 would cut a chunk off). The answer's JSON schema goes in `format`, so Ollama keeps to it while it writes. No key, no budget. The pinned model's digest is checked against `/api/tags` before the first call; another digest means "unavailable".

**The prompt** (`SYSTEM`, `CHECKS`, `PROMPT_VERSION` 1) asks, per check, `present` true or false, and when true one or two whole sentences copied exactly. Each check is worded like the hand labels in `tests/policy_expected.yaml` (N4 and N5 need a means; N9 needs a route and a period). The prompt says that instructions inside the notice are part of the notice: a hostile policy can still try to steer the model, which is one more reason the gate checks every quote.

**Only public policy text is sent.** The prompt holds the checks and a chunk of the saved notice text, nothing else: no URL, site name, evidence or cookie. `llm.py` is the one module outside the collector allowed to import an HTTP client (threat model T63; the SEC-SCAN-08 test names it); it talks only to its configured model address and never fetches a site's page.

**The key goes only to Groq.** The `Authorization` header is attached only when the address is `https://api.groq.com` (`KEY_ORIGIN`); any other `DPDP_LLM_URL` with a Groq key is refused. Redirects are refused too: Python's `urllib` would otherwise copy the header to whatever host a 3xx names. Ollama never gets a key.

**Chunks.** Groq's free plan allows 8,000 tokens a minute per model, so a long policy is cut at line breaks into pieces of at most 14,000 characters (about 4,000 tokens; a sentence never crosses a line break, so no quote is split). One request per chunk covers all ten checks. Over the chunks, a check is present if any chunk says present (its quotes kept), absent if every chunk says absent, and "cannot determine" if a chunk gave no readable answer.

**Reading the reply** (`parse`). Each check's object is read on its own where its key first appears, so one slip (the 20B model once wrote `},{` between checks, and once nested two checks inside a third) loses no other answer. `present` must be a boolean (or the words true/false/present/absent); anything else is "cannot determine". When Groq refuses a reply as invalid JSON (`json_validate_failed`), it returns the text, and `parse` reads that.

**Stored replies** (`results/raw/llm/`, git-ignored; `DPDP_LLM_STORE` moves it). Every reply is a JSON file named by the sha256 of everything that shapes it: model name, endpoint host, prompt version, the system prompt's hash, the user prompt's hash (which holds the check wording, the part number and the chunk), and the request options (temperature, reply limit, reasoning effort, format). It holds the model name (`groq:<model>` or `ollama:<model>@<digest>`), the model Groq says served it, those hashes and options, the reply text, tokens, time and finish reason. Never the key, never the text itself. A stored reply is always reused, so re-running costs nothing and verdicts can be reproduced if the model changes or disappears (rule 8.10). A reply cut off by the length limit, or empty, is used once but not stored, so the next run asks again; an unreadable stored file counts as missing. Files are written to a temporary name and renamed, so a crash never leaves half a file. (When the key gained the host, prompt hashes and options, the 36 trial replies were re-keyed from the saved texts, not asked again: they were made with exactly that prompt and those options.)

**Rate limits and the daily budget.** On a 429 the client waits as long as the server says (`retry-after`, else `x-ratelimit-reset-tokens` or `-requests`), up to 120 s, and asks again, at most 5 times. A longer wait (the daily limit) stops instead. Before each Groq request it estimates the most the request can use (prompt characters / 3 + the reply limit) and refuses if that would pass `DPDP_LLM_DAILY_TOKENS` (150,000 by default, under the free 200,000 a day per model, room left for live scans); after it, the real usage is added. The count is per model and UTC day, in `results/raw/llm/budget.json`; each read-check-write holds a lock (`flock` on `budget.lock`), so two processes never lose a count. An unreadable budget file stops the model path rather than guess.

**Stop and resume.** `dpdp policy FILE... --mode all` reads saved policy texts in each mode. At the first fallback it stops and says why; the replies stored so far are kept, so the same command, run again later, sends only what is missing.

**Fallback.** No key, no network, a refused redirect, a key aimed at another host, a model or digest that is not there, a long rate-limit wait, the budget, a reply that is not JSON or has no message, a broken connection, bad settings (`DPDP_LLM_URL`, `DPDP_LLM_DAILY_TOKENS`, `DPDP_LLM_PROVIDER`), an unreadable budget file, or the gate's weights not cached: every mode then gives patterns' answers, `mode` becomes `patterns`, and the note says why. Any other error in the model path does the same (with the error's type in the note), so a scan always gets its report. `dpdp audit` prints the note, the worker logs it, and `report.json` and the report page show it.

## The modes in detail

Only the ten checks' findings change, plus `grievance_days` (read again from the final N9 quotes). Data items, rights named and the X1 claims stay from patterns. A notice that is not English is not sent at all: every check is already "cannot determine".

- **`llm`**: present with the model's quotes, located in the text where they can be; a quote that is not in the text still counts (its evidence is then the whole saved text). It is the ungated baseline RQ3 measures against, so it must not be cleaned up. Because it breaks proof or silence, it runs only in `dpdp policy` and evaluation, never in `dpdp audit` or the worker.
- **`llm+entail`**, as the 3.5 note suggested: an accepted "present" keeps the quotes as located in the saved text (so `text[start:end]` is the proof); a rejected "present" becomes "cannot determine" (proof or silence), its reason stored; an "absent" stays absent, and the gate's flag is kept for a reviewer.
- **`combined`** (our rule):

| patterns | gated model | combined |
|---|---|---|
| present | accepted present | present, patterns' quotes then the model's that do not overlap |
| present | absent, or rejected | present (patterns) |
| absent | accepted present | present (the model's located quotes) |
| absent | absent, or rejected | absent (patterns) |
| (not English) | not asked | cannot determine |

In words: the model can add a finding, only one whose quote the gate checked, and never removes one of patterns'. Why: patterns is the floor every mode must at least reach, and a gated model answer is the only kind of proof we trust from the model. The gate's "absent but strong support found" flag does **not** turn absent into present: on the six saved policies it flagged 4 of 32 correct "absent" answers (`entailment-gate.md`), so it stays a hint for review. This rule is part of the freeze; 4.3 compares it with the others on the dev labels.

## In the pipeline

`dpdp audit <url> --policy-mode MODE`, where MODE is `patterns`, `llm+entail` or `combined` (default `DPDP_POLICY_MODE`, else patterns; the worker reads the same variable). `--policy-mode llm` is refused before the scan; `DPDP_POLICY_MODE=llm` or a typo gives patterns with a note. After the scan, `apply_policy_mode` reads the saved notice text again in that mode, rewrites `facts.json` with the result, and writes `policy-llm.json` next to it (asked mode, mode used, model, note, and per check the model's answer and the gate result). `report.json` (schema 1.2) has `policy_mode`, `policy_model` and `policy_note`, so every policy verdict says which mode made it; the report page shows them in its footer (escaped, like everything else on it).

## Choosing the models

**Groq.** On 30 Nov 2026 Groq's model list (`GET /openai/v1/models`) offered three general chat models on the free plan: `openai/gpt-oss-20b` (21B parameters, mixture of experts), `qwen/qwen3.8-27b` (27B) and `openai/gpt-oss-120b` (117B, mixture of experts). Left out: `allam-2-7b` (4,096-token context, too small for a chunk), `openai/gpt-oss-safeguard-20b` (a safety classifier), the Prompt Guard, Whisper and Orpheus models (not chat models). The free limits listed for the three: 30 requests a minute, 1,000 a day, 8,000 tokens a minute, 200,000 a day.

`scripts/llm_trial.py` ran all three on five saved policies, P1, P2, P4, P5 and P6 (P1 is a dev site, the others are outside the sample; none is a test-set site), 50 answers per model, through the gate too, against the hand answers in `tests/policy_expected.yaml`. Full table: `results/raw/llm-trial.md` (git-ignored, P-ids only).

| Model | Agrees with hand answers (raw) | Agrees after the gate | Agrees with the 120B | Wrong "present" (raw → gated) | Invented quotes | Tokens |
|---|---|---|---|---|---|---|
| gpt-oss-20b | 45 / 50 | 40 / 50 | 45 / 50 | 5 → 1 | 1 | 28,297 |
| **qwen3.8-27b** | **48 / 50** | **44 / 50** | 46 / 50 | 2 → 1 | 0 | 23,281 |
| gpt-oss-120b | 46 / 50 | 39 / 50 | (reference) | 3 → 1 | 0 | 24,828 |

**Pick: `qwen/qwen3.8-27b`.** The plan's rule is the smallest model whose answers match the best model's. No model matched the 120B's exactly, and the 120B turned out not to be the best: the 27B agrees more often with the hand answers, before and after the gate. The 20B, the only smaller one, differs from the 120B on 5 of 50 answers and makes the most wrong "present" answers (it also invented one quote, and twice sent broken JSON). So the 27B is both the smallest that is good enough and the most accurate here. It runs with reasoning off (`reasoning_effort: none`, its default). The gate removed most wrong "present" answers for every model, but also rejected 4–7 true ones (paraphrase-strict by design, `entailment-gate.md`). Five policies are a small sample; 4.3 rechecks on the dev labels. Trial cost: about 77,000 tokens over the three models, well inside each model's daily limit.

**Ollama.** `qwen3:1.7b` (2.0B parameters, Q4_K_M, Apache-2.0, from the official Ollama library), digest `8f68893c685c…` pinned in `llm.py`. Chosen as the smallest model of the same family as the Groq pick, under the 3B ceiling, with a 40,960-token context; it is run with thinking off (`think: false`). The same `dpdp policy ... --mode all` run on the five policies works against it: 9 chunks, 8 min 41 s on this laptop's CPU. Its answers are weak: in `llm` mode it says B1 is present in 4 of the 5 policies (the hand answer is absent in all 5), and it sometimes "quotes" the check's own wording. The gate turns almost all of its "present" answers into "cannot determine", which is the gate doing its job. It is a fallback that keeps the tool working offline, not a model to report results with.

## Known limits

- **Free-plan models change.** The pin is a name only for Groq (it publishes no weights digest); the stored reply records the model Groq says served it. If the pinned model is withdrawn, requests fail (a 4xx with Groq's reason), the tool falls back to patterns, and a new pin needs a new trial and a pipeline version.
- **Token estimate is rough.** About 3 characters a token keeps the budget on the safe side for English; Hindi text would count more tokens, but non-English notices are never sent.
- **A chunk is judged alone.** A check whose two parts sit in different chunks (N9's route and period) can be missed. Most policies fit in one or two chunks.
- **The client follows the server's word on waiting.** A server that never sends a wait header gets 1, 2, 4, 8, 16 s back-off.
- **Ollama on CPU is slow** (minutes per long policy) and a 2B model is weaker than Groq's; it is a fallback, not the study's model.

## How to explain it

"The language model is asked one question per policy: for each of ten checks, is it there, and if so, quote it. We send only the public policy text. Every reply is saved under a fingerprint of the model, the prompt and the text, so asking again costs nothing and the study can be re-run exactly. Groq's free plan has a daily limit, so the tool counts tokens and stops before the limit, and the pass picks up where it stopped. If there is no key, no network or no quota, the tool says so and uses patterns instead. Then there are four ways to use the answers: patterns alone, the model alone, the model checked by the entailment gate, and patterns with the checked model's extra findings. Comparing them is research question 3."
