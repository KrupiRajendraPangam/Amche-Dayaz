"""Tests for cloned family voices, kept apart from the family book."""

import json

from app.db import SessionLocal
from app.languages import VOICE_PREVIEW_LINES
from app.models import VoiceChunk, VoiceMessage, VoiceProfile
from tests.audio_samples import wav_bytes
from tests.test_api import client


def _clip(seconds=12):
    return {"file": ("voice.wav", wav_bytes(seconds), "audio/wav")}


def _create(fake_client, **overrides):
    data = {
        "name": "Aaji",
        "language_code": "mr-IN",
        "consent_given": "true",
    }
    data.update(overrides)
    return client.post("/api/voice-profiles", files=_clip(), data=data)


def _ready(fake_client, language_code="mr-IN"):
    created = _create(fake_client, language_code=language_code)
    assert created.status_code == 201, created.text
    profile_id = created.json()["id"]
    detail = client.get(f"/api/voice-profiles/{profile_id}").json()
    assert detail["status"] == "preview"
    accepted = client.post(f"/api/voice-profiles/{profile_id}/accept")
    assert accepted.status_code == 200, accepted.text
    return profile_id


def test_create_profile_stores_voice_and_chunks_and_ends_in_preview(fake_client):
    response = _create(fake_client)

    assert response.status_code == 201, response.text
    profile_id = response.json()["id"]
    detail = client.get(f"/api/voice-profiles/{profile_id}").json()
    assert detail["status"] == "preview"
    assert detail["voice_id"] == "svc-voice-1"
    assert fake_client.voice_cloning.create_calls[0]["language"] == "mr-IN"
    with SessionLocal() as db:
        chunks = db.query(VoiceChunk).filter(VoiceChunk.voice_profile_id == profile_id).all()
        profile = db.get(VoiceProfile, profile_id)
    assert chunks
    assert profile.transcript


def test_language_outside_the_twelve_is_rejected(fake_client):
    response = _create(fake_client, language_code="kok-IN")

    assert response.status_code == 400
    assert response.json()["detail"] == "Voice conversation is not available for this language yet."
    assert fake_client.voice_cloning.create_calls == []


def test_missing_consent_is_rejected(fake_client):
    response = _create(fake_client, consent_given="false")

    assert response.status_code == 400
    assert "agree" in response.json()["detail"].lower()


def test_clip_shorter_than_ten_seconds_is_rejected(fake_client):
    response = client.post(
        "/api/voice-profiles",
        files=_clip(5),
        data={"name": "Aaji", "language_code": "mr-IN", "consent_given": "true"},
    )

    assert response.status_code == 400
    assert "10 seconds" in response.json()["detail"]


def test_clip_longer_than_two_minutes_is_rejected(fake_client):
    response = client.post(
        "/api/voice-profiles",
        files=_clip(123),
        data={"name": "Aaji", "language_code": "mr-IN", "consent_given": "true"},
    )

    assert response.status_code == 400
    assert "2 minutes" in response.json()["detail"]
    assert fake_client.voice_cloning.create_calls == []


def test_clip_of_two_minutes_is_accepted(fake_client):
    response = client.post(
        "/api/voice-profiles",
        files=_clip(120),
        data={"name": "Aaji", "language_code": "mr-IN", "consent_given": "true"},
    )

    assert response.status_code == 201, response.text
    profile_id = response.json()["id"]
    assert client.get(f"/api/voice-profiles/{profile_id}").json()["status"] == "preview"


def test_preview_speaks_the_sample_sentence_in_the_cloned_voice(fake_client):
    profile_id = _create(fake_client).json()["id"]
    assert client.get(f"/api/voice-profiles/{profile_id}").json()["status"] == "preview"

    response = client.post(f"/api/voice-profiles/{profile_id}/preview")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("audio/")
    assert response.content
    call = fake_client.voice_cloning.convert_calls[-1]
    assert call["voice_id"] == "svc-voice-1"
    assert call["text"] == VOICE_PREVIEW_LINES["mr-IN"]
    assert client.get(f"/api/voice-profiles/{profile_id}").json()["status"] == "preview"


def test_chat_is_blocked_until_the_preview_is_accepted(fake_client):
    profile_id = _create(fake_client).json()["id"]

    blocked = client.post(
        f"/api/voice-profiles/{profile_id}/messages",
        json={"text": "How are you?", "language_code": "mr-IN"},
    )
    assert blocked.status_code == 400

    accepted = client.post(f"/api/voice-profiles/{profile_id}/accept")
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "ready"

    reply = client.post(
        f"/api/voice-profiles/{profile_id}/messages",
        json={"text": "How are you?", "language_code": "mr-IN"},
    )
    assert reply.status_code == 200, reply.text


