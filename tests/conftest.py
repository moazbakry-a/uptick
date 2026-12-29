"""Shared test setup. The most important rule: no test may use the internet."""

import socket
import sqlite3

import pytest

from clients.raw_store import RawStore
from core.ai_services import SERVICES
from tests.fake_market import Run

LOCAL = {"127.0.0.1", "::1", "localhost"}


@pytest.fixture(autouse=True)
def no_internet(monkeypatch):
    """A real call would use up free limits, so every outside connection fails the test."""
    real_connect = socket.socket.connect

    def connect(self, address):
        if isinstance(address, tuple) and address[0] not in LOCAL:
            raise AssertionError(f"A test tried to use the internet: {address[0]}")
        return real_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", connect)


@pytest.fixture(autouse=True, scope="session")
def fast_database():
    """Test data may get lost if the power fails, so the database does not wait for the disk."""
    real_connect = sqlite3.connect

    def connect(*args, **options):
        db = real_connect(*args, **options)
        db.execute("PRAGMA synchronous = OFF")
        db.execute("PRAGMA journal_mode = MEMORY")
        return db

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sqlite3, "connect", connect)
        yield


@pytest.fixture
def no_other_settings(monkeypatch):
    """Settings of this computer may not change a test, and no test sees a real key."""
    names = ["AI_SERVICE", "DATA_FOLDER", "JSEARCH_API_KEY", "THEIRSTACK_API_KEY"]
    parts = ("API_KEY", "API_URL", "READER_MODEL", "AGENT_MODEL")
    for name in names + [service.setting(part) for service in SERVICES.values() for part in parts]:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def run(tmp_path):
    """Prepares one report with an invented market and the given decisions of the agent."""
    return lambda sites, *decisions, **options: Run(tmp_path, sites, *decisions, **options)


@pytest.fixture
def raw(tmp_path) -> RawStore:
    return RawStore(tmp_path / "raw")
