"""Family invite codes, member tokens, and the checks that scope every book request."""

import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import SessionLocal, get_db
from app.models import Family, FamilyMember, MemberDevice

# No 0/O or 1/I, so a shared code is easy to read aloud.
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 6
INVITE_CODE_DAYS = 7
# Longer than an invite code, because it signs in as an existing person.
LINK_CODE_LENGTH = 8
LINK_CODE_MINUTES = 10
ROLES = {"editor", "listener"}
# Longer than the longest recording (2 hours), because the player keeps asking for parts of the file.
AUDIO_LINK_SECONDS = 3 * 60 * 60

SIGN_IN_AGAIN = "Please open your family book again."
EDITOR_ONLY = "Only an editor can do that."


@dataclass(frozen=True)
class Caller:
    family: Family
    member: FamilyMember
    # Empty when the caller used a signed audio link instead of a family token.
    device_id: str | None = None


def hash_invite_code(code: str) -> str:
    pepper = get_settings().invite_code_pepper.encode()
    return hmac.new(pepper, code.strip().upper().encode(), hashlib.sha256).hexdigest()


def hash_link_code(code: str) -> str:
    pepper = get_settings().invite_code_pepper.encode()
    return hmac.new(pepper, f"link:{code.strip().upper()}".encode(), hashlib.sha256).hexdigest()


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


def invite_code_expiry() -> datetime:
    return datetime.now(timezone.utc) + timedelta(days=INVITE_CODE_DAYS)


def new_link_code(db: Session) -> tuple[str, str]:
    """Return a fresh link code and its hash. The code itself is never stored."""
    for _ in range(20):
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(LINK_CODE_LENGTH))
        digest = hash_link_code(code)
        if db.scalar(select(FamilyMember.id).where(FamilyMember.link_code_hash == digest)) is None:
            return code, digest
    raise HTTPException(503, "Could not make a link code. Please try again.")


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
    found = db.execute(
        select(FamilyMember, MemberDevice.id)
        .join(MemberDevice, MemberDevice.member_id == FamilyMember.id)
        .where(MemberDevice.token_hash == hash_token(token), FamilyMember.revoked_at.is_(None))
    ).one_or_none()
    if found is None:
        return None
    member, device_id = found
    family = db.get(Family, member.family_id)
    if family is None:
        return None
    return Caller(family, member, device_id)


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


def _audio_signature(recording_id: str, member_id: str, expires: str) -> str:
    pepper = get_settings().invite_code_pepper.encode()
    message = f"audio:{recording_id}:{member_id}:{expires}"
    return hmac.new(pepper, message.encode(), hashlib.sha256).hexdigest()


def sign_audio_link(recording_id: str, member_id: str) -> str:
    """Return a short-lived value that lets one member play one recording without the family token."""
    expires = str(int(time.time()) + AUDIO_LINK_SECONDS)
    return f"{member_id}.{expires}.{_audio_signature(recording_id, member_id, expires)}"


def caller_from_audio_link(db: Session, recording_id: str, signed: str | None) -> Caller | None:
    parts = (signed or "").split(".")
    if len(parts) != 3:
        return None
    member_id, expires, signature = parts
    expected = _audio_signature(recording_id, member_id, expires)
    if not hmac.compare_digest(signature.encode(), expected.encode()) or int(expires) <= time.time():
        return None
    member = db.get(FamilyMember, member_id)
    if member is None or member.revoked_at is not None:
        return None
    family = db.get(Family, member.family_id)
    return Caller(family, member) if family else None


def require_audio_access(
    recording_id: str,
    t: str | None = None,
    x_family_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> Caller:
    """Accept the family token, or the signed link an <audio> element uses because it cannot send headers."""
    caller = caller_from_token(db, x_family_token) or caller_from_audio_link(db, recording_id, t)
    if caller is None:
        raise HTTPException(401, SIGN_IN_AGAIN)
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
