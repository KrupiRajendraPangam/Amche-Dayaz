"""Tests for saving, listing, editing, retrying, and streaming family recordings."""

import time

from sarvamai.core.api_error import ApiError

from app.db import SessionLocal
from app.models import Recording
from tests.audio_samples import wav_bytes
from tests.test_api import client

SAVE = "/api/recordings"


def save_story(
    *,
    seconds=5,
    teller_name="Aai",
    language_code="kok-IN",
    category="story",
    consent_given="true",
    filename="story.wav",
    source="upload",
):
    return client.post(
        SAVE,
        files={"file": (filename, wav_bytes(seconds), "audio/wav")},
        data={
            "teller_name": teller_name,
            "language_code": language_code,
            "category": category,
            "consent_given": consent_given,
            "source": source,
        },
    )


def test_save_works_without_a_passcode(fake_sarvam):
    response = save_story()
    assert response.status_code == 201
    assert len(fake_sarvam.calls) == 1


def test_save_requires_the_teller_consent(fake_sarvam):
    response = save_story(consent_given="false")
    assert response.status_code == 400
    assert "agreed" in response.json()["detail"]
    assert fake_sarvam.calls == []


def test_short_recording_is_saved_transcribed_and_translated(fake_client, recordings_dir):
    response = save_story()

    assert response.status_code == 201
    body = response.json()
    assert body["teller_name"] == "Aai"
    assert body["transcript"] == "नमस्ते"
    assert body["english_translation"] == "Hello"
    assert body["transcript_status"] == "ready"
    assert body["audio_url"] == f"/api/recordings/{body['id']}/audio"
    assert (recordings_dir / f"{body['id']}.wav").is_file()
    assert fake_client.speech_to_text.calls[0]["language_code"] == "kok-IN"
    assert fake_client.text.calls[0]["model"] == "sarvam-translate:v1"


def wait_until_ready(recording_id):
    body = client.get(f"/api/recordings/{recording_id}").json()
    for _ in range(40):
        if body["transcript_status"] != "pending":
            return body
        time.sleep(0.1)
        body = client.get(f"/api/recordings/{recording_id}").json()
    return body


def test_long_upload_is_split_into_rest_chunks(fake_client):
    response = save_story(seconds=31, source="upload")

    assert response.status_code == 201
    body = wait_until_ready(response.json()["id"])

    assert body["transcript_status"] == "ready"
    assert body["source"] == "upload"
    assert body["transcript"] == "नमस्ते नमस्ते"
    assert body["english_translation"] == "Hello"
    assert len(fake_client.speech_to_text.calls) == 2
    assert fake_client.speech_to_text_job.calls == []


def test_microphone_recording_uses_realtime_on_the_saved_audio(fake_client, monkeypatch):
    async def fake_realtime(path, language_code):
        assert language_code == "kok-IN"
        assert path.is_file()
        return {"transcript": "पूर्ण कोंकणी गोष्ट"}

    monkeypatch.setattr("app.recordings.transcribe_saved_with_realtime", fake_realtime)
    response = save_story(seconds=31, source="recording")

    assert response.status_code == 201
    body = wait_until_ready(response.json()["id"])

    assert body["transcript_status"] == "ready"
    assert body["source"] == "recording"
    assert body["transcript"] == "पूर्ण कोंकणी गोष्ट"
    assert fake_client.speech_to_text.calls == []
    assert fake_client.speech_to_text_job.calls == []


def test_reprocess_replaces_a_ready_transcript(fake_client):
    created = save_story()
    recording_id = created.json()["id"]
    fake_client.speech_to_text.response.transcript = "पूर्ण मजकूर"
    fake_client.text.translated_text = "Full text"

    response = client.post(f"/api/recordings/{recording_id}/reprocess")

    assert response.status_code == 200
    body = response.json()
    assert body["transcript"] == "पूर्ण मजकूर"
    assert body["english_translation"] == "Full text"
    assert body["transcript_status"] == "ready"


def test_failed_transcription_keeps_the_audio_and_can_be_retried(fake_client, recordings_dir):
    fake_client.speech_to_text.error = ApiError(status_code=500, body="down")
    created = save_story()
    assert created.status_code == 201
    body = created.json()
    assert body["transcript_status"] == "failed"
    assert (recordings_dir / f"{body['id']}.wav").is_file()

    fake_client.speech_to_text.error = None
    retried = client.post(f"/api/recordings/{body['id']}/retry-transcription")
    assert retried.status_code == 200
    assert retried.json()["transcript_status"] == "ready"
    assert retried.json()["english_translation"] == "Hello"


def test_list_can_filter_by_category(fake_sarvam):
    save_story(category="story")
    save_story(category="recipe", teller_name="Baba")

    stories = client.get("/api/recordings", params={"category": "story"}).json()
    assert len(stories) == 1
    assert stories[0]["category"] == "story"

    all_rows = client.get("/api/recordings").json()
    assert len(all_rows) == 2


def test_audio_can_be_played_back(fake_sarvam):
    recording_id = save_story().json()["id"]
    response = client.get(f"/api/recordings/{recording_id}/audio")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("audio/")
    assert response.content[:4] == b"RIFF"


def test_editing_the_transcript_updates_the_english_translation(fake_client):
    recording_id = save_story().json()["id"]
    fake_client.text.translated_text = "Corrected English"

    response = client.patch(
        f"/api/recordings/{recording_id}",
        data={"transcript": "दुरुस्त मजकूर"},
    )

    assert response.status_code == 200
    assert response.json()["transcript"] == "दुरुस्त मजकूर"
    assert response.json()["english_translation"] == "Corrected English"
    assert fake_client.text.calls[-1]["input"] == "दुरुस्त मजकूर"


def test_edit_works_without_a_passcode(fake_sarvam):
    recording_id = save_story().json()["id"]
    response = client.patch(f"/api/recordings/{recording_id}", data={"transcript": "नवीन"})
    assert response.status_code == 200
    assert response.json()["transcript"] == "नवीन"


def test_unknown_recording_returns_404():
    assert client.get("/api/recordings/missing").status_code == 404
    assert client.get("/api/recordings/missing/audio").status_code == 404


def test_saved_row_is_in_the_database(fake_sarvam):
    recording_id = save_story().json()["id"]
    with SessionLocal() as db:
        row = db.get(Recording, recording_id)
        assert row is not None
        assert row.consent_given is True
        assert row.audio_filename.endswith(".wav")
