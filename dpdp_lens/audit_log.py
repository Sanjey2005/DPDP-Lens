"""The append-only audit log: one row per action, written by ``record``.

The table and the trigger that refuses UPDATE, DELETE and TRUNCATE are in migration
0001. Never put passwords, invite codes, session or anti-forgery tokens, cookie values,
an e-mail (not even hashed), a raw request path, or a scanned site's name into a row. Docs:
docs/how-it-works/audit-log.md.
"""

import ipaddress
import json

from sqlalchemy import Connection, text

# The fixed vocabulary. A refusal's action ends in "-refused"; why goes in detail.
ACTIONS = frozenset(
    {
        "sign-up",  # an account was made with an invite (actor: the new user)
        "sign-up-refused",  # detail.reason: invite (bad, used or expired) or email-taken
        "sign-in",  # actor: the user
        "sign-in-failed",  # wrong e-mail or password; actor: the account, if one exists
        "sign-in-refused",  # slowed or locked; actor as above; detail.wait (s)
        "sign-out",  # actor: the session's user, if the session still existed
        "csrf-refused",  # missing or wrong anti-forgery token; detail.method, .route
        "scan-submitted",  # target: the new scan id
        # detail.reason: bad-url, bad-port, internal-name, private-address, no-address,
        # deny-list or daily-limit; detail.address_type: loopback, private, ... if one was seen
        "scan-refused",
        # A request of a scan that was refused as request forgery (task 2.6). Actor: the
        # scan's owner; target: the scan id; detail: reason, stage (collector or proxy;
        # the API's own refusals are scan-refused), kind (navigation, redirect, websocket,
        # subresource, robots, or tunnel: a CONNECT seen only in the proxy's log, task 4.8)
        # and address_type (when known).
        "request-blocked",
        # The proxy's refusal log may lack some of this scan's refusals (task 4.8): its
        # volume was full (detail.reason: full) or it was emptied during the scan
        # (rotated). Actor: the scan's owner; target: the scan id.
        "proxy-log-incomplete",
        "not-found",  # not the user's scan, or no such scan or file; detail.route
        "report-viewed",  # target: the scan id
        "report-refused",  # the report is not ready yet; detail.reason: not-ready
        "evidence-viewed",  # target: the scan id; detail.name: the evidence file name
        # detail.scope: scan (target: its id) or evidence (detail.rows, .files; with
        # --older-than also .older_than_days and .scans, the old scans unlinked), or
        # evidence with .files_failed (paths) when files could not be deleted
        "purge",
        "purge-refused",  # the scan or its job is running; detail.reason: running
    }
)


def record(
    conn: Connection,
    action: str,
    *,
    actor: int | None = None,
    target: str | None = None,
    address: str | None = None,
    **detail,
) -> None:
    """Add one row, inside the caller's transaction (it commits or fails with it)."""
    if action not in ACTIONS:
        raise ValueError(f"unknown audit action {action!r}")
    try:  # an inet column: anything that is not an IP address (a test client) is NULL
        address = str(ipaddress.ip_address(address)) if address else None
    except ValueError:
        address = None
    conn.execute(
        text(
            "INSERT INTO audit_log (actor_user_id, action, target, detail, request_address)"
            " VALUES (:u, :a, :t, CAST(:d AS jsonb), CAST(:ip AS inet))"
        ),
        {"u": actor, "a": action, "t": target, "d": json.dumps(detail), "ip": address},
    )
