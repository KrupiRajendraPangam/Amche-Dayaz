"""Test helpers that generate small audio files: WAV with the standard library, other formats with ffmpeg."""

import io
import subprocess
import wave
from pathlib import Path


def wav_bytes(seconds: float, rate: int = 8000) -> bytes:
    """Silent mono 16-bit WAV of the given length."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(b"\x00\x00" * int(rate * seconds))
    return buffer.getvalue()


def ffmpeg(args: list[str]) -> None:
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *args], check=True, capture_output=True)


def webm_without_length(seconds: float) -> bytes:
    """WebM piped to stdout, so it has no duration header (like browser MediaRecorder output)."""
    result = subprocess.run(
        [
            "ffmpeg", "-loglevel", "error",
            "-f", "lavfi", "-i", f"sine=duration={seconds}",
            "-c:a", "libopus", "-f", "webm", "pipe:1",
        ],
        check=True,
        capture_output=True,
    )
    return result.stdout


def video_without_audio(path: Path) -> Path:
    ffmpeg(["-f", "lavfi", "-i", "color=c=black:s=64x64:d=1", "-c:v", "mpeg4", str(path)])
    return path
