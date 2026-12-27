"""Tests for storing page embeddings and shortlisting Ask candidates."""

import json

from app.db import SessionLocal
from app.models import Recording
from app.sarvam_client import EMBED_MODEL
from tests.test_api import client
from tests.test_recordings_api import save_story


def _recording(recording_id: str) -> Recording:
    with SessionLocal() as db:
        recording = db.get(Recording, recording_id)
        db.expunge(recording)
        return recording


def test_saving_a_ready_page_stores_a_sarvam_embedding(fake_client):
    saved = save_story().json()
    recording = _recording(saved["id"])

    assert recording.transcript_status == "ready"
    assert recording.embedding_model == EMBED_MODEL
    assert recording.embedding is not None
    assert len(recording.embedding) == 768


def test_editing_a_page_refreshes_its_embedding(fake_client):
    saved = save_story().json()
    before = list(_recording(saved["id"]).embedding)

    response = client.patch(
        f"/api/recordings/{saved['id']}",
        data={"transcript": "दुरुस्त मजकूर"},
    )

    assert response.status_code == 200
    after = list(_recording(saved["id"]).embedding)
    assert after != before
    assert _recording(saved["id"]).embedding_model == EMBED_MODEL


def test_ask_sends_only_the_nearest_pages_to_sarvam_105b(fake_client, monkeypatch):
    saved_ids = [save_story(teller_name=f"Aai {index}").json()["id"] for index in range(6)]
    with SessionLocal() as db:
        for index, recording_id in enumerate(saved_ids):
            vector = [0.0] * 768
            vector[0] = (index + 1) / 10
            vector[1] = 1.0
            recording = db.get(Recording, recording_id)
            recording.embedding = vector
            recording.embedding_model = EMBED_MODEL
        db.commit()

    def question_vector(texts):
        vectors = []
        for _text in texts:
            vector = [0.0] * 768
            vector[0] = 1.0
            vectors.append(vector)
        return vectors

    monkeypatch.setattr("app.sarvam_client.embed_texts", question_vector)
    fake_client.chat.recording_id = saved_ids[-1]

    response = client.post("/api/ask", json={"question": "What did the last elder say?", "language_code": "kok-IN"})

    assert response.status_code == 200
    catalog = json.loads(fake_client.chat.calls[0]["messages"][1]["content"])["recordings"]
    sent_ids = [item["id"] for item in catalog]
    assert len(sent_ids) == 5
    assert saved_ids[-1] in sent_ids
    assert saved_ids[0] not in sent_ids


def test_ask_falls_back_to_every_ready_page_when_vectors_are_missing(fake_client):
    first = save_story(teller_name="Aai").json()
    second = save_story(teller_name="Pai").json()
    with SessionLocal() as db:
        for recording_id in (first["id"], second["id"]):
            recording = db.get(Recording, recording_id)
            recording.embedding = None
            recording.embedding_model = None
        db.commit()
    fake_client.chat.recording_id = None

    response = client.post("/api/ask", json={"question": "How do we make the Christmas kuswar?"})

    assert response.status_code == 200
    assert response.json()["status"] == "not_told_yet"
    catalog = json.loads(fake_client.chat.calls[0]["messages"][1]["content"])["recordings"]
    assert {item["id"] for item in catalog} == {first["id"], second["id"]}
