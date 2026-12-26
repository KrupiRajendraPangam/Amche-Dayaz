"""End-to-end tests of the HTTP API through FastAPI's TestClient. Sarvam is always faked."""

import pytest
from fastapi.testclient import TestClient
from sarvamai.core.api_error import ApiError

from app.db import SessionLocal
from app.main import app
from app.models import Recording
from tests.audio_samples import wav_bytes

client = TestClient(app)
PREVIEW = "/api/recordings/transcribe-preview"
MAX_BYTES = 25 * 1024 * 1024


def preview(data: bytes | None = None, filename: str = "clip.wav", content_type: str = "audio/wav", language=None):
    files = {"file": (filename, wav_bytes(5) if data is None else data, content_type)}
    form = {} if language is None else {"language_code": language}
    return client.post(PREVIEW, files=files, data=form)


def test_health_check_is_ok():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_short_clip_returns_transcript_and_duration(fake_sarvam):
    response = preview()

    assert response.status_code == 200
    body = response.json()
    assert body["transcript"] == "नमस्ते"
    assert body["language_code"] == "kok-IN"
    assert body["request_id"] == "req-1"
    assert body["duration_seconds"] == pytest.approx(5.0, abs=0.1)
    assert len(fake_sarvam.calls) == 1


def test_konkani_is_the_default_language(fake_sarvam):
    preview()
    assert fake_sarvam.calls[0]["language_code"] == "kok-IN"


@pytest.mark.parametrize("language", ["mr-IN", "hi-IN"])
def test_marathi_and_hindi_are_passed_through(fake_sarvam, language):
    assert preview(language=language).status_code == 200
    assert fake_sarvam.calls[0]["language_code"] == language


def test_uploaded_bytes_reach_sarvam_unchanged(fake_sarvam):
    data = wav_bytes(3)
    preview(data=data)
    assert fake_sarvam.calls[0]["file"][1] == data


def test_clip_of_exactly_30_seconds_is_accepted(fake_sarvam):
    assert preview(data=wav_bytes(30)).status_code == 200


def test_clip_over_30_seconds_is_refused_and_sarvam_is_not_called(fake_sarvam):
    response = preview(data=wav_bytes(31))

    assert response.status_code == 413
    assert "31 seconds" in response.json()["detail"]
    assert fake_sarvam.calls == []


def test_unsupported_language_is_refused_and_sarvam_is_not_called(fake_sarvam):
    response = preview(language="ta-IN")

    assert response.status_code == 400
    assert fake_sarvam.calls == []


def test_non_audio_file_type_is_refused(fake_sarvam):
    response = preview(data=b"hello", filename="notes.txt", content_type="text/plain")

    assert response.status_code == 415
    assert fake_sarvam.calls == []


def test_fake_audio_file_is_refused(fake_sarvam):
    response = preview(data=b"hello world", filename="fake.mp3", content_type="audio/mpeg")

    assert response.status_code == 400
    assert fake_sarvam.calls == []


def test_empty_file_is_refused(fake_sarvam):
    assert preview(data=b"").status_code == 400
    assert fake_sarvam.calls == []


def test_file_over_25_mb_is_refused_before_any_decoding(fake_sarvam):
    response = preview(data=b"\x00" * (MAX_BYTES + 1), filename="big.wav")

    assert response.status_code == 413
    assert fake_sarvam.calls == []


def test_missing_file_is_a_validation_error():
    response = client.post(PREVIEW, data={"language_code": "kok-IN"})
    assert response.status_code == 422


@pytest.mark.parametrize(
    "sarvam_status, app_status",
    [(403, 502), (402, 502), (429, 503), (400, 400), (500, 502)],
)
def test_sarvam_errors_reach_the_user_with_a_clear_message(fake_sarvam, sarvam_status, app_status):
    fake_sarvam.error = ApiError(status_code=sarvam_status, body="upstream error")
    response = preview()

    assert response.status_code == app_status
    assert response.json()["detail"]


def test_rate_limit_allows_ten_requests_then_blocks(fake_sarvam):
    statuses = [preview().status_code for _ in range(11)]

    assert statuses[:10] == [200] * 10
    assert statuses[10] == 429


def test_preview_saves_nothing(fake_sarvam, recordings_dir):
    before = set(recordings_dir.iterdir())
    assert preview().status_code == 200

    assert set(recordings_dir.iterdir()) == before
    with SessionLocal() as db:
        assert db.query(Recording).count() == 0
