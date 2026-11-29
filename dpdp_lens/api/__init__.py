"""The HTTP API: submit a scan, follow it, read its report and evidence; aggregates.

Every scan, report and evidence query has ``user_id = <signed-in user>`` in its SQL, so
another user's scan is simply not found (404, never 403). Aggregates read only the
``study_verdicts`` view. Docs: docs/how-it-works/api.md.
"""

import os
import re
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, text

from dpdp_lens import __version__, db, denylist
from dpdp_lens.api.auth import User, csrf_protect, engine, router

# Only these types are served as themselves; anything else (a saved HTML page from a
# scanned site, say) goes out as a download, so it can never run on our origin.
SAFE_MEDIA = {"image/png", "image/jpeg", "image/webp", "application/json", "text/plain"}
EVIDENCE_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; sandbox",
    "Cache-Control": "private, no-store",
}
# The scans a user may submit today: the calendar day in India.
TODAY = (
    "date_trunc('day', now() AT TIME ZONE 'Asia/Kolkata') AT TIME ZONE 'Asia/Kolkata'"
)
NOT_FOUND = "scan not found"
# Refused outright: Chromium and Python read these differently (http://a.test\@b.test/
# is b.test to Python, a.test to Chromium; %6d is decoded by Chromium only).
ODD_URL = re.compile(r"[\s\x00-\x1f\x7f]")
ODD_NETLOC = re.compile(r"[\\%]")
HOST = re.compile(r"[a-z0-9.-]+")


def canonical_url(url: str) -> tuple[str, str] | None:
    """(canonical URL, host) for a plain http(s) address, else None. Not 2.6's checks."""
    if ODD_URL.search(url):
        return None
    try:
        parts = urlsplit(url)
        port = f":{parts.port}" if parts.port is not None else ""
    except ValueError:  # a bad port or an unclosed [ipv6
        return None
    if parts.scheme not in ("http", "https") or ODD_NETLOC.search(parts.netloc):
        return None
    host = denylist.normalize(parts.hostname or "")
    if not HOST.fullmatch(host):
        return None
    # No user name, password or fragment: the collector gets exactly what was checked.
    query = f"?{parts.query}" if parts.query else ""
    return f"{parts.scheme}://{host}{port}{parts.path or '/'}{query}", host


class ScanRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2000)


def owned_scan(request: Request, scan_id: UUID, user: dict, columns: str) -> dict:
    with engine(request).connect() as c:
        row = (
            c.execute(
                text(f"SELECT {columns} FROM scans WHERE id = :s AND user_id = :u"),
                {"s": scan_id, "u": user["id"]},
            )
            .mappings()
            .first()
        )
    if row is None:
        raise HTTPException(404, NOT_FOUND)
    return dict(row)


