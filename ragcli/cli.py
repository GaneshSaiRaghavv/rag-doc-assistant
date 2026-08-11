"""Command-line interface for ragcli.

Two subcommands:

- ``ragcli ingest <docs_dir>``: reads every ``.md`` file under ``docs_dir``,
  splits them into chunks, and caches the chunk list to disk so ``ask``
  doesn't need to re-read and re-chunk the documents every time.
- ``ragcli ask "<question>"``: loads the cached chunks, builds a TF-IDF
  index in memory, retrieves the most relevant chunks, and calls the
  Anthropic API to generate a grounded answer with source citations.

Argument parsing and I/O live here; the actual logic is delegated to
plain, testable functions in ``chunking.py``, ``retriever.py``, and
``generator.py``.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ragcli.chunking import Chunk, chunk_documents
from ragcli.generator import generate_answer
from ragcli.retriever import TfidfRetriever

CACHE_DIR_NAME = ".ragcli_cache"
INDEX_FILE_NAME = "chunks.json"
DEFAULT_TOP_K = 4


def _cache_path(cache_dir: Path) -> Path:
    return cache_dir / INDEX_FILE_NAME


def _load_markdown_documents(docs_dir: Path) -> dict[str, str]:
    """Read every ``.md`` file directly under ``docs_dir`` into memory.

    Args:
        docs_dir: Directory to scan for markdown files.

    Returns:
        Mapping of filename (not full path) to file contents.

    Raises:
        FileNotFoundError: If ``docs_dir`` does not exist or is not a
            directory.
        ValueError: If no ``.md`` files are found in ``docs_dir``.
    """
    if not docs_dir.is_dir():
        raise FileNotFoundError(f"docs directory not found: {docs_dir}")

    documents: dict[str, str] = {}
    for path in sorted(docs_dir.glob("*.md")):
        documents[path.name] = path.read_text(encoding="utf-8")

    if not documents:
        raise ValueError(f"no .md files found in {docs_dir}")

    return documents


def _chunks_to_json(chunks: list[Chunk]) -> str:
    return json.dumps(
        [
            {
                "text": c.text,
                "source": c.source,
                "chunk_index": c.chunk_index,
                "start_char": c.start_char,
                "end_char": c.end_char,
            }
            for c in chunks
        ]
    )


def _chunks_from_json(data: str) -> list[Chunk]:
    raw = json.loads(data)
    return [
        Chunk(
            text=item["text"],
            source=item["source"],
            chunk_index=item["chunk_index"],
            start_char=item["start_char"],
            end_char=item["end_char"],
        )
        for item in raw
    ]


def cmd_ingest(docs_dir: str, cache_dir: str = CACHE_DIR_NAME) -> int:
    """Build and cache the chunk index for the given docs directory.

    Args:
        docs_dir: Path to the directory containing ``.md`` source files.
        cache_dir: Directory to write the cache file into.

    Returns:
        Process exit code (0 on success, 1 on failure).
    """
    try:
        documents = _load_markdown_documents(Path(docs_dir))
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    chunks = chunk_documents(documents)
    if not chunks:
        print("error: chunking produced no chunks", file=sys.stderr)
        return 1

    cache_dir_path = Path(cache_dir)
    cache_dir_path.mkdir(parents=True, exist_ok=True)
    _cache_path(cache_dir_path).write_text(_chunks_to_json(chunks), encoding="utf-8")

    print(
        f"Ingested {len(documents)} document(s) into {len(chunks)} chunk(s). "
        f"Cache written to {_cache_path(cache_dir_path)}"
    )
    return 0


def cmd_ask(
    question: str,
    cache_dir: str = CACHE_DIR_NAME,
    top_k: int = DEFAULT_TOP_K,
    model: str | None = None,
) -> int:
    """Answer a question using the cached index and the Anthropic API.

    Args:
        question: The user's natural-language question.
        cache_dir: Directory the cache file was written into by
            :func:`cmd_ingest`.
        top_k: Number of chunks to retrieve for grounding.
        model: Optional override of the Claude model ID.

    Returns:
        Process exit code (0 on success, 1 on failure).
    """
    cache_file = _cache_path(Path(cache_dir))
    if not cache_file.exists():
        print(
            "error: no index found. Run `ragcli ingest <docs_dir>` first.",
            file=sys.stderr,
        )
        return 1

    chunks = _chunks_from_json(cache_file.read_text(encoding="utf-8"))
    if not chunks:
        print("error: cached index is empty. Re-run ingest.", file=sys.stderr)
        return 1

    retriever = TfidfRetriever()
    retriever.fit(chunks)
    retrieved = retriever.query(question, top_k=top_k)

    if not retrieved:
        print("No relevant context found in the document collection.")
        return 0

    print("Retrieved sources:")
    for item in retrieved:
        print(f"  - {item.chunk.source} (score={item.score:.3f})")
    print()

    kwargs = {}
    if model:
        kwargs["model"] = model

    try:
        result = generate_answer(question, retrieved, **kwargs)
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(result.answer)
    print()
    print("Sources: " + ", ".join(result.sources))
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Construct the top-level argument parser."""
    parser = argparse.ArgumentParser(
        prog="ragcli",
        description=(
            "Retrieval-augmented generation over a local folder of "
            "markdown documents, using TF-IDF retrieval and the Claude API "
            "for generation."
        ),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    ingest_parser = subparsers.add_parser(
        "ingest", help="Build and cache a TF-IDF index from a docs directory."
    )
    ingest_parser.add_argument(
        "docs_dir", help="Path to a directory of .md files to index."
    )
    ingest_parser.add_argument(
        "--cache-dir",
        default=CACHE_DIR_NAME,
        help=f"Directory to write the index cache to (default: {CACHE_DIR_NAME}).",
    )

    ask_parser = subparsers.add_parser(
        "ask", help="Ask a question using the cached index."
    )
    ask_parser.add_argument("question", help="The question to ask.")
    ask_parser.add_argument(
        "--cache-dir",
        default=CACHE_DIR_NAME,
        help=f"Directory the index cache was written to (default: {CACHE_DIR_NAME}).",
    )
    ask_parser.add_argument(
        "--top-k",
        type=int,
        default=DEFAULT_TOP_K,
        help=f"Number of chunks to retrieve (default: {DEFAULT_TOP_K}).",
    )
    ask_parser.add_argument(
        "--model",
        default=None,
        help="Override the Claude model ID used for generation.",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point. Returns a process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "ingest":
        return cmd_ingest(args.docs_dir, cache_dir=args.cache_dir)
    if args.command == "ask":
        return cmd_ask(
            args.question,
            cache_dir=args.cache_dir,
            top_k=args.top_k,
            model=args.model,
        )

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
