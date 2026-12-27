"""Store each saved recording's original audio in Postgres.

Revision ID: 0005_recording_audio_data
Revises: 0004_recording_embedding
Create Date: 2026-12-27
"""
from alembic import op
import sqlalchemy as sa

revision = "0005_recording_audio_data"
down_revision = "0004_recording_embedding"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("recordings", sa.Column("audio_data", sa.LargeBinary(), nullable=True))


def downgrade() -> None:
    op.drop_column("recordings", "audio_data")
