"""Tests for the Sarvam speech-to-text wrapper in app/sarvam_client.py, using the fake client."""

import pytest
from fastapi import HTTPException
from sarvamai.core.api_error import ApiError

from app.sarvam_client import transcribe_short_clip


def test_sends_a_saaras_v4_transcribe_request(fake_sarvam):
    transcribe_short_clip("clip.webm", b"abc", "audio/webm", "kok-IN")

    assert fake_sarvam.calls == [
        {
            "file": ("clip.webm", b"abc", "audio/webm"),
            "model": "saaras:v4",
            "mode": "transcribe",
            "language_code": "kok-IN",
        }
    ]


def test_returns_transcript_language_and_request_id(fake_sarvam):
    result = transcribe_short_clip("clip.wav", b"abc", "audio/wav", "mr-IN")
    assert result == {"transcript": "नमस्ते", "language_code": "kok-IN", "request_id": "req-1"}


def test_unsupported_language_never_calls_sarvam(fake_sarvam):
    with pytest.raises(HTTPException) as info:
        transcribe_short_clip("clip.wav", b"abc", "audio/wav", "ta-IN")
    assert info.value.status_code == 400
    assert fake_sarvam.calls == []


@pytest.mark.parametrize(
    "sarvam_status, app_status, message_part",
    [
        (403, 502, "API key was rejected"),
        (402, 502, "credits have run out"),
        (429, 503, "too many requests"),
        (400, 400, "could not transcribe this audio"),
        (500, 502, "unavailable"),
    ],
)
def test_sarvam_errors_become_clear_app_errors(fake_sarvam, sarvam_status, app_status, message_part):
    fake_sarvam.error = ApiError(status_code=sarvam_status, body="upstream error")

    with pytest.raises(HTTPException) as info:
        transcribe_short_clip("clip.wav", b"abc", "audio/wav", "kok-IN")

    assert info.value.status_code == app_status
    assert message_part.lower() in info.value.detail.lower()
