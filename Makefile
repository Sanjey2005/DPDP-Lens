# Minimal on purpose: the project runs through uv (CLAUDE.md).
.PHONY: security-report

# Runs every security test and builds docs/security-status.md from that run (task 4.8).
# Needs Docker: the database and the sandbox tests start their own throwaway containers.
security-report:
	uv run python scripts/security_report.py
