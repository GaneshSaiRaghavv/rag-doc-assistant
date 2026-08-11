"""Split document text into overlapping chunks.

This module is pure text processing: every function takes text (and simple
config values) as input and returns data structures — no file I/O, no
network calls. That makes it trivial to unit test and reuse from any caller
(the CLI, a future web API, a notebook, whatever).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Chunk:
    """A single chunk of text extracted from a source document.

    Attributes:
        text: The chunk's text content.
        source: An identifier for the document the chunk came from
            (typically a filename).
        chunk_index: The zero-based position of this chunk within its
            source document.
        start_char: The character offset in the original document where
            this chunk begins.
        end_char: The character offset in the original document where this
            chunk ends (exclusive).
    """

    text: str
    source: str
    chunk_index: int
    start_char: int
    end_char: int


def chunk_text(
    text: str,
    source: str = "unknown",
    chunk_size: int = 800,
    chunk_overlap: int = 150,
) -> list[Chunk]:
    """Split ``text`` into overlapping chunks of roughly ``chunk_size`` characters.

    Splitting is done on whitespace-safe boundaries where possible: rather
    than slicing raw character windows (which can cut a word in half at
    every boundary), each chunk's end is nudged to the nearest preceding
    whitespace when one is available within a reasonable lookback window.
    This keeps most words intact without adding real complexity (no NLP
    dependency needed).

    Args:
        text: The full document text to split.
        source: An identifier stored on each produced ``Chunk`` (e.g. the
            originating filename). Purely metadata — does not affect
            splitting.
        chunk_size: Target maximum number of characters per chunk.
        chunk_overlap: Number of characters of overlap between consecutive
            chunks, so that context near a chunk boundary is not lost
            entirely to just one side.

    Returns:
        A list of :class:`Chunk` objects covering the input text in order.
        Empty input (or input that is only whitespace) returns an empty
        list.

    Raises:
        ValueError: If ``chunk_size`` is not positive, or if
            ``chunk_overlap`` is negative or greater than or equal to
            ``chunk_size`` (which would make the splitter loop forever or
            move backwards).
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if chunk_overlap < 0:
        raise ValueError("chunk_overlap must not be negative")
    if chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be smaller than chunk_size")

    stripped = text.strip()
    if not stripped:
        return []

    chunks: list[Chunk] = []
    text_len = len(text)
    start = 0
    index = 0
    # How far back from the target end we are willing to search for a
    # whitespace character to break on, so we don't chop words apart.
    lookback_window = min(80, chunk_size // 4) or 1

    while start < text_len:
        end = min(start + chunk_size, text_len)

        # If we're not at the very end of the text, try to break on
        # whitespace so words aren't split across chunks.
        if end < text_len:
            search_from = max(start, end - lookback_window)
            break_at = text.rfind(" ", search_from, end)
            if break_at == -1:
                break_at = text.rfind("\n", search_from, end)
            if break_at != -1 and break_at > start:
                end = break_at

        piece = text[start:end].strip()
        if piece:
            chunks.append(
                Chunk(
                    text=piece,
                    source=source,
                    chunk_index=index,
                    start_char=start,
                    end_char=end,
                )
            )
            index += 1

        if end >= text_len:
            break

        # Advance start, backing up by chunk_overlap so consecutive chunks
        # share some context. Always make forward progress even if
        # overlap would otherwise stall us.
        next_start = end - chunk_overlap
        start = next_start if next_start > start else end

    return chunks


def chunk_documents(
    documents: dict[str, str],
    chunk_size: int = 800,
    chunk_overlap: int = 150,
) -> list[Chunk]:
    """Chunk multiple documents at once.

    Args:
        documents: Mapping of source identifier (e.g. filename) to the
            document's full text content.
        chunk_size: Passed through to :func:`chunk_text` for every document.
        chunk_overlap: Passed through to :func:`chunk_text` for every
            document.

    Returns:
        A single flat list of :class:`Chunk` objects covering every input
        document, in the order the documents were provided (dict iteration
        order).
    """
    all_chunks: list[Chunk] = []
    for source, text in documents.items():
        all_chunks.extend(
            chunk_text(
                text,
                source=source,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
            )
        )
    return all_chunks
