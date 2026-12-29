"""Tests for using one member on several devices with a one-time link code."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest

from app.db import SessionLocal
from app.models import FamilyMember
from tests.test_api import client


def _get_family(token):
    return client.get("/api/family", headers={"X-Family-Token": token})


def _link_code(token=None):
    response = client.post("/api/family/me/link-code", headers={"X-Family-Token": token or client.family_token})
    assert response.status_code == 200, response.text
    return response.json()["link_code"]


def _link(code):
    """Use a link code the way a new phone does, with no family token."""
    token = client.headers.pop("X-Family-Token", None)
    try:
        return client.post("/api/families/link", json={"link_code": code})
    finally:
        if token:
            client.headers["X-Family-Token"] = token


@pytest.fixture
def phone_token():
    """A second device already linked to the shared editor."""
    return _link(_link_code()).json()["token"]


def _join(name="Kaki"):
    response = client.post("/api/families/join", json={"invite_code": client.invite_code, "member_name": name})
    assert response.status_code == 200, response.text
    return response.json()


def test_linked_phone_is_the_same_person(family_book):
    linked = _link(_link_code().lower())

    assert linked.status_code == 200
    body = linked.json()
    assert body["member"] == family_book["member"]
    assert body["family_id"] == family_book["family_id"]
    assert body["invite_code"] is None
    assert body["token"] != family_book["token"]
    for token in (family_book["token"], body["token"]):
        family = _get_family(token)
        assert family.status_code == 200
        assert family.json()["me"] == {"id": family_book["member"]["id"], "name": "Aai", "role": "editor"}
        assert len(family.json()["members"]) == 1
        assert family.json()["device_count"] == 2


def test_a_listener_can_link_and_stays_a_listener():
    listener = _join()
    linked = _link(_link_code(listener["token"])).json()

    assert linked["member"] == listener["member"]
    assert linked["member"]["role"] == "listener"
    assert _get_family(client.family_token).json()["device_count"] == 1


def test_link_code_works_once():
    code = _link_code()

    assert _link(code).status_code == 200
    assert _link(code).status_code == 404


def test_two_phones_cannot_use_the_same_code_together():
    code = _link_code()
    client.headers.pop("X-Family-Token", None)
    with ThreadPoolExecutor(max_workers=4) as pool:
        requests = [pool.submit(client.post, "/api/families/link", json={"link_code": code}) for _ in range(4)]
        statuses = sorted(request.result().status_code for request in requests)

    assert statuses == [200, 404, 404, 404]


def test_wrong_expired_replaced_and_invite_codes_all_fail_the_same_way():
    replaced = _link_code()
    expired = _link_code()
    with SessionLocal() as db:
        member = db.get(FamilyMember, client.member_id)
        left = member.link_code_expires_at - datetime.now(timezone.utc)
        assert timedelta(minutes=9) < left <= timedelta(minutes=10)
        member.link_code_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()

    refused = [_link(code) for code in ("ZZZZZZZZ", replaced, expired, client.invite_code)]

    assert [response.status_code for response in refused] == [404] * 4
    assert len({response.json()["detail"] for response in refused}) == 1


def test_link_code_of_a_removed_member_fails():
    listener = _join()
    code = _link_code(listener["token"])
    assert client.delete(f"/api/family/members/{listener['member']['id']}").status_code == 200

    assert _link(code).status_code == 404


def test_link_code_is_not_stored_and_cannot_join_the_family():
    code = _link_code()
    with SessionLocal() as db:
        stored = db.get(FamilyMember, client.member_id).link_code_hash

    assert len(code) == 8
    assert code not in stored and len(stored) == 64
    joined = client.post("/api/families/join", json={"invite_code": code, "member_name": "Kaki"})
    assert joined.status_code == 404


def test_making_and_using_link_codes_is_rate_limited():
    made = [client.post("/api/family/me/link-code").status_code for _ in range(11)]
    used = [_link("ZZZZZZZZ").status_code for _ in range(11)]

    assert made == [200] * 10 + [429]
    assert used == [404] * 10 + [429]


def test_making_a_link_code_needs_a_member():
    client.headers.pop("X-Family-Token", None)
    assert client.post("/api/family/me/link-code").status_code == 401


def test_signing_out_this_device_keeps_the_person_and_the_other_device(phone_token):
    signed_out = client.delete("/api/family/me/device", headers={"X-Family-Token": phone_token})

    assert signed_out.status_code == 200
    assert _get_family(phone_token).status_code == 401
    remaining = _get_family(client.family_token)
    assert remaining.status_code == 200
    assert remaining.json()["device_count"] == 1
    assert [member["name"] for member in remaining.json()["members"]] == ["Aai"]


def test_the_only_device_cannot_be_signed_out():
    refused = client.delete("/api/family/me/device")

    assert refused.status_code == 400
    assert _get_family(client.family_token).status_code == 200


def test_signing_out_other_devices_also_cancels_a_waiting_code(phone_token):
    listener = _join()
    waiting = _link_code(phone_token)

    assert client.delete("/api/family/me/other-devices").status_code == 200

    assert _get_family(phone_token).status_code == 401
    assert _link(waiting).status_code == 404
    assert _get_family(client.family_token).json()["device_count"] == 1
    # Somebody else's device is not touched.
    assert _get_family(listener["token"]).status_code == 200


def test_two_devices_signing_each_other_out_leaves_one(phone_token):
    tokens = [client.family_token, phone_token]
    with ThreadPoolExecutor(max_workers=2) as pool:
        requests = [
            pool.submit(client.delete, "/api/family/me/other-devices", headers={"X-Family-Token": token})
            for token in tokens
        ]
        statuses = sorted(request.result().status_code for request in requests)

    assert statuses == [200, 401]
    assert sorted(_get_family(token).status_code for token in tokens) == [200, 401]


def test_removing_a_member_signs_out_every_device():
    listener = _join()
    second = _link(_link_code(listener["token"])).json()["token"]

    assert client.delete(f"/api/family/members/{listener['member']['id']}").status_code == 200

    assert _get_family(listener["token"]).status_code == 401
    assert _get_family(second).status_code == 401
