"""Sarvam AI SDK wrapper for speech-to-text, Dictate, translation, and error mapping."""

import base64
import json
import logging
import re
import tempfile
import time
from functools import lru_cache
from pathlib import Path

import httpx
from fastapi import HTTPException
from sarvamai import SarvamAI
from sarvamai.core.api_error import ApiError

from app.audio import join_wav_bytes
from app.config import get_settings
from app.languages import (
    APP_LANGUAGES,
    LANGUAGE_NAMES,
    TRANSLITERATE_LANGUAGES,
    VOICE_CLONE_LANGUAGES,
    VOICE_PREVIEW_LINES,
    dictate_language_code,
    in_voice_script,
    script_languages,
)

logger = logging.getLogger("uvicorn.error")

STT_MODEL = "saaras:v4"
TRANSLATE_MODEL = "sarvam-translate:v1"
CHAT_MODEL = "sarvam-105b"
EMBED_MODEL = "embeddinggemma-2"
EMBED_URL = "https://api.sarvam.ai/v2/embeddings"
EMBED_DIMENSIONS = 768
# Reasoning is on for matching. Keep the budget large enough that the JSON ID still fits after thinking.
CHAT_REASONING_EFFORT = "low"
CHAT_MAX_TOKENS = 12000
ANSWER_MAX_CHARS = 1200
DICTATE_MODEL = "dictate-v1-2026-11-05"
STT_LANGUAGES = APP_LANGUAGES
TRANSLATE_LANGUAGES = APP_LANGUAGES - {"en-IN"}
# sarvam-translate:v1 accepts at most 2,000 characters per request.
TRANSLATE_LIMIT = 2000
# Voice cloning rejects text longer than 1,000 characters.
CLONE_TEXT_LIMIT = 1000
VOICE_CHAT_MARKER = "speaking from a recording they made"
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
    logger.warning("Sarvam could not %s (%s): %s", action, status, str(getattr(error, "body", ""))[:500])
    if status == 403:
        raise HTTPException(502, "The Sarvam API key was rejected. Check SARVAM_API_KEY in .env.")
    if status == 402:
        raise HTTPException(502, "Sarvam credits have run out. Add credits and try again.")
    if status == 429:
        raise HTTPException(503, "Sarvam is receiving too many requests. Please wait a moment and try again.")
    if status == 400:
        raise HTTPException(400, f"Sarvam could not {action}. Try a clearer recording or a shorter edit.")
    raise HTTPException(502, f"Sarvam {action} is unavailable right now. Please try again.")


class EmbeddingError(HTTPException):
    """An embedding failure that records whether trying again may help."""

    def __init__(self, status_code: int, detail: str, retryable: bool = False):
        super().__init__(status_code, detail)
        self.retryable = retryable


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
        raise EmbeddingError(
            502, "Sarvam embeddings are unavailable right now. Please try again.", retryable=True
        ) from error

    if response.status_code == 403:
        raise EmbeddingError(502, "The Sarvam API key was rejected. Check SARVAM_API_KEY in .env.")
    if response.status_code == 402:
        raise EmbeddingError(502, "Sarvam credits have run out. Add credits and try again.")
    if response.status_code == 429:
        raise EmbeddingError(
            503, "Sarvam is receiving too many requests. Please wait a moment and try again.", retryable=True
        )
    if response.status_code == 400:
        raise EmbeddingError(400, "Sarvam could not make an embedding for this text.")
    if response.status_code >= 400:
        raise EmbeddingError(
            502,
            "Sarvam embeddings are unavailable right now. Please try again.",
            retryable=response.status_code >= 500,
        )

    rows = sorted(response.json().get("data") or [], key=lambda item: item.get("index", 0))
    vectors = [row.get("embedding") for row in rows]
    if len(vectors) != len(texts) or any(not isinstance(vector, list) or len(vector) != EMBED_DIMENSIONS for vector in vectors):
        raise HTTPException(502, "Sarvam returned an embedding the book could not store.")
    return vectors


def transcribe_short_clip(filename: str, data: bytes, content_type: str, language_code: str) -> dict:
    """Transcribe a clip of at most 30 seconds with the REST endpoint."""
    if language_code not in STT_LANGUAGES:
        raise HTTPException(400, f"Unsupported language: {language_code}")
    # Browsers send "audio/webm;codecs=opus", and Sarvam accepts only the bare type.
    content_type = (content_type or "").split(";")[0].strip().lower() or "application/octet-stream"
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


