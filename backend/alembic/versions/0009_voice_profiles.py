"""Add cloned voice profiles, their transcript chunks, and conversation messages.

Revision ID: 0009_voice_profiles
Revises: 0008_member_devices
Create Date: 2026-12-29
"""

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

revision = "0009_voice_profiles"
down_revision = "0008_member_devices"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "voice_profiles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("family_id", sa.String(36), sa.ForeignKey("families.id"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("language_code", sa.String(10), nullable=False),
        sa.Column("voice_id", sa.String(80), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("transcript", sa.Text(), nullable=True),
        sa.Column("raw_transcript", sa.Text(), nullable=True),
        sa.Column("consent_given", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("family_members.id"), nullable=False),
        sa.Column("audio_filename", sa.String(255), nullable=False),
        sa.Column("audio_mime", sa.String(100), nullable=False),
        sa.Column("audio_data", sa.LargeBinary(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('preparing', 'preview', 'ready', 'failed')",
            name="ck_voice_profiles_status",
        ),
    )
    op.create_index("ix_voice_profiles_family_id", "voice_profiles", ["family_id"])
    op.create_index("ix_voice_profiles_created_by", "voice_profiles", ["created_by"])

    op.create_table(
        "voice_chunks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "voice_profile_id",
            sa.String(36),
            sa.ForeignKey("voice_profiles.id", ondelete="CASCADE"),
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
    op.create_index("ix_voice_chunks_voice_profile_id", "voice_chunks", ["voice_profile_id"])

    op.create_table(
        "voice_messages",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "voice_profile_id",
            sa.String(36),
            sa.ForeignKey("voice_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("matched_chunk_index", sa.Integer(), nullable=True),
        sa.Column("audio_data", sa.LargeBinary(), nullable=True),
        sa.Column("audio_mime", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="ck_voice_messages_role"),
    )
    op.create_index("ix_voice_messages_voice_profile_id", "voice_messages", ["voice_profile_id"])


def downgrade() -> None:
    op.drop_index("ix_voice_messages_voice_profile_id", table_name="voice_messages")
    op.drop_table("voice_messages")
    op.drop_index("ix_voice_chunks_voice_profile_id", table_name="voice_chunks")
    op.drop_table("voice_chunks")
    op.drop_index("ix_voice_profiles_created_by", table_name="voice_profiles")
    op.drop_index("ix_voice_profiles_family_id", table_name="voice_profiles")
    op.drop_table("voice_profiles")
