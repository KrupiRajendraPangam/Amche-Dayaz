"""Sarvam AI SDK wrapper for speech-to-text, Dictate, translation, and error mapping."""

import json
import re
import tempfile
import time
from pathlib import Path

import httpx
from fastapi import HTTPException
from sarvamai import SarvamAI
from sarvamai.core.api_error import ApiError

from app.config import get_settings
from app.languages import APP_LANGUAGES, dictate_language_code

STT_MODEL = "saaras:v4"
TRANSLATE_MODEL = "sarvam-translate:v1"
CHAT_MODEL = "sarvam-105b"
EMBED_MODEL = "embeddinggemma-2"
EMBED_URL = "https://api.sarvam.ai/v2/embeddings"
EMBED_DIMENSIONS = 768
# Reasoning is on for matching. Keep the budget large enough that the JSON ID still fits after thinking.
CHAT_REASONING_EFFORT = "low"
CHAT_MAX_TOKENS = 2048
CHAT_MATCH_SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "recording_match",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "recording_id": {
                    "anyOf": [{"type": "string"}, {"type": "null"}],
                }
            },
            "required": ["recording_id"],
            "additionalProperties": False,
        },
    },
}
DICTATE_MODEL = "dictate-v1-2026-11-05"
STT_LANGUAGES = APP_LANGUAGES
TRANSLATE_LANGUAGES = APP_LANGUAGES - {"en-IN"}
# sarvam-translate:v1 accepts at most 2,000 characters per request.
TRANSLATE_LIMIT = 2000
# Dictate clip: 30 seconds and 10,000,000 bytes. Longer files use a job, up to 1 hour.
DICTATE_CLIP_SECONDS = 30
DICTATE_CLIP_BYTES = 10_000_000
DICTATE_JOB_SECONDS = 3600
DICTATE_STYLE = {
    "preset": "clean",
    "rules": "Write the telling in short paragraphs. Keep the speaker's language and script.",
}
DICTATE_CONTEXT = {
    "text": "A family elder is telling a ritual, recipe, custom, or story.",
}
DICTATE_TITLE_RULES = (
    "Return only one JSON object and no other text. "
    '{"title": string | null}. '
    "title: a short heading of at most 8 words, in the speaker's language and script, "
    "using only words from the telling. Use null if there is no clear subject. "
    "Do not add a custom, step, place, person, or reason that was not said."
)

_client: SarvamAI | None = None


def get_client() -> SarvamAI:
    global _client
    if _client is None:
        _client = SarvamAI(api_subscription_key=get_settings().sarvam_api_key)
    return _client


