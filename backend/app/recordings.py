"""Save recordings, transcribe and translate them, and turn database rows into API responses."""

import uuid
from pathlib import Path

from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.audio import audio_duration_seconds, split_audio_for_rest
from app.config import get_settings
from app.db import SessionLocal
from app.live_stt import transcribe_saved_with_realtime
from app.models import Recording
from app.languages import APP_LANGUAGES
from app.sarvam_client import (
    DICTATE_CLIP_BYTES,
    DICTATE_CLIP_SECONDS,
    DICTATE_JOB_SECONDS,
    dictate_saved_audio,
    transcribe_short_clip,
    translate_to_english,
)

LANGUAGES = APP_LANGUAGES
CATEGORIES = {"ritual", "culture", "recipe", "story"}
SOURCES = {"recording", "upload"}


def recording_to_dict(recording: Recording) -> dict:
    return {
        "id": recording.id,
        "teller_name": recording.teller_name,
        "language_code": recording.language_code,
        "category": recording.category,
        "title": recording.title,
        "transcript": recording.transcript,
        "english_translation": recording.english_translation,
        "transcript_status": recording.transcript_status,
        "duration_seconds": recording.duration_seconds,
        "source": recording.source,
        "is_sample": recording.is_sample,
        "created_at": recording.created_at.isoformat() if recording.created_at else None,
        "audio_url": f"/api/recordings/{recording.id}/audio",
    }


def validate_metadata(teller_name: str, language_code: str, category: str, consent_given: bool) -> str:
    name = teller_name.strip()
    if not name:
        raise HTTPException(400, "Please enter the teller's name.")
    if len(name) > 120:
        raise HTTPException(400, "The teller's name is too long.")
    if language_code not in LANGUAGES:
        raise HTTPException(400, "Please choose a language from the list.")
    if category not in CATEGORIES:
        raise HTTPException(400, "Category must be ritual, culture, recipe or story.")
    if not consent_given:
        raise HTTPException(400, "Please confirm that the teller has agreed to this recording.")
    return name


def audio_path(recording: Recording) -> Path:
    return get_settings().recordings_dir / recording.audio_filename


def save_audio(recording_id: str, extension: str, data: bytes) -> str:
    filename = f"{recording_id}{extension}"
    path = get_settings().recordings_dir / filename
    path.write_bytes(data)
    return filename


def transcribe_uploaded_audio(path: Path, filename: str, mime: str, language_code: str, duration: float) -> str:
    """Transcribe an uploaded file with REST, splitting it when it is longer than 30 seconds."""
    if duration <= get_settings().max_rest_audio_seconds:
        result = transcribe_short_clip(filename, path.read_bytes(), mime, language_code)
        return (result.get("transcript") or "").strip()

    pieces = []
    for index, chunk in enumerate(split_audio_for_rest(path), start=1):
        result = transcribe_short_clip(f"chunk-{index}.wav", chunk, "audio/wav", language_code)
        text = (result.get("transcript") or "").strip()
        if text:
            pieces.append(text)
    return " ".join(pieces).strip()


async def process_recording(recording_id: str) -> None:
    """Transcribe and translate a saved recording. Failures keep the audio and mark the row failed."""
    with SessionLocal() as db:
        recording = db.get(Recording, recording_id)
        if recording is None:
            return

        path = audio_path(recording)
        try:
            if not recording.transcript:
                duration = recording.duration_seconds or 0
                if duration <= DICTATE_JOB_SECONDS:
                    result = await run_in_threadpool(
                        dictate_saved_audio,
                        path,
                        recording.audio_filename,
                        recording.audio_mime,
                        recording.language_code,
                        duration,
                    )
                    recording.transcript = (result.get("transcript") or "").strip() or None
                    recording.raw_transcript = (result.get("raw_transcript") or "").strip() or None
                    recording.title = result.get("title")
                    recording.sarvam_job_id = result.get("job_id")
                elif recording.source == "recording":
                    # Dictate jobs stop at 1 hour. A longer telling still keeps a raw transcript.
                    result = await transcribe_saved_with_realtime(path, recording.language_code)
                    recording.transcript = (result.get("transcript") or "").strip() or None
                    recording.raw_transcript = recording.transcript
                    recording.title = None
                    recording.sarvam_job_id = None
                else:
                    recording.transcript = await run_in_threadpool(
                        transcribe_uploaded_audio,
                        path,
                        recording.audio_filename,
                        recording.audio_mime,
                        recording.language_code,
                        duration,
                    ) or None
                    recording.raw_transcript = recording.transcript
                    recording.title = None
                    recording.sarvam_job_id = None

            if recording.transcript and not recording.english_translation:
                if recording.language_code == "en-IN":
                    recording.english_translation = recording.transcript
                else:
                    recording.english_translation = await run_in_threadpool(
                        translate_to_english,
                        recording.transcript,
                        recording.language_code,
                    )

            if recording.transcript:
                recording.transcript_status = "ready"
            else:
                recording.transcript_status = "failed"
        except HTTPException:
            recording.transcript_status = "failed"
        except Exception:
            recording.transcript_status = "failed"
        db.commit()


def uses_background_transcription(source: str, duration: float, size: int = 0) -> bool:
    """Microphone recordings, Dictate jobs, and files too large for a clip finish in the background."""
    if source == "recording" or duration > DICTATE_CLIP_SECONDS or size > DICTATE_CLIP_BYTES:
        return True
    return duration > get_settings().max_rest_audio_seconds


def get_recording_or_404(db: Session, recording_id: str) -> Recording:
    recording = db.get(Recording, recording_id)
    if recording is None:
        raise HTTPException(404, "That recording was not found.")
    return recording


def measure_saved_audio(path: Path) -> float:
    duration = audio_duration_seconds(path)
    limit = get_settings().max_audio_seconds
    if duration > limit:
        path.unlink(missing_ok=True)
        hours = int(limit // 3600)
        raise HTTPException(413, f"This recording is too long. The limit is {hours} hours.")
    return duration


def new_recording_id() -> str:
    return str(uuid.uuid4())
