"""FastAPI application entry point, rate limiting, and API route handlers."""

import tempfile
from pathlib import Path

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile, WebSocket
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audio import audio_duration_seconds, check_upload_type, read_limited
from app.config import get_settings
from app.db import get_db
from app.live_stt import proxy_live_transcription
from app.models import Recording
from app.recordings import (
    CATEGORIES,
    SOURCES,
    audio_path,
    get_recording_or_404,
    measure_saved_audio,
    new_recording_id,
    process_recording,
    recording_to_dict,
    save_audio,
    uses_background_transcription,
    validate_metadata,
)
from app.sarvam_client import transcribe_short_clip, translate_to_english

settings = get_settings()
settings.recordings_dir.mkdir(parents=True, exist_ok=True)

limiter = Limiter(key_func=get_remote_address)

app = FastAPI(title="Aamchem Dayaj API")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

STAGE1_LANGUAGES = {"kok-IN", "mr-IN", "hi-IN"}


def _parse_consent(value: str | bool) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.websocket("/api/live-transcribe")
async def live_transcribe(websocket: WebSocket, language_code: str = "kok-IN"):
    await proxy_live_transcription(websocket, language_code)


@app.post("/api/recordings/transcribe-preview")
@limiter.limit(settings.transcribe_rate_limit)
async def transcribe_preview(
    request: Request,
    file: UploadFile = File(...),
    language_code: str = Form("kok-IN"),
):
    if language_code not in STAGE1_LANGUAGES:
        raise HTTPException(400, "Language must be Konkani (kok-IN), Marathi (mr-IN) or Hindi (hi-IN).")

    extension = check_upload_type(file)
    data = await read_limited(file, settings.max_upload_mb * 1024 * 1024)

    with tempfile.TemporaryDirectory() as tmp:
        clip_path = Path(tmp) / f"clip{extension}"
        clip_path.write_bytes(data)
        duration = await run_in_threadpool(audio_duration_seconds, clip_path)

    if duration > settings.max_rest_audio_seconds:
        raise HTTPException(
            413,
            f"This clip is {duration:.0f} seconds long. For now, clips must be "
            f"{settings.max_rest_audio_seconds:.0f} seconds or shorter.",
        )

    result = await run_in_threadpool(
        transcribe_short_clip,
        file.filename or f"clip{extension}",
        data,
        file.content_type or "application/octet-stream",
        language_code,
    )
    return {**result, "duration_seconds": round(duration, 1)}


@app.get("/api/recordings")
def list_recordings(category: str | None = None, db: Session = Depends(get_db)):
    if category and category not in CATEGORIES:
        raise HTTPException(400, "Category must be ritual, culture, recipe or story.")

    query = select(Recording).order_by(Recording.created_at.desc())
    if category:
        query = query.where(Recording.category == category)
    rows = db.scalars(query).all()
    return [recording_to_dict(row) for row in rows]


@app.get("/api/recordings/{recording_id}")
def get_recording(recording_id: str, db: Session = Depends(get_db)):
    return recording_to_dict(get_recording_or_404(db, recording_id))


@app.get("/api/recordings/{recording_id}/audio")
def get_recording_audio(recording_id: str, db: Session = Depends(get_db)):
    recording = get_recording_or_404(db, recording_id)
    path = audio_path(recording)
    if not path.is_file():
        raise HTTPException(404, "The audio file for this recording is missing.")
    return FileResponse(path, media_type=recording.audio_mime, filename=recording.audio_filename)


@app.post("/api/recordings", status_code=201)
@limiter.limit(settings.save_rate_limit)
async def create_recording(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    teller_name: str = Form(...),
    language_code: str = Form("kok-IN"),
    category: str = Form(...),
    consent_given: str = Form(...),
    source: str = Form("upload"),
    db: Session = Depends(get_db),
):
    name = validate_metadata(teller_name, language_code, category, _parse_consent(consent_given))
    if source not in SOURCES:
        raise HTTPException(400, "Source must be recording or upload.")
    extension = check_upload_type(file)
    data = await read_limited(file, settings.max_upload_mb * 1024 * 1024)

    recording_id = new_recording_id()
    filename = save_audio(recording_id, extension, data)
    path = settings.recordings_dir / filename
    try:
        duration = await run_in_threadpool(measure_saved_audio, path)
    except HTTPException:
        path.unlink(missing_ok=True)
        raise

    recording = Recording(
        id=recording_id,
        teller_name=name,
        language_code=language_code,
        category=category,
        consent_given=True,
        audio_filename=filename,
        audio_mime=(file.content_type or "application/octet-stream").split(";")[0],
        source=source,
        duration_seconds=round(duration, 1),
        transcript_status="pending",
    )
    db.add(recording)
    db.commit()
    db.refresh(recording)

    if uses_background_transcription(source, duration):
        background_tasks.add_task(process_recording, recording.id)
        return recording_to_dict(recording)

    await process_recording(recording.id)
    db.expire_all()
    return recording_to_dict(get_recording_or_404(db, recording.id))


@app.post("/api/recordings/{recording_id}/retry-transcription")
@limiter.limit(settings.save_rate_limit)
async def retry_transcription(
    request: Request,
    recording_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    recording = get_recording_or_404(db, recording_id)
    if recording.transcript_status == "ready" and recording.english_translation:
        return recording_to_dict(recording)

    return await _reprocess_recording(recording, background_tasks, db)


@app.post("/api/recordings/{recording_id}/reprocess")
@limiter.limit(settings.save_rate_limit)
async def reprocess_recording(
    request: Request,
    recording_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    recording = get_recording_or_404(db, recording_id)
    if recording.transcript_status == "pending":
        return recording_to_dict(recording)
    return await _reprocess_recording(recording, background_tasks, db)


async def _reprocess_recording(recording: Recording, background_tasks: BackgroundTasks, db: Session) -> dict:
    recording.transcript = None
    recording.english_translation = None
    recording.sarvam_job_id = None
    recording.transcript_status = "pending"
    db.commit()

    if uses_background_transcription(recording.source, recording.duration_seconds or 0):
        background_tasks.add_task(process_recording, recording.id)
        db.refresh(recording)
        return recording_to_dict(recording)

    await process_recording(recording.id)
    db.expire_all()
    return recording_to_dict(get_recording_or_404(db, recording.id))


@app.patch("/api/recordings/{recording_id}")
async def update_recording(
    recording_id: str,
    transcript: str = Form(...),
    db: Session = Depends(get_db),
):
    recording = get_recording_or_404(db, recording_id)
    text = transcript.strip()
    if not text:
        raise HTTPException(400, "The transcript cannot be empty.")

    recording.transcript = text
    recording.english_translation = None
    recording.transcript_status = "pending"
    db.commit()

    try:
        recording.english_translation = await run_in_threadpool(
            translate_to_english, text, recording.language_code
        )
        recording.transcript_status = "ready"
    except HTTPException:
        recording.transcript_status = "failed"
        db.commit()
        raise
    db.commit()
    db.refresh(recording)
    return recording_to_dict(recording)
