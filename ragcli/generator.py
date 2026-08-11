"""Grounded answer generation using retrieved chunks and the Claude API.

The actual network call to the Anthropic API is isolated in
``call_claude`` (a thin, injectable wrapper) so that ``generate_answer``
can be unit tested end-to-end without any network access or API key —
tests simply pass a fake/mock in place of the real API call.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Callable, Optional

from ragcli.retriever import RetrievedChunk

DEFAULT_MODEL = "claude-sonnet-5"

_SYSTEM_PROMPT = (
    "You are a precise technical assistant answering questions using only "
    "the provided context excerpts. Follow these rules strictly:\n"
    "1. Base your answer only on the provided context. Do not use outside "
    "knowledge.\n"
    "2. If the context does not contain enough information to answer the "
    "question, say so plainly instead of guessing.\n"
    "3. Cite the source document for every claim using the bracketed "
    "numbers given in the context, e.g. [1].\n"
    "4. Be concise and direct."
)


@dataclass(frozen=True)
class GeneratedAnswer:
    """The result of a generation call.

    Attributes:
        answer: The generated answer text.
        sources: The list of unique source identifiers (e.g. filenames)
            that were included in the grounding context, in the order they
            were first cited.
        model: The model ID that produced the answer.
    """

    answer: str
    sources: list[str]
    model: str


def build_prompt(question: str, retrieved: list[RetrievedChunk]) -> str:
    """Build the grounded user-turn prompt from retrieved chunks.

    Each chunk is presented as a numbered, source-attributed excerpt so the
    model can cite them by number. This function is pure string
    construction — no I/O — which keeps it trivially testable.

    Args:
        question: The user's question.
        retrieved: The chunks retrieved for this question, in the order
            they should be presented (typically most-relevant first).

    Returns:
        The full user-turn text to send to the model.
    """
    if not retrieved:
        return (
            "No relevant context was found in the document collection for "
            f"the following question. Say that you don't have enough "
            f"information to answer it.\n\nQuestion: {question}"
        )

    context_blocks = []
    for i, item in enumerate(retrieved, start=1):
        context_blocks.append(
            f"[{i}] (source: {item.chunk.source})\n{item.chunk.text}"
        )
    context = "\n\n".join(context_blocks)

    return (
        "Context excerpts:\n\n"
        f"{context}\n\n"
        "---\n\n"
        f"Question: {question}\n\n"
        "Answer the question using only the context excerpts above, citing "
        "sources by their bracketed number."
    )


def call_claude(
    system: str,
    user_prompt: str,
    model: str = DEFAULT_MODEL,
    max_tokens: int = 1024,
    api_key: Optional[str] = None,
) -> str:
    """Call the Anthropic Messages API and return the response text.

    This is the single point of contact with the network / Anthropic SDK.
    Kept intentionally thin so it can be swapped out (dependency-injected)
    in tests via the ``call_fn`` parameter of :func:`generate_answer`.

    Args:
        system: The system prompt.
        user_prompt: The user-turn text (typically built with
            :func:`build_prompt`).
        model: The Claude model ID to use.
        max_tokens: Maximum tokens in the generated response.
        api_key: Explicit API key. If not provided, falls back to the
            ``ANTHROPIC_API_KEY`` environment variable (handled
            automatically by the ``anthropic`` client when no key is
            passed).

    Returns:
        The text of Claude's response.

    Raises:
        RuntimeError: If no API key is available (explicitly or via the
            ``ANTHROPIC_API_KEY`` environment variable).
    """
    if api_key is None and not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError(
            "No Anthropic API key found. Set the ANTHROPIC_API_KEY "
            "environment variable or pass api_key explicitly."
        )

    # Imported lazily so that importing this module (and running the
    # retrieval-only parts of the test suite) never requires the
    # `anthropic` package to be importable with network access configured.
    import anthropic

    client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    response = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user_prompt}],
    )
    for block in response.content:
        if block.type == "text":
            return block.text
    return ""


def generate_answer(
    question: str,
    retrieved: list[RetrievedChunk],
    call_fn: Callable[[str, str], str] = None,
    model: str = DEFAULT_MODEL,
) -> GeneratedAnswer:
    """Build a grounded prompt from retrieved chunks and generate an answer.

    Args:
        question: The user's question.
        retrieved: Chunks retrieved for this question (see
            :meth:`ragcli.retriever.TfidfRetriever.query`).
        call_fn: A callable ``(system, user_prompt) -> answer_text`` used to
            perform the actual generation call. Defaults to
            :func:`call_claude` (a real Anthropic API call). Tests pass a
            mock/fake here so no network access or API key is required.
        model: Model identifier recorded on the returned
            :class:`GeneratedAnswer` (informational only when ``call_fn``
            is overridden, since the override controls the real call).

    Returns:
        A :class:`GeneratedAnswer` with the answer text and the list of
        unique cited source documents.
    """
    if call_fn is None:
        call_fn = lambda system, user_prompt: call_claude(
            system, user_prompt, model=model
        )

    prompt = build_prompt(question, retrieved)
    answer_text = call_fn(_SYSTEM_PROMPT, prompt)

    seen: set[str] = set()
    sources: list[str] = []
    for item in retrieved:
        if item.chunk.source not in seen:
            seen.add(item.chunk.source)
            sources.append(item.chunk.source)

    return GeneratedAnswer(answer=answer_text, sources=sources, model=model)
