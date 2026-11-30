"""The PostgreSQL database: connection URL and migrations.

The schema lives in the Alembic migrations under ``migrations/versions``; see
``docs/how-it-works/database.md``. Evidence files stay on disk, named by their sha256,
and the database refers to them by that hash.
"""

import os
from pathlib import Path

from alembic import command
from alembic.config import Config

MIGRATIONS = Path(__file__).parent / "migrations"
# Advisory lock key for evidence files: a worker storing evidence holds it shared (until
# its transaction commits), `dpdp purge` holds it exclusive. Any fixed number works.
EVIDENCE_LOCK = 0x44504450  # "DPDP"
# The proxy's refusal log (task 4.8): every scan that reads it holds this shared; the
# worker that empties it takes it exclusive, so no running scan loses its lines.
PROXY_LOG_LOCK = 0x50524F58  # "PROX"
# The app's own account (migration 0003): insert-only on the audit log, owns nothing.
APP_ROLE = "dpdp_app"


def database_url() -> str:
    """The app's database URL, from ``DPDP_DATABASE_URL`` (see ``.env.example``)."""
    url = os.environ.get("DPDP_DATABASE_URL")
    if not url:
        raise RuntimeError("DPDP_DATABASE_URL is not set")
    return url


def alembic_config(url: str | None = None) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS))
    # ConfigParser treats % as interpolation, so a password with % must be escaped.
    cfg.set_main_option("sqlalchemy.url", (url or database_url()).replace("%", "%%"))
    return cfg


def upgrade(url: str | None = None, revision: str = "head") -> None:
    command.upgrade(alembic_config(url), revision)


def downgrade(url: str | None = None, revision: str = "base") -> None:
    command.downgrade(alembic_config(url), revision)
