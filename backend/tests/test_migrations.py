"""Tests for the Alembic migrations: they create and remove the schema, and match the models exactly."""

from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

from app import models  # noqa: F401  (registers tables on Base.metadata)
from app.db import Base

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture
def migration_db(tmp_path):
    """Alembic config pointing at a fresh, empty database file."""
    url = f"sqlite:///{(tmp_path / 'migrate.db').as_posix()}"
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg, create_engine(url)


def test_upgrade_creates_both_tables_and_the_category_index(migration_db):
    cfg, engine = migration_db
    command.upgrade(cfg, "head")

    insp = inspect(engine)
    assert {"recordings", "unanswered_questions"} <= set(insp.get_table_names())
    index_names = {index["name"] for index in insp.get_indexes("recordings")}
    assert "ix_recordings_category" in index_names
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
    assert "unanswered_questions" not in tables
    engine.dispose()
