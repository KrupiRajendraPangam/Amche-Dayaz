"""Tests for asking the family book, keeping unanswered questions, and deleting a page."""

from tests.audio_samples import wav_bytes
from tests.test_api import client
from tests.test_recordings_api import save_story


def test_ask_returns_the_matching_recording(fake_client):
    saved = save_story().json()
    fake_client.chat.recording_id = saved["id"]

    response = client.post("/api/ask", json={"question": "What did Aai say?", "language_code": "kok-IN"})

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "answered"
    assert body["recording"]["id"] == saved["id"]
    call = fake_client.chat.calls[0]
    assert call["model"] == "sarvam-105b"
    assert call["reasoning_effort"] == "low"
    assert call["max_tokens"] >= 500
    assert call["temperature"] == 0.2
    assert "response_format" not in call
    assert body["matched_chunk"]["chunk_index"] == 0


def test_ask_ignores_a_recording_id_that_is_not_in_the_book(fake_client):
    save_story()
    fake_client.chat.recording_id = "not-a-saved-page"

    response = client.post("/api/ask", json={"question": "What did Aai say?", "language_code": "kok-IN"})

    assert response.status_code == 200
    assert response.json()["status"] == "not_told_yet"


def test_ask_treats_an_empty_reasoned_reply_as_not_told_yet(fake_client):
    save_story()
    fake_client.chat.content = None
    fake_client.chat.recording_id = "should-not-be-used"
    # Force the fake to return empty visible content, as when reasoning used the token budget.
    original = fake_client.chat.completions_v2

    def empty_reply(**kwargs):
        result = original(**kwargs)
        result.choices[0].message.content = None
        return result

    fake_client.chat.completions_v2 = empty_reply

    response = client.post("/api/ask", json={"question": "What did Aai say?"})

    assert response.status_code == 200
    assert response.json()["status"] == "not_told_yet"


def test_ask_keeps_a_question_when_no_recording_answers_it(fake_client):
    save_story()
    fake_client.chat.recording_id = None

    response = client.post("/api/ask", json={"question": "How do we make the Christmas kuswar?"})

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "not_told_yet"
    questions = client.get("/api/questions").json()
    assert questions[0]["question_text"] == "How do we make the Christmas kuswar?"


def test_spoken_question_is_transcribed_before_matching(fake_client):
    fake_client.speech_to_text.response.transcript = "Who keeps the family songs?"
    fake_client.chat.recording_id = None

    response = client.post(
        "/api/ask/spoken",
        files={"file": ("question.wav", wav_bytes(3), "audio/wav")},
        data={"language_code": "kok-IN"},
    )

    assert response.status_code == 200
    assert response.json()["heard"] == "Who keeps the family songs?"
    assert response.json()["status"] == "not_told_yet"


def test_recording_an_answer_clears_the_waiting_question(fake_client):
    fake_client.chat.recording_id = None
    asked = client.post("/api/ask", json={"question": "How do we make the Christmas kuswar?"}).json()
    question_id = asked["saved_question"]["id"]

    saved = client.post(
        "/api/recordings",
        files={"file": ("answer.wav", wav_bytes(4), "audio/wav")},
        data={
            "teller_name": "Aai",
            "language_code": "kok-IN",
            "category": "recipe",
            "consent_given": "true",
            "source": "upload",
            "question_id": question_id,
        },
    )

    assert saved.status_code == 201
    assert client.get("/api/questions").json() == []


def test_delete_removes_the_page_and_its_audio(fake_client):
    saved = save_story().json()
    assert client.get(saved["audio_url"]).status_code == 200

    response = client.delete(f"/api/recordings/{saved['id']}")

    assert response.status_code == 200
    assert client.get("/api/recordings").json() == []
    assert client.get(saved["audio_url"]).status_code == 404
