"""Tests for settings loading in app/config.py."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import Settings


def test_missing_sarvam_key_fails_validation(monkeypatch):
    monkeypatch.delenv("SARVAM_API_KEY")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_missing_edit_passcode_fails_validation(monkeypatch):
    monkeypatch.delenv("EDIT_PASSCODE")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_defaults_match_the_plan(monkeypatch):
    monkeypatch.delenv("DATABASE_URL")
    monkeypatch.delenv("RECORDINGS_DIR")
    settings = Settings(_env_file=None)

    assert settings.max_upload_mb == 25
    assert settings.max_rest_audio_seconds == 30.0
    assert settings.max_audio_seconds == 7200
    assert settings.transcribe_rate_limit == "10/minute"
    assert settings.database_url.startswith("postgresql+psycopg://")
    assert settings.database_url.endswith("/aamchem")
    assert settings.recordings_dir.name == "recordings"


def test_environment_variables_override_defaults(monkeypatch, tmp_path):
    monkeypatch.setenv("MAX_UPLOAD_MB", "5")
    monkeypatch.setenv("RECORDINGS_DIR", str(tmp_path / "audio"))
    monkeypatch.setenv("TRANSCRIBE_RATE_LIMIT", "3/minute")
    settings = Settings(_env_file=None)

    assert settings.max_upload_mb == 5
    assert settings.recordings_dir == tmp_path / "audio"
    assert settings.transcribe_rate_limit == "3/minute"
