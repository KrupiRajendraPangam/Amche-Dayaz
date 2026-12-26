"""Sarvam AI SDK wrapper for speech-to-text, batch transcription, translation, and error mapping."""

import json
import re
import tempfile
from pathlib import Path

from fastapi import HTTPException
from sarvamai import SarvamAI
from sarvamai.core.api_error import ApiError

from app.config import get_settings

STT_MODEL = "saaras:v4"
TRANSLATE_MODEL = "sarvam-translate:v1"
STT_LANGUAGES = {"kok-IN", "mr-IN", "hi-IN", "en-IN"}
TRANSLATE_LANGUAGES = {"kok-IN", "mr-IN", "hi-IN"}
# sarvam-translate:v1 accepts at most 2,000 characters per request.
TRANSLATE_LIMIT = 2000

_client: SarvamAI | None = None


def get_client() -> SarvamAI:
    global _client
    if _client is None:
        _client = SarvamAI(api_subscription_key=get_settings().sarvam_api_key)
    return _client


def _raise_for_sarvam_error(error: ApiError, action: str) -> None:
    status = error.status_code
    if status == 403:
        raise HTTPException(502, "The Sarvam API key was rejected. Check SARVAM_API_KEY in .env.")
    if status == 402:
        raise HTTPException(502, "Sarvam credits have run out. Add credits and try again.")
    if status == 429:
        raise HTTPException(503, "Sarvam is receiving too many requests. Please wait a moment and try again.")
    if status == 400:
        raise HTTPException(400, f"Sarvam could not {action}. Try a clearer recording or a shorter edit.")
    raise HTTPException(502, f"Sarvam {action} is unavailable right now. Please try again.")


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
        _raise_for_sarvam_error(error, "transcribe this audio")
    return {
        "transcript": response.transcript,
        "language_code": response.language_code,
        "request_id": response.request_id,
    }


def transcribe_long_clip(path: Path, language_code: str) -> dict:
    """Transcribe a recording longer than 30 seconds with the Batch API (up to 2 hours)."""
    if language_code not in STT_LANGUAGES:
        raise HTTPException(400, f"Unsupported language: {language_code}")

    try:
        job = get_client().speech_to_text_job.create_job(
            model=STT_MODEL,
            mode="transcribe",
            language_code=language_code,
        )
        job.upload_files(file_paths=[str(path)])
        job.start()
        job.wait_until_complete()
        results = job.get_file_results()
        if not results.get("successful"):
            failed = results.get("failed") or []
            detail = failed[0].get("error_message") if failed else "no transcript was returned"
            raise HTTPException(502, f"Sarvam could not transcribe this recording: {detail}.")

        with tempfile.TemporaryDirectory() as tmp:
            job.download_outputs(output_dir=tmp)
            outputs = list(Path(tmp).rglob("*.json"))
            if not outputs:
                raise HTTPException(502, "Sarvam finished the job but returned no transcript file.")
            payload = json.loads(outputs[0].read_text(encoding="utf-8"))
    except HTTPException:
        raise
    except ApiError as error:
        _raise_for_sarvam_error(error, "transcribe this audio")

    transcript = (payload.get("transcript") or "").strip()
    if not transcript:
        raise HTTPException(502, "Sarvam finished the job but the transcript was empty.")
    return {"transcript": transcript, "job_id": getattr(job, "job_id", None)}


def split_for_translation(text: str, limit: int = TRANSLATE_LIMIT) -> list[str]:
    """Split text into pieces that fit the translate limit, preferring sentence boundaries."""
    text = text.strip()
    if not text:
        return []
    if len(text) <= limit:
        return [text]

    chunks: list[str] = []
    current = ""
    for part in re.split(r"(?<=[।.!?])\s+", text):
        if len(part) > limit:
            if current:
                chunks.append(current)
                current = ""
            chunks.extend(part[index : index + limit] for index in range(0, len(part), limit))
            continue
        candidate = f"{current} {part}".strip()
        if len(candidate) <= limit:
            current = candidate
        else:
            chunks.append(current)
            current = part
    if current:
        chunks.append(current)
    return chunks


def translate_to_english(text: str, source_language_code: str) -> str:
    """Translate a transcript to English with sarvam-translate:v1, which supports Konkani."""
    if source_language_code not in TRANSLATE_LANGUAGES:
        raise HTTPException(400, f"Unsupported language: {source_language_code}")

    pieces = []
    for chunk in split_for_translation(text):
        try:
            response = get_client().text.translate(
                input=chunk,
                source_language_code=source_language_code,
                target_language_code="en-IN",
                model=TRANSLATE_MODEL,
            )
        except ApiError as error:
            _raise_for_sarvam_error(error, "translate this text")
        pieces.append(response.translated_text.strip())
    return " ".join(piece for piece in pieces if piece)
