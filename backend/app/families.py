"""Create a family book, join with an invite code, and manage its members."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.auth import (
    LINK_CODE_MINUTES,
    ROLES,
    SIGN_IN_AGAIN,
    Caller,
    find_family_by_code,
    hash_link_code,
    invite_code_expiry,
    new_invite_code,
    new_link_code,
    new_member_token,
    optional_caller,
    require_editor,
    require_family,
)
from app.db import get_db
from app.limits import limiter
from app.models import Family, FamilyMember, MemberDevice

router = APIRouter()

CODE_FAILED = "That code did not work. Check it and try again."


class CreateFamily(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    member_name: str = Field(min_length=1, max_length=120)


class JoinFamily(BaseModel):
    invite_code: str = Field(min_length=1, max_length=12)
    member_name: str = Field(min_length=1, max_length=120)
    role: str = "listener"


class LinkDevice(BaseModel):
    link_code: str = Field(min_length=1, max_length=20)


class RotateCode(BaseModel):
    invite_code_expires_at: datetime | None = None


class FamilyName(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class MemberUpdate(BaseModel):
    role: str | None = None
    name: str | None = Field(default=None, min_length=1, max_length=120)


def _clean_name(value: str, message: str) -> str:
    name = " ".join(value.split())
    if not name:
        raise HTTPException(400, message)
    return name


def _member_dict(member: FamilyMember) -> dict:
    return {"id": member.id, "name": member.name, "role": member.role}


def _session_dict(family: Family, member: FamilyMember, token: str, invite_code: str | None) -> dict:
    return {
        "family_id": family.id,
        "family_name": family.name,
        "invite_code": invite_code,
        "member": _member_dict(member),
        "token": token,
    }


def _add_device(db: Session, member: FamilyMember) -> str:
    """Sign one more browser in as this member and return its token."""
    token, token_hash = new_member_token()
    db.add(MemberDevice(member_id=member.id, token_hash=token_hash))
    return token


def _device_count(db: Session, member_id: str) -> int:
    return db.scalar(select(func.count()).select_from(MemberDevice).where(MemberDevice.member_id == member_id)) or 0


def _active_members(db: Session, family_id: str) -> list[FamilyMember]:
    return list(
        db.scalars(
            select(FamilyMember)
            .where(FamilyMember.family_id == family_id, FamilyMember.revoked_at.is_(None))
            .order_by(FamilyMember.created_at, FamilyMember.name)
        )
    )


def _editor_count(db: Session, family_id: str) -> int:
    return db.scalar(
        select(func.count())
        .select_from(FamilyMember)
        .where(
            FamilyMember.family_id == family_id,
            FamilyMember.role == "editor",
            FamilyMember.revoked_at.is_(None),
        )
    ) or 0


@router.post("/api/families", status_code=201)
@limiter.limit("10/minute")
def create_family(request: Request, payload: CreateFamily, db: Session = Depends(get_db)):
    name = _clean_name(payload.name, "Please enter a family name.")
    member_name = _clean_name(payload.member_name, "Please enter your name.")
    code, code_hash = new_invite_code(db)
    family = Family(name=name, invite_code_hash=code_hash, invite_code_expires_at=invite_code_expiry())
    db.add(family)
    db.flush()
    member = FamilyMember(family_id=family.id, name=member_name, role="editor")
    db.add(member)
    db.flush()
    token = _add_device(db, member)
    db.commit()
    db.refresh(family)
    db.refresh(member)
    return _session_dict(family, member, token, code)


@router.post("/api/families/join")
@limiter.limit("10/minute")
def join_family(
    request: Request,
    payload: JoinFamily,
    db: Session = Depends(get_db),
    caller: Caller | None = Depends(optional_caller),
):
    if payload.role not in ROLES:
        raise HTTPException(400, "Role must be editor or listener.")
    member_name = _clean_name(payload.member_name, "Please enter your name.")
    family = find_family_by_code(db, payload.invite_code)
    if family is None:
        raise HTTPException(404, CODE_FAILED)

    members = _active_members(db, family.id)
    role = "listener"
    if not members:
        # A book with nobody in it, such as the migrated family, is claimed by the first person.
        role = "editor"
    elif payload.role == "editor":
        if caller is None or caller.family.id != family.id or caller.member.role != "editor":
            raise HTTPException(403, "Only an editor of this family can add another editor.")
        role = "editor"

    member = FamilyMember(family_id=family.id, name=member_name, role=role)
    db.add(member)
    db.flush()
    token = _add_device(db, member)
    new_code = None
    if not members:
        # The code just used stops working, so the new editor needs its replacement to share.
        new_code, family.invite_code_hash = new_invite_code(db)
        family.invite_code_expires_at = invite_code_expiry()
    db.commit()
    db.refresh(member)
    return _session_dict(family, member, token, new_code)


@router.post("/api/families/link")
@limiter.limit("10/minute")
def link_device(request: Request, payload: LinkDevice, db: Session = Depends(get_db)):
    """Sign this browser in as the member who made the link code."""
    # The lock makes a second request with the same code wait, then find the code already cleared.
    member = db.scalar(
        select(FamilyMember)
        .where(
            FamilyMember.link_code_hash == hash_link_code(payload.link_code),
            FamilyMember.link_code_expires_at > datetime.now(timezone.utc),
            FamilyMember.revoked_at.is_(None),
        )
        .with_for_update()
    )
    if member is None:
        raise HTTPException(404, CODE_FAILED)
    member.link_code_hash = None
    member.link_code_expires_at = None
    token = _add_device(db, member)
    db.commit()
    db.refresh(member)
    return _session_dict(db.get(Family, member.family_id), member, token, None)


@router.get("/api/family")
def read_family(caller: Caller = Depends(require_family), db: Session = Depends(get_db)):
    members = _active_members(db, caller.family.id)
    me = next((member for member in members if member.id == caller.member.id), caller.member)
    return {
        "family": {"id": caller.family.id, "name": caller.family.name},
        "members": [_member_dict(member) for member in members],
        "me": _member_dict(me),
        "device_count": _device_count(db, caller.member.id),
        "invite_code_expires_at": (
            caller.family.invite_code_expires_at.isoformat() if caller.family.invite_code_expires_at else None
        ),
    }


@router.patch("/api/family")
def rename_family(
    payload: FamilyName,
    caller: Caller = Depends(require_editor),
    db: Session = Depends(get_db),
):
    family = db.get(Family, caller.family.id)
    family.name = _clean_name(payload.name, "Please enter a family name.")
    db.commit()
    return {"id": family.id, "name": family.name}


@router.post("/api/family/invite-code/rotate")
def rotate_invite_code(
    payload: RotateCode = RotateCode(),
    caller: Caller = Depends(require_editor),
    db: Session = Depends(get_db),
):
    family = db.get(Family, caller.family.id)
    code, family.invite_code_hash = new_invite_code(db)
    family.invite_code_expires_at = payload.invite_code_expires_at or invite_code_expiry()
    db.commit()
    return {
        "invite_code": code,
        "invite_code_expires_at": (
            family.invite_code_expires_at.isoformat() if family.invite_code_expires_at else None
        ),
    }


def _locked_member(db: Session, caller: Caller, member_id: str) -> FamilyMember:
    db.execute(select(Family.id).where(Family.id == caller.family.id).with_for_update())
    member = db.get(FamilyMember, member_id)
    if member is None or member.family_id != caller.family.id or member.revoked_at is not None:
        raise HTTPException(404, "That family member was not found.")
    return member


def _locked_me(db: Session, caller: Caller) -> FamilyMember:
    """Lock the caller's member row, and check this device was not signed out while waiting."""
    member = db.scalar(
        select(FamilyMember)
        .where(FamilyMember.id == caller.member.id, FamilyMember.revoked_at.is_(None))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    device = db.scalar(select(MemberDevice.id).where(MemberDevice.id == caller.device_id))
    if member is None or device is None:
        raise HTTPException(401, SIGN_IN_AGAIN)
    return member


@router.post("/api/family/me/link-code")
@limiter.limit("10/minute")
def make_link_code(request: Request, caller: Caller = Depends(require_family), db: Session = Depends(get_db)):
    """Make a one-time code that signs another device in as the caller. It replaces any earlier code."""
    member = _locked_me(db, caller)
    code, member.link_code_hash = new_link_code(db)
    member.link_code_expires_at = datetime.now(timezone.utc) + timedelta(minutes=LINK_CODE_MINUTES)
    db.commit()
    return {"link_code": code, "link_code_expires_at": member.link_code_expires_at.isoformat()}


@router.delete("/api/family/me/device")
def sign_out_this_device(caller: Caller = Depends(require_family), db: Session = Depends(get_db)):
    _locked_me(db, caller)
    if _device_count(db, caller.member.id) <= 1:
        raise HTTPException(400, "This is your only device.")
    db.execute(delete(MemberDevice).where(MemberDevice.id == caller.device_id))
    db.commit()
    return {"status": "signed_out"}


@router.delete("/api/family/me/other-devices")
def sign_out_other_devices(caller: Caller = Depends(require_family), db: Session = Depends(get_db)):
    member = _locked_me(db, caller)
    db.execute(
        delete(MemberDevice).where(MemberDevice.member_id == member.id, MemberDevice.id != caller.device_id)
    )
    # A code made on a lost phone must not bring that phone back.
    member.link_code_hash = None
    member.link_code_expires_at = None
    db.commit()
    return {"status": "signed_out"}


@router.patch("/api/family/members/{member_id}")
def change_member(
    member_id: str,
    payload: MemberUpdate,
    caller: Caller = Depends(require_family),
    db: Session = Depends(get_db),
):
    if payload.role is None and payload.name is None:
        raise HTTPException(400, "Please enter a name or a role.")
    if payload.role is not None and payload.role not in ROLES:
        raise HTTPException(400, "Role must be editor or listener.")
    if payload.role is not None and caller.member.role != "editor":
        raise HTTPException(403, "Only an editor can do that.")
    if payload.name is not None and member_id != caller.member.id and caller.member.role != "editor":
        raise HTTPException(403, "Only an editor can do that.")
    member = _locked_member(db, caller, member_id)
    if payload.role is not None:
        if member.role == "editor" and payload.role != "editor" and _editor_count(db, caller.family.id) <= 1:
            raise HTTPException(400, "The family book needs at least one editor.")
        member.role = payload.role
    if payload.name is not None:
        member.name = _clean_name(payload.name, "Please enter your name.")
    db.commit()
    db.refresh(member)
    return _member_dict(member)


@router.delete("/api/family/members/{member_id}")
def remove_member(
    member_id: str,
    caller: Caller = Depends(require_editor),
    db: Session = Depends(get_db),
):
    member = _locked_member(db, caller, member_id)
    if member.id == caller.member.id:
        raise HTTPException(400, "You cannot remove yourself.")
    if member.role == "editor" and _editor_count(db, caller.family.id) <= 1:
        raise HTTPException(400, "The family book needs at least one editor.")
    member.revoked_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": "removed", "id": member.id}