def _json_reply(content: str | None) -> dict | None:
    if not content:
        return None
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        payload = json.loads(text, strict=False)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            return None
        try:
            payload = json.loads(match.group(0), strict=False)
        except json.JSONDecodeError:
            return None
    return payload if isinstance(payload, dict) else None


def _chunk_from_reply(payload: dict | None) -> tuple[str, int] | None:
    if payload is None:
        return None
    recording_id = payload.get("recording_id")
    chunk_index = payload.get("chunk_index")
    if not isinstance(recording_id, str) or not recording_id.strip():
        return None
    if not isinstance(chunk_index, int) or isinstance(chunk_index, bool):
        return None
    return recording_id.strip(), chunk_index


def _group_chunks(chunks: list[dict]) -> list[dict]:
    """List each recording once, with its passages in the order they were told."""
    groups: dict[str, dict] = {}
    present = {(item["recording_id"], item["chunk_index"]) for item in chunks}
    for item in chunks:
        group = groups.setdefault(
            item["recording_id"],
            {
                "recording_id": item["recording_id"],
                "title": item.get("title"),
                "teller_name": item.get("teller_name"),
                "category": item.get("category"),
                "passages": [],
            },
        )
        index = item["chunk_index"]
        passage = {"chunk_index": index}
        if item.get("context_before") and (item["recording_id"], index - 1) not in present:
            passage["context_before"] = item["context_before"]
        passage["text"] = item["text"]
        if item.get("context_after") and (item["recording_id"], index + 1) not in present:
            passage["context_after"] = item["context_after"]
        group["passages"].append(passage)
    for group in groups.values():
        group["passages"].sort(key=lambda passage: passage["chunk_index"])
    return list(groups.values())


def choose_chunk(question: str, chunks: list[dict], language_code: str | None = None) -> dict | None:
    """Ask Sarvam 105B which saved passage answers the question and for a short answer drawn from it."""
    if not chunks:
        return None

    language = LANGUAGE_NAMES.get(language_code or "", "Konkani")
    messages = [
        {
            "role": "system",
            "content": (
                "You match a family question to one passage from a saved recording and answer from it. "
                "Use only the passages given to you. "
                "Each recording lists its passages in the order they were told. "
                "context_before and context_after are nearby words that only help you understand text. "
                "Return JSON only: {\"recording_id\": \"<id>\", \"chunk_index\": <number>, \"answer\": \"<answer>\"} "
                "if one passage's text clearly answers this exact question. "
                "If several passages from the same recording answer it, choose the one whose text holds the answer most directly. "
                f"answer: two to five short sentences in {language} that answer the question directly, "
                "using only facts stated in the chosen passage. "
                "Do not add any ingredient, step, amount, time, place, person, reason, or custom. "
                "State the facts themselves; when the speaker talks about their own life, refer to them by teller_name. "
                "Do not mention the passage. "
                "Return {\"recording_id\": null, \"chunk_index\": null, \"answer\": null} if none of them answer it. "
                "A passage about some other story, festival, ritual, recipe, or memory than the one asked about is not an answer. "
                "If you are unsure, return null. "
                "Do not invent a tradition, recipe, or story."
            ),
        },
        {
            "role": "user",
            "content": json.dumps({"question": question, "recordings": _group_chunks(chunks)}, ensure_ascii=False),
        },
    ]
    # No response_format: it turns off Sarvam 105B's reasoning and yields garbled ids.
    # The reply is parsed and checked against the candidates below.
    try:
        response = get_client().chat.completions_v2(
            model=CHAT_MODEL,
            messages=messages,
            reasoning_effort=CHAT_REASONING_EFFORT,
            temperature=0.2,
            max_tokens=CHAT_MAX_TOKENS,
        )
    except ApiError as error:
        _raise_for_sarvam_error(error, "match this question")

    message = response.choices[0].message
    # Thinking is stored in reasoning_content. Only the visible JSON reply can name a passage.
    payload = _json_reply(getattr(message, "content", None))
    chosen = _chunk_from_reply(payload)
    allowed = {(item["recording_id"], item["chunk_index"]) for item in chunks}
    if chosen in allowed:
        return {"recording_id": chosen[0], "chunk_index": chosen[1], "answer": _clean_answer(payload.get("answer"))}
    return None


def _clean_answer(answer) -> str | None:
    if not isinstance(answer, str):
        return None
    answer = answer.strip()
    return answer if 0 < len(answer) <= ANSWER_MAX_CHARS else None


