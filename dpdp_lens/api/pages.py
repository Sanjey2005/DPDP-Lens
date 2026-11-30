"""The web pages (task 3.1): sign in, sign up, submit a URL, scan progress, report, my scans.

Server-rendered Jinja pages on the same app as the API. Every page calls the API's own
handlers (sign-in, sign-up, submit, status, report), so the limits, deny list, URL checks,
owner-only queries and audit rows are the API's, not a second copy. Imported by
``create_app`` once ``dpdp_lens.api`` has loaded. Forms carry the
anti-forgery token as the ``csrf_token`` field, which the app-wide ``csrf_protect`` reads.
No page has any script; progress reloads itself with a meta refresh.
Docs: docs/how-it-works/web-app.md.
"""

from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import FastAPI, Form, HTTPException, Request, Response
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from pydantic import ValidationError
from sqlalchemy import text

from dpdp_lens import report as report_page
from dpdp_lens.api import ScanRequest, auth, inside_root

HERE = Path(__file__).parent
STYLES = {
    "app.css": HERE / "static" / "app.css",
    "label.css": HERE / "static" / "label.css",  # the labelling pages (task 3.2)
    "report.css": report_page.CSS,
}

# On every response, API included (evidence files keep their own, stricter policy). No
# script from anywhere, nothing from another origin, never inside another site's frame.
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; "
        "frame-ancestors 'none'; base-uri 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}

templates = Jinja2Templates(
    env=Environment(
        # The report body is shared with the file report (task 1.11).
        loader=FileSystemLoader([HERE / "templates", report_page.HERE]),
        autoescape=True,  # every template, whatever its name; never |safe on site content
        undefined=StrictUndefined,
        finalize=report_page.visible_controls,  # bidi and zero-width shown, not obeyed
    )
)


async def security_headers(request: Request, call_next):
    response = await call_next(request)
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    return response


def keep_cookies(page: Response, sub: Response) -> Response:
    """Copy the cookies an API handler set on ``sub`` onto the page we send."""
    page.raw_headers += [(k, v) for k, v in sub.raw_headers if k == b"set-cookie"]
    return page


def render(request: Request, name: str, status: int = 200, headers=None, **context):
    """A page, with who is signed in and the anti-forgery token for its forms."""
    sub = Response()
    me = auth.session(request, sub)  # sets the pre-session cookie when needed
    page = templates.TemplateResponse(
        request, name, {"me": me, **context}, status_code=status, headers=headers
    )
    return keep_cookies(page, sub)


def redirect(to: str, sub: Response | None = None) -> RedirectResponse:
    page = RedirectResponse(to, status_code=303)
    return keep_cookies(page, sub) if sub else page


def failed(request: Request, error: HTTPException):
    """An API refusal as a page: same status, same message, same Retry-After."""
    return render(request, "error.html", error.status_code, error.headers,
                  code=error.status_code, message=error.detail)  # fmt: skip


