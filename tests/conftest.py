import pytest
from fakesites.server import FakeWeb

from dpdp_lens.collect import urlcheck

# What names resolve to in tests: no test asks a real DNS server (rule 8.1). A name not
# listed gets one public address, which nothing ever connects to.
FAKE_DNS = {
    "private.example.test": ["10.0.0.5"],
    "two.example.test": ["100.0.0.1", "127.0.0.1"],
}
PUBLIC = ["100.0.0.1"]


@pytest.fixture(autouse=True)
def fake_dns(monkeypatch):
    monkeypatch.setattr(urlcheck, "resolve", lambda host: FAKE_DNS.get(host, PUBLIC))


@pytest.fixture(autouse=True)
def no_language_model(monkeypatch, tmp_path):
    """No test reaches a real language model or the real reply store: no key from the
    environment or .env, patterns mode unless a test says otherwise (task 3.7)."""
    from dpdp_lens.policy import llm

    for name in ("GROQ_API_KEY", "DPDP_POLICY_MODE", "DPDP_LLM_PROVIDER",
                 "DPDP_LLM_MODEL", "DPDP_LLM_URL", "DPDP_LLM_STORE",
                 "DPDP_LLM_DAILY_TOKENS"):  # fmt: skip
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(llm, "ENV_FILE", tmp_path / "no.env")
    monkeypatch.setattr(llm, "STORE", tmp_path / "llm-store")


@pytest.fixture
def fake_web():
    """The fake internet: a local proxy serving every fake site and tracker host."""
    with FakeWeb() as web:
        yield web


@pytest.fixture(scope="session")
def postgres_url():
    """A throwaway PostgreSQL: DPDP_TEST_DATABASE_URL if set, else a docker container.

    The container gets a random local port and is removed afterwards. It never uses the
    system Postgres or any other running container.
    """
    import os
    import shutil
    import subprocess
    import time

    import psycopg

    url = os.environ.get("DPDP_TEST_DATABASE_URL")
    if url:
        if url == os.environ.get("DPDP_DATABASE_URL"):
            pytest.fail(
                "DPDP_TEST_DATABASE_URL is the app database; the tests would wipe it"
            )
        yield url
        return
    if not shutil.which("docker"):
        if os.environ.get("DPDP_SKIP_DB_TESTS") == "1":
            pytest.skip("DPDP_SKIP_DB_TESTS=1")
        pytest.fail(
            "database tests need DPDP_TEST_DATABASE_URL or docker "
            "(set DPDP_SKIP_DB_TESTS=1 to skip them on purpose)"
        )
    name = f"dpdp-test-pg-{os.getpid()}"
    subprocess.run(
        ["docker", "run", "-d", "--rm", "--name", name, "-e", "POSTGRES_PASSWORD=test",
         "-p", "127.0.0.1::5432", "postgres:17-alpine"],
        check=True, capture_output=True,
    )  # fmt: skip
    try:
        port = subprocess.run(
            ["docker", "port", name, "5432/tcp"],
            check=True, capture_output=True, text=True,
        ).stdout.split()[0].rsplit(":", 1)[1]  # fmt: skip
        dsn = f"postgresql://postgres:test@127.0.0.1:{port}/postgres"
        deadline = time.monotonic() + 60
        while True:
            try:
                psycopg.connect(dsn, connect_timeout=2).close()
                break
            except psycopg.OperationalError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.5)
        yield dsn.replace("postgresql://", "postgresql+psycopg://", 1)
    finally:
        subprocess.run(["docker", "rm", "-f", name], check=False, capture_output=True)


APP_DB_PASSWORD = "apptest1"  # the throwaway database's app account (migration 0003)


@pytest.fixture
def app_db_url(postgres_url, monkeypatch):
    """The throwaway database at head, as the app's own account ``dpdp_app``: what the
    API, the workers and the CLI use. ``postgres_url`` stays the owner (migrations and
    test set-up, such as TRUNCATE, which the app account may not do)."""
    from sqlalchemy.engine import make_url

    from dpdp_lens import db

    monkeypatch.setenv("DPDP_APP_DB_PASSWORD", APP_DB_PASSWORD)
    db.upgrade(postgres_url)  # env.py sets the password
    url = make_url(postgres_url).set(username=db.APP_ROLE, password=APP_DB_PASSWORD)
    return url.render_as_string(hide_password=False)


def as_owner(url, statement):
    """Run one statement as the owner (test set-up the app account may not do)."""
    from sqlalchemy import create_engine, text

    engine = create_engine(url)
    try:
        with engine.begin() as c:
            c.execute(text(statement))
    finally:
        engine.dispose()
