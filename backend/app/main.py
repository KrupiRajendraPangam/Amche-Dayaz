"""FastAPI application entry point, rate limiting, and API route handlers."""

import asyncio
import json
import logging
import tempfile
from pathlib import Path

from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile, WebSocket
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from sqlalchemy import select
from sqlalchemy.orm import Session, defer

from app.audio import audio_duration_seconds, check_upload_type, read_limited
from app.config import get_settings
from app.db import get_db
from app.embeddings import (
    backfill_missing_embeddings,
    candidate_chunks,
    clear_recording_embedding,
    shown_context,
    store_recording_embedding,
    with_context,
)
from app.languages import APP_LANGUAGES
from app.live_stt import proxy_live_transcription
from app.models import Recording, UnansweredQuestion
from app.recordings import (
    CATEGORIES,
    SOURCES,
    backfill_audio_from_disk,
    get_recording_or_404,
    measure_audio_bytes,
    new_recording_id,
    process_recording,
    recording_audio_bytes,
    recording_to_dict,
    uses_background_transcription,
    validate_metadata,
)
from app.sarvam_client import choose_chunk, transcribe_short_clip, translate_to_english

settings = get_settings()
settings.recordings_dir.mkdir(parents=True, exist_ok=True)

limiter = Limiter(key_func=get_remote_address)

logger = logging.getLogger("uvicorn.error")


def _run_chunk_backfill() -> None:
    try:
        backfill_missing_embeddings()
    except Exception:
        logger.exception("Chunk backfill failed")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await run_in_threadpool(backfill_audio_from_disk)
    backfill = asyncio.create_task(asyncio.to_thread(_run_chunk_backfill))
    try:
        yield
    finally:
        backfill.cancel()


app = FastAPI(title="Aamchem Dayaj API", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

STAGE1_LANGUAGES = APP_LANGUAGES
LANGUAGE_ERROR = "Please choose a language from the list."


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
        raise HTTPException(400, LANGUAGE_ERROR)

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

    query = select(Recording).options(defer(Recording.audio_data)).order_by(Recording.created_at.desc())
    if category:
        query = query.where(Recording.category == category)
    rows = db.scalars(query).all()
    return [recording_to_dict(row) for row in rows]


@app.get("/api/recordings/{recording_id}")
def get_recording(recording_id: str, db: Session = Depends(get_db)):
    recording = db.scalars(
        select(Recording).options(defer(Recording.audio_data)).where(Recording.id == recording_id)
    ).first()
    if recording is None:
        raise HTTPException(404, "That recording was not found.")
    return recording_to_dict(recording)


@app.get("/api/recordings/{recording_id}/audio")
def get_recording_audio(recording_id: str, db: Session = Depends(get_db)):
    recording = get_recording_or_404(db, recording_id)
    data = recording_audio_bytes(recording)
    if not data:
        raise HTTPException(404, "The audio file for this recording is missing.")
    return Response(
        content=data,
        media_type=recording.audio_mime,
        headers={"Content-Disposition": f'inline; filename="{recording.audio_filename}"'},
    )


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
    question_id: str | None = Form(None),
    db: Session = Depends(get_db),
):
    name = validate_metadata(teller_name, language_code, category, _parse_consent(consent_given))
    if source not in SOURCES:
        raise HTTPException(400, "Source must be recording or upload.")
    extension = check_upload_type(file)
    data = await read_limited(file, settings.max_upload_mb * 1024 * 1024)

    recording_id = new_recording_id()
    filename = f"{recording_id}{extension}"
    duration = await run_in_threadpool(measure_audio_bytes, data, extension)

    recording = Recording(
        id=recording_id,
        teller_name=name,
        language_code=language_code,
        category=category,
        consent_given=True,
        audio_filename=filename,
        audio_mime=(file.content_type or "application/octet-stream").split(";")[0],
        audio_data=data,
        source=source,
        duration_seconds=round(duration, 1),
        transcript_status="pending",
    )
    db.add(recording)
    db.commit()
    db.refresh(recording)

    if question_id:
        question = db.get(UnansweredQuestion, question_id)
        if question is None:
            raise HTTPException(404, "That question was not found.")
        if question.answered_recording_id:
            raise HTTPException(400, "That question already has an answer.")
        question.answered_recording_id = recording.id
        db.commit()

    if uses_background_transcription(source, duration, len(data)):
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
    recording.raw_transcript = None
    recording.title = None
    recording.english_translation = None
    recording.sarvam_job_id = None
    recording.transcript_status = "pending"
    clear_recording_embedding(recording)
    db.commit()

    size = len(recording_audio_bytes(recording) or b"")
    if uses_background_transcription(recording.source, recording.duration_seconds or 0, size):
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
    clear_recording_embedding(recording)
    db.commit()

    try:
        recording.english_translation = await run_in_threadpool(
            translate_to_english, text, recording.language_code
        )
        recording.transcript_status = "ready"
        store_recording_embedding(recording)
    except HTTPException:
        recording.transcript_status = "failed"
        clear_recording_embedding(recording)
        db.commit()
        raise
    db.commit()
    db.refresh(recording)
    return recording_to_dict(recording)


