"""Store Sarvam meaning vectors for transcript chunks and find the nearest chunks for a question."""

import logging
import time
from dataclasses import dataclass, replace

from fastapi import HTTPException
from sqlalchemy import delete, func, select, tuple_
from sqlalchemy.orm import Session, object_session

from app import sarvam_client
from app.chunking import Chunk, chunk_document_text, chunk_transcript, sentence_spans
from app.config import get_settings
from app.db import SessionLocal
from app.models import Recording, RecordingChunk
from app.sarvam_client import EMBED_MODEL

EMBED_BATCH_SIZE = 32
CONTEXT_CHARS = 300
SHOWN_CONTEXT_CHARS = 100
RETRY_DELAY_SECONDS = 0.5

logger = logging.getLogger("uvicorn.error")


@dataclass(frozen=True)
class ChunkMatch:
    id: str
    recording_id: str
    chunk_index: int
    text: str
    char_start: int
    char_end: int
    title: str | None
    teller_name: str
    category: str
    distance: float
    context_before: str | None = None
    context_after: str | None = None


def question_query_text(question: str) -> str:
    return f"task: search result | query: {question}"


def _chunks_for(transcript: str) -> list[Chunk]:
    settings = get_settings()
    return chunk_transcript(
        transcript, settings.chunk_chars, settings.chunk_overlap_sentences, settings.chunk_min_chars
    )


def _embed_in_batches(texts: list[str]) -> list[list[float]]:
    vectors: list[list[float]] = []
    for start in range(0, len(texts), EMBED_BATCH_SIZE):
        vectors.extend(sarvam_client.embed_texts(texts[start : start + EMBED_BATCH_SIZE]))
    return vectors


def _add_chunks(db: Session, recording_id: str, chunks: list[Chunk], vectors: list[list[float]]) -> None:
    db.add_all(
        RecordingChunk(
            recording_id=recording_id,
            chunk_index=chunk.index,
            text=chunk.text,
            char_start=chunk.char_start,
            char_end=chunk.char_end,
            embedding=vector,
            embedding_model=EMBED_MODEL,
        )
        for chunk, vector in zip(chunks, vectors, strict=True)
    )


def _delete_chunks(db: Session, recording_id: str) -> None:
    for pending in list(db.new):
        if isinstance(pending, RecordingChunk) and pending.recording_id == recording_id:
            db.expunge(pending)
    db.execute(delete(RecordingChunk).where(RecordingChunk.recording_id == recording_id))


def clear_recording_embedding(recording: Recording) -> None:
    recording.embedding = None
    recording.embedding_model = None
    db = object_session(recording)
    if db is not None and recording.id:
        _delete_chunks(db, recording.id)


def store_recording_embedding(recording: Recording) -> None:
    """Replace a ready page's embedded chunks. A failed embed leaves the page saved."""
    clear_recording_embedding(recording)
    transcript = recording.transcript or ""
    db = object_session(recording)
    if recording.transcript_status != "ready" or not transcript.strip() or db is None:
        return
    chunks = _chunks_for(transcript)
    try:
        vectors = _embed_in_batches([chunk_document_text(recording.title, chunk.text) for chunk in chunks])
    except HTTPException:
        return
    _add_chunks(db, recording.id, chunks, vectors)


def backfill_missing_embeddings() -> None:
    """Chunk ready pages whose chunks are missing, from an older model, or split differently."""
    with SessionLocal() as db:
        pages = db.execute(
            select(Recording.id, Recording.title, Recording.transcript).where(
                Recording.transcript_status == "ready",
                Recording.transcript.is_not(None),
            )
        ).all()
        stored: dict[str, list[tuple[int, int, int]]] = {}
        stale: set[str] = set()
        for row in db.execute(
            select(
                RecordingChunk.recording_id,
                RecordingChunk.chunk_index,
                RecordingChunk.char_start,
                RecordingChunk.char_end,
                RecordingChunk.embedding.is_not(None).label("embedded"),
                RecordingChunk.embedding_model,
            ).order_by(RecordingChunk.recording_id, RecordingChunk.chunk_index)
        ):
            if not row.embedded or row.embedding_model != EMBED_MODEL:
                stale.add(row.recording_id)
            stored.setdefault(row.recording_id, []).append((row.chunk_index, row.char_start, row.char_end))

    pending: list[tuple] = []
    size = 0
    for page in pages:
        chunks = _chunks_for(page.transcript)
        if not chunks:
            continue
        expected = [(chunk.index, chunk.char_start, chunk.char_end) for chunk in chunks]
        if page.id not in stale and stored.get(page.id) == expected:
            continue
        if pending and size + len(chunks) > EMBED_BATCH_SIZE:
            if not _backfill_group(pending):
                return
            pending, size = [], 0
        pending.append((page, chunks))
        size += len(chunks)
    if pending:
        _backfill_group(pending)


def _backfill_group(group: list[tuple]) -> bool:
    texts = [chunk_document_text(page.title, chunk.text) for page, chunks in group for chunk in chunks]
    try:
        vectors = _embed_in_batches(texts)
    except HTTPException as error:
        logger.warning("Chunk backfill stopped: %s", error.detail)
        return False

    offset = 0
    with SessionLocal() as db:
        for page, chunks in group:
            page_vectors = vectors[offset : offset + len(chunks)]
            offset += len(chunks)
            latest = db.execute(
                select(Recording.transcript, Recording.title, Recording.transcript_status)
                .where(Recording.id == page.id)
                .with_for_update()
            ).first()
            if (
                latest is None
                or latest.transcript_status != "ready"
                or latest.transcript != page.transcript
                or latest.title != page.title
            ):
                continue
            _delete_chunks(db, page.id)
            _add_chunks(db, page.id, chunks, page_vectors)
        db.commit()
    return True


