# How it works

One short note per module, named `<module>.md`: what it does, why it is built that way, and how to explain it to an examiner. The team must be able to explain every module (`CLAUDE.md` rule 8).

- `entailment-gate.md`: passage retrieval, the NLI check and the entailment gate over language-model answers (task 3.5).
- [llm-modes.md](llm-modes.md): the language-model client (Groq, Ollama), stored replies, the daily budget and the four policy modes, task 3.7.
- [web-app.md](web-app.md): the web pages (sign in, submit a URL, progress, report, my scans), task 3.1.
- [labelling.md](labelling.md): the labelling page, blind and assisted modes, labels saved to a CSV (task 3.2).
- [rescan-compare.md](rescan-compare.md): scan again and compare two scans: fixed, still open, new (task 3.3).
- `dashboard.md`: the study dashboard, method page and `dpdp export-static` (task 3.4).
- [security-report.md](security-report.md): `make security-report`, the generated threat-model status table, the report-page review, the insert-only database account and per-scan proxy user names (task 4.8).
- [eval.md](eval.md): `dpdp eval`, precision, recall, coverage, agreement, RQ2 and RQ3 from labels and saved scans (task 4.1).
- [supply-chain.md](supply-chain.md): `make checks`: dependency audit, secret scan, the stored-evidence check and the retention dry run; `dpdp purge --older-than` (task 4.9).
