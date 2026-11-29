"""Re-scan and compare pages (task 3.3).

``POST /scans/{id}/rescan`` submits a new scan of the same address through the API's own
``submit_scan`` (daily limit, deny list, URL checks, audit row). The compare pages read
both reports through the API's ``scan_report``, which is owner-only: someone else's scan
is "not found". The comparison itself is ``dpdp_lens.compare.compare``, a pure function.
Docs: docs/how-it-works/rescan-compare.md.
"""

from uuid import UUID

from fastapi import FastAPI, HTTPException, Request
from sqlalchemy import text

from dpdp_lens import compare as comparison
from dpdp_lens.api import ScanRequest, auth
from dpdp_lens.api.pages import failed, redirect, render


def add_compare_pages(app: FastAPI, submit_scan, scan_status, scan_report) -> None:
    @app.post("/scans/{scan_id}/rescan", include_in_schema=False)
    def rescan(scan_id: UUID, request: Request):
        if not (user := auth.session_user(request)):
            return redirect("/sign-in")
        try:
            scan = scan_status(scan_id, request, user)  # not mine: 404
            new = submit_scan(ScanRequest(url=scan["target_url"]), request, user)
        except HTTPException as e:  # the API's own refusal, as a page
            return failed(request, e)
        return redirect(f"/scans/{new['id']}")

    @app.get("/scans/{scan_id}/compare", include_in_schema=False)
    def compare_with_previous(scan_id: UUID, request: Request):
        """Against this user's latest earlier finished scan of the same address."""
        if not (user := auth.session_user(request)):
            return redirect("/sign-in")
        try:
            scan = scan_status(scan_id, request, user)
        except HTTPException as e:
            return failed(request, e)
        with auth.engine(request).connect() as c:
            earlier = c.execute(
                text(
                    "SELECT id FROM scans WHERE user_id = :u AND target_url = :t"
                    " AND status = 'done' AND report IS NOT NULL AND created_at < :c"
                    " ORDER BY created_at DESC LIMIT 1"
                ),
                {"u": user["id"], "t": scan["target_url"], "c": scan["created_at"]},
            ).scalar()
        if earlier is None:
            return failed(request, HTTPException(
                404, "There is no earlier finished scan of this address to compare with."
            ))  # fmt: skip
        return redirect(f"/scans/{earlier}/compare/{scan_id}")

    @app.get("/scans/{old_id}/compare/{new_id}", include_in_schema=False)
    def compare_page(old_id: UUID, new_id: UUID, request: Request):
        if not (user := auth.session_user(request)):
            return redirect("/sign-in")
        try:
            old = scan_report(old_id, request, user)  # owner check, audit row
            new = scan_report(new_id, request, user)
        except HTTPException as e:
            return failed(request, e)
        return render(
            request, "compare.html", old=old, new=new, old_id=old_id, new_id=new_id,
            result=comparison.compare(old, new), labels=comparison.LABELS,
        )  # fmt: skip
