"""The labelling page (task 3.2): people label one site's checks, blind or assisted.

Blind (for the test set): the saved policy text and screenshots, and the codebook questions.
No verdict anywhere. This code path never reads the report: the scan query asks only for id,
address and status, so a tool result cannot leak into the page by accident.
Assisted (for the dev set): the tool's verdict and evidence (the report's own card), and the
labeller marks it right or wrong, with an optional corrected answer and a note.
Labels go to a git-ignored CSV, one file per labeller. Same rules as the other pages: signed
in only, owner-only scans, the app-wide CSRF token in every form, escaped text, no script.
Docs: docs/how-it-works/labelling.md.
"""

import csv
import os
import re
import threading
from datetime import UTC, datetime
from functools import cache
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import text

from dpdp_lens import report as report_page
from dpdp_lens import site
from dpdp_lens.api import auth, inside_root, owned_scan, pages

CODEBOOK = Path(__file__).parent.parent.parent / "docs" / "labelling-codebook.md"
ANSWERS = ("yes", "no", "unclear", "na")  # codebook 1.1
FOUND_IN = ("policy", "page", "runtime", "app")  # codebook section 2
MODES = ("blind", "assisted")
APP_ONLY = {"X3"}  # labelled for apps only (codebook 7)
# What the tool's verdict means as a codebook answer (codebook 1.1).
TOOL_ANSWER = {
    "pass": "yes",
    "fail": "no",
    "cannot determine": "unclear",
    "not applicable": "na",
}
# The codebook's columns (section 2), then ours.
COLUMNS = ["label_set", "mode", "labeller", "date", "domain", "check_id", "answer",
           "evidence_url", "evidence", "found_in", "notes",
           "tool_verdict", "tool_correct", "scan_id", "saved_at", "codebook_version"]  # fmt: skip
TEXT_LIMIT = 1000  # characters per free-text cell
POLICY_LIMIT = 200_000  # characters of saved text shown on the page
_HEADING = re.compile(r"^### ([A-Z]\d[a-z]?)\. (.+)$")
_write = (
    threading.Lock()
)  # ponytail: one process; add file locking if the app is ever scaled


# --- the codebook: which checks, in which order, with what questions ---


def neutral(line: str) -> str:
    """A codebook line as plain text, without the words about how the tool scores a check."""
    line = re.sub(r"\*\*|`", "", line).replace("unscored ", "")
    return line.replace(", not scored", "").strip()


@cache
def codebook() -> tuple[str, dict[str, dict]]:
    """(version, checks): a short hash of the file, and per check id its title and lines.

    The order of the dict is the codebook's, so it says nothing about any verdict.
    """
    if not CODEBOOK.is_file():
        return "unknown", {}
    raw = CODEBOOK.read_bytes()
    checks, current = {}, None
    for line in raw.decode("utf-8").splitlines():
        if m := _HEADING.match(line):
            current = checks[m[1]] = {"id": m[1], "title": neutral(m[2]), "lines": []}
        elif line.startswith("#"):
            current = None
        elif current and line.strip() and not line.startswith(("|", "```")):
            current["lines"].append(neutral(line.removeprefix("- ")))
    return sha256(raw).hexdigest()[:12], {
        k: v for k, v in checks.items() if k not in APP_ONLY
    }


# --- which mode a site may be labelled in ---


def split_of(host: str) -> tuple[str, str]:
    """(domain, split) from the site sample; ("host", "unlisted") when not in it."""
    host = (host or "").lower().rstrip(".")
    path = site.SITES_CSV
    if path.is_file():
        with path.open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                domain = row["domain"].lower().strip()
                if host == domain or host.endswith("." + domain):
                    return domain, row["split"].strip()
    return host, "unlisted"


def allowed_modes(split: str) -> tuple[str, ...]:
    """Only a dev site may be shown the tool's answer. Test, study and unlisted sites (and
    every site when the sample file is missing) are blind only: the safe way to be wrong."""
    return MODES if split == "dev" else ("blind",)


# --- the CSV: one file per labeller, one row per site x check x mode ---


def labeller_of(user: dict) -> str:
    """The labeller's name: the part of the e-mail before the @, safe as a file name."""
    name = re.sub(r"[^a-z0-9._-]+", "_", user["email"].split("@")[0].lower()).strip(
        "._"
    )
    return name or f"user{user['id']}"


def labels_file(labeller: str) -> Path:
    return Path(os.environ.get("DPDP_LABELS_DIR") or "results/raw/labels") / f"{labeller}.csv"


def guard(value: str) -> str:
    """Plain text for a cell: one line, capped, and a leading = + - @ made safe for a
    spreadsheet with a ' in front (codebook section 2)."""
    value = re.sub(r"[\x00-\x1f\x7f]+", " ", value).strip()[:TEXT_LIMIT]
    return "'" + value if value[:1] in ("=", "+", "-", "@") else value


