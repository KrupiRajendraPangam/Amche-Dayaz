"""Sarvam AI SDK wrapper for speech-to-text transcription and error mapping."""

from fastapi import HTTPException
from sarvamai import SarvamAI
from sarvamai.core.api_error import ApiError

from app.config import get_settings

STT_MODEL = "saaras:v4"
STT_LANGUAGES = {"kok-IN", "mr-IN", "hi-IN", "en-IN"}

_client: SarvamAI | None = None


def get_client() -> SarvamAI:
    global _client
    if _client is None:
        _client = SarvamAI(api_subscription_key=get_settings().sarvam_api_key)
    return _client


def _raise_for_sarvam_error(error: ApiError) -> None:
    status = error.status_code
    if status == 403:
        raise HTTPException(502, "The Sarvam API key was rejected. Check SARVAM_API_KEY in .env.")
    if status == 402:
        raise HTTPException(502, "Sarvam credits have run out. Add credits and try again.")
    if status == 429:
        raise HTTPException(503, "Sarvam is receiving too many requests. Please wait a moment and try again.")
    if status == 400:
        raise HTTPException(400, "Sarvam could not process this audio. Try a clearer or shorter clip.")
    raise HTTPException(502, "Sarvam speech-to-text is unavailable right now. Please try again.")


def transcribe_short_clip(filename: str, data: bytes, content_type: str, language_code: str) -> dict:
    """Transcribe a clip of at most 30 seconds with the REST endpoint."""
    if language_code not in STT_LANGUAGES:
        raise HTTPException(400, f"Unsupported language: {language_code}")
    try:
        response = get_client().speech_to_text.transcribe(
            file=(filename, data, content_type),
            model=STT_MODEL,
            mode="transcribe",
            language_code=language_code,
        )
    except ApiError as error:
        _raise_for_sarvam_error(error)
    return {
        "transcript": response.transcript,
        "language_code": response.language_code,
        "request_id": response.request_id,
    }
