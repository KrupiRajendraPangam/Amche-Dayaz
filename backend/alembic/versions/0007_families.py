"""Give each family its own private book.

Revision ID: 0007_families
Revises: 0006_recording_chunks
Create Date: 2026-12-28
"""
import secrets
import uuid
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa

revision = "0007_families"
down_revision = "0006_recording_chunks"
branch_labels = None
depends_on = None

DEFAULT_FAMILY_NAME = "Our family"


def upgrade() -> None:
    op.create_table(
        "families",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("invite_code_hash", sa.String(64), nullable=False),
        sa.Column("invite_code_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("invite_code_hash"),
    )
    op.create_table(
        "family_members",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("family_id", sa.String(36), sa.ForeignKey("families.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("token_hash"),
        sa.CheckConstraint("role IN ('editor', 'listener')", name="ck_family_members_role"),
    )
    op.create_index("ix_family_members_family_id", "family_members", ["family_id"])

    # Nobody can join with this hash. `python -m app.claim_family` issues a real code later.
    family_id = str(uuid.uuid4())
    op.get_bind().execute(
        sa.text(
            "INSERT INTO families (id, name, invite_code_hash, invite_code_expires_at, created_at) "
            "VALUES (:id, :name, :invite_code_hash, NULL, :created_at)"
        ),
        {
            "id": family_id,
            "name": DEFAULT_FAMILY_NAME,
            "invite_code_hash": secrets.token_hex(32),
            "created_at": datetime.now(timezone.utc),
        },
    )

    for table in ("recordings", "unanswered_questions"):
        op.add_column(table, sa.Column("family_id", sa.String(36), nullable=True))
        op.get_bind().execute(sa.text(f"UPDATE {table} SET family_id = :family_id"), {"family_id": family_id})
        op.alter_column(table, "family_id", nullable=False)
        op.create_foreign_key(f"fk_{table}_family_id", table, "families", ["family_id"], ["id"])
        op.create_index(f"ix_{table}_family_id", table, ["family_id"])


def downgrade() -> None:
    for table in ("unanswered_questions", "recordings"):
        op.drop_index(f"ix_{table}_family_id", table_name=table)
        op.drop_constraint(f"fk_{table}_family_id", table, type_="foreignkey")
        op.drop_column(table, "family_id")
    op.drop_index("ix_family_members_family_id", table_name="family_members")
    op.drop_table("family_members")
    op.drop_table("families")
