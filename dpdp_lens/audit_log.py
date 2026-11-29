"""The append-only audit log: one row per action, written by ``record``.

The table and the trigger that refuses UPDATE, DELETE and TRUNCATE are in migration
0001. Never put passwords, invite codes, session or anti-forgery tokens, cookie values,
a failed sign-in's e-mail, or a scanned site's name into a row. Docs:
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
        "sign-in-failed",  # wrong e-mail or password; detail.email_hash, no actor
        "sign-in-refused",  # slowed or locked; detail.email_hash, detail.wait (s)
        "sign-out",  # actor: the session's user, if the session still existed
        "csrf-refused",  # missing or wrong anti-forgery token; detail.method, .path
        "scan-submitted",  # target: the new scan id
        "scan-refused",  # detail.reason: bad-url, deny-list or daily-limit
        "not-found",  # not the user's scan, or no such scan or file; detail.route
        "report-viewed",  # target: the scan id
        "evidence-viewed",  # target: the scan id; detail.name: the evidence file name
        "purge",  # detail.scope: scan (target: its id) or evidence (detail.rows, .files)
        "purge-refused",  # a running scan cannot be deleted; detail.reason: running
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
