"""Proxy live microphone audio to Saaras realtime, and transcribe a saved recording the same way."""

import asyncio
import base64
import json
from pathlib import Path

from fastapi import HTTPException, WebSocket, WebSocketDisconnect
from sarvamai import AsyncSarvamAI, RealtimeAudioInput, RealtimeEnd

from app.audio import convert_to_pcm16k
from app.config import get_settings
from app.languages import APP_LANGUAGES, realtime_language_code

# Same languages the story form accepts.
LANGUAGES = APP_LANGUAGES

# 100 ms of 16 kHz mono 16-bit PCM. Realtime rejects frames larger than 500 ms.
PCM_CHUNK_BYTES = 3200


def get_realtime_client() -> AsyncSarvamAI:
    return AsyncSarvamAI(api_subscription_key=get_settings().sarvam_api_key)


def open_realtime_session(language_code: str):
    """Open a Saaras v4 realtime session for live partial transcripts."""
    return get_realtime_client().speech_to_text_realtime_streaming.connect(
        language_code=realtime_language_code(language_code),
        model="saaras:v4",
        stream_type="balanced",
        mode="transcribe",
        encoding="linear16",
        sample_rate="16000",
    )


async def _send_pcm(sarvam_ws, data: bytes) -> None:
    for index in range(0, len(data), PCM_CHUNK_BYTES):
        chunk = data[index : index + PCM_CHUNK_BYTES]
        if not chunk:
            continue
        await sarvam_ws.send_realtime_audio_input(
            RealtimeAudioInput(audio=base64.b64encode(chunk).decode("ascii"))
        )


async def proxy_live_transcription(websocket: WebSocket, language_code: str) -> None:
    """Accept browser PCM frames and forward Saaras partial and final transcripts."""
    await websocket.accept()

    from app.auth import websocket_caller

    try:
        first = await websocket.receive_json()
    except Exception:
        await websocket.close()
        return
    if first.get("type") != "auth" or websocket_caller(first.get("token")) is None:
        await websocket.send_json({"type": "error", "message": "Please open your family book again."})
        await websocket.close()
        return

    if language_code not in LANGUAGES:
        await websocket.send_json({"type": "error", "message": "Please choose a language from the list."})
        await websocket.close()
        return

    try:
        async with open_realtime_session(language_code) as sarvam_ws:
            await websocket.send_json({"type": "ready"})

            async def pump_browser() -> None:
                try:
                    while True:
                        message = await websocket.receive()
                        if message.get("type") == "websocket.disconnect":
                            break
                        if message.get("bytes"):
                            await _send_pcm(sarvam_ws, message["bytes"])
                        elif message.get("text"):
                            payload = json.loads(message["text"])
                            if payload.get("type") == "end":
                                break
                except WebSocketDisconnect:
                    pass
                await sarvam_ws.send_realtime_end(RealtimeEnd())

            async def pump_sarvam() -> None:
                async for event in sarvam_ws:
                    name = getattr(event, "event", "")
                    if name == "transcript.partial":
                        await websocket.send_json({"type": "partial", "text": event.text or ""})
                    elif name == "transcript.final":
                        await websocket.send_json({"type": "final", "text": event.text or ""})
                    elif name == "error":
                        await websocket.send_json(
                            {
                                "type": "error",
                                "message": event.message or "Live transcription failed.",
                            }
                        )
                        if getattr(event, "is_fatal", False):
                            return
                    elif name == "session.end":
                        return

            browser_task = asyncio.create_task(pump_browser())
            sarvam_task = asyncio.create_task(pump_sarvam())
            done, pending = await asyncio.wait(
                {browser_task, sarvam_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            if browser_task in done and not sarvam_task.done():
                try:
                    await asyncio.wait_for(sarvam_task, timeout=4)
                except TimeoutError:
                    sarvam_task.cancel()
            for task in pending:
                task.cancel()
    except Exception:
        try:
            await websocket.send_json(
                {"type": "error", "message": "Live transcription is unavailable right now. You can still save the recording."}
            )
        except Exception:
            pass
    finally:
        try:
            await websocket.close()
        except Exception:
            pass


async def transcribe_saved_with_realtime(path: Path, language_code: str) -> dict:
    """Transcribe a finished recording by streaming its PCM through Saaras realtime."""
    if language_code not in LANGUAGES:
        raise HTTPException(400, f"Unsupported language: {language_code}")

    pcm = convert_to_pcm16k(path)
    finals: list[str] = []
    try:
        async with open_realtime_session(language_code) as sarvam_ws:
            async def send_audio() -> None:
                for index in range(0, len(pcm), PCM_CHUNK_BYTES):
                    chunk = pcm[index : index + PCM_CHUNK_BYTES]
                    if not chunk:
                        continue
                    await sarvam_ws.send_realtime_audio_input(
                        RealtimeAudioInput(audio=base64.b64encode(chunk).decode("ascii"))
                    )
                    await asyncio.sleep(len(chunk) / 32000)
                await sarvam_ws.send_realtime_end(RealtimeEnd())

            async def receive_text() -> None:
                async for event in sarvam_ws:
                    name = getattr(event, "event", "")
                    if name == "transcript.final" and (event.text or "").strip():
                        finals.append(event.text.strip())
                    elif name == "error" and getattr(event, "is_fatal", False):
                        raise HTTPException(502, event.message or "Sarvam could not transcribe this recording.")
                    elif name == "session.end":
                        return

            await asyncio.gather(send_audio(), receive_text())
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(502, "Sarvam could not transcribe this recording. Please try again.")

    transcript = " ".join(finals).strip()
    if not transcript:
        raise HTTPException(502, "Sarvam finished the recording but the transcript was empty.")
    return {"transcript": transcript}
