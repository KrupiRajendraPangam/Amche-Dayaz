"""Tests for storing chunk embeddings and retrieving the chunk that answers a question."""

import json
import logging

import httpx
import pytest
from sqlalchemy import delete, select, update

from app import embeddings, sarvam_client
from app.db import SessionLocal
from app.models import Recording, RecordingChunk
from app.sarvam_client import EMBED_MODEL, EmbeddingError
from tests.conftest import fake_embed_texts
from tests.test_api import client
from tests.test_recordings_api import save_story

REAL_EMBED_TEXTS = sarvam_client.embed_texts

LAST_PARAGRAPH = (
    "At the very end, grandmother hid the brass lamp inside the old well. "
    "She told only her eldest daughter, who kept the secret until the whole family came home for the feast."
)
LONG_STORY = "\n\n".join(
    " ".join(f"The family walked to the river on day {part}-{step}." for step in range(8)) for part in range(12)
) + f"\n\n{LAST_PARAGRAPH}"


def _chunks(recording_id: str) -> list[RecordingChunk]:
    with SessionLocal() as db:
        rows = db.scalars(
            select(RecordingChunk)
            .where(RecordingChunk.recording_id == recording_id)
            .order_by(RecordingChunk.chunk_index)
        ).all()
        db.expunge_all()
        return list(rows)


def _vector(x: float, y: float = 0.0) -> list[float]:
    vector = [0.0] * 768
    vector[0], vector[1] = x, y
    return vector


def _save_long(fake_client, teller_name="Aai") -> dict:
    fake_client.dictate.response.text = LONG_STORY
    return save_story(teller_name=teller_name).json()


def _ask(question="What did Aai say?"):
    return client.post("/api/ask", json={"question": question, "language_code": "kok-IN"})


def _sent_recordings(fake_client) -> list[dict]:
    return json.loads(fake_client.chat.calls[0]["messages"][1]["content"])["recordings"]


def _sent_chunks(fake_client) -> list[dict]:
    return [passage for recording in _sent_recordings(fake_client) for passage in recording["passages"]]


def _record_embeds(monkeypatch):
    calls = []

    def record(texts):
        calls.append(list(texts))
        return fake_embed_texts(texts)

    monkeypatch.setattr("app.sarvam_client.embed_texts", record)
    return calls


def test_saving_a_ready_page_stores_embedded_chunks(fake_client, monkeypatch):
    calls = _record_embeds(monkeypatch)
    saved = _save_long(fake_client)
    chunks = _chunks(saved["id"])

    assert len(chunks) > 2
    assert len(calls) == 1
    assert len(calls[0]) == len(chunks)
    assert all(text.startswith("title: नमस्कार | text: ") for text in calls[0])
    assert not any("Hello" in text for text in calls[0])
    for chunk in chunks:
        assert chunk.embedding_model == EMBED_MODEL
        assert len(chunk.embedding) == 768
        assert chunk.text == saved["transcript"][chunk.char_start : chunk.char_end]


def test_editing_and_reprocessing_replace_chunks(fake_client):
    saved = _save_long(fake_client)

    edited = client.patch(f"/api/recordings/{saved['id']}", data={"transcript": "दुरुस्त मजकूर"})
    assert edited.status_code == 200
    assert [chunk.text for chunk in _chunks(saved["id"])] == ["दुरुस्त मजकूर"]

    fake_client.dictate.response.text = "पूर्ण मजकूर."
    reprocessed = client.post(f"/api/recordings/{saved['id']}/reprocess")
    assert reprocessed.status_code == 200
    assert [chunk.text for chunk in _chunks(saved["id"])] == ["पूर्ण मजकूर."]


def test_deleting_a_page_removes_its_chunks(fake_client):
    saved = save_story().json()
    assert _chunks(saved["id"])

    client.delete(f"/api/recordings/{saved['id']}")
    assert _chunks(saved["id"]) == []


def test_failed_embedding_keeps_the_page_without_chunks(fake_client, monkeypatch):
    def fail(texts):
        raise EmbeddingError(502, "down", retryable=True)

    monkeypatch.setattr("app.sarvam_client.embed_texts", fail)
    saved = save_story().json()

    assert saved["transcript_status"] == "ready"
    assert _chunks(saved["id"]) == []


