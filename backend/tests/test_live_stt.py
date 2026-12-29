"""Tests for the live Saaras transcription WebSocket proxy. Sarvam is faked."""

import asyncio
from types import SimpleNamespace

from tests.test_api import client


class FakeRealtimeSocket:
    def __init__(self):
        self.queue = asyncio.Queue()
        self.audio_chunks = []
        self.ended = False

    async def send_realtime_audio_input(self, message):
        self.audio_chunks.append(message.audio)
        await self.queue.put(SimpleNamespace(event="transcript.partial", text="नम"))
        await self.queue.put(SimpleNamespace(event="transcript.final", text="नमस्कार"))

    async def send_realtime_end(self, message):
        self.ended = True
        await self.queue.put(SimpleNamespace(event="session.end"))

    def __aiter__(self):
        return self

    async def __anext__(self):
        return await self.queue.get()


class FakeConnect:
    def __init__(self, socket):
        self.socket = socket
        self.kwargs = None

    async def __aenter__(self):
        return self.socket

    async def __aexit__(self, exc_type, exc, tb):
        return False


def test_live_transcribe_forwards_partial_and_final_text(monkeypatch):
    socket = FakeRealtimeSocket()
    opened = {}

    def fake_open(language_code):
        opened["language_code"] = language_code
        return FakeConnect(socket)

    monkeypatch.setattr("app.live_stt.open_realtime_session", fake_open)

    with client.websocket_connect("/api/live-transcribe?language_code=mr-IN") as websocket:
        websocket.send_json({"type": "auth", "token": client.family_token})
        assert websocket.receive_json() == {"type": "ready"}
        websocket.send_bytes(b"\x00\x00" * 1600)
        assert websocket.receive_json() == {"type": "partial", "text": "नम"}
        assert websocket.receive_json() == {"type": "final", "text": "नमस्कार"}
        websocket.send_json({"type": "end"})

    assert opened["language_code"] == "mr-IN"
    assert socket.audio_chunks
    assert socket.ended is True


def test_live_transcribe_rejects_an_unsupported_language():
    with client.websocket_connect("/api/live-transcribe?language_code=fr-FR") as websocket:
        websocket.send_json({"type": "auth", "token": client.family_token})
        message = websocket.receive_json()
        assert message["type"] == "error"
        assert "language" in message["message"].lower()
