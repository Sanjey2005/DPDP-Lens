"""Accounts: passwords, invite codes, sessions, the anti-forgery token, sign-in limits.

Docs: docs/how-it-works/api.md. Phase 3 web pages reuse ``current_user`` and the
app-wide ``csrf_protect`` dependency.
"""

import hashlib
import hmac
import math
import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import Connection, Engine, text
from starlette.concurrency import run_in_threadpool

from dpdp_lens import audit_log

SESSION_COOKIE = (
    "__Host-dpdp_session"  # __Host-: Secure, path /, no subdomain can set it
)
PRE_COOKIE = "__Host-dpdp_pre"  # seeds the anti-forgery token before sign-in
CSRF_HEADER = "X-CSRF-Token"
CSRF_FIELD = "csrf_token"  # the same token as a form field, for Phase 3 pages
COOKIE = {"secure": True, "httponly": True, "samesite": "lax"}
SESSION_HOURS = 12
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

# Failed sign-ins per account and per address (owner's answer, docs/checkpoints.md).
WINDOW = "interval '15 minutes'"
SLOW_AFTER, LOCK_AFTER = 5, 10

SCRYPT = {"n": 2**14, "r": 8, "p": 1}  # about 16 MB and 50 ms per hash


# --- secrets and hashes ---


def digest(value: str) -> str:
    """sha256 of a high-entropy token or an e-mail. Passwords use ``hash_password``."""
    return hashlib.sha256(value.encode("utf-8", "surrogatepass")).hexdigest()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode("utf-8", "surrogatepass"), salt=salt, **SCRYPT)
    n, r, p = SCRYPT.values()
    return f"scrypt${n}${r}${p}${salt.hex()}${key.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        name, n, r, p, salt, key = stored.split("$")
        key = bytes.fromhex(key)
        got = hashlib.scrypt(
            password.encode("utf-8", "surrogatepass"),
            salt=bytes.fromhex(salt),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(key),
        )
    except ValueError:
        return False
    return name == "scrypt" and hmac.compare_digest(got, key)


# Checked when the e-mail has no account, so both cases take the same time.
DUMMY_HASH = hash_password(secrets.token_urlsafe())


def csrf_for(seed: str) -> str:
    """The anti-forgery token for a session (or pre-session) cookie value."""
    return hmac.new(seed.encode(), b"dpdp-lens csrf", "sha256").hexdigest()


def create_invite(conn: Connection, created_by: int | None = None) -> tuple[str, str]:
    """A new single-use invite code (valid 14 days). Only its hash is stored."""
    code = secrets.token_urlsafe(18)
    expires = conn.execute(
        text(
            "INSERT INTO invite_codes (code_hash, created_by) VALUES (:h, :u)"
            " RETURNING expires_at"
        ),
        {"h": digest(code), "u": created_by},
    ).scalar()
    return code, f"{expires:%Y-%m-%d %H:%M %Z}"


# --- request helpers ---


def engine(request: Request) -> Engine:
    return request.app.state.engine


