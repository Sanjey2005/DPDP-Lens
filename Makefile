# Supply-chain and data checks (task 4.9, docs/how-it-works/supply-chain.md).
# `make checks` runs all four; `make -k checks` carries on past a failure.
# DPDP_DATABASE_URL and DPDP_EVIDENCE_ROOT come from .env when it exists.
ENV_FILE ?= .env
RETAIN ?= 90d
UV_RUN = uv run $(if $(wildcard $(ENV_FILE)),--env-file $(ENV_FILE))

.PHONY: checks deps-audit secret-scan evidence-check retention-check purge-old security-report

checks: deps-audit secret-scan evidence-check retention-check

deps-audit:
	uv run --no-project python scripts/supply_chain.py deps

secret-scan:
	uv run --no-project python scripts/supply_chain.py secrets

evidence-check:
	$(UV_RUN) dpdp check-evidence

# What purge-old would delete: a read-only count, no locks, never fails. Needs the database.
retention-check:
	@$(UV_RUN) sh -c 'if [ -n "$$DPDP_DATABASE_URL" ]; \
	  then dpdp purge --older-than $(RETAIN) --dry-run; \
	  else echo "retention: not checked (DPDP_DATABASE_URL is not set)"; fi'

# Deletes the evidence of scans older than RETAIN (audited). Not part of `checks`.
purge-old:
	$(UV_RUN) dpdp purge --older-than $(RETAIN)

# Runs every security test and builds docs/security-status.md from that run (task 4.8).
# Needs Docker: the database and the sandbox tests start their own throwaway containers.
security-report:
	uv run python scripts/security_report.py