def _question_to_dict(question: UnansweredQuestion) -> dict:
    return {
        "id": question.id,
        "question_text": question.question_text,
        "language_code": question.language_code,
        "created_at": question.created_at.isoformat() if question.created_at else None,
    }


def _clean_question(text: str) -> str:
    question = " ".join(text.split())
    if not question:
        raise HTTPException(400, "Please ask a question.")
    if len(question) > 500:
        raise HTTPException(400, "That question is too long.")
    return question


def _save_unanswered(db: Session, question: str, language_code: str | None) -> UnansweredQuestion:
    existing = db.scalars(
        select(UnansweredQuestion).where(
            UnansweredQuestion.question_text == question,
            UnansweredQuestion.answered_recording_id.is_(None),
        )
    ).first()
    if existing:
        return existing
    row = UnansweredQuestion(question_text=question, language_code=language_code)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _answer_question(db: Session, question: str, language_code: str | None) -> dict:
    nearest = []
    chosen = None
    try:
        nearest = candidate_chunks(db, question)
        candidates = with_context(db, nearest[: settings.ask_rerank_candidates])
        picked = choose_chunk(
            question,
            [
                {
                    "recording_id": chunk.recording_id,
                    "chunk_index": chunk.chunk_index,
                    "title": chunk.title,
                    "teller_name": chunk.teller_name,
                    "category": chunk.category,
                    "text": chunk.text,
                    "context_before": chunk.context_before,
                    "context_after": chunk.context_after,
                }
                for chunk in candidates
            ],
            language_code,
        )
        if picked:
            chosen = next(
                chunk
                for chunk in candidates
                if chunk.recording_id == picked["recording_id"] and chunk.chunk_index == picked["chunk_index"]
            )
    finally:
        logger.info(
            "ask %s",
            json.dumps(
                {
                    "question": question,
                    "candidates": [[chunk.id, round(chunk.distance, 4)] for chunk in nearest],
                    "chosen": chosen.id if chosen else None,
                },
                ensure_ascii=False,
            ),
        )

    if chosen:
        recording = get_recording_or_404(db, chosen.recording_id)
        context_before, context_after = shown_context(chosen)
        return {
            "status": "answered",
            "question": question,
            "recording": recording_to_dict(recording),
            "refined_answer": picked.get("answer"),
            "matched_chunk": {
                "chunk_index": chosen.chunk_index,
                "text": chosen.text,
                "context_before": context_before,
                "context_after": context_after,
                "char_start": chosen.char_start,
                "char_end": chosen.char_end,
            },
        }

    saved = _save_unanswered(db, question, language_code)
    return {
        "status": "not_told_yet",
        "question": question,
        "saved_question": _question_to_dict(saved),
    }


@app.post("/api/ask")
@limiter.limit(settings.save_rate_limit)
async def ask_question(request: Request, db: Session = Depends(get_db)):
    payload = await request.json()
    question = _clean_question(str(payload.get("question") or ""))
    language_code = payload.get("language_code") or "kok-IN"
    if language_code not in STAGE1_LANGUAGES:
        raise HTTPException(400, LANGUAGE_ERROR)
    return await run_in_threadpool(_answer_question, db, question, language_code)


@app.post("/api/ask/spoken")
@limiter.limit(settings.transcribe_rate_limit)
async def ask_spoken_question(
    request: Request,
    file: UploadFile = File(...),
    language_code: str = Form("kok-IN"),
    db: Session = Depends(get_db),
):
    if language_code not in STAGE1_LANGUAGES:
        raise HTTPException(400, LANGUAGE_ERROR)

    extension = check_upload_type(file)
    data = await read_limited(file, settings.max_upload_mb * 1024 * 1024)
    with tempfile.TemporaryDirectory() as tmp:
        clip_path = Path(tmp) / f"question{extension}"
        clip_path.write_bytes(data)
        duration = await run_in_threadpool(audio_duration_seconds, clip_path)
    if duration > settings.max_rest_audio_seconds:
        raise HTTPException(413, "Please ask a shorter question.")

    result = await run_in_threadpool(
        transcribe_short_clip,
        file.filename or f"question{extension}",
        data,
        file.content_type or "application/octet-stream",
        language_code,
    )
    question = _clean_question(result.get("transcript") or "")
    answer = await run_in_threadpool(_answer_question, db, question, language_code)
    return {**answer, "heard": question}


@app.get("/api/questions")
def list_questions(db: Session = Depends(get_db)):
    rows = db.scalars(
        select(UnansweredQuestion)
        .where(UnansweredQuestion.answered_recording_id.is_(None))
        .order_by(UnansweredQuestion.created_at.desc())
    ).all()
    return [_question_to_dict(row) for row in rows]


@app.delete("/api/recordings/{recording_id}")
def delete_recording(recording_id: str, db: Session = Depends(get_db)):
    recording = get_recording_or_404(db, recording_id)
    linked = db.scalars(
        select(UnansweredQuestion).where(UnansweredQuestion.answered_recording_id == recording.id)
    ).all()
    for question in linked:
        question.answered_recording_id = None
    db.delete(recording)
    db.commit()
    return {"status": "deleted", "id": recording_id}