def test_retry_replaces_the_voice_and_chunks_on_the_same_profile(fake_client):
    profile_id = _create(fake_client).json()["id"]
    first = client.get(f"/api/voice-profiles/{profile_id}").json()
    with SessionLocal() as db:
        old_chunks = [chunk.id for chunk in db.query(VoiceChunk).filter(VoiceChunk.voice_profile_id == profile_id)]

    retried = client.post(f"/api/voice-profiles/{profile_id}/retry", files=_clip())

    assert retried.status_code == 200, retried.text
    assert retried.json()["id"] == profile_id
    detail = client.get(f"/api/voice-profiles/{profile_id}").json()
    assert detail["status"] == "preview"
    assert detail["voice_id"] != first["voice_id"]
    assert client.get("/api/voice-profiles").json()[0]["id"] == profile_id
    with SessionLocal() as db:
        new_chunks = db.query(VoiceChunk).filter(VoiceChunk.voice_profile_id == profile_id).all()
        profiles = db.query(VoiceProfile).all()
    assert len(profiles) == 1
    assert new_chunks
    assert {chunk.id for chunk in new_chunks}.isdisjoint(old_chunks)


def test_chat_returns_reply_and_audio(fake_client):
    profile_id = _ready(fake_client, "en-IN")
    fake_client.chat.voice_reply = "Yes, I am here."

    response = client.post(
        f"/api/voice-profiles/{profile_id}/messages",
        json={"text": "Hello", "language_code": "en-IN"},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["reply_text"] == "Yes, I am here."
    assert body["matched_chunk"] is None
    assert body["audio_url"]
    spoken = fake_client.voice_cloning.convert_calls[-1]
    assert spoken["text"] == "Yes, I am here."
    assert spoken["voice_id"] == "svc-voice-1"
    assert spoken["language_code"] == "en-IN"
    audio = client.get(body["audio_url"])
    assert audio.status_code == 200
    assert audio.content


def test_typed_voice_messages_are_rate_limited(fake_client):
    profile_id = _ready(fake_client, "en-IN")
    fake_client.chat.voice_reply = "Yes, I am here."

    statuses = [
        client.post(
            f"/api/voice-profiles/{profile_id}/messages",
            json={"text": f"Hello {index}", "language_code": "en-IN"},
        ).status_code
        for index in range(11)
    ]

    assert statuses[:10] == [200] * 10
    assert statuses[10] == 429


def test_greeting_is_answered_as_conversation(fake_client):
    profile_id = _ready(fake_client, "en-IN")
    fake_client.chat.voice_reply = "Hello. I am glad you called."

    response = client.post(
        f"/api/voice-profiles/{profile_id}/messages",
        json={"text": "Hello", "language_code": "en-IN"},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["reply_text"] == "Hello. I am glad you called."
    assert body["matched_chunk"] is None
    system = fake_client.chat.calls[-1]["messages"][0]["content"]
    payload = json.loads(fake_client.chat.calls[-1]["messages"][1]["content"])
    assert "Converse naturally" in system
    assert "Greet them" in system
    assert "passages" not in payload
    assert "I don't remember that" not in system


def test_chat_sends_the_last_ten_messages_as_history(fake_client):
    profile_id = _ready(fake_client)
    for index in range(6):
        response = client.post(
            f"/api/voice-profiles/{profile_id}/messages",
            json={"text": f"Question {index}", "language_code": "mr-IN"},
        )
        assert response.status_code == 200, response.text

    last_call = fake_client.chat.calls[-1]
    payload = json.loads(last_call["messages"][1]["content"])
    assert len(payload["history"]) == 10
    assert payload["history"][0]["text"] == "Question 0"
    assert payload["question"] == "Question 5"


def test_listener_can_chat_but_cannot_manage_voices(fake_client):
    profile_id = _ready(fake_client)
    listener = client.post(
        "/api/families/join",
        json={"invite_code": client.invite_code, "member_name": "Kaki"},
    ).json()
    editor_token = client.family_token
    client.headers["X-Family-Token"] = listener["token"]

    assert _create(fake_client).status_code == 403
    assert client.post(f"/api/voice-profiles/{profile_id}/accept").status_code == 403
    assert client.post(f"/api/voice-profiles/{profile_id}/retry", files=_clip()).status_code == 403
    assert client.delete(f"/api/voice-profiles/{profile_id}").status_code == 403

    chat = client.post(
        f"/api/voice-profiles/{profile_id}/messages",
        json={"text": "Are you there?", "language_code": "mr-IN"},
    )
    assert chat.status_code == 200, chat.text
    client.headers["X-Family-Token"] = editor_token


def test_another_family_cannot_see_the_voice(fake_client):
    profile_id = _ready(fake_client)
    chat = client.post(
        f"/api/voice-profiles/{profile_id}/messages",
        json={"text": "Hello", "language_code": "mr-IN"},
    ).json()
    other = client.post("/api/families", json={"name": "Other family", "member_name": "Pai"}).json()
    client.headers["X-Family-Token"] = other["token"]

    assert client.get(f"/api/voice-profiles/{profile_id}").status_code == 404
    assert client.post(
        f"/api/voice-profiles/{profile_id}/messages",
        json={"text": "Hello", "language_code": "mr-IN"},
    ).status_code == 404
    assert client.get(chat["audio_url"]).status_code == 404
    client.headers["X-Family-Token"] = client.family_token


def _chat_system(fake_client):
    return fake_client.chat.calls[-1]["messages"][0]["content"]


def test_relation_is_saved_and_returned_on_the_voice(fake_client):
    created = _create(fake_client, relation="mother")

    assert created.status_code == 201, created.text
    assert created.json()["relation"] == "mother"
    profile_id = created.json()["id"]
    assert client.get(f"/api/voice-profiles/{profile_id}").json()["relation"] == "mother"
    assert client.get("/api/voice-profiles").json()[0]["relation"] == "mother"


def test_missing_relation_stays_empty(fake_client):
    profile_id = _create(fake_client).json()["id"]

    assert client.get(f"/api/voice-profiles/{profile_id}").json()["relation"] is None


def test_editor_can_change_and_clear_the_relation(fake_client):
    profile_id = _create(fake_client, relation="mother").json()["id"]

    updated = client.patch(f"/api/voice-profiles/{profile_id}", json={"relation": "grandfather"})
    assert updated.status_code == 200, updated.text
    assert updated.json()["relation"] == "grandfather"

    cleared = client.patch(f"/api/voice-profiles/{profile_id}", json={"relation": ""})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["relation"] is None
    assert client.get(f"/api/voice-profiles/{profile_id}").json()["relation"] is None


def test_listener_cannot_change_the_relation(fake_client):
    profile_id = _create(fake_client, relation="mother").json()["id"]
    listener = client.post(
        "/api/families/join",
        json={"invite_code": client.invite_code, "member_name": "Kaki"},
    ).json()
    editor_token = client.family_token
    client.headers["X-Family-Token"] = listener["token"]

    refused = client.patch(f"/api/voice-profiles/{profile_id}", json={"relation": "aunt"})
    assert refused.status_code == 403
    client.headers["X-Family-Token"] = editor_token
    assert client.get(f"/api/voice-profiles/{profile_id}").json()["relation"] == "mother"


def test_voice_prompt_includes_name_member_relation_and_language(fake_client):
    created = _create(fake_client, relation="mother")
    profile_id = created.json()["id"]
    client.post(f"/api/voice-profiles/{profile_id}/accept")

    response = client.post(
        f"/api/voice-profiles/{profile_id}/messages",
        json={"text": "How are you?", "language_code": "mr-IN"},
    )

    assert response.status_code == 200, response.text
    system = _chat_system(fake_client)
    assert "Aaji" in system
    assert "Aai" in system
    assert "You are their mother." in system
    assert "Speak the way a mother speaks to Aai" in system
    assert "Always reply in Marathi" in system


def test_voice_prompt_omits_the_relation_when_it_is_empty(fake_client):
    profile_id = _ready(fake_client)

    response = client.post(
        f"/api/voice-profiles/{profile_id}/messages",
        json={"text": "How are you?", "language_code": "en-IN"},
    )

    assert response.status_code == 200, response.text
    system = _chat_system(fake_client)
    assert "Aaji" in system
    assert "Aai" in system
    assert "You are their" not in system
    assert "Speak warmly and plainly" in system


def test_spoken_message_is_transcribed_then_answered(fake_client):
    profile_id = _ready(fake_client, "en-IN")
    fake_client.speech_to_text.response.transcript = "Hello"
    fake_client.speech_to_text.response.language_code = "en-IN"
    fake_client.chat.voice_reply = "Hello. How are you?"

    response = client.post(
        f"/api/voice-profiles/{profile_id}/messages/spoken",
        files={"file": ("message.wav", wav_bytes(3), "audio/wav")},
        data={"language_code": "en-IN"},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["heard"] == "Hello"
    assert body["reply_text"] == "Hello. How are you?"
    assert body["matched_chunk"] is None
    detail = client.get(f"/api/voice-profiles/{profile_id}").json()
    assert detail["messages"][0]["text"] == "Hello"
    assert detail["messages"][1]["text"] == "Hello. How are you?"


def _send(profile_id, text="tu kashi aahes", language_code="en-IN"):
    response = client.post(
        f"/api/voice-profiles/{profile_id}/messages",
        json={"text": text, "language_code": language_code},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_typed_reply_uses_the_voice_language(fake_client):
    profile_id = _ready(fake_client)
    fake_client.chat.voice_reply = "मी ठीक आहे."

    _send(profile_id, "How are you?", "en-IN")

    assert "Always reply in Marathi" in _chat_system(fake_client)
    assert "native script" in _chat_system(fake_client)
    assert len(fake_client.chat.calls) == 1
    assert fake_client.voice_cloning.convert_calls[-1]["language_code"] == "mr-IN"


def test_spoken_message_uses_the_voice_language(fake_client):
    profile_id = _ready(fake_client)
    fake_client.speech_to_text.response.language_code = "en-IN"
    fake_client.chat.voice_reply = "मी ठीक आहे."

    response = client.post(
        f"/api/voice-profiles/{profile_id}/messages/spoken",
        files={"file": ("message.wav", wav_bytes(3), "audio/wav")},
        data={"language_code": "en-IN"},
    )

    assert response.status_code == 200, response.text
    assert fake_client.speech_to_text.calls[-1]["language_code"] == "mr-IN"
    assert "Always reply in Marathi" in _chat_system(fake_client)
    assert fake_client.voice_cloning.convert_calls[-1]["language_code"] == "mr-IN"


def test_reply_in_the_wrong_script_is_asked_again(fake_client):
    profile_id = _ready(fake_client)
    fake_client.chat.voice_replies = ["I am fine.", "मी ठीक आहे."]

    assert _send(profile_id)["reply_text"] == "मी ठीक आहे."
    assert len(fake_client.chat.calls) == 2
    assert fake_client.text.transliterate_calls == []


def test_english_voice_asks_again_for_another_script(fake_client):
    profile_id = _ready(fake_client, "en-IN")
    fake_client.chat.voice_replies = ["मी ठीक आहे.", "I am fine."]

    assert _send(profile_id, "तू कशी आहेस?", "mr-IN")["reply_text"] == "I am fine."
    assert "Always reply in English" in _chat_system(fake_client)
    assert fake_client.voice_cloning.convert_calls[-1]["language_code"] == "en-IN"


def test_name_left_in_english_letters_is_converted_once(fake_client):
    profile_id = _ready(fake_client)
    fake_client.text.transliterations["Aai"] = "आई"
    fake_client.chat.voice_reply = "Aai, मी ठीक आहे."

    first = _send(profile_id)
    _send(profile_id)

    assert first["reply_text"] == "आई, मी ठीक आहे."
    assert fake_client.voice_cloning.convert_calls[-1]["text"] == "आई, मी ठीक आहे."
    assert len(fake_client.text.transliterate_calls) == 1


def test_name_slot_is_filled_in_the_reply_script(fake_client):
    profile_id = _ready(fake_client)
    fake_client.text.transliterations["Aai"] = "आई"
    fake_client.chat.voice_reply = "{name}, मी ठीक आहे."
    assert _send(profile_id)["reply_text"] == "आई, मी ठीक आहे."

    english_id = _ready(fake_client, "en-IN")
    fake_client.chat.voice_reply = "Hello {name}."
    assert _send(english_id, "Hello")["reply_text"] == "Hello Aai."


def test_romanized_reply_is_converted(fake_client):
    profile_id = _ready(fake_client)
    fake_client.text.transliterations["Mi thik aahe."] = "मी ठीक आहे."
    fake_client.chat.voice_reply = "Mi thik aahe."

    assert _send(profile_id)["reply_text"] == "मी ठीक आहे."
    assert fake_client.voice_cloning.convert_calls[-1]["language_code"] == "mr-IN"


def test_failed_conversion_keeps_the_reply(fake_client):
    profile_id = _ready(fake_client)
    fake_client.text.transliterate_error = RuntimeError("down")
    fake_client.chat.voice_reply = "{name}, मी ठीक आहे."

    body = _send(profile_id)

    assert body["reply_text"] == "Aai, मी ठीक आहे."
    assert body["audio_url"]


def test_delete_removes_chunks_and_messages(fake_client):
    profile_id = _ready(fake_client)
    client.post(
        f"/api/voice-profiles/{profile_id}/messages",
        json={"text": "Hello", "language_code": "mr-IN"},
    )

    deleted = client.delete(f"/api/voice-profiles/{profile_id}")

    assert deleted.status_code == 200
    assert client.get(f"/api/voice-profiles/{profile_id}").status_code == 404
    with SessionLocal() as db:
        assert db.query(VoiceChunk).filter(VoiceChunk.voice_profile_id == profile_id).count() == 0
        assert db.query(VoiceMessage).filter(VoiceMessage.voice_profile_id == profile_id).count() == 0
