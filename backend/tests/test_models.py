"""Tests for the database models' default values, using a temporary migrated database."""

import os
import uuid

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.models import Family, Recording, UnansweredQuestion
from tests.conftest import BACKEND_DIR


def _migrate_url() -> str:
    return make_url(os.environ["DATABASE_URL"]).set(database="aamchem_migrate").render_as_string(hide_password=False)


@pytest.fixture
def migrated_session():
    admin_url = make_url(os.environ["DATABASE_URL"]).set(database="postgres")
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text("DROP DATABASE IF EXISTS aamchem_migrate"))
        connection.execute(text("CREATE DATABASE aamchem_migrate"))
    admin.dispose()

    url = _migrate_url()
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")

    engine = create_engine(url)
    with Session(engine) as session:
        yield session
    engine.dispose()


def _family(session) -> Family:
    family = Family(name="Test family", invite_code_hash="a" * 64)
    session.add(family)
    session.flush()
    return family


def test_recording_gets_uuid_and_pending_status(migrated_session):
    recording = Recording(
        family_id=_family(migrated_session).id,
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
    assert recording.embedding is None
    assert recording.created_at is not None
    assert recording.updated_at is not None


def test_unanswered_question_gets_uuid_and_timestamp(migrated_session):
    question = UnansweredQuestion(
        family_id=_family(migrated_session).id,
        question_text="Gudi Padwa cha prasad kay asto?",
        language_code="kok-IN",
    )
    migrated_session.add(question)
    migrated_session.flush()

    assert uuid.UUID(question.id).version == 4
    assert question.answered_recording_id is None
    assert question.created_at is not None
