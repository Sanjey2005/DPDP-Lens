# Retrieval, NLI check and entailment gate

Files: `dpdp_lens/policy/entail.py` (claims, quote matching, retrieval, the gate), `dpdp_lens/policy/models.py` (the two pinned models, download, ONNX runtime). Tests: `tests/test_entail_gate.py` (fake scorers, no weights, runs in CI), `tests/test_entail_models.py` (the real models; skipped unless the weights are cached).

## What it does

In the `llm` mode (task 3.7) a language model answers each policy check (N2–N6, N8, N9, K1, R1, B1) with "present" plus verbatim quotes, or "absent". Language models sometimes invent quotes, or quote a real sentence that does not say what they claim. The gate checks every answer against the saved policy text before `llm+entail` uses it. RQ3 counts how many wrong "present" verdicts this removes.

```
model answer ──► present? ──yes──► every quote in the text? ──no──► rejected: quote_not_in_text
                    │                         │yes
                    │                         ▼
                    │              NLI: quotes entail a claim? ──no──► rejected: not_supported
                    │                         │yes
                    │                         ▼
                    │                    accepted: supported
                    │no
                    ▼
     retrieve top 5 passages ──► NLI on each ──► best ≥ 0.9? ──► accepted, flagged: absent_support_found
                                                     │no
                                                     ▼
                                     accepted: absent_no_support_found
```

1. **Quote in the text** (`locate`). Both the text and the quote are normalised the same way: every run of whitespace (spaces, tabs, line breaks, non-breaking spaces) becomes one space, and curly quote marks (‘ ’ ‚ ‛ ′ ʼ and “ ” „ ‟ ″) become straight ones. Nothing else: case, words, punctuation and dashes must match. The quote's position is mapped back to the saved text, so `text[start:end]` is the proof, word for word, as in patterns mode. A quote of fewer than 3 words is refused ("withdraw consent" is in every policy and proves nothing). One invented quote rejects the whole answer: a model that invents one quote is not trusted for the rest. Invented quotes are rejected before any model runs.
2. **Does the quote say it** (NLI, natural language inference). A small model reads two sentences, a premise and a hypothesis, and gives the probability that the premise entails the hypothesis. The premise is the quote; the hypotheses are the check's claims in `CLAIMS`, for example N4: "Users can withdraw their consent." Each quote is scored alone and all quotes together in text order (N9 may need a grievance route in one sentence and a period in another); the best score counts. The answer is accepted when it reaches `ENTAIL_MIN` = 0.5.
3. **Absent answers.** The gate cannot prove that something is missing, so "absent" is always accepted. But retrieval looks for the 5 passages closest to the check's claims (`retrieve`, embedding similarity), and the NLI model scores each. When one reaches `FLAG_MIN` = 0.9, the answer is flagged and the passages come back, so a reviewer or the `combined` mode can look at them.
4. **Not English or empty**: the models only read English, so the gate refuses to judge (`not_english`), as patterns mode does.

The result (`GateResult`, `to_dict()` for storage) holds the check, the answer, `accepted`, `flagged`, a `reason` from `REASONS`, the best entailment score, the located quotes or retrieved passages with their offsets and scores, and the gate version. Suggested use in 3.7: an accepted "present" becomes present with the located quotes; a rejected "present" becomes "cannot determine" (proof or silence), with the reason stored; an "absent" stays absent and its flag is shown for review.

## The models

| Role | Model | Licence | Size | Why |
|---|---|---|---|---|
| Retrieval | `BAAI/bge-small-en-v1.5` | MIT | 133 MB ONNX | 33M parameters, 384-number vectors, strong on retrieval benchmarks for its size; its repository ships an ONNX file. |
| NLI | `cross-encoder/nli-deberta-v3-xsmall` | Apache-2.0 | 284 MB ONNX | 71M parameters; its model card gives 91.6% on SNLI and 87.8% on MNLI mismatched, the same as the `small` model at half the size. Labels: contradiction, entailment, neutral (read from its `config.json`). |

Both are pinned in `models.py` and nowhere else: repository, full commit hash, licence, and the sha256 of every file used. The ONNX hashes are the ones the Hugging Face hub publishes; the small JSON files were hashed on first download.

**Runtime: ONNX Runtime, not PyTorch.** The models run as ONNX files with `onnxruntime` (CPU) and `tokenizers` (the fast tokenizer, Rust). PyTorch plus `transformers` would be well over 1 GB to install and a slower start; these four packages take about 130 MB installed. The repositories ship official ONNX exports, so nothing is converted by us. No pickle files are ever loaded.

**Weights are not in git.** `uv run python -m dpdp_lens.policy.models` downloads the pinned files (about 410 MB) from the Hugging Face hub into `.cache/models/` (git-ignored; `DPDP_MODEL_DIR` moves it), without any account token, and checks each sha256. Loading never uses the network (`local_files_only`), so a scan cannot start a download. CI never downloads: the real-model tests skip when the cache is empty.

New dependencies: `onnxruntime` (MIT), `tokenizers` (Apache-2.0), `huggingface-hub` (Apache-2.0, already pulled in by `tokenizers`), `numpy` (BSD-3-Clause).

## How the claims were chosen

An NLI model compares two statements about the world, so the claims are written the way a policy sentence would say it ("Users can withdraw their consent."), not as a description of a document ("The notice explains how to withdraw consent."). They were tuned on about 50 made-up sentences, a supporting and a non-supporting kind per check (for example, "We do not collect your name or email address" must not support N2; "Data Breach Notification" as a heading must not support B1). Never on the test set. Changing a claim or a threshold changes verdicts: bump `GATE_VERSION`. The claims, thresholds and model pins are part of the freeze.

**One local run, for orientation only** (30 Nov 2026, not a result): the gate was fed patterns mode's own answers on the six saved real policies (`docs/policy-patterns-expected.md`). Of 27 correct "present" answers it accepted 20, judged 5 not supported, and refused 2 for a quote under 3 words (patterns quotes single list items such as "Name"); it rejected the one wrong "present" (patterns' known N3 error). Of 32 correct "absent" answers it flagged 4. About 0.5 s per check on this laptop's CPU. Patterns quotes are not what a language model gives, so the real measure is RQ3 in task 3.7 and the study.

## Known limits

- **Strict by design.** A true "present" whose quote is a paraphrase, or is reworded by the model, is rejected. That costs recall to cut wrong "present" verdicts, which is the trade RQ3 measures.
- **The NLI model reads at most 512 tokens** of a premise; very long quotes are cut.
- **Thresholds are calibration knobs** (0.5 and 0.9), set on made-up sentences. Tune them only on dev policies.
- **N3 is the hardest claim**: purposes vary so much that the claims cover common kinds (providing a service, a goal, marketing).
- **English only**, like the models.

## How to explain it

"When the language model says a policy covers something, it must quote it. We check the quote is really in the saved text, letter for letter apart from spaces and curly quotes. Then a second, small model, trained only to say whether one sentence follows from another, checks that the quote really says what the check needs. If either test fails, we do not believe the answer. When the language model says something is missing, we cannot prove it is, so we accept it, but we search the text ourselves and flag it if we find a sentence that clearly says it. Both models are small, free, and run on a laptop CPU."
