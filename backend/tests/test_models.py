"""Tests for the database models' default values, using a temporary migrated database."""

import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models import Recording, UnansweredQuestion

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture
def migrated_session(tmp_path):
    url = f"sqlite:///{(tmp_path / 'models.db').as_posix()}"
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")

    engine = create_engine(url)
    with Session(engine) as session:
        yield session
    engine.dispose()


def test_recording_gets_uuid_and_pending_status(migrated_session):
    recording = Recording(
        teller_name="Aai",
        language_code="kok-IN",
        category="story",
        consent_given=True,
        audio_filename="rec.wav",
        audio_mime="audio/wav",
    )
    migrated_session.add(recording)
    migrated_session.flush()

    assert uuid.UUID(recording.id).version == 4
    assert recording.transcript_status == "pending"
    assert recording.is_sample is False
    assert recording.created_at is not None
    assert recording.updated_at is not None


def test_unanswered_question_gets_uuid_and_timestamp(migrated_session):
    question = UnansweredQuestion(question_text="Gudi Padwa cha prasad kay asto?", language_code="kok-IN")
    migrated_session.add(question)
    migrated_session.flush()

    assert uuid.UUID(question.id).version == 4
    assert question.answered_recording_id is None
    assert question.created_at is not None