def unguard(value: str) -> str:
    return (
        value[1:] if value[:1] == "'" and value[1:2] in ("=", "+", "-", "@") else value
    )


def read_rows(labeller: str) -> list[dict]:
    path = labels_file(labeller)
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return [{c: row.get(c) or "" for c in COLUMNS} for row in csv.DictReader(f)]


def save_rows(labeller: str, new: list[dict]) -> None:
    """Add the rows, replacing any with the same (domain, check_id, mode). The file is
    written whole to a temporary file and moved into place, so a crash never half-writes it."""
    path = labels_file(labeller)
    with _write:
        key = lambda r: (r["domain"], r["check_id"], r["mode"])
        rows = {key(r): r for r in read_rows(labeller)}
        rows.update({key(r): r for r in new})
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, COLUMNS)
            writer.writeheader()
            writer.writerows(rows.values())
        os.replace(tmp, path)


# --- the pages ---


def add_labelling(app: FastAPI, scan_report) -> None:
    """The labelling routes. ``scan_report`` is the API's owner-checked report handler."""
    render, redirect, failed = pages.render, pages.redirect, pages.failed

    def open_scan(request: Request, scan_id: UUID, user: dict, mode: str) -> dict:
        """This user's finished scan, and the site's domain and split; or the refusal."""
        if mode not in MODES:
            raise HTTPException(404, "not found")
        # No `report` here: a blind page must not even read it.
        scan = owned_scan(request, scan_id, user, "id, target_url, status", "label")
        if scan["status"] != "done":
            raise HTTPException(409, "the scan has not finished")
        domain, split = split_of(urlsplit(scan["target_url"]).hostname or "")
        if mode not in allowed_modes(split):
            why = "in the test set" if split == "test" else f"not a dev site ({split})"
            raise HTTPException(
                403, f"this site is {why}: it can only be labelled blind"
            )
        return {**scan, "domain": domain, "split": split}

    def mine(user: dict, domain: str, mode: str) -> dict[str, dict]:
        """This labeller's saved rows for the site and mode, by check id."""
        return {
            r["check_id"]: {
                **r,
                **{c: unguard(r[c]) for c in ("evidence_url", "evidence", "notes")},
            }
            for r in read_rows(labeller_of(user))
            if r["domain"] == domain and r["mode"] == mode
        }

    @app.get("/label", include_in_schema=False)
    def index(request: Request):
        if not (user := auth.session_user(request)):
            return redirect("/sign-in")
        with auth.engine(
            request
        ).connect() as c:  # no score, no report: just which scans
            scans = c.execute(
                text(
                    "SELECT id, target_url, created_at FROM scans"
                    " WHERE user_id = :u AND status = 'done' ORDER BY created_at DESC LIMIT 100"
                ),
                {"u": user["id"]},
            ).mappings().all()  # fmt: skip
        saved = read_rows(labeller_of(user))
        rows = []
        for s in scans:
            domain, split = split_of(urlsplit(s["target_url"]).hostname or "")
            counts = {
                m: sum(r["domain"] == domain and r["mode"] == m for r in saved)
                for m in MODES
            }
            rows.append({**s, "domain": domain, "split": split, "counts": counts,
                         "modes": allowed_modes(split)})  # fmt: skip
        return render(request, "label_index.html", scans=rows, total=len(codebook()[1]))

    @app.get("/label/{scan_id}/{mode}", include_in_schema=False)
    def label_page(
        scan_id: UUID, mode: str, request: Request, saved: int | None = None
    ):
        if not (user := auth.session_user(request)):
            return redirect("/sign-in")
        try:
            scan = open_scan(request, scan_id, user, mode)
            version, checks = codebook()
            prior = mine(user, scan["domain"], mode)
            common = {"scan": scan, "saved": saved, "prior": prior, "version": version,
                      "answers": ANSWERS, "found_in": FOUND_IN}  # fmt: skip
            if mode == "blind":
                return render(request, "label_blind.html", checks=list(checks.values()),
                              **common, **blind_evidence(request, scan_id, user))  # fmt: skip
            data = scan_report(
                scan_id, request, user
            )  # owner check and audit row, as ever
        except HTTPException as e:
            return failed(request, e)
        files = pages.evidence_files(request, scan_id, user)

        def find(path: str) -> Path | None:
            return files.get(path) if report_page.safe_evidence_path(path) else None

        context = report_page.report_context(
            data, find, lambda path: f"/api/scans/{scan_id}/evidence/{path}"
        )
        # The codebook's order, so the page does not depend on the tool's.
        order = list(checks)
        items = sorted(
            (c for c in context["report"].checks if c.id in checks),
            key=lambda c: order.index(c.id),
        )
        return render(request, "label_assisted.html", **common, **context,
                      items=[(c, checks[c.id]) for c in items])  # fmt: skip

    @app.post("/label/{scan_id}/{mode}", include_in_schema=False)
    async def save(scan_id: UUID, mode: str, request: Request):
        if not (user := auth.session_user(request)):
            return redirect("/sign-in")
        form = await request.form()  # the CSRF check has already read it

        def work():
            try:
                scan = open_scan(request, scan_id, user, mode)
                version, checks = codebook()
                if mode == "blind":
                    verdicts = {}
                else:  # the tool's verdicts come from our database, never from the form
                    report = owned_scan(request, scan_id, user, "report", "label")[
                        "report"
                    ]
                    verdicts = {
                        c["id"]: c["verdict"] for c in (report or {}).get("checks", [])
                    }
                now = datetime.now(UTC)
                base = {
                    "label_set": scan["split"], "mode": mode, "labeller": labeller_of(user),
                    "date": now.date().isoformat(), "domain": scan["domain"],
                    "tool_verdict": "", "tool_correct": "", "scan_id": str(scan_id),
                    "saved_at": now.isoformat(timespec="seconds"), "codebook_version": version,
                }  # fmt: skip
                rows = [
                    row
                    for cid in (checks if mode == "blind" else verdicts)
                    if cid in checks
                    if (
                        row := (blind_row if mode == "blind" else assisted_row)(
                            form, cid, verdicts
                        )
                    )
                ]
                save_rows(labeller_of(user), [{**base, **r} for r in rows])
            except HTTPException as e:
                return failed(request, e)
            return redirect(f"/label/{scan_id}/{mode}?saved={len(rows)}")

        return await run_in_threadpool(work)


