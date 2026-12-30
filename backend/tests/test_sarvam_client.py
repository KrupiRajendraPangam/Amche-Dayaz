"""Tests for the Sarvam speech-to-text wrapper in app/sarvam_client.py, using the fake client."""

import pytest
from fastapi import HTTPException
from sarvamai.core.api_error import ApiError

from app.sarvam_client import _address_name, dictate_clip, transcribe_short_clip


def test_conversation_uses_the_first_name():
    assert _address_name("Meera Kamat") == "Meera"
    assert _address_name("Meera") == "Meera"
    assert _address_name("Dr. Kamat") == "Dr. Kamat"
    assert _address_name("M. Kamat") == "M. Kamat"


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


def test_drops_the_codec_from_a_browser_content_type(fake_sarvam):
    transcribe_short_clip("story.webm", b"abc", "audio/webm;codecs=opus", "mr-IN")
    assert fake_sarvam.calls[0]["file"] == ("story.webm", b"abc", "audio/webm")


def test_returns_transcript_language_and_request_id(fake_sarvam):
    result = transcribe_short_clip("clip.wav", b"abc", "audio/wav", "mr-IN")
    assert result == {"transcript": "नमस्ते", "language_code": "kok-IN", "request_id": "req-1"}


def test_unsupported_language_never_calls_sarvam(fake_sarvam):
    with pytest.raises(HTTPException) as info:
        transcribe_short_clip("clip.wav", b"abc", "audio/wav", "fr-FR")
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


def test_dictate_clip_asks_for_clean_story_text(fake_client):
    result = dictate_clip("clip.wav", b"abc", "audio/wav", "od-IN")

    assert fake_client.dictate.calls[0]["language_code"] == "or-IN"
    assert fake_client.dictate.calls[0]["mode"] == "transcribe"
    assert fake_client.dictate.calls[0]["style"]["preset"] == "clean"
    assert fake_client.dictate.calls[0]["model"] == "dictate-v1-2026-11-05"
    assert result["transcript"] == "नमस्ते."
    assert result["raw_transcript"] == "उम नमस्ते नमस्ते"
    assert result["title"] == "नमस्कार"


def test_dictate_drops_a_heading_that_adds_too_much(fake_client):
    fake_client.dictate.response.output.text = '{"title": "' + ("लांब " * 30) + '"}'
    result = dictate_clip("clip.wav", b"abc", "audio/wav", "kok-IN")
    assert result["title"] is None
