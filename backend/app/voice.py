"""Cloned family voices: prepare a profile, preview it, and answer in that voice."""

import logging
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, defer

from app.audio import audio_duration_seconds, check_upload_type, read_limited, reference_wav_bytes
from app.auth import Caller, require_editor, require_family
from app.chunking import chunk_transcript
from app.config import get_settings
from app.db import SessionLocal, get_db
from app.embeddings import _embed_in_batches
from app.languages import VOICE_CLONE_LANGUAGES, VOICE_PREVIEW_LINES
from app.limits import limiter
from app.models import VoiceChunk, VoiceMessage, VoiceProfile
from app.recordings import transcribe_uploaded_audio
from app.sarvam_client import EMBED_MODEL, clone_speech, create_cloned_voice, reply_in_voice, transcribe_short_clip

router = APIRouter()
logger = logging.getLogger("uvicorn.error")

LANGUAGE_ERROR = "Voice conversation is not available for this language yet."
NOT_FOUND = "That voice was not found."
NOT_READY = "This voice is not ready to talk yet."


def _parse_consent(value: str | bool) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _clean_name(name: str) -> str:
    cleaned = " ".join((name or "").split())
    if not cleaned:
        raise HTTPException(400, "Please enter the person's name.")
    if len(cleaned) > 120:
        raise HTTPException(400, "That name is too long.")
    return cleaned


def _clean_relation(relation: str | None) -> str | None:
    cleaned = " ".join((relation or "").split())
    if not cleaned:
        return None
    if len(cleaned) > 60:
        raise HTTPException(400, "That relation is too long.")
    return cleaned


def _require_voice_language(language_code: str) -> str:
    if language_code not in VOICE_CLONE_LANGUAGES:
        raise HTTPException(400, LANGUAGE_ERROR)
    return language_code


def _profile_or_404(db: Session, profile_id: str, family_id: str) -> VoiceProfile:
    profile = db.scalars(
        select(VoiceProfile)
        .options(defer(VoiceProfile.audio_data))
        .where(VoiceProfile.id == profile_id, VoiceProfile.family_id == family_id)
    ).first()
    if profile is None:
        raise HTTPException(404, NOT_FOUND)
    return profile


def _profile_dict(profile: VoiceProfile, message_count: int | None = None) -> dict:
    body = {
        "id": profile.id,
        "name": profile.name,
        "relation": profile.relation,
        "language_code": profile.language_code,
        "status": profile.status,
        "voice_id": profile.voice_id,
        "created_at": profile.created_at.isoformat() if profile.created_at else None,
    }
    if message_count is not None:
        body["message_count"] = message_count
    return body


def _message_dict(message: VoiceMessage, chunk_text: str | None) -> dict:
    matched = None
    if message.matched_chunk_index is not None and chunk_text is not None:
        matched = {"chunk_index": message.matched_chunk_index, "text": chunk_text}
    audio_url = None
    if message.audio_data:
        audio_url = f"/api/voice-profiles/{message.voice_profile_id}/messages/{message.id}/audio"
    return {
        "id": message.id,
        "role": message.role,
        "text": message.text,
        "matched_chunk": matched,
        "audio_url": audio_url,
        "created_at": message.created_at.isoformat() if message.created_at else None,
    }


async def _read_clip(file: UploadFile) -> tuple[bytes, str, str, float]:
    settings = get_settings()
    extension = check_upload_type(file)
    data = await read_limited(file, settings.max_upload_mb * 1024 * 1024)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"voice{extension}"
        path.write_bytes(data)
        duration = await run_in_threadpool(audio_duration_seconds, path)
    if duration < settings.voice_min_seconds:
        raise HTTPException(
            400,
            f"Please use a recording of at least {settings.voice_min_seconds:.0f} seconds.",
        )
    # The recorder stops at the limit, and the saved clip can run a moment longer.
    if duration > settings.voice_max_seconds + 2:
        raise HTTPException(
            400,
            f"Please use a recording of at most {settings.voice_max_seconds / 60:.0f} minutes.",
        )
    mime = (file.content_type or "application/octet-stream").split(";")[0]
    filename = file.filename or f"voice{extension}"
    return data, filename, mime, duration


