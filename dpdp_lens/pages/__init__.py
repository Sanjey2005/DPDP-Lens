"""Page discovery, forms and transport signals (task 1.6). Loads pages only via the collector."""

from dpdp_lens.pages.scan import read_pages, scan

__all__ = ["read_pages", "scan"]
