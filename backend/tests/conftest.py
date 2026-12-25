"""Shared test setup: temporary storage, a fake Sarvam client, and a reset rate limiter for each test."""

import os
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

# Set these before the app is imported: settings and the database engine are created on import.
_TMP = Path(tempfile.mkdtemp(prefix="aamchem-tests-"))
os.environ["SARVAM_API_KEY"] = "test-key"
os.environ["EDIT_PASSCODE"] = "test-passcode"
os.environ["DATABASE_URL"] = f"sqlite:///{(_TMP / 'test.db').as_posix()}"
os.environ["RECORDINGS_DIR"] = str(_TMP / "recordings")

from app import sarvam_client  # noqa: E402
from app.db import Base, engine  # noqa: E402
from app.main import limiter, settings  # noqa: E402


class FakeSpeechToText:
    """Records each call and returns a canned transcript (or raises a preset error)."""

    def __init__(self):
        self.calls = []
        self.error = None
        self.response = SimpleNamespace(transcript="नमस्ते", language_code="kok-IN", request_id="req-1")

    def transcribe(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.response


class FakeSarvamClient:
    def __init__(self):
        self.speech_to_text = FakeSpeechToText()


@pytest.fixture(scope="session", autouse=True)
def create_test_tables():
    Base.metadata.create_all(engine)
    yield


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    limiter.reset()
    yield


@pytest.fixture
def fake_sarvam(monkeypatch):
    """Replaces the real Sarvam client so no test calls the network or spends credits."""
    client = FakeSarvamClient()
    monkeypatch.setattr(sarvam_client, "get_client", lambda: client)
    return client.speech_to_text


@pytest.fixture
def recordings_dir() -> Path:
    return settings.recordings_dir