def test_ask_returns_the_answering_chunk_from_the_end_of_a_long_story(fake_client, monkeypatch):
    saved = _save_long(fake_client)
    chunks = _chunks(saved["id"])
    last = chunks[-1]
    assert last.char_start > 1500
    with SessionLocal() as db:
        for chunk in chunks:
            vector = _vector(1.0) if chunk.id == last.id else _vector(0.0, 1.0)
            db.execute(update(RecordingChunk).where(RecordingChunk.id == chunk.id).values(embedding=vector))
        db.commit()
    monkeypatch.setattr("app.sarvam_client.embed_texts", lambda texts: [_vector(1.0) for _ in texts])
    fake_client.chat.recording_id = saved["id"]
    fake_client.chat.chunk_index = last.chunk_index

    response = _ask("Where is the brass lamp?")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "answered"
    assert body["recording"]["id"] == saved["id"]
    matched = body["matched_chunk"]
    assert matched["chunk_index"] == last.chunk_index
    assert "brass lamp" in matched["text"]
    assert matched["char_start"] == last.char_start
    assert matched["char_end"] == last.char_end
    assert matched["context_after"] is None
    assert matched["text"] == LAST_PARAGRAPH
    assert 0 < len(matched["context_before"]) <= 100
    assert saved["transcript"][: last.char_start].rstrip().endswith(matched["context_before"])

    [sent] = _sent_recordings(fake_client)
    assert set(sent) == {"recording_id", "title", "teller_name", "category", "passages"}
    passages = sent["passages"]
    assert [passage["chunk_index"] for passage in passages] == [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, last.chunk_index]
    assert passages[-1] == {
        "chunk_index": last.chunk_index,
        "context_before": passages[-1]["context_before"],
        "text": last.text,
    }
    assert "context_after" not in passages[0]
    assert "context_after" in passages[-2]


def test_answer_comes_with_the_chosen_passage(fake_client):
    saved = _save_long(fake_client)
    chunk = _chunks(saved["id"])[0]
    fake_client.chat.recording_id = saved["id"]

    body = _ask("कुटुंब खंय गेलें?").json()

    assert body["refined_answer"] == "A short answer from the passage."
    assert body["matched_chunk"]["text"] == chunk.text
    assert len(fake_client.chat.calls) == 1
    assert "in Konkani" in fake_client.chat.calls[0]["messages"][0]["content"]


@pytest.mark.parametrize("language_code, language", [("kok-IN", "Konkani"), ("ta-IN", "Tamil"), ("en-IN", "English")])
def test_answer_uses_the_chosen_app_language(fake_client, language_code, language):
    saved = save_story().json()
    fake_client.chat.recording_id = saved["id"]

    client.post("/api/ask", json={"question": "Where did they walk?", "language_code": language_code})

    assert f"in {language} " in fake_client.chat.calls[0]["messages"][0]["content"]


@pytest.mark.parametrize("answer", [None, "", 42, "x" * 2000])
def test_unusable_refined_answer_keeps_the_passage(fake_client, answer):
    saved = save_story().json()
    fake_client.chat.recording_id = saved["id"]
    fake_client.chat.answer = answer

    body = _ask().json()

    assert body["status"] == "answered"
    assert body["refined_answer"] is None
    assert body["matched_chunk"]["text"] == saved["transcript"]


def test_ask_search_stays_inside_the_family(fake_client):
    saved = save_story().json()
    other = client.post("/api/families", json={"name": "Other family", "member_name": "Pai"}).json()

    with SessionLocal() as db:
        found = embeddings.candidate_chunks(db, "What did Aai say?", other["family_id"])

    assert all(match.recording_id != saved["id"] for match in found)
    assert found == []


def test_each_page_gets_a_turn_before_spare_places_are_filled(fake_client, monkeypatch):
    short_page = save_story(teller_name="Pai").json()["id"]
    long_page = _save_long(fake_client)["id"]
    monkeypatch.setattr("app.sarvam_client.embed_texts", lambda texts: [_vector(1.0) for _ in texts])
    with SessionLocal() as db:
        db.execute(update(RecordingChunk).where(RecordingChunk.recording_id == long_page).values(embedding=_vector(1.0)))
        db.execute(
            update(RecordingChunk).where(RecordingChunk.recording_id == short_page).values(embedding=_vector(0.0, 1.0))
        )
        db.commit()
        found = embeddings.candidate_chunks(db, "lamp", client.family_id)

    assert [match.recording_id for match in found[:3]] == [long_page, long_page, short_page]
    assert len(found) == 14


def test_ask_reranks_at_most_twelve_chunks(fake_client):
    with SessionLocal() as db:
        for index in range(14):
            recording = Recording(
                family_id=client.family_id,
                teller_name=f"Aai {index}",
                language_code="kok-IN",
                category="story",
                consent_given=True,
                audio_filename=f"{index}.wav",
                audio_mime="audio/wav",
                transcript=f"Story number {index}.",
                transcript_status="ready",
            )
            db.add(recording)
            db.flush()
            embeddings.store_recording_embedding(recording)
        db.commit()

    assert _ask().status_code == 200
    assert len(_sent_chunks(fake_client)) == 12


def test_unknown_chunk_index_gives_not_told_yet(fake_client):
    saved = save_story().json()
    fake_client.chat.recording_id = saved["id"]
    fake_client.chat.chunk_index = 99

    body = _ask().json()
    assert body["status"] == "not_told_yet"
    assert "matched_chunk" not in body


