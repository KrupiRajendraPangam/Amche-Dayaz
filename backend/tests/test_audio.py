"""Tests for upload checks and audio duration in app/audio.py."""

import asyncio
import io

import pytest
from fastapi import HTTPException
from starlette.datastructures import Headers, UploadFile

from app import audio
from tests.audio_samples import video_without_audio, wav_bytes, webm_without_length


def make_upload(filename: str, data: bytes = b"x", content_type: str | None = None) -> UploadFile:
    headers = Headers({"content-type": content_type}) if content_type else Headers()
    return UploadFile(file=io.BytesIO(data), filename=filename, headers=headers)


def expect_http_error(status: int, func, *args):
    with pytest.raises(HTTPException) as info:
        func(*args)
    assert info.value.status_code == status
    return info.value.detail


# --- check_upload_type -------------------------------------------------------

@pytest.mark.parametrize(
    "filename, expected",
    [("story.wav", ".wav"), ("VOICE.MP3", ".mp3"), ("clip.webm", ".webm"), ("note.m4a", ".m4a")],
)
def test_allowed_extensions_are_accepted_in_any_case(filename, expected):
    assert audio.check_upload_type(make_upload(filename, content_type="audio/mpeg")) == expected


@pytest.mark.parametrize("filename", ["notes.txt", "photo.png", "archive.zip"])
def test_non_audio_extensions_are_rejected(filename):
    expect_http_error(415, audio.check_upload_type, make_upload(filename, content_type="audio/mpeg"))


def test_audio_extension_with_non_audio_mime_is_rejected():
    expect_http_error(415, audio.check_upload_type, make_upload("song.mp3", content_type="image/png"))


def test_mime_with_codec_parameter_is_accepted():
    assert audio.check_upload_type(make_upload("clip.webm", content_type="audio/webm;codecs=opus")) == ".webm"


def test_video_webm_mime_is_accepted_for_browser_recordings():
    assert audio.check_upload_type(make_upload("clip.webm", content_type="video/webm")) == ".webm"


def test_octet_stream_is_accepted_for_mobile_uploads():
    assert audio.check_upload_type(make_upload("clip.m4a", content_type="application/octet-stream")) == ".m4a"


def test_missing_content_type_is_accepted_when_extension_is_allowed():
    assert audio.check_upload_type(make_upload("clip.wav")) == ".wav"


# --- read_limited -------------------------------------------------------------

def test_empty_upload_is_rejected():
    with pytest.raises(HTTPException) as info:
        asyncio.run(audio.read_limited(make_upload("a.wav", b""), 100))
    assert info.value.status_code == 400


def test_upload_over_the_limit_is_rejected():
    with pytest.raises(HTTPException) as info:
        asyncio.run(audio.read_limited(make_upload("a.wav", b"x" * 101), 100))
    assert info.value.status_code == 413


def test_upload_exactly_at_the_limit_is_read():
    data = b"x" * 100
    assert asyncio.run(audio.read_limited(make_upload("a.wav", data), 100)) == data


# --- audio_duration_seconds ---------------------------------------------------

def test_wav_duration_is_read_from_the_header(tmp_path):
    path = tmp_path / "five.wav"
    path.write_bytes(wav_bytes(5))
    assert audio.audio_duration_seconds(path) == pytest.approx(5.0, abs=0.05)


def test_webm_without_a_stored_length_is_measured_by_decoding(tmp_path):
    path = tmp_path / "browser.webm"
    path.write_bytes(webm_without_length(12))
    assert audio.audio_duration_seconds(path) == pytest.approx(12.0, abs=0.5)


def test_text_file_named_as_mp3_is_rejected(tmp_path):
    path = tmp_path / "fake.mp3"
    path.write_bytes(b"this is not audio")
    expect_http_error(400, audio.audio_duration_seconds, path)


def test_video_without_an_audio_track_is_rejected(tmp_path):
    path = video_without_audio(tmp_path / "silent.mp4")
    detail = expect_http_error(400, audio.audio_duration_seconds, path)
    assert "no audio track" in detail