def create_app(
    database_url: str | None = None, evidence_root: str | None = None
) -> FastAPI:
    app = FastAPI(
        title="DPDP-Lens", version=__version__, dependencies=[Depends(csrf_protect)]
    )
    app.state.engine = create_engine(
        database_url or db.database_url(), pool_pre_ping=True
    )
    app.state.evidence_root = Path(
        evidence_root or os.environ.get("DPDP_EVIDENCE_ROOT") or "evidence"
    ).resolve()
    app.include_router(router)

    @app.post("/api/scans", status_code=201)
    def submit_scan(body: ScanRequest, request: Request, user: User):
        """Queue a private scan. Basic URL checks only; full validation is task 2.6."""
        checked = canonical_url(body.url.strip())
        if checked is None:
            raise HTTPException(
                400, "give a plain http:// or https:// address with a host"
            )
        url, host = checked
        if denylist.denied(host, denylist.load()):
            raise HTTPException(403, "this site asked not to be scanned")
        scan_id = None
        with engine(request).begin() as c:
            # The row lock makes two parallel submissions count one after the other.
            limit = c.execute(
                text("SELECT daily_scan_limit FROM users WHERE id = :u FOR UPDATE"),
                {"u": user["id"]},
            ).scalar()
            used = c.execute(
                text(
                    f"SELECT count(*) FROM scans WHERE user_id = :u AND created_at >= {TODAY}"
                ),
                {"u": user["id"]},
            ).scalar()
            if used < limit:
                scan_id = c.execute(
                    text(
                        "INSERT INTO scans (user_id, kind, target_url)"
                        " VALUES (:u, 'private', :url) RETURNING id"
                    ),
                    {"u": user["id"], "url": url},
                ).scalar()
                # The worker's queue function: one site_host rule for API and workers.
                from dpdp_lens.worker import enqueue

                enqueue(c, scan_id, url)
        if scan_id is None:
            raise HTTPException(
                429, f"daily scan limit of {limit} reached; try tomorrow"
            )
        return {"id": str(scan_id), "status": "queued"}

    @app.get("/api/scans")
    def list_scans(request: Request, user: User):
        # ponytail: newest 100, add paging when someone has more.
        with engine(request).connect() as c:
            rows = c.execute(
                text(
                    "SELECT id, target_url, status, score, created_at, finished_at FROM scans"
                    " WHERE user_id = :u ORDER BY created_at DESC LIMIT 100"
                ),
                {"u": user["id"]},
            ).mappings()
            return [dict(r) for r in rows]

    @app.get("/api/scans/{scan_id}")
    def scan_status(scan_id: UUID, request: Request, user: User):
        return owned_scan(
            request,
            scan_id,
            user,
            "id, kind, target_url, status, ruleset_version, pipeline_version, score,"
            " coverage_determined, coverage_total, failure_reason, created_at,"
            " started_at, finished_at",
        )

    @app.get("/api/scans/{scan_id}/report")
    def scan_report(scan_id: UUID, request: Request, user: User):
        report = owned_scan(request, scan_id, user, "report")["report"]
        if report is None:
            raise HTTPException(404, "the report is not ready")
        return report

    @app.get("/api/scans/{scan_id}/evidence/{name:path}")
    def evidence_file(scan_id: UUID, name: str, request: Request, user: User):
        # evidence.path and evidence.created_at are never sent: evidence rows are shared
        # by sha256 across owners, and they would show that someone else scanned the site.
        with engine(request).connect() as c:
            row = c.execute(
                text(
                    "SELECT e.path, e.media_type FROM scans s"
                    " JOIN scan_evidence se ON se.scan_id = s.id"
                    " JOIN evidence e ON e.sha256 = se.sha256"
                    " WHERE s.id = :s AND s.user_id = :u AND se.name = :n"
                ),
                {"s": scan_id, "u": user["id"], "n": name},
            ).first()
        root = request.app.state.evidence_root
        path = (root / row.path).resolve() if row else None
        if path is None or not path.is_relative_to(root) or not path.is_file():
            raise HTTPException(404, "evidence file not found")
        return FileResponse(
            path,
            media_type=row.media_type
            if row.media_type in SAFE_MEDIA
            else "application/octet-stream",
            filename=PurePosixPath(name).name,
            headers=EVIDENCE_HEADERS,
        )

    @app.get("/api/aggregates")
    def aggregates(request: Request, user: User):
        """Verdict counts per check over finished study scans; never a private scan."""
        with engine(request).connect() as c:
            scans = c.execute(
                text("SELECT count(DISTINCT scan_id) FROM study_verdicts")
            ).scalar()
            rows = c.execute(
                text(
                    "SELECT check_id, verdict, count(*) AS n FROM study_verdicts"
                    " GROUP BY check_id, verdict ORDER BY check_id, verdict"
                )
            )
            checks: dict[str, dict[str, int]] = {}
            for check_id, verdict, n in rows:
                checks.setdefault(check_id, {})[verdict] = n
        return {"study_scans": scans, "checks": checks}

    return app
