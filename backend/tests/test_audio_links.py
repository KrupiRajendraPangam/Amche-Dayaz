"""Tests for signed audio links and partial audio responses."""

import pytest

from app import auth
from tests.test_api import client
from tests.test_recordings_api import save_story


@pytest.fixture
def saved(fake_client):
    return save_story().json()


def _link(recording_id: str) -> str:
    response = client.get(f"/api/recordings/{recording_id}/audio-link")
    assert response.status_code == 200, response.text
    return response.json()["url"]


def _without_token(url: str, **headers):
    """Request audio the way an <audio> element does, with no family token."""
    token = client.headers.pop("X-Family-Token", None)
    try:
        return client.get(url, headers=headers)
    finally:
        if token:
            client.headers["X-Family-Token"] = token


def test_signed_link_plays_without_the_family_token(saved):
    url = _link(saved["id"])
    response = _without_token(url)

    assert url.startswith(f"{saved['audio_url']}?t=")
    assert client.family_token not in url
    assert response.status_code == 200
    assert response.headers["accept-ranges"] == "bytes"
    assert response.content[:4] == b"RIFF"
    assert _without_token(saved["audio_url"]).status_code == 401


def test_link_needs_a_member_of_the_same_family(saved):
    assert _without_token(f"/api/recordings/{saved['id']}/audio-link").status_code == 401

    other = client.post("/api/families", json={"name": "Other family", "member_name": "Pai"}).json()
    client.headers["X-Family-Token"] = other["token"]
    assert client.get(f"/api/recordings/{saved['id']}/audio-link").status_code == 404


def test_expired_link_is_refused(saved, monkeypatch):
    monkeypatch.setattr(auth, "AUDIO_LINK_SECONDS", -1)
    assert _without_token(_link(saved["id"])).status_code == 401


def test_changed_link_is_refused(saved):
    path, signed = _link(saved["id"]).split("?t=")
    member_id, expires, signature = signed.split(".")
    changed = [
        f"{member_id}.{int(expires) + 60}.{signature}",
        f"someone-else.{expires}.{signature}",
        f"{member_id}.{expires}.{'0' * 64}",
        f"{member_id}.{expires}.é",
        f"{member_id}.later.{signature}",
        "nonsense",
        "",
    ]

    for value in changed:
        assert _without_token(f"{path}?t={value}").status_code == 401, value


def test_link_works_only_for_its_own_recording(saved, fake_client):
    second = save_story(teller_name="Baba").json()
    signed = _link(saved["id"]).split("?t=")[1]

    assert _without_token(f"{second['audio_url']}?t={signed}").status_code == 401


def test_link_stops_working_when_the_member_is_removed(saved):
    url = _link(saved["id"])
    assert _without_token(url).status_code == 200

    other = client.post(
        "/api/families/join",
        json={"invite_code": client.invite_code, "member_name": "Pai", "role": "editor"},
    ).json()
    client.headers["X-Family-Token"] = other["token"]
    assert client.delete(f"/api/family/members/{client.member_id}").status_code == 200
    assert _without_token(url).status_code == 401


def test_audio_can_be_requested_in_parts(saved):
    url = _link(saved["id"])
    whole = _without_token(url).content
    size = len(whole)
    parts = {
        "bytes=0-": (0, size - 1),
        "bytes=10-19": (10, 19),
        "bytes=-100": (size - 100, size - 1),
        f"bytes=5-{size * 2}": (5, size - 1),
    }

    for header, (start, end) in parts.items():
        response = _without_token(url, Range=header)
        assert response.status_code == 206, header
        assert response.headers["content-range"] == f"bytes {start}-{end}/{size}"
        assert response.headers["content-length"] == str(end - start + 1)
        assert response.content == whole[start : end + 1]


def test_impossible_and_unreadable_ranges(saved):
    url = _link(saved["id"])
    whole = _without_token(url).content

    for header in (f"bytes={len(whole)}-", "bytes=-0"):
        refused = _without_token(url, Range=header)
        assert refused.status_code == 416
        assert refused.headers["content-range"] == f"bytes */{len(whole)}"
    for header in ("bytes=-", "bytes=9-3", "bytes=0-1,4-5", "items=0-1"):
        ignored = _without_token(url, Range=header)
        assert ignored.status_code == 200, header
        assert ignored.content == whole
