"""Tests for private family books, invite codes, roles, and isolation."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.claim_family import claim_default_family
from app.db import SessionLocal
from app.limits import limiter
from app.models import Family, MemberDevice
from tests.test_api import client
from tests.test_recordings_api import save_story


def _create(name="Other family", member_name="Pai"):
    response = client.post("/api/families", json={"name": name, "member_name": member_name})
    assert response.status_code == 201, response.text
    return response.json()


def _as(token):
    client.headers["X-Family-Token"] = token


def test_create_returns_a_working_token(family_book):
    response = client.get("/api/family")

    assert response.status_code == 200
    body = response.json()
    assert body["family"]["name"] == "Test family"
    assert body["me"]["role"] == "editor"
    assert body["members"] == [{"id": family_book["member"]["id"], "name": "Aai", "role": "editor"}]


def test_create_is_rate_limited():
    # The shared fixture has already created one family in this minute.
    limiter.reset()
    statuses = [
        client.post("/api/families", json={"name": f"Family {index}", "member_name": "Pai"}).status_code
        for index in range(11)
    ]

    assert statuses[:10] == [201] * 10
    assert statuses[10] == 429


def test_a_removed_member_rejoins_as_a_new_listener(family_book):
    old_token = family_book["token"]
    second_editor = client.post(
        "/api/families/join",
        json={"invite_code": family_book["invite_code"], "member_name": "Pai", "role": "editor"},
    ).json()

    _as(second_editor["token"])
    removed = client.delete(f"/api/family/members/{family_book['member']['id']}")

    assert removed.status_code == 200
    _as(old_token)
    assert client.get("/api/family").status_code == 401

    # The old token is still sent here, and must not bring the old member or role back.
    rejoined = client.post(
        "/api/families/join",
        json={"invite_code": family_book["invite_code"], "member_name": "Aai"},
    )
    assert rejoined.status_code == 200
    body = rejoined.json()
    assert body["member"]["id"] != family_book["member"]["id"]
    assert body["member"]["role"] == "listener"
    assert body["token"] != old_token

    _as(second_editor["token"])
    names = [(member["name"], member["role"]) for member in client.get("/api/family").json()["members"]]
    assert sorted(names) == [("Aai", "listener"), ("Pai", "editor")]
    promoted = client.patch(f"/api/family/members/{body['member']['id']}", json={"role": "editor"})
    assert promoted.status_code == 200
    _as(body["token"])
    assert client.get("/api/family").json()["me"]["role"] == "editor"


def test_join_with_the_code_returns_a_listener_token():
    client.headers.pop("X-Family-Token", None)
    joined = client.post(
        "/api/families/join",
        json={"invite_code": client.invite_code.lower(), "member_name": "Kaki"},
    )

    assert joined.status_code == 200
    body = joined.json()
    assert body["invite_code"] is None
    assert body["member"]["role"] == "listener"
    _as(body["token"])
    assert client.get("/api/recordings").status_code == 200


def test_wrong_and_expired_codes_are_the_same_not_found():
    wrong = client.post("/api/families/join", json={"invite_code": "ZZZZZZ", "member_name": "Kaki"})
    with SessionLocal() as db:
        family = db.get(Family, client.family_id)
        family.invite_code_expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
    expired = client.post(
        "/api/families/join",
        json={"invite_code": client.invite_code, "member_name": "Kaki"},
    )

    assert wrong.status_code == 404
    assert expired.status_code == 404
    assert wrong.json()["detail"] == expired.json()["detail"]


def test_join_is_rate_limited():
    statuses = [
        client.post("/api/families/join", json={"invite_code": "ZZZZZZ", "member_name": "Kaki"}).status_code
        for _ in range(11)
    ]

    assert statuses[:10] == [404] * 10
    assert statuses[10] == 429


def test_database_stores_no_plaintext_code_or_token(family_book):
    with SessionLocal() as db:
        family = db.get(Family, family_book["family_id"])
        device = db.scalar(select(MemberDevice).where(MemberDevice.member_id == family_book["member"]["id"]))

    assert family.invite_code_hash != family_book["invite_code"]
    assert family_book["invite_code"] not in family.invite_code_hash
    assert device.token_hash != family_book["token"]
    assert family_book["token"] not in device.token_hash


def _assert_expires_in_seven_days(family_id):
    with SessionLocal() as db:
        left = db.get(Family, family_id).invite_code_expires_at - datetime.now(timezone.utc)
    assert timedelta(days=6, hours=23) < left <= timedelta(days=7)


def test_new_and_rotated_codes_last_seven_days(family_book):
    _assert_expires_in_seven_days(family_book["family_id"])

    with SessionLocal() as db:
        db.get(Family, family_book["family_id"]).invite_code_expires_at = datetime.now(timezone.utc)
        db.commit()
    assert client.post("/api/family/invite-code/rotate", json={}).status_code == 200
    _assert_expires_in_seven_days(family_book["family_id"])


def test_rotating_still_accepts_a_chosen_date():
    chosen = datetime(2030, 1, 1, tzinfo=timezone.utc)
    rotated = client.post("/api/family/invite-code/rotate", json={"invite_code_expires_at": chosen.isoformat()})

    assert rotated.status_code == 200
    assert datetime.fromisoformat(rotated.json()["invite_code_expires_at"]) == chosen


def test_rotating_replaces_the_code_and_keeps_existing_tokens(family_book):
    old_code = family_book["invite_code"]
    with SessionLocal() as db:
        old_hash = db.get(Family, family_book["family_id"]).invite_code_hash

    rotated = client.post("/api/family/invite-code/rotate", json={})
    assert rotated.status_code == 200
    new_code = rotated.json()["invite_code"]
    assert new_code != old_code

    with SessionLocal() as db:
        assert db.get(Family, family_book["family_id"]).invite_code_hash != old_hash

    client.headers.pop("X-Family-Token", None)
    old_join = client.post("/api/families/join", json={"invite_code": old_code, "member_name": "Kaki"})
    new_join = client.post("/api/families/join", json={"invite_code": new_code, "member_name": "Kaki"})
    _as(client.family_token)
    assert old_join.status_code == 404
    assert new_join.status_code == 200
    assert client.get("/api/family").status_code == 200


def test_another_family_cannot_see_or_change_a_recording(fake_client):
    saved = save_story().json()
    waiting = client.post("/api/ask", json={"question": "A private question?"}).json()
    other = _create()
    _as(other["token"])

    assert client.get("/api/recordings").json() == []
    assert client.get("/api/questions").json() == []
    assert client.get(f"/api/recordings/{saved['id']}").status_code == 404
    assert client.get(saved["audio_url"]).status_code == 404
    assert client.patch(f"/api/recordings/{saved['id']}", data={"transcript": "दुसरें"}).status_code == 404
    assert client.delete(f"/api/recordings/{saved['id']}").status_code == 404
    assert client.post(f"/api/recordings/{saved['id']}/reprocess").status_code == 404
    assert client.post(f"/api/recordings/{saved['id']}/retry-transcription").status_code == 404

    fake_client.chat.calls.clear()
    fake_client.chat.recording_id = saved["id"]
    asked = client.post("/api/ask", json={"question": "What did Aai say?", "language_code": "kok-IN"})
    assert asked.status_code == 200
    assert asked.json()["status"] == "not_told_yet"
    assert fake_client.chat.calls == []

    borrowed = save_story(question_id=waiting["saved_question"]["id"])
    assert borrowed.status_code == 404


def test_listener_can_ask_and_read_but_cannot_edit(fake_client):
    saved = save_story().json()
    client.headers.pop("X-Family-Token", None)
    listener = client.post(
        "/api/families/join",
        json={"invite_code": client.invite_code, "member_name": "Kaki"},
    ).json()
    _as(listener["token"])
    fake_client.chat.recording_id = saved["id"]

    assert client.get("/api/recordings").status_code == 200
    assert client.get(saved["audio_url"]).status_code == 200
    assert client.get("/api/questions").status_code == 200
    assert client.post("/api/ask", json={"question": "What did Aai say?"}).json()["status"] == "answered"

    assert save_story().status_code == 403
    assert client.patch(f"/api/recordings/{saved['id']}", data={"transcript": "बदल"}).status_code == 403
    assert client.delete(f"/api/recordings/{saved['id']}").status_code == 403
    assert client.post(f"/api/recordings/{saved['id']}/reprocess").status_code == 403
    assert client.post(f"/api/recordings/{saved['id']}/retry-transcription").status_code == 403
    assert client.post("/api/family/invite-code/rotate", json={}).status_code == 403
    assert client.patch(f"/api/family/members/{listener['member']['id']}", json={"role": "editor"}).status_code == 403
    assert client.delete(f"/api/family/members/{client.member_id}").status_code == 403


def test_editor_can_promote_a_listener():
    client.headers.pop("X-Family-Token", None)
    listener = client.post(
        "/api/families/join",
        json={"invite_code": client.invite_code, "member_name": "Kaki"},
    ).json()
    _as(client.family_token)

    promoted = client.patch(f"/api/family/members/{listener['member']['id']}", json={"role": "editor"})

    assert promoted.status_code == 200
    assert promoted.json()["role"] == "editor"
    _as(listener["token"])
    assert client.post("/api/family/invite-code/rotate", json={}).status_code == 200


def test_removing_a_member_revokes_the_token_and_keeps_the_last_editor():
    client.headers.pop("X-Family-Token", None)
    listener = client.post(
        "/api/families/join",
        json={"invite_code": client.invite_code, "member_name": "Kaki"},
    ).json()
    _as(client.family_token)

    removed = client.delete(f"/api/family/members/{listener['member']['id']}")
    assert removed.status_code == 200
    _as(listener["token"])
    assert client.get("/api/family").status_code == 401

    _as(client.family_token)
    refused = client.delete(f"/api/family/members/{client.member_id}")
    assert refused.status_code == 400


def test_names_can_be_edited():
    renamed = client.patch("/api/family", json={"name": "Pangam Family"})
    mine = client.patch(f"/api/family/members/{client.member_id}", json={"name": "Krupi"})

    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Pangam Family"
    assert mine.status_code == 200
    assert mine.json()["name"] == "Krupi"
    body = client.get("/api/family").json()
    assert body["family"]["name"] == "Pangam Family"
    assert body["me"]["name"] == "Krupi"

    client.headers.pop("X-Family-Token", None)
    listener = client.post(
        "/api/families/join",
        json={"invite_code": client.invite_code, "member_name": "Kaki"},
    ).json()
    _as(listener["token"])
    own = client.patch(f"/api/family/members/{listener['member']['id']}", json={"name": "Mai"})
    family = client.patch("/api/family", json={"name": "Other"})
    other = client.patch(f"/api/family/members/{client.member_id}", json={"name": "Aai"})

    assert own.status_code == 200
    assert own.json()["name"] == "Mai"
    assert family.status_code == 403
    assert other.status_code == 403


def test_last_editor_cannot_be_demoted():
    response = client.patch(f"/api/family/members/{client.member_id}", json={"role": "listener"})
    assert response.status_code == 400


def test_claim_code_lets_the_first_person_become_editor():
    with SessionLocal() as db:
        family = Family(name="Our family", invite_code_hash="b" * 64)
        db.add(family)
        db.commit()
        family_id = family.id

    code = claim_default_family()
    joined = client.post("/api/families/join", json={"invite_code": code, "member_name": "Aai"})

    assert joined.status_code == 200
    assert joined.json()["member"]["role"] == "editor"
    assert joined.json()["family_id"] == family_id
    again = client.post("/api/families/join", json={"invite_code": code, "member_name": "Pai"})
    assert again.status_code == 404

    new_code = joined.json()["invite_code"]
    assert new_code and new_code != code
    _assert_expires_in_seven_days(family_id)
    second = client.post("/api/families/join", json={"invite_code": new_code, "member_name": "Pai"})
    assert second.status_code == 200
    assert second.json()["family_id"] == family_id
    assert second.json()["member"]["role"] == "listener"
    assert second.json()["invite_code"] is None


def test_joining_as_editor_needs_an_editor_token():
    code = client.invite_code
    client.headers.pop("X-Family-Token", None)
    refused = client.post(
        "/api/families/join",
        json={"invite_code": code, "member_name": "Pai", "role": "editor"},
    )
    other = _create()
    _as(other["token"])
    other_family = client.post(
        "/api/families/join",
        json={"invite_code": code, "member_name": "Pai", "role": "editor"},
    )
    _as(client.family_token)
    allowed = client.post(
        "/api/families/join",
        json={"invite_code": code, "member_name": "Pai", "role": "editor"},
    )

    assert refused.status_code == 403
    assert other_family.status_code == 403
    assert allowed.status_code == 200
    assert allowed.json()["member"]["role"] == "editor"


def test_missing_token_is_unauthorized():
    client.headers.pop("X-Family-Token", None)
    assert client.get("/api/recordings").status_code == 401
    assert client.post("/api/recordings/transcribe-preview").status_code == 401
    assert client.get("/api/health").status_code == 200


def test_live_transcribe_rejects_a_missing_token():
    with client.websocket_connect("/api/live-transcribe?language_code=kok-IN") as websocket:
        websocket.send_json({"type": "auth", "token": "not-a-token"})
        message = websocket.receive_json()
    assert message["type"] == "error"