def field(form, name: str) -> str:
    value = form.get(name)
    return value if isinstance(value, str) else ""


def blind_row(form, cid: str, _verdicts) -> dict | None:
    """The row for one check from the blind form, or None when it was left unanswered."""
    answer = field(form, f"answer_{cid}")
    if not answer:
        return None
    found = [f for f in form.getlist(f"found_{cid}") if isinstance(f, str)]
    if answer not in ANSWERS or not set(found) <= set(FOUND_IN):
        raise HTTPException(400, "not an answer the codebook allows")
    if answer == "na":  # codebook section 2: empty for na
        return {"check_id": cid, "answer": answer}
    return {
        "check_id": cid, "answer": answer, "found_in": "+".join(f for f in FOUND_IN if f in found),
        **{c: guard(field(form, f"{c}_{cid}")) for c in ("evidence_url", "evidence", "notes")},
    }  # fmt: skip


def assisted_row(form, cid: str, verdicts: dict) -> dict | None:
    """The row for one check from the assisted form: tool right, or wrong with a correction."""
    right = field(form, f"right_{cid}")
    if not right:
        return None
    given = field(form, f"answer_{cid}")
    if right not in ("right", "wrong") or given not in ("", *ANSWERS):
        raise HTTPException(400, "not an answer the codebook allows")
    tool = TOOL_ANSWER[verdicts[cid]]
    # A mark of "wrong" with no corrected answer leaves the answer empty: nothing is guessed.
    answer = tool if right == "right" else given
    return {"check_id": cid, "answer": answer, "tool_verdict": verdicts[cid],
            "tool_correct": "yes" if right == "right" else "no",
            "notes": guard(field(form, f"notes_{cid}"))}  # fmt: skip


def blind_evidence(request: Request, scan_id: UUID, user: dict) -> dict:
    """The scan's saved policy text and screenshots (and nothing else), owner only."""
    with auth.engine(request).connect() as c:
        rows = c.execute(
            text(
                "SELECT se.name, e.path, p.kind, p.url FROM scans s"
                " JOIN scan_evidence se ON se.scan_id = s.id"
                " JOIN evidence e ON e.sha256 = se.sha256"
                " LEFT JOIN pages p ON p.id = se.page_id"
                " WHERE s.id = :s AND s.user_id = :u"
                " ORDER BY p.position NULLS LAST, se.name"
            ),
            {"s": scan_id, "u": user["id"]},
        ).all()
    root = request.app.state.evidence_root
    policies, shots = [], []
    for name, path, kind, url in rows:
        if not report_page.safe_evidence_path(name):
            continue
        what = {"page": url or "(page not recorded)", "visit": kind or ""}
        if name.endswith(".png"):
            shots.append({**what, "href": f"/api/scans/{scan_id}/evidence/{name}"})
        elif (
            name.endswith(".txt")
            and kind == "page:policy"
            and (f := inside_root(root, path))
        ):
            body = f.read_text(encoding="utf-8", errors="replace")
            policies.append(
                {**what, "text": body[:POLICY_LIMIT], "cut": len(body) > POLICY_LIMIT}
            )
    return {"policies": policies, "shots": shots}
