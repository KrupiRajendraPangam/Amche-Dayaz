"""Audio upload validation (file type, size limit) and duration measurement via ffprobe/ffmpeg."""

import json
import re
import subprocess
from pathlib import Path

from fastapi import HTTPException, UploadFile

# Formats accepted by Sarvam speech-to-text (REST and Batch).
ALLOWED_EXTENSIONS = {".wav", ".mp3", ".m4a", ".mp4", ".aac", ".ogg", ".opus", ".webm", ".flac", ".amr"}
ALLOWED_MIME_PREFIXES = ("audio/",)
ALLOWED_MIME_EXACT = {"video/webm", "video/mp4", "application/octet-stream"}

_FFMPEG_TIME = re.compile(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)")


def check_upload_type(upload: UploadFile) -> str:
    extension = Path(upload.filename or "").suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise HTTPException(415, f"Unsupported file type. Please upload one of: {allowed}.")

    mime = (upload.content_type or "application/octet-stream").split(";")[0].strip().lower()
    if not (mime.startswith(ALLOWED_MIME_PREFIXES) or mime in ALLOWED_MIME_EXACT):
        raise HTTPException(415, "That file does not look like audio.")
    return extension


async def read_limited(upload: UploadFile, max_bytes: int) -> bytes:
    data = await upload.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(413, f"File is too large. The limit is {max_bytes // (1024 * 1024)} MB.")
    if not data:
        raise HTTPException(400, "The uploaded file is empty.")
    return data


def audio_duration_seconds(path: Path) -> float:
    """Return the audio duration, decoding the file when the container has no duration header
    (common for browser-recorded WebM)."""
    probe = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-select_streams", "a:0",
            "-show_entries", "stream=codec_type:format=duration",
            "-of", "json", str(path),
        ],
        capture_output=True, text=True, timeout=30,
    )
    if probe.returncode != 0:
        raise HTTPException(400, "Could not read this audio file. It may be damaged or not audio.")

    info = json.loads(probe.stdout or "{}")
    if not info.get("streams"):
        raise HTTPException(400, "This file has no audio track.")

    duration = info.get("format", {}).get("duration")
    if duration not in (None, "N/A"):
        return float(duration)

    decode = subprocess.run(
        ["ffmpeg", "-i", str(path), "-f", "null", "-"],
        capture_output=True, text=True, timeout=120,
    )
    matches = _FFMPEG_TIME.findall(decode.stderr)
    if not matches:
        raise HTTPException(400, "Could not work out how long this audio is.")
    hours, minutes, seconds = matches[-1]
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)
