"""Create recordings and unanswered_questions tables

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-25
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "recordings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("teller_name", sa.String(120), nullable=False),
        sa.Column("language_code", sa.String(10), nullable=False),
        sa.Column("category", sa.String(20), nullable=False),
        sa.Column("consent_given", sa.Boolean(), nullable=False),
        sa.Column("audio_filename", sa.String(255), nullable=False),
        sa.Column("audio_mime", sa.String(100), nullable=False),
        sa.Column("duration_seconds", sa.Float(), nullable=True),
        sa.Column("transcript", sa.Text(), nullable=True),
        sa.Column("english_translation", sa.Text(), nullable=True),
        sa.Column("transcript_status", sa.String(20), nullable=False),
        sa.Column("sarvam_job_id", sa.String(100), nullable=True),
        sa.Column("is_sample", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_recordings_category", "recordings", ["category"])

    op.create_table(
        "unanswered_questions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("language_code", sa.String(10), nullable=True),
        sa.Column(
            "answered_recording_id",
            sa.String(36),
            sa.ForeignKey("recordings.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("unanswered_questions")
    op.drop_index("ix_recordings_category", table_name="recordings")
    op.drop_table("recordings")
