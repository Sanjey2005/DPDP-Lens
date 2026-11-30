"""The HTTP API: submit a scan, follow it, read its report and evidence; aggregates.

Every scan, report and evidence query has ``user_id = <signed-in user>`` in its SQL, so
another user's scan is simply not found (404, never 403). Aggregates read only the
``study_verdicts`` view. Docs: docs/how-it-works/api.md.
"""

import os
from pathlib import Path, PurePosixPath
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, text

from dpdp_lens import __version__, dashboard, db, denylist
from dpdp_lens.api.auth import User, csrf_protect, engine, log, log_refusal, router
from dpdp_lens.collect import urlcheck

# Only these types are served as themselves; anything else (a saved HTML page from a
# scanned site, say) goes out as a download, so it can never run on our origin.
SAFE_MEDIA = {"image/png", "image/jpeg", "image/webp", "application/json", "text/plain"}
EVIDENCE_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; sandbox; frame-ancestors 'none'",
    "Cache-Control": "private, no-store",
}
# The scans a user may submit today: the calendar day in India.
TODAY = (
    "date_trunc('day', now() AT TIME ZONE 'Asia/Kolkata') AT TIME ZONE 'Asia/Kolkata'"
)
NOT_FOUND = "scan not found"
# What a refused URL is told (400). The reason itself goes to the audit log.
REFUSED_URL = {
    "bad-url": "give a plain http:// or https:// address with a host",
    "bad-port": "only the standard web ports (80 and 443) can be scanned",
    "internal-name": "give the public name of a website, not an internal one",
    "private-address": "that address is not a public website",
    "no-address": "that host name does not resolve to an address",
}


class ScanRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2000)


def not_found(c, request: Request, user: dict, scan_id: UUID, route: str) -> None:
    """Audit a scan that is not this user's (or not there); the caller raises 404."""
    log(c, request, "not-found", actor=user["id"], target=str(scan_id), route=route)


def scans_today(c, user: dict, lock=False) -> tuple[int, int]:
    """(daily limit, scans submitted today). ``lock``: hold the user row until commit."""
    limit = c.execute(
        text(
            "SELECT daily_scan_limit FROM users WHERE id = :u"
            + (" FOR UPDATE" if lock else "")
        ),
        {"u": user["id"]},
    ).scalar()
    used = c.execute(
        text(
            f"SELECT count(*) FROM scans WHERE user_id = :u AND created_at >= {TODAY}"
        ),
        {"u": user["id"]},
    ).scalar()
    return limit, used


def inside_root(root: Path, path: str) -> Path | None:
    """The stored evidence file, if it resolves (symlinks too) to a file inside ``root``."""
    f = (root / path).resolve()
    return f if f.is_relative_to(root) and f.is_file() else None


def owned_scan(
    request: Request, scan_id: UUID, user: dict, columns: str, route: str
) -> dict:
    with engine(request).begin() as c:
        row = (
            c.execute(
                text(f"SELECT {columns} FROM scans WHERE id = :s AND user_id = :u"),
                {"s": scan_id, "u": user["id"]},
            )
            .mappings()
            .first()
        )
        if row is None:
            not_found(c, request, user, scan_id, route)
    if row is None:
        raise HTTPException(404, NOT_FOUND)
    return dict(row)


