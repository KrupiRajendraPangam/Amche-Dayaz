"""Tests for the Alembic migrations: they create and remove the schema, and match the models exactly."""

import os

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from app import models  # noqa: F401  (registers tables on Base.metadata)
from app.db import Base
from tests.conftest import BACKEND_DIR


@pytest.fixture
def migration_db():
    """Alembic config pointing at a fresh, empty Postgres database."""
    admin_url = make_url(os.environ["DATABASE_URL"]).set(database="postgres")
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text("DROP DATABASE IF EXISTS aamchem_migrate"))
        connection.execute(text("CREATE DATABASE aamchem_migrate"))
    admin.dispose()

    url = make_url(os.environ["DATABASE_URL"]).set(database="aamchem_migrate").render_as_string(hide_password=False)
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    engine = create_engine(url)
    yield cfg, engine
    engine.dispose()


def test_upgrade_creates_both_tables_and_the_category_index(migration_db):
    cfg, engine = migration_db
    command.upgrade(cfg, "head")

    insp = inspect(engine)
    assert {"families", "family_members", "recordings", "recording_chunks", "unanswered_questions"} <= set(
        insp.get_table_names()
    )
    assert "family_id" in {column["name"] for column in insp.get_columns("recordings")}
    assert "family_id" in {column["name"] for column in insp.get_columns("unanswered_questions")}
    chunk_indexes = {index["name"] for index in insp.get_indexes("recording_chunks")}
    assert "ix_recording_chunks_recording_id" in chunk_indexes
    index_names = {index["name"] for index in insp.get_indexes("recordings")}
    assert "ix_recordings_category" in index_names
    columns = {column["name"] for column in insp.get_columns("recordings")}
    assert {"embedding", "embedding_model", "audio_data"} <= columns
    engine.dispose()


def test_migrated_schema_matches_the_models(migration_db):
    cfg, engine = migration_db
    command.upgrade(cfg, "head")

    with engine.connect() as connection:
        differences = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    engine.dispose()

    assert differences == [], f"Models and migrations have drifted apart: {differences}"


def test_downgrade_removes_both_tables(migration_db):
    cfg, engine = migration_db
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")

    tables = set(inspect(engine).get_table_names())
    assert "recordings" not in tables
    assert "recording_chunks" not in tables
    assert "unanswered_questions" not in tables
    assert "families" not in tables
    assert "family_members" not in tables
    engine.dispose()


def test_migration_assigns_existing_rows_to_the_default_family(migration_db):
    cfg, engine = migration_db
    command.upgrade(cfg, "0006_recording_chunks")
    now = "2026-12-28T00:00:00+00:00"
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO recordings (id, teller_name, language_code, category, consent_given, "
                "audio_filename, audio_mime, source, transcript_status, is_sample, created_at, updated_at) "
                "VALUES ('rec-1', 'Aai', 'kok-IN', 'story', true, 'rec.wav', 'audio/wav', 'upload', "
                "'ready', false, :now, :now)"
            ),
            {"now": now},
        )
        connection.execute(
            text(
                "INSERT INTO unanswered_questions (id, question_text, language_code, created_at) "
                "VALUES ('q-1', 'What did Aai say?', 'kok-IN', :now)"
            ),
            {"now": now},
        )

    command.upgrade(cfg, "head")

    with engine.connect() as connection:
        family = connection.execute(text("SELECT id, name FROM families")).one()
        recording_family = connection.execute(text("SELECT family_id FROM recordings WHERE id = 'rec-1'")).scalar()
        question_family = connection.execute(
            text("SELECT family_id FROM unanswered_questions WHERE id = 'q-1'")
        ).scalar()
    engine.dispose()

    assert family.name == "Our family"
    assert recording_family == family.id
    assert question_family == family.id