def add_pages(app: FastAPI, submit_scan, list_scans, scan_status, scan_report) -> None:
    """The page routes, calling the API handlers passed in from ``create_app``."""

    @app.get("/static/{name}", include_in_schema=False)
    def style(name: str):
        if name not in STYLES:
            raise HTTPException(404, "not found")
        return FileResponse(STYLES[name], media_type="text/css")

    @app.get("/", include_in_schema=False)
    def home(request: Request):
        return redirect("/scans" if auth.session_user(request) else "/sign-in")

    # --- signing in and out ---

    @app.get("/sign-in", include_in_schema=False)
    def sign_in_page(request: Request):
        if auth.session_user(request):
            return redirect("/scans")
        return render(request, "sign_in.html", email="", error=None)

    @app.post("/sign-in", include_in_schema=False)
    def sign_in(
        request: Request,
        email: Annotated[str, Form()] = "",
        password: Annotated[str, Form()] = "",
    ):
        sub = Response()
        try:
            auth.sign_in(auth.Credentials(email=email, password=password), request, sub)
        except ValidationError:
            return render(request, "sign_in.html", 400, email=email,
                          error="Give your e-mail address and password.")  # fmt: skip
        except HTTPException as e:
            return render(request, "sign_in.html", e.status_code, e.headers,
                          email=email, error=e.detail)  # fmt: skip
        return redirect("/scans", sub)

    @app.get("/sign-up", include_in_schema=False)
    def sign_up_page(request: Request):
        return render(request, "sign_up.html", email="", error=None)

    @app.post("/sign-up", include_in_schema=False)
    def sign_up(
        request: Request,
        invite_code: Annotated[str, Form()] = "",
        email: Annotated[str, Form()] = "",
        password: Annotated[str, Form()] = "",
    ):
        sub = Response()
        try:
            body = auth.SignUp(invite_code=invite_code, email=email, password=password)
            auth.sign_up(body, request, sub)
        except ValidationError:
            return render(request, "sign_up.html", 400, email=email,
                          error="Give the invite code, an e-mail address and a "
                          "password of 12 to 256 characters.")  # fmt: skip
        except HTTPException as e:
            return render(request, "sign_up.html", e.status_code,
                          email=email, error=e.detail)  # fmt: skip
        return redirect("/scans", sub)

    @app.post("/sign-out", include_in_schema=False)
    def sign_out(request: Request):
        sub = Response()
        auth.sign_out(request, sub)
        return redirect("/sign-in", sub)

    # --- scans: signed in only; someone else's scan is "not found", as in the API ---

    @app.get("/scans", include_in_schema=False)
    def my_scans(request: Request):
        if not (user := auth.session_user(request)):
            return redirect("/sign-in")
        return render(request, "scans.html", scans=list_scans(request, user))

    @app.get("/scans/new", include_in_schema=False)
    def new_scan_page(request: Request):
        if not auth.session_user(request):
            return redirect("/sign-in")
        return render(request, "new_scan.html", url="", error=None)

    @app.post("/scans", include_in_schema=False)
    def new_scan(request: Request, url: Annotated[str, Form()] = ""):
        if not (user := auth.session_user(request)):
            return redirect("/sign-in")
        try:
            scan = submit_scan(ScanRequest(url=url), request, user)
        except ValidationError:
            return render(request, "new_scan.html", 400, url=url,
                          error="Give the address of a website.")  # fmt: skip
        except HTTPException as e:
            return render(request, "new_scan.html", e.status_code, e.headers,
                          url=url, error=e.detail)  # fmt: skip
        return redirect(f"/scans/{scan['id']}")

    @app.get("/scans/{scan_id}", include_in_schema=False)
    def progress(scan_id: UUID, request: Request):
        if not (user := auth.session_user(request)):
            return redirect("/sign-in")
        try:
            scan = scan_status(scan_id, request, user)
        except HTTPException as e:
            return failed(request, e)
        return render(request, "scan.html", scan=scan)

    @app.get("/scans/{scan_id}/report", include_in_schema=False)
    def report(scan_id: UUID, request: Request):
        if not (user := auth.session_user(request)):
            return redirect("/sign-in")
        try:
            data = scan_report(scan_id, request, user)  # owner check and audit row
        except HTTPException as e:
            return failed(request, e)
        files = evidence_files(request, scan_id, user)

        def find(path: str) -> Path | None:
            return files.get(path) if report_page.safe_evidence_path(path) else None

        def link(path: str) -> str:  # the API's owner-checked evidence route
            return f"/api/scans/{scan_id}/evidence/{path}"

        context = report_page.report_context(data, find, link)
        return render(request, "report.html", scan_id=scan_id, **context)


def evidence_files(request: Request, scan_id: UUID, user: dict) -> dict[str, Path]:
    """This user's scan's evidence files, by name, that are really inside the root."""
    with auth.engine(request).connect() as c:
        rows = c.execute(
            text(
                "SELECT se.name, e.path FROM scans s"
                " JOIN scan_evidence se ON se.scan_id = s.id"
                " JOIN evidence e ON e.sha256 = se.sha256"
                " WHERE s.id = :s AND s.user_id = :u"
            ),
            {"s": scan_id, "u": user["id"]},
        ).all()
    root = request.app.state.evidence_root
    found = {name: inside_root(root, path) for name, path in rows}
    return {name: f for name, f in found.items() if f}
