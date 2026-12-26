"""Tests for translation chunking and the sarvam-translate:v1 request."""

from app.sarvam_client import split_for_translation, translate_to_english


def test_short_text_is_one_chunk():
    assert split_for_translation("नमस्कार") == ["नमस्कार"]


def test_long_text_is_split_under_the_limit():
    text = ("ही एक गोष्ट आहे। " * 200).strip()
    chunks = split_for_translation(text, limit=80)
    assert len(chunks) > 1
    assert all(len(chunk) <= 80 for chunk in chunks)
    assert chunks[0].startswith("ही")


def test_translate_uses_sarvam_translate_and_konkani(fake_client):
    result = translate_to_english("नमस्कार", "kok-IN")

    assert result == "Hello"
    assert fake_client.text.calls == [
        {
            "input": "नमस्कार",
            "source_language_code": "kok-IN",
            "target_language_code": "en-IN",
            "model": "sarvam-translate:v1",
        }
    ]
