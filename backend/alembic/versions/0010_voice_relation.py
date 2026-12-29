"""Store who a cloned voice is to the family.

Revision ID: 0010_voice_relation
Revises: 0009_voice_profiles
Create Date: 2026-12-29
"""

from alembic import op
import sqlalchemy as sa

revision = "0010_voice_relation"
down_revision = "0009_voice_profiles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("voice_profiles", sa.Column("relation", sa.String(60), nullable=True))


def downgrade() -> None:
    op.drop_column("voice_profiles", "relation")
