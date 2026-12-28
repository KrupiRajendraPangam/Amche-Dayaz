"""Tests for splitting transcripts into paragraph passages."""

from app.chunking import chunk_document_text, chunk_transcript


def _story(count=60):
    endings = [".", "।", "!", "?"]
    sentences = [f"वाक्य क्रमांक {index} इथे आहे{endings[index % 4]}" for index in range(count)]
    paragraphs = [" ".join(sentences[i : i + 5]) for i in range(0, count, 5)]
    return "\n\n".join(paragraphs), sentences


def _joined_words(text, chunks):
    words = []
    covered = 0
    for chunk in chunks:
        words.extend(text[max(covered, chunk.char_start) : chunk.char_end].split())
        covered = chunk.char_end
    return words


def test_each_paragraph_is_its_own_chunk():
    text, _ = _story()
    chunks = chunk_transcript(text)

    assert [chunk.text for chunk in chunks] == text.split("\n\n")
    assert [chunk.index for chunk in chunks] == list(range(len(chunks)))
    for chunk in chunks:
        assert chunk.text == text[chunk.char_start : chunk.char_end]


def test_a_long_paragraph_is_split_by_sentence_and_keeps_every_word():
    _, sentences = _story()
    text = "सुरुवात.\n\n" + " ".join(sentences) + "\n\nशेवट."
    chunks = chunk_transcript(text, target=300)

    assert chunks[0].text == "सुरुवात."
    assert chunks[-1].text == "शेवट."
    middle = chunks[1:-1]
    assert len(middle) > 2
    for chunk in middle:
        assert chunk.text == text[chunk.char_start : chunk.char_end]
        assert len(chunk.text) <= 300
        assert any(chunk.text.startswith(sentence) for sentence in sentences)
        assert any(chunk.text.endswith(sentence) for sentence in sentences)
    assert _joined_words(text, chunks) == text.split()


def test_pieces_of_a_long_paragraph_repeat_the_last_sentence():
    _, sentences = _story()
    text = " ".join(sentences)
    first, second = chunk_transcript(text, target=300)[:2]

    overlap = text[second.char_start : first.char_end]
    assert overlap in sentences


def test_short_and_empty_transcripts():
    assert chunk_transcript("   ") == []
    chunks = chunk_transcript("  नमस्ते.  ")
    assert len(chunks) == 1
    assert (chunks[0].text, chunks[0].char_start) == ("नमस्ते.", 2)


def test_an_oversized_sentence_is_split_between_words():
    text = " ".join(f"word{index}" for index in range(200))
    chunks = chunk_transcript(text, target=100)

    assert all(len(chunk.text) <= 100 for chunk in chunks)
    assert [word for chunk in chunks for word in chunk.text.split()] == text.split()


def test_embedding_input_uses_the_document_prefix():
    assert chunk_document_text("तिळगुळ", "तीळ") == "title: तिळगुळ | text: तीळ"
    assert chunk_document_text(None, "तीळ") == "title: none | text: तीळ"
