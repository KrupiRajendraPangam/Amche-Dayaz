"""Print a one-hour invite code for the migrated family while it has no members."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app.auth import new_invite_code
from app.db import SessionLocal
from app.models import Family, FamilyMember

DEFAULT_FAMILY_NAME = "Our family"


def claim_default_family() -> str:
    with SessionLocal() as db:
        family = db.scalar(
            select(Family).where(Family.name == DEFAULT_FAMILY_NAME).order_by(Family.created_at).limit(1)
        )
        if family is None:
            raise SystemExit("The default family book was not found.")
        members = db.scalar(
            select(func.count())
            .select_from(FamilyMember)
            .where(FamilyMember.family_id == family.id, FamilyMember.revoked_at.is_(None))
        )
        if members:
            raise SystemExit("This family book already has members.")
        code, family.invite_code_hash = new_invite_code(db)
        family.invite_code_expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
        db.commit()
        return code


def main() -> None:
    print(claim_default_family())


if __name__ == "__main__":
    main()
