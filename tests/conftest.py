import pytest
from fakesites.server import FakeWeb


@pytest.fixture
def fake_web():
    """The fake internet: a local proxy serving every fake site and tracker host."""
    with FakeWeb() as web:
        yield web