def _raise_for_sarvam_error(error: ApiError, action: str) -> None:
    status = error.status_code
    if status == 403:
        raise HTTPException(502, "The Sarvam API key was rejected. Check SARVAM_API_KEY in .env.")
    if status == 402:
        raise HTTPException(502, "Sarvam credits have run out. Add credits and try again.")
    if status == 429:
        raise HTTPException(503, "Sarvam is receiving too many requests. Please wait a moment and try again.")
    if status == 400:
        raise HTTPException(400, f"Sarvam could not {action}. Try a clearer recording or a shorter edit.")
    raise HTTPException(502, f"Sarvam {action} is unavailable right now. Please try again.")


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Turn text into Sarvam embeddinggemma-2 vectors. Calls stay on the backend."""
    if not texts:
        return []
    try:
        response = httpx.post(
            EMBED_URL,
            headers={
                "api-subscription-key": get_settings().sarvam_api_key,
                "Content-Type": "application/json",
            },
            json={"model": EMBED_MODEL, "input": texts},
            timeout=60,
        )
    except httpx.HTTPError as error:
        raise HTTPException(502, "Sarvam embeddings are unavailable right now. Please try again.") from error

    if response.status_code == 403:
        raise HTTPException(502, "The Sarvam API key was rejected. Check SARVAM_API_KEY in .env.")
    if response.status_code == 402:
        raise HTTPException(502, "Sarvam credits have run out. Add credits and try again.")
    if response.status_code == 429:
        raise HTTPException(503, "Sarvam is receiving too many requests. Please wait a moment and try again.")
    if response.status_code == 400:
        raise HTTPException(400, "Sarvam could not make an embedding for this text.")
    if response.status_code >= 400:
        raise HTTPException(502, "Sarvam embeddings are unavailable right now. Please try again.")

    rows = sorted(response.json().get("data") or [], key=lambda item: item.get("index", 0))
    vectors = [row.get("embedding") for row in rows]
    if len(vectors) != len(texts) or any(not isinstance(vector, list) or len(vector) != EMBED_DIMENSIONS for vector in vectors):
        raise HTTPException(502, "Sarvam returned an embedding the book could not store.")
    return vectors


def transcribe_short_clip(filename: str, data: bytes, content_type: str, language_code: str) -> dict:
    """Transcribe a clip of at most 30 seconds with the REST endpoint."""
    if language_code not in STT_LANGUAGES:
        raise HTTPException(400, f"Unsupported language: {language_code}")
    try:
        response = get_client().speech_to_text.transcribe(
            file=(filename, data, content_type),
            model=STT_MODEL,
            mode="transcribe",
            language_code=language_code,
        )
    except ApiError as error:
        _raise_for_sarvam_error(error, "transcribe this audio")
    return {
        "transcript": response.transcript,
        "language_code": response.language_code,
        "request_id": response.request_id,
    }


def _dictate_fields(language_code: str) -> dict:
    return {
        "language_code": dictate_language_code(language_code),
        "mode": "transcribe",
        "style": DICTATE_STYLE,
        "context": DICTATE_CONTEXT,
        "output_rules": DICTATE_TITLE_RULES,
        "model": DICTATE_MODEL,
    }


def _title_from_output(output) -> str | None:
    """Read a short heading from Dictate output. A bad or long title is dropped."""
    if output is None:
        return None
    degraded = output.get("degraded") if isinstance(output, dict) else getattr(output, "degraded", None)
    if degraded:
        return None
    raw = output.get("text") if isinstance(output, dict) else getattr(output, "text", None)
    text = (raw or "").strip()
    if not text:
        return None
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            return None
        try:
            payload = json.loads(match.group(0))
        except json.JSONDecodeError:
            return None
    title = payload.get("title") if isinstance(payload, dict) else None
    if not isinstance(title, str):
        return None
    cleaned = " ".join(title.split())
    if not cleaned or cleaned.lower() == "null" or len(cleaned) > 80:
        return None
    return cleaned


def _story_from_dictate(result) -> dict:
    transcript = (getattr(result, "transcript", None) or "").strip()
    text = (getattr(result, "text", None) or "").strip() or transcript
    if not text:
        raise HTTPException(502, "Sarvam finished the recording but the transcript was empty.")
    return {
        "transcript": text,
        "raw_transcript": transcript or text,
        "title": _title_from_output(getattr(result, "output", None)),
        "degraded": getattr(result, "degraded", None),
    }


def dictate_clip(filename: str, data: bytes, content_type: str, language_code: str) -> dict:
    """Clean a clip of at most 30 seconds with Dictate."""
    if language_code not in STT_LANGUAGES:
        raise HTTPException(400, f"Unsupported language: {language_code}")
    try:
        response = get_client().dictate.transcribe(
            file=(filename, data, content_type),
            request_options={"timeout_in_seconds": 120},
            **_dictate_fields(language_code),
        )
    except ApiError as error:
        _raise_for_sarvam_error(error, "clean this recording")
    return _story_from_dictate(response)


def dictate_job(path: Path, filename: str, content_type: str, language_code: str) -> dict:
    """Clean a recording longer than 30 seconds with a Dictate job, up to 1 hour."""
    if language_code not in STT_LANGUAGES:
        raise HTTPException(400, f"Unsupported language: {language_code}")

    job_id = None
    try:
        with path.open("rb") as audio:
            created = get_client().dictate.jobs.create(
                file=(filename, audio, content_type),
                request_options={"timeout_in_seconds": 600},
                **_dictate_fields(language_code),
            )
        job_id = created.job_id
        deadline = time.time() + 15 * 60
        job = get_client().dictate.jobs.get(job_id=job_id)
        while job.job_state not in ("Completed", "Failed"):
            if time.time() >= deadline:
                raise HTTPException(502, "Sarvam could not clean this recording in time. Please try again.")
            time.sleep(5)
            job = get_client().dictate.jobs.get(job_id=job_id)
        if job.job_state == "Failed":
            detail = getattr(job.error, "message", None) or "no cleaned text was returned"
            raise HTTPException(502, f"Sarvam could not clean this recording: {detail}.")
        if job.result is None:
            raise HTTPException(502, "Sarvam finished the job but returned no cleaned text.")
        story = _story_from_dictate(job.result)
        story["job_id"] = job_id
        return story
    except HTTPException:
        raise
    except ApiError as error:
        _raise_for_sarvam_error(error, "clean this recording")
    finally:
        if job_id:
            try:
                get_client().dictate.jobs.delete(job_id=job_id)
            except Exception:
                pass


def dictate_saved_audio(path: Path, filename: str, content_type: str, language_code: str, duration: float) -> dict:
    """Clean a saved recording. Short small files use a clip; longer files use a job."""
    size = path.stat().st_size
    if duration <= DICTATE_CLIP_SECONDS and size <= DICTATE_CLIP_BYTES:
        return dictate_clip(filename, path.read_bytes(), content_type, language_code)
    if duration <= DICTATE_JOB_SECONDS:
        return dictate_job(path, filename, content_type, language_code)
    raise HTTPException(400, "Dictate can clean a recording of up to 1 hour.")


def transcribe_long_clip(path: Path, language_code: str) -> dict:
    """Transcribe a recording longer than 30 seconds with the Batch API (up to 2 hours)."""
    if language_code not in STT_LANGUAGES:
        raise HTTPException(400, f"Unsupported language: {language_code}")

    try:
        job = get_client().speech_to_text_job.create_job(
            model=STT_MODEL,
            mode="transcribe",
            language_code=language_code,
        )
        job.upload_files(file_paths=[str(path)])
        job.start()
        job.wait_until_complete()
        results = job.get_file_results()
        if not results.get("successful"):
            failed = results.get("failed") or []
            detail = failed[0].get("error_message") if failed else "no transcript was returned"
            raise HTTPException(502, f"Sarvam could not transcribe this recording: {detail}.")

        with tempfile.TemporaryDirectory() as tmp:
            job.download_outputs(output_dir=tmp)
            outputs = list(Path(tmp).rglob("*.json"))
            if not outputs:
                raise HTTPException(502, "Sarvam finished the job but returned no transcript file.")
            payload = json.loads(outputs[0].read_text(encoding="utf-8"))
    except HTTPException:
        raise
    except ApiError as error:
        _raise_for_sarvam_error(error, "transcribe this audio")

    transcript = (payload.get("transcript") or "").strip()
    if not transcript:
        raise HTTPException(502, "Sarvam finished the job but the transcript was empty.")
    return {"transcript": transcript, "job_id": getattr(job, "job_id", None)}


def split_for_translation(text: str, limit: int = TRANSLATE_LIMIT) -> list[str]:
    """Split text into pieces that fit the translate limit, preferring sentence boundaries."""
    text = text.strip()
    if not text:
        return []
    if len(text) <= limit:
        return [text]

    chunks: list[str] = []
    current = ""
    for part in re.split(r"(?<=[।.!?])\s+", text):
        if len(part) > limit:
            if current:
                chunks.append(current)
                current = ""
            chunks.extend(part[index : index + limit] for index in range(0, len(part), limit))
            continue
        candidate = f"{current} {part}".strip()
        if len(candidate) <= limit:
            current = candidate
        else:
            chunks.append(current)
            current = part
    if current:
        chunks.append(current)
    return chunks


def _recording_id_from_reply(content: str | None) -> str | None:
    if not content:
        return None
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            return None
        try:
            payload = json.loads(match.group(0))
        except json.JSONDecodeError:
            return None
    recording_id = payload.get("recording_id") if isinstance(payload, dict) else None
    if isinstance(recording_id, str) and recording_id.strip():
        return recording_id.strip()
    return None


def choose_recording(question: str, recordings: list[dict]) -> str | None:
    """Ask Sarvam 105B which saved recording answers the question. Never invent an answer."""
    if not recordings:
        return None

    catalog = []
    for item in recordings:
        transcript = (item.get("transcript") or "")[:1500]
        english = (item.get("english_translation") or "")[:800]
        catalog.append(
            {
                "id": item["id"],
                "category": item.get("category"),
                "teller_name": item.get("teller_name"),
                "transcript": transcript,
                "english_translation": english,
            }
        )

    messages = [
        {
            "role": "system",
            "content": (
                "You match a family question to one saved recording. "
                "Use only the recordings given to you. "
                "Return JSON only: {\"recording_id\": \"<id>\"} if one recording clearly answers this exact question. "
                "Return {\"recording_id\": null} if none of them answer it. "
                "A recording about a different story, festival, ritual, recipe, or memory is not an answer. "
                "If you are unsure, return null. "
                "Do not invent a tradition, recipe, or story."
            ),
        },
        {
            "role": "user",
            "content": json.dumps({"question": question, "recordings": catalog}, ensure_ascii=False),
        },
    ]
    try:
        response = get_client().chat.completions_v2(
            model=CHAT_MODEL,
            messages=messages,
            reasoning_effort=CHAT_REASONING_EFFORT,
            temperature=0.2,
            max_tokens=CHAT_MAX_TOKENS,
            response_format=CHAT_MATCH_SCHEMA,
        )
    except ApiError as error:
        _raise_for_sarvam_error(error, "match this question")

    message = response.choices[0].message
    # Thinking is stored in reasoning_content. Only the visible JSON reply can name a recording.
    chosen = _recording_id_from_reply(getattr(message, "content", None))
    allowed = {item["id"] for item in recordings}
    if chosen in allowed:
        return chosen
    return None


def translate_to_english(text: str, source_language_code: str) -> str:
    """Translate a transcript to English with sarvam-translate:v1, which supports Konkani."""
    if source_language_code not in TRANSLATE_LANGUAGES:
        raise HTTPException(400, f"Unsupported language: {source_language_code}")

    pieces = []
    for chunk in split_for_translation(text):
        try:
            response = get_client().text.translate(
                input=chunk,
                source_language_code=source_language_code,
                target_language_code="en-IN",
                model=TRANSLATE_MODEL,
            )
        except ApiError as error:
            _raise_for_sarvam_error(error, "translate this text")
        pieces.append(response.translated_text.strip())
    return " ".join(piece for piece in pieces if piece)
