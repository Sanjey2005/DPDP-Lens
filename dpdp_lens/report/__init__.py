"""Per-site HTML report page, rendered from ``report.json``.

Everything in a report can come from the scanned site, so: autoescape is on for every
template, scanned data is never marked safe, the page carries a Content-Security-Policy
that allows no script at all, and only plain relative evidence paths become links.
"""

import base64
import hashlib
import re
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markupsafe import Markup

from dpdp_lens.engine import Report, Verdict
from dpdp_lens.facts import EvidenceRef

HERE = Path(__file__).parent
CSS = HERE / "report.css"  # also served by the web app as /static/report.css
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp")  # no .svg: it can carry script
QUOTE_LIMIT = 2000  # characters of a quoted span shown on the page
# Evidence files are named by content hash (threat model T36), so a plain name is all we allow.
_SAFE_PATH = re.compile(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*")
# Characters that reorder or hide text (bidi overrides and isolates, zero-width space,
# direction marks, byte-order mark): a policy with "share with \u202eSRENTRAP ON\u202c"
# would read "NO PARTNERS" to a reviewer. ZWJ/ZWNJ (U+200C/D) stay: Indic scripts need them.
_HIDDEN = re.compile("[\u061c\u200b\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]")


def visible_controls(value):
    """Jinja ``finalize``: every printed value shows those characters as [U+XXXX].
    Our own Markup (the CSS) is left alone; it never holds site data."""
    if isinstance(value, str) and not isinstance(value, Markup):
        return _HIDDEN.sub(lambda m: f"[U+{ord(m.group()):04X}]", value)
    return value

_env = Environment(
    loader=FileSystemLoader(HERE),
    autoescape=True,  # every template, whatever its name
    undefined=StrictUndefined,
    finalize=visible_controls,
)


def safe_evidence_path(path: str) -> str | None:
    """The path if it may become a link: relative, inside the evidence folder, no scheme."""
    if not _SAFE_PATH.fullmatch(path) or any(p in (".", "..") for p in path.split("/")):
        return None
    return path


def _inside(root: Path, path: str) -> Path | None:
    """The evidence file, if ``path`` is safe and names a file inside ``root``."""
    rel = safe_evidence_path(path)
    if rel is None:
        return None
    f = (root / rel).resolve()
    # a symlink out of the folder is refused
    return f if f.is_relative_to(root.resolve()) and f.is_file() else None


def _quote(ref: EvidenceRef, f: Path | None) -> str | None:
    """The quoted span from the saved text file ``f``."""
    if f is None or ref.start is None:
        return None
    text = f.read_text(encoding="utf-8", errors="replace")[ref.start : ref.end]
    return text if len(text) <= QUOTE_LIMIT else text[:QUOTE_LIMIT] + " […]"


def _evidence(refs: list[EvidenceRef], find, link) -> list[dict]:
    out = []
    for ref in refs:
        # Linked only when the file is in this scan: no broken or outside links.
        f = find(ref.file)
        href = link(ref.file) if f else None  # link may say None: shown, not linked
        out.append(
            {
                "ref": ref,
                "href": href,
                "image": href is not None and ref.file.lower().endswith(IMAGE_SUFFIXES),
                "quote": _quote(ref, f),
                "kind": getattr(ref, "kind", None),
                "request": getattr(ref, "request", None),
            }
        )
    return out


def file_link(path: str) -> str | None:
    """The file report's link: the relative path, except a saved page (.html), which
    opened from disk would run the scanned site's own script; it is named, not linked."""
    return None if path.lower().endswith((".html", ".htm")) else path


def report_context(report: Report | dict, find, link=file_link) -> dict:
    """What ``report_body.html.j2`` needs. ``find(path)`` gives the scan's evidence file
    for a report path, or None; ``link(path)`` is the URL a found file is linked at.

    ``find`` must return None for any path ``safe_evidence_path`` refuses.
    """
    if not isinstance(report, Report):
        report = Report.model_validate(report)
    by = {v: [c for c in report.checks if c.verdict is v] for v in Verdict}
    return {
        "report": report,
        "well": by[Verdict.passed],
        "to_fix": sorted(by[Verdict.failed], key=lambda c: (-c.weight, c.check_class)),
        "undetermined": by[Verdict.cannot_determine],
        "not_applicable": by[Verdict.not_applicable],
        "evidence_for": lambda c: _evidence(c.evidence, find, link),
    }


def render_report(report: Report | dict, out_dir: Path) -> Path:
    """Write ``report.html`` into ``out_dir``, the scan folder that holds the evidence files.

    Evidence paths in the report are relative to ``out_dir``; links and quotes are made only
    for paths that pass ``safe_evidence_path``.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    css = CSS.read_text(encoding="utf-8")
    css_hash = base64.b64encode(hashlib.sha256(css.encode()).digest()).decode()
    csp = (
        "default-src 'none'; script-src 'none'; "
        f"style-src 'sha256-{css_hash}'; img-src 'self'; "
        "base-uri 'none'; form-action 'none'"
    )
    html = _env.get_template("report.html.j2").render(
        csp=csp,
        css=Markup(css),  # our own static file, never scanned data
        **report_context(report, lambda path: _inside(out_dir, path)),
    )
    path = out_dir / "report.html"
    path.write_text(html, encoding="utf-8")
    return path