def test_backfill_chunks_missing_and_outdated_pages_in_one_batch(fake_client, monkeypatch):
    missing = save_story(teller_name="Aai").json()["id"]
    outdated = save_story(teller_name="Pai").json()["id"]
    current = save_story(teller_name="Aaji").json()["id"]
    current_id = _chunks(current)[0].id
    with SessionLocal() as db:
        db.execute(delete(RecordingChunk).where(RecordingChunk.recording_id == missing))
        db.execute(
            update(RecordingChunk).where(RecordingChunk.recording_id == outdated).values(embedding_model="old-model")
        )
        db.commit()
    calls = _record_embeds(monkeypatch)

    embeddings.backfill_missing_embeddings()

    assert len(calls) == 1
    assert len(calls[0]) == 2
    for recording_id in (missing, outdated):
        assert [chunk.embedding_model for chunk in _chunks(recording_id)] == [EMBED_MODEL]
    assert _chunks(current)[0].id == current_id


def test_backfill_resplits_chunks_with_old_boundaries(fake_client):
    saved = _save_long(fake_client)
    transcript = saved["transcript"]
    with SessionLocal() as db:
        db.execute(delete(RecordingChunk))
        db.add(
            RecordingChunk(
                recording_id=saved["id"],
                chunk_index=0,
                text=transcript,
                char_start=0,
                char_end=len(transcript),
                embedding=_vector(1.0),
                embedding_model=EMBED_MODEL,
            )
        )
        db.commit()

    embeddings.backfill_missing_embeddings()

    assert [chunk.text for chunk in _chunks(saved["id"])] == transcript.split("\n\n")


def test_backfill_skips_a_page_edited_while_embedding(fake_client, monkeypatch):
    saved = save_story().json()["id"]
    with SessionLocal() as db:
        db.execute(delete(RecordingChunk))
        db.commit()

    def edit_meanwhile(texts):
        with SessionLocal() as db:
            db.execute(update(Recording).where(Recording.id == saved).values(transcript="नवीन मजकूर"))
            db.commit()
        return fake_embed_texts(texts)

    monkeypatch.setattr("app.sarvam_client.embed_texts", edit_meanwhile)
    embeddings.backfill_missing_embeddings()

    assert _chunks(saved) == []


def test_outdated_chunks_are_not_searched(fake_client):
    saved = save_story().json()
    with SessionLocal() as db:
        db.execute(update(RecordingChunk).values(embedding_model="old-model"))
        db.commit()
    fake_client.chat.recording_id = saved["id"]

    assert _ask().json()["status"] == "not_told_yet"
    assert fake_client.chat.calls == []


def test_question_embedding_retries_once(fake_client, monkeypatch):
    saved = save_story().json()
    fake_client.chat.recording_id = saved["id"]
    calls = []

    def flaky(texts):
        calls.append(texts)
        if len(calls) == 1:
            raise EmbeddingError(503, "busy", retryable=True)
        return fake_embed_texts(texts)

    monkeypatch.setattr(embeddings, "RETRY_DELAY_SECONDS", 0)
    monkeypatch.setattr("app.sarvam_client.embed_texts", flaky)

    assert _ask().json()["status"] == "answered"
    assert len(calls) == 2


@pytest.mark.parametrize("retryable, attempts", [(True, 2), (False, 1)])
def test_failed_question_embedding_returns_an_error(fake_client, monkeypatch, retryable, attempts):
    save_story()
    calls = []

    def fail(texts):
        calls.append(texts)
        raise EmbeddingError(502, "down", retryable=retryable)

    monkeypatch.setattr(embeddings, "RETRY_DELAY_SECONDS", 0)
    monkeypatch.setattr("app.sarvam_client.embed_texts", fail)

    assert _ask().status_code == 502
    assert len(calls) == attempts
    assert fake_client.chat.calls == []
    assert client.get("/api/questions").json() == []


@pytest.mark.parametrize("status, retryable", [(429, True), (503, True), (402, False), (403, False), (400, False)])
def test_embedding_errors_say_whether_to_retry(monkeypatch, status, retryable):
    monkeypatch.setattr(sarvam_client.httpx, "post", lambda *args, **kwargs: httpx.Response(status))

    with pytest.raises(EmbeddingError) as error:
        REAL_EMBED_TEXTS(["text"])
    assert error.value.retryable is retryable


def test_ask_writes_one_log_line_without_transcripts(fake_client, caplog):
    saved = save_story().json()
    chunk = _chunks(saved["id"])[0]
    fake_client.chat.recording_id = saved["id"]

    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        _ask("What did Aai say?")

    lines = [record.getMessage() for record in caplog.records if record.getMessage().startswith("ask ")]
    assert len(lines) == 1
    entry = json.loads(lines[0][4:])
    assert entry["question"] == "What did Aai say?"
    assert entry["candidates"][0][0] == chunk.id
    assert isinstance(entry["candidates"][0][1], float)
    assert entry["chosen"] == chunk.id
    assert chunk.text not in lines[0]