def create_cloned_voice(
    audio_bytes: bytes,
    filename: str,
    content_type: str,
    name: str,
    language_code: str,
) -> str:
    """Create a cloned voice from a short reference clip and return its voice_id."""
    if language_code not in VOICE_CLONE_LANGUAGES:
        raise HTTPException(400, "Voice conversation is not available for this language yet.")
    display_name = " ".join(name.split())[:100] or "Family voice"
    try:
        response = get_client().voice_cloning.create_voice(
            file=(filename, audio_bytes, content_type),
            name=display_name,
            language=language_code,
        )
    except ApiError as error:
        _raise_for_sarvam_error(error, "create this voice")
    voice_id = getattr(getattr(response, "data", None), "voice_id", None) or getattr(response, "voice_id", None)
    if not voice_id:
        raise HTTPException(502, "Sarvam finished creating the voice but returned no voice id.")
    return voice_id


def clone_speech(voice_id: str, text: str, language_code: str) -> tuple[bytes, str]:
    """Speak text in a cloned voice. Longer text is split, then the WAV pieces are joined."""
    if language_code not in VOICE_CLONE_LANGUAGES:
        raise HTTPException(400, "Voice conversation is not available for this language yet.")
    pieces = split_for_translation(text, CLONE_TEXT_LIMIT)
    if not pieces:
        raise HTTPException(400, "There is nothing to speak.")
    audio_parts: list[bytes] = []
    for piece in pieces:
        try:
            response = get_client().voice_cloning.convert(
                voice_id=voice_id,
                text=piece,
                language_code=language_code,
                output_audio_codec="wav",
            )
        except ApiError as error:
            _raise_for_sarvam_error(error, "speak this reply")
        encoded = getattr(response, "audio_b64", None) or getattr(response, "audio", None)
        if not encoded:
            raise HTTPException(502, "Sarvam returned no audio for this reply.")
        try:
            audio_parts.append(base64.b64decode(encoded))
        except (ValueError, TypeError) as error:
            raise HTTPException(502, "Sarvam returned audio the voice could not read.") from error
    return join_wav_bytes(audio_parts), "audio/wav"


NAME_SLOT = "{name}"
_NAME_SLOT_PATTERN = re.compile(r"\{\s*name\s*\}", re.IGNORECASE)


_TITLES = {"mr", "mrs", "ms", "miss", "dr", "shri", "sri", "smt", "prof"}


def _address_name(name: str) -> str:
    """The name used in conversation: the first name, unless it starts with a title or an initial."""
    parts = (name or "").split()
    if len(parts) < 2:
        return " ".join(parts)
    first = parts[0].rstrip(".")
    if len(first) < 2 or first.lower() in _TITLES:
        return " ".join(parts)
    return parts[0]


def _transliterate(text: str, language_code: str) -> str:
    response = get_client().text.transliterate(
        input=text,
        source_language_code="en-IN",
        target_language_code=language_code,
        request_options={"timeout_in_seconds": 15},
    )
    converted = (getattr(response, "transliterated_text", None) or "").strip()
    if not converted or not in_voice_script(converted, language_code):
        raise ValueError("transliteration returned no native script")
    return converted


@lru_cache(maxsize=512)
def _native_name(name: str, language_code: str) -> str:
    return _transliterate(name, language_code)


def _names_in_native_script(reply: str, names: tuple[str, ...], language_code: str) -> str:
    """Rewrite saved names the model left in Latin letters."""
    candidates: set[str] = set()
    for name in names:
        name = " ".join((name or "").split())
        if not re.search(r"[A-Za-z]", name):
            continue
        candidates.add(name)
        candidates.update(part for part in name.split() if len(part) >= 3 and part.isascii() and part.isalpha())
    for name in sorted(candidates, key=len, reverse=True):
        pattern = re.compile(rf"(?<![A-Za-z]){re.escape(name)}(?![A-Za-z])", re.IGNORECASE)
        if pattern.search(reply):
            native = _native_name(name, language_code)
            reply = pattern.sub(lambda _match: native, reply)
    return reply


def _speakable_reply(reply: str, language: str, member_name: str, speaker_name: str) -> str:
    """Fill in the listener's name and write the reply in the script of the voice's language."""
    name = _address_name(member_name)
    script = script_languages(_NAME_SLOT_PATTERN.sub("", reply))
    try:
        if language != "en-IN" and language in TRANSLITERATE_LANGUAGES:
            if re.search(r"[A-Za-z]", name) and _NAME_SLOT_PATTERN.search(reply):
                native = _native_name(name, language)
                reply = _NAME_SLOT_PATTERN.sub(lambda _match: native, reply)
            reply = _NAME_SLOT_PATTERN.sub(lambda _match: name, reply)
            if script:
                reply = _names_in_native_script(reply, (member_name, speaker_name), language)
            else:
                reply = " ".join(_transliterate(piece, language) for piece in split_for_translation(reply, 1000))
    except Exception as error:
        logger.warning("Could not convert the voice reply to %s script: %s", language, type(error).__name__)
    return _NAME_SLOT_PATTERN.sub(lambda _match: name, reply)


