"""Store Sarvam meaning vectors for saved pages and find the nearest pages for a question."""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, defer

from app.db import SessionLocal
from app.models import Recording
from app import sarvam_client
from app.sarvam_client import EMBED_MODEL

ASK_CANDIDATE_LIMIT = 5
# Keep each embedding input under EmbeddingGemma 2's token window.
DOCUMENT_CHAR_LIMIT = 8000


def recording_document_text(recording: Recording) -> str:
    """Build the document string EmbeddingGemma 2 expects for a saved page."""
    title = (recording.title or "none").strip() or "none"
    body = "\n".join(
        part.strip()
        for part in (recording.transcript, recording.english_translation)
        if part and part.strip()
    )
    return f"title: {title} | text: {body}"[:DOCUMENT_CHAR_LIMIT]


def question_query_text(question: str) -> str:
    return f"task: search result | query: {question}"


def clear_recording_embedding(recording: Recording) -> None:
    recording.embedding = None
    recording.embedding_model = None


def store_recording_embedding(recording: Recording) -> None:
    """Write a fresh vector for a ready page. A failed embed leaves the page saved."""
    if recording.transcript_status != "ready" or not (recording.transcript or "").strip():
        clear_recording_embedding(recording)
        return
    try:
        recording.embedding = sarvam_client.embed_texts([recording_document_text(recording)])[0]
        recording.embedding_model = EMBED_MODEL
    except HTTPException:
        clear_recording_embedding(recording)


def backfill_missing_embeddings() -> None:
    """Embed ready pages that were saved before a vector could be stored."""
    with SessionLocal() as db:
        rows = db.scalars(
            select(Recording)
            .options(defer(Recording.audio_data))
            .where(
                Recording.transcript_status == "ready",
                Recording.transcript.is_not(None),
                Recording.embedding.is_(None),
            )
        ).all()
        for recording in rows:
            store_recording_embedding(recording)
        db.commit()


def candidate_recordings(db: Session, question: str, ready: list[Recording]) -> list[Recording]:
    """Return the nearest embedded pages, or the full catalog when vectors are missing."""
    usable = [row for row in ready if (row.transcript or "").strip()]
    if not usable or any(row.embedding is None for row in usable):
        return usable
    try:
        query_vector = sarvam_client.embed_texts([question_query_text(question)])[0]
    except HTTPException:
        return usable
    nearest = db.scalars(
        select(Recording)
        .options(defer(Recording.audio_data))
        .where(
            Recording.transcript_status == "ready",
            Recording.transcript.is_not(None),
            Recording.embedding.is_not(None),
        )
        .order_by(Recording.embedding.cosine_distance(query_vector))
        .limit(ASK_CANDIDATE_LIMIT)
    ).all()
    return list(nearest) or usable
