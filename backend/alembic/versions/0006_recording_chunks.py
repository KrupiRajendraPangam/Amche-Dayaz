"""Store embedded transcript chunks for Ask retrieval.

Revision ID: 0006_recording_chunks
Revises: 0005_recording_audio_data
Create Date: 2026-12-28
"""
from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

revision = "0006_recording_chunks"
down_revision = "0005_recording_audio_data"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "recording_chunks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "recording_id",
            sa.String(36),
            sa.ForeignKey("recordings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("char_start", sa.Integer(), nullable=False),
        sa.Column("char_end", sa.Integer(), nullable=False),
        sa.Column("embedding", Vector(768), nullable=True),
        sa.Column("embedding_model", sa.String(40), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_recording_chunks_recording_id", "recording_chunks", ["recording_id"])


def downgrade() -> None:
    op.drop_index("ix_recording_chunks_recording_id", table_name="recording_chunks")
    op.drop_table("recording_chunks")