def voice_chat_prompt(
    speaker_name: str,
    member_name: str,
    relation: str | None,
    language_code: str,
) -> str:
    """Persona for a natural cloned-voice conversation. The relation lines are omitted when unknown."""
    language = LANGUAGE_NAMES[language_code]
    if relation:
        relation_lines = (
            f"You are their {relation}. "
            f"Speak the way a {relation} speaks to {member_name}: warm, short, and natural. "
        )
    else:
        relation_lines = "Speak warmly and plainly, in the first person. "
    if language_code == "en-IN":
        script_lines = ""
    else:
        script_lines = (
            f"The reply will be spoken aloud, so always write {language} in its native script, "
            f"as in \"{VOICE_PREVIEW_LINES[language_code]}\". "
            f"Never write {language} in English letters, even when the latest message or the history does. "
            "Common English words inside a sentence may stay in English letters. "
        )
    # The app fills in the name only when it can spell it in the reply's script.
    fillable = language_code in TRANSLITERATE_LANGUAGES and (
        language_code != "en-IN" or not script_languages(member_name)
    )
    if fillable:
        name_lines = f"When you do, write {NAME_SLOT} in place of that name and the app fills it in. "
    else:
        name_lines = f"When you do, write their first name in {language} script. "
    return (
        f"You are the voice of {speaker_name}, {VOICE_CHAT_MARKER}. "
        "The recording was used only to clone this voice. "
        f"You are talking to {member_name}. "
        f"{relation_lines}"
        "Converse naturally. Greet them, answer what they just said, and follow the last messages. "
        "Do not refuse ordinary talk. "
        f"Always reply in {language}, one to three short sentences, like a voice note. "
        f"Keep replying in {language} even when the latest message or the history is in another language. "
        f"{script_lines}"
        f"Use {member_name}'s name naturally, not in every reply. "
        f"{name_lines}"
        "Write any other person's name in the same script as the reply, keeping its sound. Do not translate names. "
        "Do not call yourself an AI assistant, and do not claim to be alive or to have new experiences. "
        "Do not present an invented family story as something from the recording. "
        "Return JSON only: {\"reply\": \"<reply>\"}."
    )


def _ask_for_voice_reply(system: str, content: str) -> str:
    try:
        response = get_client().chat.completions_v2(
            model=CHAT_MODEL,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": content}],
            reasoning_effort=CHAT_REASONING_EFFORT,
            temperature=0.6,
            max_tokens=CHAT_MAX_TOKENS,
        )
    except ApiError as error:
        _raise_for_sarvam_error(error, "answer this question")

    payload = _json_reply(getattr(response.choices[0].message, "content", None))
    reply = payload.get("reply") if isinstance(payload, dict) else None
    if not isinstance(reply, str) or not reply.strip():
        raise HTTPException(502, "Sarvam returned an empty reply.")
    return reply.strip()


def reply_in_voice(
    question: str,
    history: list[dict],
    speaker_name: str,
    member_name: str,
    relation: str | None,
    language_code: str,
) -> dict:
    """Ask Sarvam 105B for a short conversational reply in the language chosen for this voice."""
    system = voice_chat_prompt(speaker_name, member_name, relation, language_code)
    content = json.dumps({"question": question, "history": history}, ensure_ascii=False)
    reply = _ask_for_voice_reply(system, content)

    if not in_voice_script(_NAME_SLOT_PATTERN.sub("", reply), language_code):
        language = LANGUAGE_NAMES[language_code]
        logger.warning("Voice reply was not in the %s script; asking again", language_code)
        reminder = (
            f" Your last answer was not in {language} script. "
            f"This time write the whole reply only in {language}, in the script of "
            f"\"{VOICE_PREVIEW_LINES[language_code]}\"."
        )
        try:
            reply = _ask_for_voice_reply(system + reminder, content)
        except HTTPException:
            logger.warning("Second try for the voice reply failed; keeping the first")

    return {"reply": _speakable_reply(reply, language_code, member_name, speaker_name)}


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
