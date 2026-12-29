"""Tests for settings loading in app/config.py."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import Settings


def test_missing_sarvam_key_fails_validation(monkeypatch):
    monkeypatch.delenv("SARVAM_API_KEY")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_missing_invite_code_pepper_fails_validation(monkeypatch):
    monkeypatch.delenv("INVITE_CODE_PEPPER")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_short_invite_code_pepper_fails_validation(monkeypatch):
    monkeypatch.setenv("INVITE_CODE_PEPPER", "too-short")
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
    assert settings.chunk_chars == 800
    assert settings.chunk_min_chars == 150
    assert settings.chunk_overlap_sentences == 1
    assert settings.ask_vector_candidates == 24
    assert settings.ask_rerank_candidates == 12
    assert settings.ask_chunks_per_recording == 2


@pytest.mark.parametrize(
    ("incoming", "expected"),
    [
        (
            "postgresql://aamchem:secret@dpg-example:5432/aamchem",
            "postgresql+psycopg://aamchem:secret@dpg-example:5432/aamchem",
        ),
        (
            "postgres://aamchem:secret@dpg-example:5432/aamchem",
            "postgresql+psycopg://aamchem:secret@dpg-example:5432/aamchem",
        ),
        (
            "postgresql+psycopg://aamchem:aamchem@localhost:5432/aamchem",
            "postgresql+psycopg://aamchem:aamchem@localhost:5432/aamchem",
        ),
    ],
)
def test_database_url_uses_the_psycopg_driver(monkeypatch, incoming, expected):
    monkeypatch.setenv("DATABASE_URL", incoming)
    settings = Settings(_env_file=None)
    assert settings.database_url == expected


def test_environment_variables_override_defaults(monkeypatch, tmp_path):
    monkeypatch.setenv("MAX_UPLOAD_MB", "5")
    monkeypatch.setenv("RECORDINGS_DIR", str(tmp_path / "audio"))
    monkeypatch.setenv("TRANSCRIBE_RATE_LIMIT", "3/minute")
    settings = Settings(_env_file=None)

    assert settings.max_upload_mb == 5
    assert settings.recordings_dir == tmp_path / "audio"
    assert settings.transcribe_rate_limit == "3/minute"
