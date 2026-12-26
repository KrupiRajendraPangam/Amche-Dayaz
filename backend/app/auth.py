"""Shared edit-passcode check. Unused during the hackathon demo so judges can save and edit freely."""

import hmac

from fastapi import Header, HTTPException

from app.config import get_settings


def require_edit_passcode(x_edit_passcode: str | None = Header(default=None)) -> None:
    expected = get_settings().edit_passcode
    given = x_edit_passcode or ""
    if not hmac.compare_digest(given, expected):
        raise HTTPException(401, "The edit passcode is missing or wrong.")
