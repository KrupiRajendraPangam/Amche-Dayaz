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
    question_id=None,
):
    data = {
        "teller_name": teller_name,
        "language_code": language_code,
        "category": category,
        "consent_given": consent_given,
        "source": source,
    }
    if question_id:
        data["question_id"] = question_id
    return client.post(
        SAVE,
        files={"file": (filename, wav_bytes(seconds), "audio/wav")},
        data=data,
    )


def test_save_works_without_a_passcode(fake_client):
    response = save_story()
    assert response.status_code == 201
    assert len(fake_client.dictate.calls) == 1


def test_save_requires_the_teller_consent(fake_client):
    response = save_story(consent_given="false")
    assert response.status_code == 400
    assert "agreed" in response.json()["detail"]
    assert fake_client.dictate.calls == []


def test_short_recording_is_saved_transcribed_and_translated(fake_client, recordings_dir):
    response = save_story()

    assert response.status_code == 201
    body = response.json()
    assert body["teller_name"] == "Aai"
    assert body["title"] == "नमस्कार"
    assert body["transcript"] == "नमस्ते."
    assert body["english_translation"] == "Hello"
    assert body["transcript_status"] == "ready"
    assert body["audio_url"] == f"/api/recordings/{body['id']}/audio"
    assert not (recordings_dir / f"{body['id']}.wav").exists()
    audio = client.get(body["audio_url"])
    assert audio.status_code == 200
    assert audio.content[:4] == b"RIFF"
    assert fake_client.dictate.calls[0]["language_code"] == "kok-IN"
    assert fake_client.dictate.calls[0]["model"] == "dictate-v1-2026-11-05"
    assert fake_client.dictate.calls[0]["style"]["preset"] == "clean"
    assert fake_client.speech_to_text.calls == []
    assert fake_client.text.calls[0]["model"] == "sarvam-translate:v1"
    assert fake_client.text.calls[0]["input"] == "नमस्ते."


def wait_until_ready(recording_id):
    body = client.get(f"/api/recordings/{recording_id}").json()
    for _ in range(40):
        if body["transcript_status"] != "pending":
            return body
        time.sleep(0.1)
        body = client.get(f"/api/recordings/{recording_id}").json()
    return body


def test_long_upload_is_cleaned_with_a_dictate_job(fake_client):
    response = save_story(seconds=31, source="upload")

    assert response.status_code == 201
    body = wait_until_ready(response.json()["id"])

    assert body["transcript_status"] == "ready"
    assert body["source"] == "upload"
    assert body["title"] == "नमस्कार"
    assert body["transcript"] == "नमस्ते."
    assert body["english_translation"] == "Hello"
    assert fake_client.dictate.calls == []
    assert len(fake_client.dictate.job_calls) == 1
    assert fake_client.dictate.deleted == ["dictate-job-1"]
    assert fake_client.speech_to_text.calls == []


def test_microphone_recording_is_cleaned_from_the_saved_audio(fake_client):
    response = save_story(seconds=31, source="recording")

    assert response.status_code == 201
    body = wait_until_ready(response.json()["id"])

    assert body["transcript_status"] == "ready"
    assert body["source"] == "recording"
    assert body["title"] == "नमस्कार"
    assert body["transcript"] == "नमस्ते."
    assert fake_client.dictate.calls == []
    assert len(fake_client.dictate.job_calls) == 1
    assert fake_client.speech_to_text.calls == []


def test_reprocess_replaces_a_ready_transcript(fake_client):
    created = save_story()
    recording_id = created.json()["id"]
    fake_client.dictate.response.text = "पूर्ण मजकूर."
    fake_client.dictate.response.output.text = '{"title": "पूर्ण गोष्ट"}'
    fake_client.text.translated_text = "Full text"

    response = client.post(f"/api/recordings/{recording_id}/reprocess")

    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "पूर्ण गोष्ट"
    assert body["transcript"] == "पूर्ण मजकूर."
    assert body["english_translation"] == "Full text"
    assert body["transcript_status"] == "ready"


def test_failed_transcription_keeps_the_audio_and_can_be_retried(fake_client):
    fake_client.dictate.error = ApiError(status_code=500, body="down")
    created = save_story()
    assert created.status_code == 201
    body = created.json()
    assert body["transcript_status"] == "failed"
    audio = client.get(body["audio_url"])
    assert audio.status_code == 200
    assert audio.content[:4] == b"RIFF"

    fake_client.dictate.error = None
    retried = client.post(f"/api/recordings/{body['id']}/retry-transcription")
    assert retried.status_code == 200
    assert retried.json()["transcript_status"] == "ready"
    assert retried.json()["english_translation"] == "Hello"


def test_list_can_filter_by_category(fake_client):
    save_story(category="story")
    save_story(category="recipe", teller_name="Baba")

    stories = client.get("/api/recordings", params={"category": "story"}).json()
    assert len(stories) == 1
    assert stories[0]["category"] == "story"

    all_rows = client.get("/api/recordings").json()
    assert len(all_rows) == 2


def test_audio_can_be_played_back(fake_client):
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


def test_editing_an_english_page_does_not_translate_it(fake_client):
    recording_id = save_story(language_code="en-IN").json()["id"]
    calls_before = list(fake_client.text.calls)

    response = client.patch(
        f"/api/recordings/{recording_id}",
        data={"transcript": "We made sweets for the feast."},
    )

    assert response.status_code == 200
    assert response.json()["english_translation"] == "We made sweets for the feast."
    assert response.json()["transcript_status"] == "ready"
    assert fake_client.text.calls == calls_before


def test_edit_works_without_a_passcode(fake_client):
    recording_id = save_story().json()["id"]
    response = client.patch(f"/api/recordings/{recording_id}", data={"transcript": "नवीन"})
    assert response.status_code == 200
    assert response.json()["transcript"] == "नवीन"


def test_unknown_recording_returns_404():
    assert client.get("/api/recordings/missing").status_code == 404
    assert client.get("/api/recordings/missing/audio").status_code == 404


def test_startup_copies_leftover_disk_audio_into_the_database(fake_client, recordings_dir):
    from app.recordings import backfill_audio_from_disk

    saved = save_story().json()
    with SessionLocal() as db:
        row = db.get(Recording, saved["id"])
        data = bytes(row.audio_data)
        row.audio_data = None
        db.commit()
    (recordings_dir / f"{saved['id']}.wav").write_bytes(data)

    backfill_audio_from_disk()

    with SessionLocal() as db:
        row = db.get(Recording, saved["id"])
        assert row.audio_data[:4] == b"RIFF"
    assert client.get(saved["audio_url"]).status_code == 200


def test_saved_row_keeps_the_raw_transcript_and_heading(fake_client):
    recording_id = save_story().json()["id"]
    with SessionLocal() as db:
        row = db.get(Recording, recording_id)
        assert row is not None
        assert row.consent_given is True
        assert row.audio_filename.endswith(".wav")
        assert row.audio_data
        assert row.audio_data[:4] == b"RIFF"
        assert row.title == "नमस्कार"
        assert row.transcript == "नमस्ते."
        assert row.raw_transcript == "उम नमस्ते नमस्ते"
