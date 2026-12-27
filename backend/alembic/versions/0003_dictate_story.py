"""Keep the cleaned story heading and the raw Dictate transcript.

Revision ID: 0003_dictate_story
Revises: 0002_recording_source
Create Date: 2026-12-27
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_dictate_story"
down_revision = "0002_recording_source"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("recordings", sa.Column("raw_transcript", sa.Text(), nullable=True))
    op.add_column("recordings", sa.Column("title", sa.String(160), nullable=True))


def downgrade() -> None:
    op.drop_column("recordings", "title")
    op.drop_column("recordings", "raw_transcript")
