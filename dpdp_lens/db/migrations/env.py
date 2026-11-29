"""Alembic environment: online only, URL from the config or else DPDP_DATABASE_URL.

Offline ``--sql`` output is not supported: the initial migration sends its DDL straight
to the driver.
"""

from alembic import context
from sqlalchemy import create_engine

from dpdp_lens.db import database_url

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
