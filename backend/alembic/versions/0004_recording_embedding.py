"""Store a Sarvam embedding vector on each saved recording.

Revision ID: 0004_recording_embedding
Revises: 0003_dictate_story
Create Date: 2026-12-27
"""
from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

revision = "0004_recording_embedding"
down_revision = "0003_dictate_story"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.add_column("recordings", sa.Column("embedding", Vector(768), nullable=True))
    op.add_column("recordings", sa.Column("embedding_model", sa.String(40), nullable=True))


def downgrade() -> None:
    op.drop_column("recordings", "embedding_model")
    op.drop_column("recordings", "embedding")