def create_app(
    database_url: str | None = None, evidence_root: str | None = None
) -> FastAPI:
    # No /docs or /redoc: they load script from a CDN, which our CSP refuses.
    app = FastAPI(
        title="DPDP-Lens",
        version=__version__,
        dependencies=[Depends(csrf_protect)],
        docs_url=None,
        redoc_url=None,
    )
    app.state.engine = create_engine(
        database_url or db.database_url(), pool_pre_ping=True
    )
    app.state.evidence_root = Path(
        evidence_root or os.environ.get("DPDP_EVIDENCE_ROOT") or "evidence"
    ).resolve()
    app.include_router(router)
    dashboard.mount(app)  # public study pages: /dashboard/ (task 3.4)

    @app.post("/api/scans", status_code=201)
    def submit_scan(body: ScanRequest, request: Request, user: User):
        """Queue a private scan, if the URL is a public website (request forgery, 2.6).

        Cheap checks first; the DNS question (at most a few seconds) only for a URL
        that would otherwise be queued: not on the deny list, under the daily limit.
        """

        def refused(blocked: urlcheck.Blocked) -> HTTPException:
            # The kind of address (loopback, private, ...), never the site's name.
            seen = {"address_type": blocked.address} if blocked.address else {}
            log_refusal(request, "scan-refused", actor=user["id"],
                        reason=blocked.reason, **seen)  # fmt: skip
            return HTTPException(400, REFUSED_URL[blocked.reason])

        try:
            url, host = urlcheck.check(body.url.strip())
        except urlcheck.Blocked as blocked:
            raise refused(blocked) from None
        if denylist.denied(host, denylist.load()):
            log_refusal(request, "scan-refused", actor=user["id"], reason="deny-list")
            raise HTTPException(403, "this site asked not to be scanned")
        with engine(request).begin() as c:  # no lock here: counted again below
            limit, used = scans_today(c, user)
        if used >= limit:
            log_refusal(request, "scan-refused", actor=user["id"], reason="daily-limit")
            raise HTTPException(
                429, f"daily scan limit of {limit} reached; try tomorrow"
            )
        try:
            urlcheck.check_dns(host)
        except urlcheck.Blocked as blocked:
            raise refused(blocked) from None
        scan_id = None
        with engine(request).begin() as c:
            # The row lock makes two parallel submissions count one after the other.
            limit, used = scans_today(c, user, lock=True)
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
                log(c, request, "scan-submitted", actor=user["id"], target=str(scan_id))
            else:
                log(c, request, "scan-refused", actor=user["id"], reason="daily-limit")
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
            "status",
        )

    @app.get("/api/scans/{scan_id}/report")
    def scan_report(scan_id: UUID, request: Request, user: User):
        report = owned_scan(request, scan_id, user, "report", "report")["report"]
        with engine(request).begin() as c:
            if report is None:
                log(c, request, "report-refused", actor=user["id"],
                    target=str(scan_id), reason="not-ready")  # fmt: skip
            else:
                log(c, request, "report-viewed", actor=user["id"], target=str(scan_id))
        if report is None:
            raise HTTPException(404, "the report is not ready")
        return report

    @app.delete("/api/scans/{scan_id}")
    def delete_scan(scan_id: UUID, request: Request, user: User):
        """Purge my scan: its pages, verdicts, job and evidence links go with it.

        The evidence files stay until ``dpdp purge``, which removes those no scan links.
        """
        params = {"s": scan_id, "u": user["id"]}
        with engine(request).begin() as c:
            # Locked in the worker's order, job then scan (no deadlock), so a worker cannot
            # start the scan between this check and the delete. A scan may have no job.
            job = c.execute(
                text(
                    "SELECT j.status FROM jobs j JOIN scans s ON s.id = j.scan_id"
                    " WHERE j.scan_id = :s AND s.user_id = :u FOR UPDATE OF j"
                ),
                params,
            ).scalar()
            status = c.execute(
                text(
                    "SELECT status FROM scans WHERE id = :s AND user_id = :u FOR UPDATE"
                ),
                params,
            ).scalar()
            # A cancelled scan can still have a running job until its worker stops.
            if status is not None and "running" in (status, job):
                status = "running"
            if status is None:
                not_found(c, request, user, scan_id, "delete")
            elif status == "running":
                log(c, request, "purge-refused", actor=user["id"],
                    target=str(scan_id), reason="running")  # fmt: skip
            else:
                c.execute(text("DELETE FROM scans WHERE id = :s"), {"s": scan_id})
                log(c, request, "purge", actor=user["id"], target=str(scan_id),
                    scope="scan")  # fmt: skip
        if status is None:
            raise HTTPException(404, NOT_FOUND)
        if status == "running":
            raise HTTPException(
                409, "the scan is running; try again when it has finished"
            )
        return {"id": str(scan_id), "deleted": True}

    @app.get("/api/scans/{scan_id}/evidence/{name:path}")
    def evidence_file(scan_id: UUID, name: str, request: Request, user: User):
        # evidence.path and evidence.created_at are never sent: evidence rows are shared
        # by sha256 across owners, and they would show that someone else scanned the site.
        with engine(request).begin() as c:
            row = c.execute(
                text(
                    "SELECT e.path, e.media_type FROM scans s"
                    " JOIN scan_evidence se ON se.scan_id = s.id"
                    " JOIN evidence e ON e.sha256 = se.sha256"
                    " WHERE s.id = :s AND s.user_id = :u AND se.name = :n"
                ),
                {"s": scan_id, "u": user["id"], "n": name},
            ).first()
            path = inside_root(request.app.state.evidence_root, row.path) if row else None
            if found := path is not None:
                log(c, request, "evidence-viewed", actor=user["id"],
                    target=str(scan_id), name=name)  # fmt: skip
            else:  # not this user's scan, no such file name, or the file is gone
                not_found(c, request, user, scan_id, "evidence")
        if not found:
            raise HTTPException(404, "evidence file not found")
        filename = PurePosixPath(name).name
        if row.media_type == "text/html":
            # A saved page is the site's own HTML, scripts and all: sent as its source
            # (text), and named .txt, so a reviewer who opens the download does not run
            # it either (task 4.8 review).
            media, filename = "text/plain; charset=utf-8", f"{filename}.txt"
        elif row.media_type in SAFE_MEDIA:
            media = row.media_type
        else:
            media = "application/octet-stream"
        return FileResponse(path, media_type=media, filename=filename,
                            headers=EVIDENCE_HEADERS)  # fmt: skip

    @app.get("/api/aggregates")
    def aggregates(request: Request, user: User):
        """Verdict counts per check over the study sites: the dashboard's own figures
        (one finished study scan per site, never a private scan). A check decided on
        fewer than MIN_GROUP sites is withheld and listed in ``suppressed``; a study of
        fewer than MIN_GROUP sites shows nothing."""
        data = dashboard.cached_build(request.app)
        checks = {
            c["id"]: {"pass": g["n"] - g["k"], "fail": g["k"],
                      "not applicable": c["na"], "cannot determine": c["cd"]}
            for c in data["checks"] if (g := c["gap"])
        }  # fmt: skip
        return {
            "study_sites": data["sites"],
            "min_group": dashboard.MIN_GROUP,
            "checks": checks,
            "suppressed": sorted(c["id"] for c in data["checks"] if not c["gap"]),
        }

    from dpdp_lens.api import labelling, pages  # the web pages call the handlers above

    app.middleware("http")(pages.security_headers)
    pages.add_pages(app, submit_scan, list_scans, scan_status, scan_report)
    labelling.add_labelling(app, scan_report)
    from dpdp_lens.api import compare_pages  # re-scan and compare (task 3.3)

    compare_pages.add_compare_pages(app, submit_scan, scan_status, scan_report)
    return app
