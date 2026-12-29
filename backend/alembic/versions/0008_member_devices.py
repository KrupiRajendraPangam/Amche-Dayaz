"""Let one member sign in on several devices, and give every invite code an expiry.

Revision ID: 0008_member_devices
Revises: 0007_families
Create Date: 2026-12-29
"""
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from alembic import op
import sqlalchemy as sa

revision = "0008_member_devices"
down_revision = "0007_families"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "member_devices",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("member_id", sa.String(36), sa.ForeignKey("family_members.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_member_devices_member_id", "member_devices", ["member_id"])

    # Every browser that is signed in now becomes that member's first device.
    connection = op.get_bind()
    for member in connection.execute(sa.text("SELECT id, token_hash, created_at FROM family_members")).all():
        connection.execute(
            sa.text(
                "INSERT INTO member_devices (id, member_id, token_hash, created_at) "
                "VALUES (:id, :member_id, :token_hash, :created_at)"
            ),
            {
                "id": str(uuid.uuid4()),
                "member_id": member.id,
                "token_hash": member.token_hash,
                "created_at": member.created_at,
            },
        )
    op.drop_column("family_members", "token_hash")

    op.add_column("family_members", sa.Column("link_code_hash", sa.String(64), nullable=True))
    op.add_column("family_members", sa.Column("link_code_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.create_unique_constraint("family_members_link_code_hash_key", "family_members", ["link_code_hash"])

    connection.execute(
        sa.text("UPDATE families SET invite_code_expires_at = :expires WHERE invite_code_expires_at IS NULL"),
        {"expires": datetime.now(timezone.utc) + timedelta(days=7)},
    )


def downgrade() -> None:
    op.drop_constraint("family_members_link_code_hash_key", "family_members", type_="unique")
    op.drop_column("family_members", "link_code_expires_at")
    op.drop_column("family_members", "link_code_hash")

    # Only one device per member fits the old schema, so the oldest one stays signed in.
    op.add_column("family_members", sa.Column("token_hash", sa.String(64), nullable=True))
    connection = op.get_bind()
    for member_id in connection.execute(sa.text("SELECT id FROM family_members")).scalars().all():
        token_hash = connection.execute(
            sa.text(
                "SELECT token_hash FROM member_devices WHERE member_id = :member_id ORDER BY created_at, id LIMIT 1"
            ),
            {"member_id": member_id},
        ).scalar()
        connection.execute(
            sa.text("UPDATE family_members SET token_hash = :token_hash WHERE id = :member_id"),
            # No token has a random hash, so a member without a device stays signed out.
            {"token_hash": token_hash or secrets.token_hex(32), "member_id": member_id},
        )
    op.alter_column("family_members", "token_hash", nullable=False)
    op.create_unique_constraint("family_members_token_hash_key", "family_members", ["token_hash"])

    op.drop_index("ix_member_devices_member_id", table_name="member_devices")
    op.drop_table("member_devices")
