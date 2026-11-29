"""Runtime collection. Only this package may import a browser or HTTP client (SEC-SCAN-08)."""

from dpdp_lens.collect.collector import (
    Collector,
    Limits,
    Refused,
    Stop,
    Visit,
    collect,
)

__all__ = ["Collector", "Limits", "Refused", "Stop", "Visit", "collect"]