def client_address(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def log(conn: Connection, request: Request, action: str, **fields) -> None:
    """One audit row for this request, in the caller's transaction."""
    audit_log.record(conn, action, address=client_address(request), **fields)


def log_refusal(request: Request, action: str, **fields) -> None:
    """A refusal's own row, committed before the request fails."""
    with engine(request).begin() as c:
        log(c, request, action, **fields)


def session_user(request: Request) -> dict | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    with engine(request).connect() as c:
        row = (
            c.execute(
                text(
                    "SELECT u.id, u.email FROM sessions s JOIN users u ON u.id = s.user_id"
                    " WHERE s.token_hash = :h AND s.expires_at > now() AND NOT u.disabled"
                ),
                {"h": digest(token)},
            )
            .mappings()
            .first()
        )
    return dict(row) if row else None


def current_user(request: Request) -> dict:
    """Dependency: the signed-in user, or 401."""
    user = session_user(request)
    if user is None:
        raise HTTPException(401, "sign in first")
    return user


User = Annotated[dict, Depends(current_user)]


async def csrf_protect(request: Request) -> None:
    """App-wide dependency: a state-changing request must carry the anti-forgery token.

    The token is derived from a secret HttpOnly cookie (the session, or before sign-in
    the pre-session cookie), so another site can make the browser send the cookie but
    cannot know the token. It comes in the ``X-CSRF-Token`` header or a form field.
    """
    if request.method in SAFE_METHODS:
        return
    given = request.headers.get(CSRF_HEADER)
    kind = request.headers.get("content-type", "")
    if given is None and kind.startswith(
        ("application/x-www-form-urlencoded", "multipart/form-data")
    ):
        given = (await request.form()).get(CSRF_FIELD)
    # With a session cookie, only the session's token counts, never the pre-session one.
    seed = request.cookies.get(SESSION_COOKIE) or request.cookies.get(PRE_COOKIE)
    if not (
        seed
        and isinstance(given, str)
        and hmac.compare_digest(given.encode(), csrf_for(seed).encode())
    ):
        await run_in_threadpool(
            log_refusal,
            request,
            "csrf-refused",
            method=request.method,
            # The route template (/api/scans/{scan_id}), never the raw path.
            route=getattr(request.scope.get("route"), "path", "unrouted"),
        )
        raise HTTPException(403, "missing or wrong anti-forgery token")


def start_session(conn: Connection, user_id: int, response: Response) -> str:
    """A fresh session token in the cookie (never reused, so no fixation)."""
    token = secrets.token_urlsafe(32)
    conn.execute(
        text(
            "INSERT INTO sessions (token_hash, user_id, expires_at)"
            " VALUES (:h, :u, now() + make_interval(hours => :hours))"
        ),
        {"h": digest(token), "u": user_id, "hours": SESSION_HOURS},
    )
    response.set_cookie(SESSION_COOKIE, token, max_age=SESSION_HOURS * 3600, **COOKIE)
    response.delete_cookie(PRE_COOKIE, **COOKIE)
    return csrf_for(token)


# --- failed sign-ins ---


def sign_in_wait(conn: Connection, email_hash: str, address: str) -> int:
    """Seconds this attempt must wait: 0, a growing gap after 5 failures, 15 min after 10.

    Counted separately for the account and the address; the longer wait wins. Refused
    attempts are not recorded, so waiting is enough to be let in again.
    """
    wait = 0
    for column, value in (("email_hash", email_hash), ("address", address)):
        # Lock: the latest failure that was the 10th within 15 minutes; refused for
        # 15 minutes after it.
        locked = conn.execute(
            text(
                f"SELECT ceil(extract(epoch FROM max(f.at) + {WINDOW} - now()))"
                f" FROM sign_in_failures f WHERE f.{column} = :v AND f.at > now() - {WINDOW}"
                f" AND (SELECT count(*) FROM sign_in_failures g WHERE g.{column} = :v"
                f" AND g.at > f.at - {WINDOW} AND g.at <= f.at) >= :lock"
            ),
            {"v": value, "lock": LOCK_AFTER},
        ).scalar()
        # Slow: after 5 failures, wait 1, 2, 4, 8 ... seconds since the last one.
        n, since = conn.execute(
            text(
                "SELECT count(*), extract(epoch FROM now() - max(at))"
                f" FROM sign_in_failures WHERE {column} = :v AND at > now() - {WINDOW}"
            ),
            {"v": value},
        ).one()
        slow = 2 ** (n - SLOW_AFTER) - float(since) if n >= SLOW_AFTER else 0
        wait = max(wait, int(locked or 0), math.ceil(slow))
    return wait


# --- routes ---


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class SignUp(BaseModel):
    invite_code: str = Field(min_length=1, max_length=200)
    email: str = Field(max_length=254, pattern=r"^\s*[^@\s]+@[^@\s]+\s*$")
    password: str = Field(min_length=12, max_length=256)


router = APIRouter(prefix="/api")


@router.get("/session")
def session(request: Request, response: Response):
    """Who is signed in, and the anti-forgery token to send with the next POST."""
    if user := session_user(request):
        csrf = csrf_for(request.cookies[SESSION_COOKIE])
        return {"signed_in": True, "email": user["email"], "csrf_token": csrf}
    if SESSION_COOKIE in request.cookies:  # expired or ended: it would spoil the token
        response.delete_cookie(SESSION_COOKIE, **COOKIE)
    pre = request.cookies.get(PRE_COOKIE)
    if not pre:
        pre = secrets.token_urlsafe(32)
        response.set_cookie(PRE_COOKIE, pre, **COOKIE)
    return {"signed_in": False, "csrf_token": csrf_for(pre)}


@router.post("/sign-up", status_code=201)
def sign_up(body: SignUp, request: Request, response: Response):
    email, hashed = body.email.strip(), hash_password(body.password)
    user = None
    with engine(request).begin() as c:
        invite = c.execute(
            text(
                "SELECT id FROM invite_codes WHERE code_hash = :h AND used_at IS NULL"
                " AND expires_at > now() FOR UPDATE"
            ),
            {"h": digest(body.invite_code)},
        ).scalar()
        if invite:
            user = c.execute(
                text(
                    "INSERT INTO users (email, password_hash) VALUES (:e, :p)"
                    " ON CONFLICT DO NOTHING RETURNING id"
                ),
                {"e": email, "p": hashed},
            ).scalar()
        if user:
            c.execute(
                text(
                    "UPDATE invite_codes SET used_by = :u, used_at = now() WHERE id = :i"
                ),
                {"u": user, "i": invite},
            )
            csrf = start_session(c, user, response)
            log(c, request, "sign-up", actor=user)
        elif (
            invite
        ):  # e-mail taken: the code is spent anyway, so it cannot probe e-mails
            c.execute(
                text("UPDATE invite_codes SET used_at = now() WHERE id = :i"),
                {"i": invite},
            )
            log(c, request, "sign-up-refused", reason="email-taken")
        else:
            log(c, request, "sign-up-refused", reason="invite")
    if not user:  # one message for a bad code and a taken e-mail
        raise HTTPException(400, "sign-up refused: check the invite code and e-mail")
    return {"csrf_token": csrf}


@router.post("/sign-in")
def sign_in(body: Credentials, request: Request, response: Response):
    email_hash, address = digest(body.email.strip().lower()), client_address(request)
    ok, csrf = False, None
    with engine(request).begin() as c:
        # One attempt at a time per account, then per address (always in this order, so
        # no deadlock): parallel guesses cannot slip past the count.
        for key in (f"email:{email_hash}", f"address:{address}"):
            c.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
                {"k": key},
            )
        wait = sign_in_wait(c, email_hash, address)
        # Looked up on every attempt, refused or not, so the time is the same whether or
        # not the e-mail has an account. The audit row names the account, never the e-mail.
        user = (
            c.execute(
                text(
                    "SELECT id, password_hash FROM users"
                    " WHERE lower(email) = lower(:e) AND NOT disabled"
                ),
                {"e": body.email.strip()},
            )
            .mappings()
            .first()
        )
        actor = user["id"] if user else None
        if wait:
            log(c, request, "sign-in-refused", actor=actor, wait=wait)
        else:
            ok = verify_password(
                body.password, user["password_hash"] if user else DUMMY_HASH
            )
            ok = ok and user is not None
            if ok:
                c.execute(
                    text("DELETE FROM sign_in_failures WHERE email_hash = :h"),
                    {"h": email_hash},
                )
                csrf = start_session(c, user["id"], response)
                log(c, request, "sign-in", actor=user["id"])
            else:
                log(c, request, "sign-in-failed", actor=actor)
                # ponytail: old rows go on each failure; a timed clean-up if this grows.
                c.execute(
                    text(
                        "DELETE FROM sign_in_failures WHERE at < now() - interval '1 day'"
                    )
                )
                c.execute(
                    text(
                        "INSERT INTO sign_in_failures (email_hash, address) VALUES (:h, :a)"
                    ),
                    {"h": email_hash, "a": address},
                )
    if wait:  # the same answer whether or not the e-mail has an account
        raise HTTPException(
            429,
            f"too many failed sign-ins: try again in {wait} s",
            headers={"Retry-After": str(wait)},
        )
    if not ok:
        raise HTTPException(401, "wrong e-mail or password")
    return {"csrf_token": csrf}


@router.post("/sign-out")
def sign_out(request: Request, response: Response):
    if token := request.cookies.get(SESSION_COOKIE):
        with engine(request).begin() as c:
            user = c.execute(
                text("DELETE FROM sessions WHERE token_hash = :h RETURNING user_id"),
                {"h": digest(token)},
            ).scalar()
            log(c, request, "sign-out", actor=user)
    response.delete_cookie(SESSION_COOKIE, **COOKIE)
    return {"signed_in": False}
