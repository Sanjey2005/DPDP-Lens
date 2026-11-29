"""Sign-in sessions and failed sign-in attempts (task 2.3, the API).

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-29
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TABLES = """
-- One row per signed-in browser. Only the sha256 of the cookie's random token is kept,
-- so a copy of the database cannot be used to sign in.
CREATE TABLE sessions (
    token_hash text PRIMARY KEY CHECK (token_hash ~ '^[0-9a-f]{64}$'),
    user_id    bigint NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    CHECK (expires_at > created_at)
);
CREATE INDEX sessions_user ON sessions (user_id);

-- Failed sign-ins, counted per account and per address to slow and then refuse guessing.
-- The e-mail is stored as the sha256 of its lower-case form, not as text: the table
-- also records e-mails that have no account. Old rows are deleted by the API.
CREATE TABLE sign_in_failures (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    at         timestamptz NOT NULL DEFAULT now(),
    email_hash text NOT NULL CHECK (email_hash ~ '^[0-9a-f]{64}$'),
    address    text NOT NULL
);
CREATE INDEX sign_in_failures_email ON sign_in_failures (email_hash, at);
CREATE INDEX sign_in_failures_address ON sign_in_failures (address, at);
"""


def upgrade() -> None:
    op.get_bind().connection.dbapi_connection.cursor().execute(TABLES)


def downgrade() -> None:
    op.execute("DROP TABLE sign_in_failures")
    op.execute("DROP TABLE sessions")
