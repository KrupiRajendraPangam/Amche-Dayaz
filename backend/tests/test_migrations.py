"""Tests for the Alembic migrations: they create and remove the schema, and match the models exactly."""

import os
from datetime import datetime, timedelta, timezone

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app import models
from app.auth import caller_from_token, hash_token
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
    assert {
        "families",
        "family_members",
        "member_devices",
        "recordings",
        "recording_chunks",
        "unanswered_questions",
        "voice_profiles",
        "voice_chunks",
        "voice_messages",
    } <= set(insp.get_table_names())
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
    assert "member_devices" not in tables
    assert "voice_profiles" not in tables
    assert "voice_chunks" not in tables
    assert "voice_messages" not in tables
    engine.dispose()


def test_member_devices_migration_keeps_sign_ins_in_both_directions(migration_db):
    cfg, engine = migration_db
    command.upgrade(cfg, "0007_families")
    old = "2026-12-28T00:00:00+00:00"
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO families (id, name, invite_code_hash, invite_code_expires_at, created_at) VALUES "
                "('fam-1', 'Pangam', :open_hash, NULL, :old), ('fam-2', 'Other', :dated_hash, :dated, :old)"
            ),
            {"open_hash": "a" * 64, "dated_hash": "b" * 64, "dated": "2027-01-01T00:00:00+00:00", "old": old},
        )
        connection.execute(
            text(
                "INSERT INTO family_members (id, family_id, name, role, token_hash, created_at) VALUES "
                "('mem-1', 'fam-1', 'Aai', 'editor', :first, :old), ('mem-2', 'fam-1', 'Pai', 'listener', :second, :old)"
            ),
            {"first": hash_token("aai-token"), "second": hash_token("pai-token"), "old": old},
        )

    command.upgrade(cfg, "head")

    with Session(engine) as db:
        caller = caller_from_token(db, "aai-token")
        assert (caller.member.id, caller.member.role, caller.family.id) == ("mem-1", "editor", "fam-1")
        left = db.get(models.Family, "fam-1").invite_code_expires_at - datetime.now(timezone.utc)
        assert timedelta(days=6, hours=23) < left <= timedelta(days=7)
        assert db.get(models.Family, "fam-2").invite_code_expires_at == datetime(2027, 1, 1, tzinfo=timezone.utc)
        # A second device, and a member with none, for the downgrade.
        db.add(models.MemberDevice(member_id="mem-1", token_hash=hash_token("phone-token")))
        db.query(models.MemberDevice).filter_by(member_id="mem-2").delete()
        db.commit()

    command.downgrade(cfg, "0007_families")

    with engine.connect() as connection:
        hashes = dict(connection.execute(text("SELECT id, token_hash FROM family_members")).tuples().all())
    engine.dispose()

    assert hashes["mem-1"] == hash_token("aai-token")
    assert len(hashes["mem-2"]) == 64 and hashes["mem-2"] != hash_token("pai-token")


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
