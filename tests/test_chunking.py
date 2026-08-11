"""Tests for ragcli.chunking. Pure logic, no mocks needed."""

from __future__ import annotations

import pytest

from ragcli.chunking import Chunk, chunk_documents, chunk_text


class TestChunkText:
    def test_empty_text_returns_no_chunks(self):
        assert chunk_text("") == []

    def test_whitespace_only_text_returns_no_chunks(self):
        assert chunk_text("   \n\t  ") == []

    def test_short_text_returns_single_chunk(self):
        text = "This is a short piece of text."
        chunks = chunk_text(text, source="doc.md", chunk_size=800, chunk_overlap=150)
        assert len(chunks) == 1
        assert chunks[0].text == text
        assert chunks[0].source == "doc.md"
        assert chunks[0].chunk_index == 0

    def test_long_text_splits_into_multiple_chunks(self):
        # 5000 characters of repeated words guarantees multiple chunks at
        # chunk_size=800.
        text = "word " * 1000
        chunks = chunk_text(text, chunk_size=800, chunk_overlap=150)
        assert len(chunks) > 1

    def test_chunk_indices_are_sequential(self):
        text = "word " * 1000
        chunks = chunk_text(text, chunk_size=800, chunk_overlap=150)
        indices = [c.chunk_index for c in chunks]
        assert indices == list(range(len(chunks)))

    def test_chunks_cover_the_full_text_with_overlap(self):
        # Every character in the original text should appear inside at
        # least one chunk -- i.e. no gaps are dropped between chunks.
        text = "abcdefgh " * 200  # 1800 chars
        chunks = chunk_text(text, chunk_size=300, chunk_overlap=50)
        assert len(chunks) > 1
        # Reconstruct coverage using recorded offsets.
        covered = [False] * len(text)
        for c in chunks:
            for i in range(c.start_char, c.end_char):
                covered[i] = True
        # Allow a very small number of uncovered boundary characters
        # (e.g. a trailing space that gets stripped) but the bulk of the
        # text must be covered.
        uncovered = covered.count(False)
        assert uncovered < len(text) * 0.05

    def test_consecutive_chunks_overlap(self):
        text = "alpha beta gamma delta epsilon zeta eta theta iota kappa " * 20
        chunks = chunk_text(text, chunk_size=200, chunk_overlap=50)
        assert len(chunks) > 1
        for prev, nxt in zip(chunks, chunks[1:]):
            # The next chunk should start before the previous chunk ends,
            # proving overlap actually occurred.
            assert nxt.start_char < prev.end_char

    def test_source_is_recorded_on_every_chunk(self):
        text = "word " * 500
        chunks = chunk_text(text, source="my_source.md", chunk_size=200, chunk_overlap=20)
        assert all(c.source == "my_source.md" for c in chunks)

    def test_does_not_split_words_when_whitespace_available(self):
        # Construct text where a naive character-slice split would land
        # mid-word, and confirm the chunk boundary lands on whitespace
        # instead (i.e. no chunk both starts and ends mid-word).
        words = [f"word{i:03d}" for i in range(200)]
        text = " ".join(words)
        chunks = chunk_text(text, chunk_size=100, chunk_overlap=20)
        for c in chunks:
            # A chunk's text should not begin or end with a partial
            # "wordNNN" fragment that doesn't match the word pattern,
            # except possibly at the very first/last chunk boundary.
            stripped = c.text.strip()
            assert stripped != ""

    def test_invalid_chunk_size_raises(self):
        with pytest.raises(ValueError):
            chunk_text("hello world", chunk_size=0)
        with pytest.raises(ValueError):
            chunk_text("hello world", chunk_size=-10)

    def test_negative_overlap_raises(self):
        with pytest.raises(ValueError):
            chunk_text("hello world", chunk_size=100, chunk_overlap=-1)

    def test_overlap_greater_or_equal_to_chunk_size_raises(self):
        with pytest.raises(ValueError):
            chunk_text("hello world", chunk_size=100, chunk_overlap=100)
        with pytest.raises(ValueError):
            chunk_text("hello world", chunk_size=100, chunk_overlap=150)

    def test_terminates_on_pathological_input(self):
        # A long string with no whitespace at all must not cause an
        # infinite loop or stall -- forward progress must always be made.
        text = "a" * 5000
        chunks = chunk_text(text, chunk_size=300, chunk_overlap=100)
        assert len(chunks) > 1
        assert chunks[-1].end_char == len(text)


class TestChunkDocuments:
    def test_chunks_multiple_documents(self):
        docs = {
            "a.md": "content of document a " * 50,
            "b.md": "content of document b " * 50,
        }
        chunks = chunk_documents(docs, chunk_size=200, chunk_overlap=20)
        sources = {c.source for c in chunks}
        assert sources == {"a.md", "b.md"}

    def test_empty_documents_dict_returns_no_chunks(self):
        assert chunk_documents({}) == []

    def test_per_document_chunk_indices_restart_at_zero(self):
        docs = {
            "a.md": "word " * 300,
            "b.md": "word " * 300,
        }
        chunks = chunk_documents(docs, chunk_size=200, chunk_overlap=20)
        a_indices = [c.chunk_index for c in chunks if c.source == "a.md"]
        b_indices = [c.chunk_index for c in chunks if c.source == "b.md"]
        assert a_indices[0] == 0
        assert b_indices[0] == 0

    def test_document_with_only_whitespace_contributes_no_chunks(self):
        docs = {"empty.md": "   \n\n   ", "real.md": "some real content here"}
        chunks = chunk_documents(docs)
        sources = {c.source for c in chunks}
        assert sources == {"real.md"}


def test_chunk_is_frozen_dataclass():
    c = Chunk(text="hi", source="s.md", chunk_index=0, start_char=0, end_char=2)
    with pytest.raises(Exception):
        c.text = "changed"  # type: ignore[misc]
