"""The app's own database account, which can only add to and read the audit log (task 4.8).

Two accounts from here on:

- the **owner** (``POSTGRES_USER``, the account that runs these migrations) owns every
  table, the audit log's trigger included;
- ``dpdp_app``, the account the API, the workers and the CLI use. It reads and writes
  the app's tables, but on ``audit_log`` it has only ``SELECT`` and ``INSERT``: no
  ``UPDATE``, ``DELETE`` or ``TRUNCATE``, and as it does not own the table it cannot
  drop it, disable its trigger or grant itself more. No sequence rights either: an
  identity column needs none for ``INSERT``, so the app cannot burn audit ids.

Tables made by later migrations get the same rights through default privileges (a test
checks every table's rights, so an append-only table cannot be added by mistake). The
password is set by ``env.py`` on every upgrade, from ``DPDP_APP_DB_PASSWORD``. Nothing
is moved or rewritten, so existing rows stay as they are. Docs: database.md.

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-30
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

APP_ROLE = "dpdp_app"  # also in env.py

UPGRADE = f"""
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN
        CREATE ROLE {APP_ROLE} LOGIN;
    END IF;
END
$$;
-- Whatever the role was before: a plain login, nothing more.
ALTER ROLE {APP_ROLE} WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION
    NOBYPASSRLS NOINHERIT;
-- ...and a member of no other role: NOINHERIT alone still allows SET ROLE to one.
DO $$
DECLARE m record;
BEGIN
    FOR m IN SELECT roleid::regrole AS role, grantor::regrole AS grantor
             FROM pg_auth_members WHERE member = '{APP_ROLE}'::regrole LOOP
        EXECUTE format('REVOKE %s FROM {APP_ROLE} GRANTED BY %s', m.role, m.grantor);
    END LOOP;
END
$$;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {APP_ROLE};
REVOKE UPDATE, DELETE ON audit_log FROM {APP_ROLE};
REVOKE ALL ON alembic_version FROM {APP_ROLE};
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {APP_ROLE};
"""


def upgrade() -> None:
    op.get_bind().connection.dbapi_connection.cursor().execute(UPGRADE)


# Roles belong to the whole server, not to this database. DROP OWNED takes away the
# role's rights and default privileges here; the role itself is dropped only if nothing
# else on the server still refers to it (rights in another database, an object it owns,
# a membership), else it is kept, without a login, and a notice says so.
DOWNGRADE = f"""
DROP OWNED BY {APP_ROLE};
DO $$
BEGIN
    IF EXISTS (SELECT FROM pg_shdepend d WHERE d.refobjid = '{APP_ROLE}'::regrole
               AND d.dbid <> (SELECT oid FROM pg_database WHERE datname = current_database()))
       OR EXISTS (SELECT FROM pg_auth_members
                  WHERE member = '{APP_ROLE}'::regrole OR roleid = '{APP_ROLE}'::regrole) THEN
        ALTER ROLE {APP_ROLE} NOLOGIN;
        RAISE NOTICE '{APP_ROLE} is still used outside this database: kept, without login';
    ELSE
        DROP ROLE {APP_ROLE};
    END IF;
END
$$;
"""


def downgrade() -> None:
    op.get_bind().connection.dbapi_connection.cursor().execute(DOWNGRADE)
