"""Alembic environment: online only, URL from the config or else DPDP_DATABASE_URL.

Offline ``--sql`` output is not supported: the initial migration sends its DDL straight
to the driver. Run migrations as the database owner, never as the app's account
(database.md). After them, the app account's password is set from
``DPDP_APP_DB_PASSWORD`` when that is given, so a changed password takes effect at the
next upgrade.
"""

import os

from alembic import context
from psycopg import sql
from sqlalchemy import create_engine

from dpdp_lens.db import APP_ROLE, database_url


def set_app_password(raw) -> None:
    password = os.environ.get("DPDP_APP_DB_PASSWORD")
    if not password:
        return
    cur = raw.cursor()
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (APP_ROLE,))
    if cur.fetchone() is None:  # migrated down below 0003
        return
    # Hashed here (SCRAM, by libpq), so the server and its logs never see the password.
    hashed = raw.pgconn.encrypt_password(
        password.encode(), APP_ROLE.encode(), b"scram-sha-256"
    ).decode()
    cur.execute(
        sql.SQL("ALTER ROLE {} PASSWORD {}").format(
            sql.Identifier(APP_ROLE), sql.Literal(hashed)
        )
    )
    raw.commit()


cfg = context.config
if context.is_offline_mode():
    raise SystemExit("offline (--sql) migrations are not supported")
# get_section, not get_main_option: with only pyproject.toml there is no ini section.
url = (cfg.get_section(cfg.config_ini_section) or {}).get(
    "sqlalchemy.url"
) or database_url()
with create_engine(url).connect() as connection:
    context.configure(connection=connection, transaction_per_migration=True)
    with context.begin_transaction():
        context.run_migrations()
    set_app_password(connection.connection.dbapi_connection)