def _replace_chunks(db: Session, profile_id: str, transcript: str) -> None:
    db.execute(delete(VoiceChunk).where(VoiceChunk.voice_profile_id == profile_id))
    settings = get_settings()
    chunks = chunk_transcript(
        transcript, settings.chunk_chars, settings.chunk_overlap_sentences, settings.chunk_min_chars
    )
    if not chunks:
        return
    vectors = _embed_in_batches([chunk.text for chunk in chunks])
    db.add_all(
        VoiceChunk(
            voice_profile_id=profile_id,
            chunk_index=chunk.index,
            text=chunk.text,
            char_start=chunk.char_start,
            char_end=chunk.char_end,
            embedding=vector,
            embedding_model=EMBED_MODEL,
        )
        for chunk, vector in zip(chunks, vectors, strict=True)
    )


def process_voice_profile(profile_id: str) -> None:
    """Clone the voice from the clip. A transcript is kept when one can be made."""
    settings = get_settings()
    with SessionLocal() as db:
        profile = db.get(VoiceProfile, profile_id)
        if profile is None or not profile.audio_data:
            return
        try:
            with tempfile.TemporaryDirectory() as tmp:
                suffix = Path(profile.audio_filename).suffix or ".wav"
                path = Path(tmp) / f"clip{suffix}"
                path.write_bytes(profile.audio_data)
                duration = audio_duration_seconds(path)
                transcript = ""
                try:
                    transcript = transcribe_uploaded_audio(
                        path, profile.audio_filename, profile.audio_mime, profile.language_code, duration
                    )
                except Exception:
                    logger.exception("Voice profile %s transcript failed", profile_id)
                reference = reference_wav_bytes(path, settings.voice_reference_seconds)
            voice_id = create_cloned_voice(
                reference,
                "reference.wav",
                "audio/wav",
                profile.name,
                profile.language_code,
            )
            profile.raw_transcript = transcript or None
            profile.transcript = transcript or None
            profile.voice_id = voice_id
            if transcript:
                _replace_chunks(db, profile.id, transcript)
            profile.status = "preview"
            profile.updated_at = datetime.now(timezone.utc)
            db.commit()
        except Exception:
            logger.exception("Voice profile %s failed", profile_id)
            db.rollback()
            profile = db.get(VoiceProfile, profile_id)
            if profile is not None:
                profile.status = "failed"
                profile.updated_at = datetime.now(timezone.utc)
                db.commit()


