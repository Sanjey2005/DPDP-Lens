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
