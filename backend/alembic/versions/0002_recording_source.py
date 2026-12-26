"""Add source so saved stories remember whether they were recorded or uploaded.

Revision ID: 0002_recording_source
Revises: 0001_initial
Create Date: 2026-12-26
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_recording_source"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "recordings",
        sa.Column("source", sa.String(20), nullable=False, server_default="recording"),
    )


def downgrade() -> None:
    op.drop_column("recordings", "source")
