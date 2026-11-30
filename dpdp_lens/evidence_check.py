"""Check stored evidence for cookie values and personal data (task 4.9).

Reads every file under the evidence root and every row of the database tables that hold
scan data, and reports where it finds a cookie value, a cookie header, an e-mail address,
an Indian phone number, an Aadhaar-like or an individual's PAN-like number. A report
names the place and the kind, never the value. Docs: docs/how-it-works/supply-chain.md.

Where contact details are expected: text copied from public pages (saved HTML and text,
and the ``quotes`` and ``text`` fields of the facts) may hold the e-mail or phone number a
business publishes, which DPDP asks it to publish. Everywhere else none should be.
Aadhaar- and individual-PAN-like numbers and cookie values are never expected anywhere.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path

# JSON keys whose strings are text copied from a public page (facts.Link.text,
# Withdrawal.text, Contact.quotes, PolicyFinding.quotes, the model's quotes).
PAGE_TEXT_KEYS = {"quotes", "text"}
PAGE_FILES = {".html", ".htm", ".txt"}  # saved pages: contact details allowed
# Images: their pixels cannot be read here. Every other file is read as text.
IMAGE_FILES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif", ".ico", ".bmp"}
# Account tables: users.email is the account itself; the others hold only hashes.
NOT_SCAN_DATA = {"users", "sessions", "invite_codes", "sign_in_failures", "alembic_version"}

# ponytail: patterns, not understanding. False positives go to a person to review.
EMAIL = re.compile(
    r"(?<![\w.%+-])[\w.%+-]+@(?:[A-Za-z0-9-]+\.)+([A-Za-z]{2,})(?![A-Za-z0-9-])"
)
# File names like logo@2x.png look like addresses.
NOT_A_TLD = {"png", "jpg", "jpeg", "gif", "svg", "webp", "avif", "ico", "js", "mjs",
             "css", "html", "json", "woff", "ttf", "map"}  # fmt: skip
PHONE = re.compile(r"(?<![\w+])(?:\+91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?!\w)")
# Printed form only (4-4-4 with one separator); a bare 12-digit run is too often an id.
AADHAAR = re.compile(r"(?<![\w-])([2-9]\d{3})([ -])(\d{4})\2(\d{4})(?![\w-])")
# The fourth letter P marks an individual (C company, F firm, ...): only those are personal.
PAN = re.compile(r"(?<![A-Za-z0-9+/])[A-Z]{3}P[A-Z]\d{4}[A-Z](?![A-Za-z0-9+/=])")

# Verhoeff tables (UIDAI's check digit): a random 12 digits pass 1 time in 10.
_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6], [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4], [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]  # fmt: skip
_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2], [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]  # fmt: skip


def verhoeff_ok(digits: str) -> bool:
    c = 0
    for i, d in enumerate(reversed(digits)):
        c = _D[c][_P[i % 8][int(d)]]
    return c == 0


@dataclass(frozen=True)
class Finding:
    where: str  # a file (relative to the root) or "table <name> <key>"
    field: str  # the JSON path inside it, "" for a whole text file
    kind: str  # email, phone, aadhaar, pan, cookie-value, cookie-header

    def __str__(self):
        return f"{self.where}{' ' + self.field if self.field else ''}: {self.kind}"


def text_kinds(text: str, page_text: bool) -> set[str]:
    """The kinds of personal data in ``text``; contact details count only off a page."""
    kinds = set()
    if any(verhoeff_ok(m[1] + m[3] + m[4]) for m in AADHAAR.finditer(text)):
        kinds.add("aadhaar")
    if PAN.search(text):
        kinds.add("pan")
    if not page_text:
        if any(m[1].lower() not in NOT_A_TLD for m in EMAIL.finditer(text)):
            kinds.add("email")
        if PHONE.search(text):
            kinds.add("phone")
    return kinds


def json_findings(value, where: str, path: str = "", page_text=False, parent=""):
    if isinstance(value, dict):
        # The collector keeps cookie names and flags, never a value, and no headers.
        if "value" in value and ("domain" in value or parent == "cookies"):
            yield Finding(where, path, "cookie-value")
        for k, v in value.items():
            if str(k).lower() in ("cookie", "set-cookie"):
                yield Finding(where, f"{path}.{k}", "cookie-header")
            yield from json_findings(
                v, where, f"{path}.{k}", page_text or k in PAGE_TEXT_KEYS, k
            )
    elif isinstance(value, list):
        for v in value:
            yield from json_findings(v, where, f"{path}[]", page_text, parent)
    elif isinstance(value, str):
        for kind in sorted(text_kinds(value, page_text)):
            yield Finding(where, path, kind)


def check_files(root: Path) -> tuple[list[Finding], int, int]:
    """Findings in the files under ``root``, files read, files not read (images)."""
    found, read, skipped = [], 0, 0
    for f in sorted(root.rglob("*")) if root.is_dir() else []:
        if f.is_symlink() or not f.is_file():
            continue
        where, suffix = f.relative_to(root).as_posix(), f.suffix.lower()
        if suffix in IMAGE_FILES:
            skipped += 1
            continue
        read += 1  # ponytail: whole file in memory; evidence files are size-capped
        text = f.read_text("utf-8", errors="replace")
        if suffix == ".json":
            docs = [text]
        elif suffix == ".jsonl":  # one JSON object per line (blocked.jsonl)
            docs = [line for line in text.splitlines() if line.strip()]
        else:
            docs = []
        try:
            found += {x for d in docs for x in json_findings(json.loads(d), where)}
            if docs:
                continue
        except ValueError:
            pass  # not JSON after all: checked as text, with no contact allowed
        page = suffix in PAGE_FILES
        found += [Finding(where, "", k) for k in sorted(text_kinds(text, page))]
    return found, read, skipped


def check_database(conn) -> tuple[list[Finding], int]:
    """Findings in every row of the scan-data tables (all but the account tables)."""
    from sqlalchemy import text

    tables = conn.execute(
        text(
            "SELECT table_name FROM information_schema.tables WHERE"
            " table_schema = current_schema() AND table_type = 'BASE TABLE'"
            " ORDER BY table_name"
        )
    ).scalars()
    found, rows = [], 0
    for table in [t for t in tables if t not in NOT_SCAN_DATA]:
        query = text(f'SELECT to_jsonb(t) FROM "{table}" t')  # name from the catalogue
        for (row,) in conn.execution_options(yield_per=500).execute(query):
            rows += 1
            key = next((f"{k}={row[k]}" for k in ("id", "sha256", "scan_id") if k in row), "")
            found += set(json_findings(row, f"table {table} {key}".rstrip()))
    return found, rows
