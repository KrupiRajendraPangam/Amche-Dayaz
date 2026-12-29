"""Audio upload validation (file type, size limit) and duration measurement via ffprobe/ffmpeg."""

import json
import re
import subprocess
import tempfile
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


def requested_range(header: str | None, size: int) -> tuple[int, int] | None:
    """Return the first and last byte a Range header asks for, or None to send the whole file."""
    match = re.fullmatch(r"bytes=([0-9]{0,18})-([0-9]{0,18})", (header or "").strip())
    if match is None or match.groups() == ("", ""):
        return None
    first, last = match.groups()
    if first:
        start, end = int(first), min(int(last), size - 1) if last else size - 1
        if last and int(last) < start:
            return None
    else:
        start, end = max(0, size - int(last)), size - 1
    if start >= size:
        raise HTTPException(416, "That part of the recording does not exist.", {"Content-Range": f"bytes */{size}"})
    return start, end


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


def convert_to_pcm16k(path: Path) -> bytes:
    """Decode any accepted recording to 16 kHz mono 16-bit PCM for Saaras realtime."""
    decoded = subprocess.run(
        [
            "ffmpeg", "-v", "error", "-i", str(path),
            "-ac", "1", "-ar", "16000", "-f", "s16le", "-",
        ],
        capture_output=True, timeout=180,
    )
    if decoded.returncode != 0 or not decoded.stdout:
        raise HTTPException(400, "Could not prepare this audio for transcription.")
    return decoded.stdout


def reference_wav_bytes(path: Path, seconds: float) -> bytes:
    """Keep the first seconds of a clip as 16 kHz mono WAV for voice cloning."""
    converted = subprocess.run(
        [
            "ffmpeg", "-v", "error", "-i", str(path),
            "-t", str(seconds),
            "-ac", "1", "-ar", "16000",
            "-f", "wav", "-",
        ],
        capture_output=True, timeout=180,
    )
    if converted.returncode != 0 or not converted.stdout:
        raise HTTPException(400, "Could not prepare this recording for the voice.")
    return converted.stdout


def join_wav_bytes(pieces: list[bytes]) -> bytes:
    """Join WAV clips into one WAV, in order."""
    if not pieces:
        raise HTTPException(502, "Sarvam returned no audio for this reply.")
    if len(pieces) == 1:
        return pieces[0]
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        listing = []
        for index, piece in enumerate(pieces):
            part = folder / f"part-{index:03d}.wav"
            part.write_bytes(piece)
            listing.append(f"file '{part.as_posix()}'")
        list_path = folder / "parts.txt"
        list_path.write_text("\n".join(listing), encoding="utf-8")
        joined = folder / "joined.wav"
        result = subprocess.run(
            [
                "ffmpeg", "-v", "error", "-f", "concat", "-safe", "0",
                "-i", str(list_path), "-c", "copy", str(joined),
            ],
            capture_output=True, timeout=180,
        )
        if result.returncode != 0 or not joined.is_file():
            raise HTTPException(502, "Could not join the spoken reply.")
        return joined.read_bytes()


def split_audio_for_rest(path: Path, chunk_seconds: float = 29.0) -> list[bytes]:
    """Cut a long upload into WAV pieces that each fit the 30-second REST limit."""
    with tempfile.TemporaryDirectory() as tmp:
        pattern = str(Path(tmp) / "chunk-%03d.wav")
        split = subprocess.run(
            [
                "ffmpeg", "-v", "error", "-i", str(path),
                "-ac", "1", "-ar", "16000",
                "-f", "segment", "-segment_time", str(chunk_seconds),
                "-reset_timestamps", "1",
                pattern,
            ],
            capture_output=True, timeout=180,
        )
        if split.returncode != 0:
            raise HTTPException(400, "Could not split this audio for transcription.")
        chunks = [chunk.read_bytes() for chunk in sorted(Path(tmp).glob("chunk-*.wav"))]
    if not chunks:
        raise HTTPException(400, "Could not split this audio for transcription.")
    return chunks
