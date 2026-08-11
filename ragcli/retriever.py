"""TF-IDF based retrieval over a set of text chunks.

Uses scikit-learn's ``TfidfVectorizer`` plus cosine similarity. This avoids
any embedding-model download, so building and querying the index works
fully offline. Only the generation step (calling the Anthropic API) needs
network access.
"""

from __future__ import annotations

from dataclasses import dataclass

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ragcli.chunking import Chunk


@dataclass(frozen=True)
class RetrievedChunk:
    """A chunk returned from a similarity search, with its score."""

    chunk: Chunk
    score: float


class TfidfRetriever:
    """Builds a TF-IDF index over chunks and retrieves the most similar ones.

    Example:
        >>> retriever = TfidfRetriever()
        >>> retriever.fit(chunks)
        >>> results = retriever.query("how do I publish to PyPI?", top_k=3)
    """

    def __init__(self, **vectorizer_kwargs) -> None:
        """Create a retriever.

        Args:
            **vectorizer_kwargs: Extra keyword arguments forwarded to
                ``sklearn.feature_extraction.text.TfidfVectorizer``. Useful
                for tuning ``stop_words``, ``ngram_range``, etc. without
                needing to subclass anything.
        """
        vectorizer_kwargs.setdefault("stop_words", "english")
        vectorizer_kwargs.setdefault("lowercase", True)
        self._vectorizer = TfidfVectorizer(**vectorizer_kwargs)
        self._matrix = None
        self._chunks: list[Chunk] = []
        self._is_fitted = False

    @property
    def is_fitted(self) -> bool:
        """Whether :meth:`fit` has been called with at least one chunk."""
        return self._is_fitted

    def fit(self, chunks: list[Chunk]) -> None:
        """Build the TF-IDF index over ``chunks``.

        Args:
            chunks: The chunks to index. Must be non-empty.

        Raises:
            ValueError: If ``chunks`` is empty.
        """
        if not chunks:
            raise ValueError("cannot fit a retriever on zero chunks")
        self._chunks = list(chunks)
        corpus = [c.text for c in self._chunks]
        self._matrix = self._vectorizer.fit_transform(corpus)
        self._is_fitted = True

    def query(self, question: str, top_k: int = 5) -> list[RetrievedChunk]:
        """Return the ``top_k`` chunks most similar to ``question``.

        Similarity is cosine similarity between the TF-IDF vector of the
        query and the TF-IDF vectors of the indexed chunks. Results are
        sorted by descending score. Chunks with zero similarity (no
        vocabulary overlap at all) are excluded, since they carry no
        useful signal for grounding a generated answer.

        Args:
            question: The user's natural-language query.
            top_k: Maximum number of results to return.

        Returns:
            A list of :class:`RetrievedChunk`, longest-similarity-first,
            with at most ``top_k`` entries. Returns an empty list if the
            retriever has not been fitted, if ``question`` is blank, or if
            no chunk has any similarity to the query.

        Raises:
            ValueError: If ``top_k`` is not positive.
        """
        if top_k <= 0:
            raise ValueError("top_k must be positive")
        if not self._is_fitted:
            return []
        if not question or not question.strip():
            return []

        query_vec = self._vectorizer.transform([question])
        scores = cosine_similarity(query_vec, self._matrix)[0]

        ranked = sorted(
            range(len(scores)), key=lambda i: scores[i], reverse=True
        )
        results: list[RetrievedChunk] = []
        for i in ranked[:top_k]:
            score = float(scores[i])
            if score <= 0.0:
                continue
            results.append(RetrievedChunk(chunk=self._chunks[i], score=score))
        return results

    def __len__(self) -> int:
        return len(self._chunks)
