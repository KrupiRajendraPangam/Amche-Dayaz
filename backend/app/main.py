"""FastAPI application entry point, rate limiting, and API route handlers."""

import tempfile
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.audio import audio_duration_seconds, check_upload_type, read_limited
from app.config import get_settings
from app.sarvam_client import transcribe_short_clip

settings = get_settings()
settings.recordings_dir.mkdir(parents=True, exist_ok=True)

limiter = Limiter(key_func=get_remote_address)

app = FastAPI(title="Aamchem Dayaj API")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

STAGE1_LANGUAGES = {"kok-IN", "mr-IN", "hi-IN"}


@app.get("/api/health")
def health():
    return {"status": "ok"}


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
