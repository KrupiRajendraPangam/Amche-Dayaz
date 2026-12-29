"""Family invite codes, member tokens, and the checks that scope every book request."""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import SessionLocal, get_db
from app.models import Family, FamilyMember

# No 0/O or 1/I, so a shared code is easy to read aloud.
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 6
ROLES = {"editor", "listener"}

SIGN_IN_AGAIN = "Please open your family book again."
EDITOR_ONLY = "Only an editor can do that."


@dataclass(frozen=True)
class Caller:
    family: Family
    member: FamilyMember


def hash_invite_code(code: str) -> str:
    pepper = get_settings().invite_code_pepper.encode()
    return hmac.new(pepper, code.strip().upper().encode(), hashlib.sha256).hexdigest()


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_invite_code(db: Session) -> tuple[str, str]:
    """Return a fresh code and its hash. The code itself is never stored."""
    for _ in range(20):
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        digest = hash_invite_code(code)
        taken = db.scalar(select(Family.id).where(Family.invite_code_hash == digest))
        if taken is None:
            return code, digest
    raise HTTPException(503, "Could not make an invite code. Please try again.")


def new_member_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    return token, hash_token(token)


def code_is_expired(family: Family) -> bool:
    expires = family.invite_code_expires_at
    if expires is None:
        return False
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    return expires <= datetime.now(timezone.utc)


def find_family_by_code(db: Session, invite_code: str) -> Family | None:
    family = db.scalar(select(Family).where(Family.invite_code_hash == hash_invite_code(invite_code)))
    if family is None or code_is_expired(family):
        return None
    return family


def caller_from_token(db: Session, token: str | None) -> Caller | None:
    if not token:
        return None
    member = db.scalar(
        select(FamilyMember).where(
            FamilyMember.token_hash == hash_token(token),
            FamilyMember.revoked_at.is_(None),
        )
    )
    if member is None:
        return None
    family = db.get(Family, member.family_id)
    if family is None:
        return None
    return Caller(family, member)


def require_family(
    x_family_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> Caller:
    caller = caller_from_token(db, x_family_token)
    if caller is None:
        raise HTTPException(401, SIGN_IN_AGAIN)
    return caller


def require_editor(caller: Caller = Depends(require_family)) -> Caller:
    if caller.member.role != "editor":
        raise HTTPException(403, EDITOR_ONLY)
    return caller


def optional_caller(
    x_family_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> Caller | None:
    if not x_family_token:
        return None
    return caller_from_token(db, x_family_token)


def websocket_caller(token: str | None) -> Caller | None:
    with SessionLocal() as db:
        caller = caller_from_token(db, token)
        if caller is None:
            return None
        db.expunge(caller.member)
        db.expunge(caller.family)
        return caller
