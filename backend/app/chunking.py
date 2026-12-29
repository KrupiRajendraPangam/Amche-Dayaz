"""Split a transcript into paragraph passages, dividing only very long paragraphs."""

import re
from dataclasses import dataclass

_PARAGRAPH_BREAK = re.compile(r"\s*\n\s*")
# A sentence ends at terminal punctuation followed by space.
_SENTENCE_END = re.compile(r"[।॥.!?\u061F۔]+[\"'”’)\]]*(?=\s|$)")


@dataclass(frozen=True)
class Chunk:
    index: int
    text: str
    char_start: int
    char_end: int


def _trim(text: str, start: int, end: int) -> tuple[int, int]:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


def _paragraphs(text: str) -> list[tuple[int, int]]:
    spans = []
    position = 0
    for match in _PARAGRAPH_BREAK.finditer(text):
        start, end = _trim(text, position, match.start())
        if start < end:
            spans.append((start, end))
        position = match.end()
    start, end = _trim(text, position, len(text))
    if start < end:
        spans.append((start, end))
    return spans


def _split_long(text: str, start: int, end: int, limit: int) -> list[tuple[int, int]]:
    """Cut one oversized sentence on whitespace."""
    pieces = []
    while end - start > limit:
        cut = start + limit
        space = max(text.rfind(" ", start, cut), text.rfind("\t", start, cut))
        if space > start:
            cut = space
        pieces.append(_trim(text, start, cut))
        start, _ = _trim(text, cut, end)
    pieces.append((start, end))
    return pieces


def sentence_spans(text: str, start: int = 0, end: int | None = None) -> list[tuple[int, int]]:
    end = len(text) if end is None else end
    spans = []
    position = start
    for match in _SENTENCE_END.finditer(text, start, end):
        span = _trim(text, position, match.end())
        if span[0] < span[1]:
            spans.append(span)
        position = match.end()
    span = _trim(text, position, end)
    if span[0] < span[1]:
        spans.append(span)
    return spans


def _split_paragraph(text: str, start: int, end: int, target: int, overlap: int) -> list[tuple[int, int]]:
    sentences = [
        piece for span in sentence_spans(text, start, end) for piece in _split_long(text, *span, target)
    ]
    passages = []
    first = 0
    while first < len(sentences):
        begin = sentences[first][0]
        last = first
        while last + 1 < len(sentences) and sentences[last + 1][1] - begin <= target:
            last += 1
        passages.append((begin, sentences[last][1]))
        if last + 1 >= len(sentences):
            break

        next_first = max(first + 1, last + 1 - overlap)
        # Drop overlap that would leave no room for the next sentence.
        while next_first <= last and sentences[last + 1][1] - sentences[next_first][0] > target:
            next_first += 1
        first = next_first
    return passages


def _merge_short(spans: list[tuple[int, int]], minimum: int, limit: int) -> list[tuple[int, int]]:
    """Join each paragraph under `minimum` to the next one, or the last one to the one before it."""
    merged: list[tuple[int, int]] = []
    index = 0
    while index < len(spans):
        start, end = spans[index]
        index += 1
        while end - start < minimum and index < len(spans) and spans[index][1] - start <= limit:
            end = spans[index][1]
            index += 1
        merged.append((start, end))
    if len(merged) > 1:
        previous_start = merged[-2][0]
        start, end = merged[-1]
        if end - start < minimum and end - previous_start <= limit:
            merged[-2:] = [(previous_start, end)]
    return merged


def chunk_transcript(text: str, target: int = 800, overlap: int = 1, minimum: int = 150) -> list[Chunk]:
    """Make one passage per paragraph.

    Paragraphs shorter than `minimum` join a neighbour when the result fits `target`.
    Paragraphs longer than `target` are split by sentence.
    """
    text = text or ""
    target = max(1, target)
    overlap = max(0, overlap)
    spans: list[tuple[int, int]] = []
    for start, end in _merge_short(_paragraphs(text), minimum, target):
        if end - start <= target:
            spans.append((start, end))
        else:
            spans.extend(_split_paragraph(text, start, end, target, overlap))
    return [Chunk(index, text[start:end], start, end) for index, (start, end) in enumerate(spans)]


def chunk_document_text(title: str | None, chunk: str) -> str:
    """Build the document string EmbeddingGemma 2 expects for a passage."""
    heading = (title or "none").strip() or "none"
    return f"title: {heading} | text: {chunk}"