@router.post("/api/voice-profiles", status_code=201)
@limiter.limit(get_settings().save_rate_limit)
async def create_voice_profile(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    name: str = Form(...),
    language_code: str = Form(...),
    consent_given: str = Form(...),
    relation: str | None = Form(None),
    db: Session = Depends(get_db),
    caller: Caller = Depends(require_editor),
):
    _require_voice_language(language_code)
    if not _parse_consent(consent_given):
        raise HTTPException(400, "Please confirm that the family agrees to use this recording and this voice.")
    cleaned = _clean_name(name)
    cleaned_relation = _clean_relation(relation)
    data, filename, mime, _duration = await _read_clip(file)
    profile = VoiceProfile(
        family_id=caller.family.id,
        name=cleaned,
        relation=cleaned_relation,
        language_code=language_code,
        status="preparing",
        consent_given=True,
        created_by=caller.member.id,
        audio_filename=filename,
        audio_mime=mime,
        audio_data=data,
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    background_tasks.add_task(process_voice_profile, profile.id)
    return _profile_dict(profile, 0)


@router.get("/api/voice-profiles")
def list_voice_profiles(db: Session = Depends(get_db), caller: Caller = Depends(require_family)):
    counts = dict(
        db.execute(
            select(VoiceMessage.voice_profile_id, func.count(VoiceMessage.id)).group_by(VoiceMessage.voice_profile_id)
        ).all()
    )
    rows = db.scalars(
        select(VoiceProfile)
        .options(defer(VoiceProfile.audio_data))
        .where(VoiceProfile.family_id == caller.family.id)
        .order_by(VoiceProfile.created_at.desc())
    ).all()
    return [_profile_dict(row, int(counts.get(row.id, 0))) for row in rows]


@router.get("/api/voice-profiles/{profile_id}")
def get_voice_profile(profile_id: str, db: Session = Depends(get_db), caller: Caller = Depends(require_family)):
    profile = _profile_or_404(db, profile_id, caller.family.id)
    messages = db.scalars(
        select(VoiceMessage)
        .options(defer(VoiceMessage.audio_data))
        .where(VoiceMessage.voice_profile_id == profile.id)
        .order_by(VoiceMessage.created_at, VoiceMessage.id)
    ).all()
    chunk_text = {
        chunk.chunk_index: chunk.text
        for chunk in db.scalars(select(VoiceChunk).where(VoiceChunk.voice_profile_id == profile.id)).all()
    }
    # audio_data was deferred, so ask the database which messages have audio without loading the bytes.
    with_audio = set(
        db.scalars(
            select(VoiceMessage.id).where(
                VoiceMessage.voice_profile_id == profile.id,
                VoiceMessage.audio_data.is_not(None),
            )
        ).all()
    )
    body = _profile_dict(profile, len(messages))
    body["messages"] = []
    for message in messages:
        item = _message_dict(message, chunk_text.get(message.matched_chunk_index))
        if message.id in with_audio:
            item["audio_url"] = f"/api/voice-profiles/{profile.id}/messages/{message.id}/audio"
        else:
            item["audio_url"] = None
        body["messages"].append(item)
    return body


@router.post("/api/voice-profiles/{profile_id}/preview")
def preview_voice(profile_id: str, db: Session = Depends(get_db), caller: Caller = Depends(require_family)):
    profile = _profile_or_404(db, profile_id, caller.family.id)
    if profile.status != "preview" or not profile.voice_id:
        raise HTTPException(400, "This voice is not ready to preview yet.")
    line = VOICE_PREVIEW_LINES[profile.language_code]
    audio, mime = clone_speech(profile.voice_id, line, profile.language_code)
    return Response(content=audio, media_type=mime)


@router.post("/api/voice-profiles/{profile_id}/accept")
def accept_voice(
    profile_id: str,
    db: Session = Depends(get_db),
    caller: Caller = Depends(require_editor),
):
    profile = _profile_or_404(db, profile_id, caller.family.id)
    if profile.status != "preview":
        raise HTTPException(400, "This voice is not waiting for a preview.")
    profile.status = "ready"
    profile.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(profile)
    return _profile_dict(profile)


@router.post("/api/voice-profiles/{profile_id}/retry")
@limiter.limit(get_settings().save_rate_limit)
async def retry_voice(
    request: Request,
    profile_id: str,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    caller: Caller = Depends(require_editor),
):
    profile = db.scalars(
        select(VoiceProfile).where(VoiceProfile.id == profile_id, VoiceProfile.family_id == caller.family.id)
    ).first()
    if profile is None:
        raise HTTPException(404, NOT_FOUND)
    if profile.status not in {"preview", "failed"}:
        raise HTTPException(400, "Record again after the preview is ready.")
    data, filename, mime, _duration = await _read_clip(file)
    db.execute(delete(VoiceChunk).where(VoiceChunk.voice_profile_id == profile.id))
    profile.audio_data = data
    profile.audio_filename = filename
    profile.audio_mime = mime
    profile.voice_id = None
    profile.transcript = None
    profile.raw_transcript = None
    profile.status = "preparing"
    profile.updated_at = datetime.now(timezone.utc)
    db.commit()
    background_tasks.add_task(process_voice_profile, profile.id)
    return _profile_dict(profile)


def _speak_language(requested: str | None, profile: VoiceProfile) -> str:
    if requested in VOICE_CLONE_LANGUAGES:
        return requested
    return profile.language_code


async def _reply_to_voice_message(
    db: Session,
    profile: VoiceProfile,
    caller: Caller,
    text: str,
    speak_language: str,
) -> dict:
    history_rows = db.scalars(
        select(VoiceMessage)
        .options(defer(VoiceMessage.audio_data))
        .where(VoiceMessage.voice_profile_id == profile.id)
        .order_by(VoiceMessage.created_at.desc(), VoiceMessage.id.desc())
        .limit(get_settings().voice_history_messages)
    ).all()
    history = [{"role": row.role, "text": row.text} for row in reversed(history_rows)]

    db.add(VoiceMessage(voice_profile_id=profile.id, role="user", text=text))
    db.commit()

    answer = await run_in_threadpool(
        reply_in_voice,
        text,
        history,
        profile.name,
        caller.member.name,
        profile.relation,
    )

    audio = None
    mime = None
    try:
        audio, mime = await run_in_threadpool(clone_speech, profile.voice_id, answer["reply"], speak_language)
    except HTTPException:
        logger.exception("Voice reply audio failed for %s", profile.id)

    message = VoiceMessage(
        voice_profile_id=profile.id,
        role="assistant",
        text=answer["reply"],
        matched_chunk_index=None,
        audio_data=audio,
        audio_mime=mime,
    )
    db.add(message)
    db.commit()
    db.refresh(message)
    return {
        "heard": text,
        "reply_text": answer["reply"],
        "matched_chunk": None,
        "audio_url": (
            f"/api/voice-profiles/{profile.id}/messages/{message.id}/audio" if audio else None
        ),
    }


@router.post("/api/voice-profiles/{profile_id}/messages")
@limiter.limit(get_settings().save_rate_limit)
async def create_voice_message(
    request: Request,
    profile_id: str,
    payload: dict,
    db: Session = Depends(get_db),
    caller: Caller = Depends(require_family),
):
    profile = _profile_or_404(db, profile_id, caller.family.id)
    if profile.status != "ready" or not profile.voice_id:
        raise HTTPException(400, NOT_READY)
    text = " ".join(str(payload.get("text") or "").split())
    if not text:
        raise HTTPException(400, "Please write a message.")
    if len(text) > 500:
        raise HTTPException(400, "That message is too long.")
    speak_language = _speak_language(str(payload.get("language_code") or ""), profile)
    return await _reply_to_voice_message(db, profile, caller, text, speak_language)


@router.post("/api/voice-profiles/{profile_id}/messages/spoken")
@limiter.limit(get_settings().transcribe_rate_limit)
async def create_spoken_voice_message(
    request: Request,
    profile_id: str,
    file: UploadFile = File(...),
    language_code: str = Form(""),
    db: Session = Depends(get_db),
    caller: Caller = Depends(require_family),
):
    profile = _profile_or_404(db, profile_id, caller.family.id)
    if profile.status != "ready" or not profile.voice_id:
        raise HTTPException(400, NOT_READY)
    settings = get_settings()
    extension = check_upload_type(file)
    data = await read_limited(file, settings.max_upload_mb * 1024 * 1024)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"message{extension}"
        path.write_bytes(data)
        duration = await run_in_threadpool(audio_duration_seconds, path)
    if duration > settings.max_rest_audio_seconds:
        raise HTTPException(413, "Please speak a shorter message.")
    heard_language = language_code if language_code in VOICE_CLONE_LANGUAGES else profile.language_code
    result = await run_in_threadpool(
        transcribe_short_clip,
        file.filename or f"message{extension}",
        data,
        file.content_type or "application/octet-stream",
        heard_language,
    )
    text = " ".join(str(result.get("transcript") or "").split())
    if not text:
        raise HTTPException(400, "Please speak a message.")
    if len(text) > 500:
        raise HTTPException(400, "That message is too long.")
    detected = str(result.get("language_code") or "")
    speak_language = _speak_language(detected or heard_language, profile)
    return await _reply_to_voice_message(db, profile, caller, text, speak_language)


@router.get("/api/voice-profiles/{profile_id}/messages/{message_id}/audio")
def get_voice_message_audio(
    profile_id: str,
    message_id: str,
    db: Session = Depends(get_db),
    caller: Caller = Depends(require_family),
):
    profile = _profile_or_404(db, profile_id, caller.family.id)
    message = db.get(VoiceMessage, message_id)
    if message is None or message.voice_profile_id != profile.id or not message.audio_data:
        raise HTTPException(404, "That voice note was not found.")
    return Response(content=message.audio_data, media_type=message.audio_mime or "audio/wav")


@router.patch("/api/voice-profiles/{profile_id}")
def update_voice_profile(
    profile_id: str,
    payload: dict,
    db: Session = Depends(get_db),
    caller: Caller = Depends(require_editor),
):
    profile = db.scalars(
        select(VoiceProfile).where(VoiceProfile.id == profile_id, VoiceProfile.family_id == caller.family.id)
    ).first()
    if profile is None:
        raise HTTPException(404, NOT_FOUND)
    if "relation" not in payload:
        raise HTTPException(400, "Please send the relation.")
    raw = payload.get("relation")
    if raw is not None and not isinstance(raw, str):
        raise HTTPException(400, "Please send the relation.")
    profile.relation = _clean_relation(raw)
    profile.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(profile)
    return _profile_dict(profile)


@router.delete("/api/voice-profiles/{profile_id}")
def delete_voice_profile(
    profile_id: str,
    db: Session = Depends(get_db),
    caller: Caller = Depends(require_editor),
):
    profile = db.scalars(
        select(VoiceProfile).where(VoiceProfile.id == profile_id, VoiceProfile.family_id == caller.family.id)
    ).first()
    if profile is None:
        raise HTTPException(404, NOT_FOUND)
    db.delete(profile)
    db.commit()
    return {"status": "deleted", "id": profile_id}