def _embed_question(question: str) -> list[float]:
    query = [question_query_text(question)]
    try:
        return sarvam_client.embed_texts(query)[0]
    except HTTPException as error:
        if not getattr(error, "retryable", False):
            raise
    time.sleep(RETRY_DELAY_SECONDS)
    return sarvam_client.embed_texts(query)[0]


def _searchable_chunks(family_id: str):
    return (
        Recording.family_id == family_id,
        Recording.transcript_status == "ready",
        RecordingChunk.embedding.is_not(None),
        RecordingChunk.embedding_model == EMBED_MODEL,
    )


def candidate_chunks(db: Session, question: str, family_id: str) -> list[ChunkMatch]:
    """Return the nearest chunks in this family, a few from each page first, then any spare places."""
    settings = get_settings()
    searchable = _searchable_chunks(family_id)
    has_chunks = db.scalar(
        select(RecordingChunk.id)
        .join(Recording, Recording.id == RecordingChunk.recording_id)
        .where(*searchable)
        .limit(1)
    )
    if has_chunks is None:
        return []

    query_vector = _embed_question(question)
    distance = RecordingChunk.embedding.cosine_distance(query_vector)
    ranked = (
        select(
            RecordingChunk.id,
            distance.label("distance"),
            func.row_number()
            .over(partition_by=RecordingChunk.recording_id, order_by=(distance, RecordingChunk.chunk_index))
            .label("rank"),
        )
        .join(Recording, Recording.id == RecordingChunk.recording_id)
        .where(*searchable)
        .subquery()
    )
    rows = db.execute(
        select(
            RecordingChunk.id,
            RecordingChunk.recording_id,
            RecordingChunk.chunk_index,
            RecordingChunk.text,
            RecordingChunk.char_start,
            RecordingChunk.char_end,
            Recording.title,
            Recording.teller_name,
            Recording.category,
            ranked.c.distance,
        )
        .join(ranked, ranked.c.id == RecordingChunk.id)
        .join(Recording, Recording.id == RecordingChunk.recording_id)
        .order_by(
            ranked.c.rank > settings.ask_chunks_per_recording,
            ranked.c.distance,
            RecordingChunk.recording_id,
            RecordingChunk.chunk_index,
        )
        .limit(settings.ask_vector_candidates)
    ).all()
    return [ChunkMatch(**{**row._mapping, "distance": float(row.distance)}) for row in rows]


def _tail(text: str, limit: int) -> str | None:
    text = text.strip()
    if len(text) > limit:
        cut = text[-limit:]
        if not text[-limit - 1].isspace():
            space = next((index for index, char in enumerate(cut) if char.isspace()), None)
            cut = cut[space:] if space is not None else cut
        text = cut.strip()
    return text or None


def _head(text: str, limit: int) -> str | None:
    text = text.strip()
    if len(text) > limit:
        cut = text[:limit]
        if not text[limit].isspace():
            space = max(cut.rfind(" "), cut.rfind("\n"))
            cut = cut[:space] if space > 0 else cut
        text = cut.strip()
    return text or None


def shown_context(match: ChunkMatch) -> tuple[str | None, str | None]:
    """Keep only the nearest sentence on each side for the chat."""
    before = after = None
    if match.context_before:
        start, end = sentence_spans(match.context_before)[-1]
        before = _tail(match.context_before[start:end], SHOWN_CONTEXT_CHARS)
    if match.context_after:
        start, end = sentence_spans(match.context_after)[0]
        after = _head(match.context_after[start:end], SHOWN_CONTEXT_CHARS)
    return before, after


def with_context(db: Session, matches: list[ChunkMatch]) -> list[ChunkMatch]:
    """Attach trimmed text from the chunks just before and after each match."""
    wanted = {
        (match.recording_id, index)
        for match in matches
        for index in (match.chunk_index - 1, match.chunk_index + 1)
        if index >= 0
    }
    if not wanted:
        return matches
    neighbours = {
        (row.recording_id, row.chunk_index): row
        for row in db.execute(
            select(
                RecordingChunk.recording_id,
                RecordingChunk.chunk_index,
                RecordingChunk.text,
                RecordingChunk.char_start,
                RecordingChunk.char_end,
            ).where(tuple_(RecordingChunk.recording_id, RecordingChunk.chunk_index).in_(list(wanted)))
        )
    }

    result = []
    for match in matches:
        before = neighbours.get((match.recording_id, match.chunk_index - 1))
        after = neighbours.get((match.recording_id, match.chunk_index + 1))
        context_before = None
        context_after = None
        if before is not None:
            context_before = _tail(before.text[: max(0, match.char_start - before.char_start)], CONTEXT_CHARS)
        if after is not None:
            context_after = _head(after.text[max(0, match.char_end - after.char_start) :], CONTEXT_CHARS)
        result.append(replace(match, context_before=context_before, context_after=context_after))
    return result
