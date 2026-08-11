"""Tests for ragcli.retriever. Real TF-IDF logic, no mocks needed."""

from __future__ import annotations

import pytest

from ragcli.chunking import Chunk
from ragcli.retriever import RetrievedChunk, TfidfRetriever


def make_chunk(text: str, source: str, index: int = 0) -> Chunk:
    return Chunk(
        text=text, source=source, chunk_index=index, start_char=0, end_char=len(text)
    )


@pytest.fixture
def sample_chunks() -> list[Chunk]:
    return [
        make_chunk(
            "Python packaging uses pyproject.toml to declare build "
            "configuration and project metadata for a distribution.",
            source="packaging.md",
        ),
        make_chunk(
            "To publish a package to PyPI, build the wheel and source "
            "distribution, then upload them with twine.",
            source="publishing.md",
        ),
        make_chunk(
            "Cats are small domesticated carnivorous mammals that are "
            "popular household pets around the world.",
            source="cats.md",
        ),
        make_chunk(
            "The command line interface should validate arguments and "
            "return non-zero exit codes on failure for scripting.",
            source="cli.md",
        ),
    ]


class TestFit:
    def test_fit_raises_on_empty_chunks(self):
        retriever = TfidfRetriever()
        with pytest.raises(ValueError):
            retriever.fit([])

    def test_is_fitted_false_before_fit(self):
        retriever = TfidfRetriever()
        assert retriever.is_fitted is False

    def test_is_fitted_true_after_fit(self, sample_chunks):
        retriever = TfidfRetriever()
        retriever.fit(sample_chunks)
        assert retriever.is_fitted is True

    def test_len_matches_number_of_chunks(self, sample_chunks):
        retriever = TfidfRetriever()
        retriever.fit(sample_chunks)
        assert len(retriever) == len(sample_chunks)


class TestQuery:
    def test_query_before_fit_returns_empty(self):
        retriever = TfidfRetriever()
        results = retriever.query("anything")
        assert results == []

    def test_query_returns_relevant_chunk_first(self, sample_chunks):
        retriever = TfidfRetriever()
        retriever.fit(sample_chunks)
        results = retriever.query("how do I publish a package to PyPI with twine?")
        assert len(results) > 0
        assert results[0].chunk.source == "publishing.md"

    def test_query_for_unrelated_topic_ranks_correct_chunk_first(self, sample_chunks):
        retriever = TfidfRetriever()
        retriever.fit(sample_chunks)
        results = retriever.query("tell me about domesticated cats and pets")
        assert len(results) > 0
        assert results[0].chunk.source == "cats.md"

    def test_results_sorted_by_descending_score(self, sample_chunks):
        retriever = TfidfRetriever()
        retriever.fit(sample_chunks)
        results = retriever.query("packaging and publishing to PyPI with pyproject.toml")
        scores = [r.score for r in results]
        assert scores == sorted(scores, reverse=True)

    def test_respects_top_k(self, sample_chunks):
        retriever = TfidfRetriever()
        retriever.fit(sample_chunks)
        results = retriever.query("packaging publishing cli cats pets", top_k=2)
        assert len(results) <= 2

    def test_top_k_must_be_positive(self, sample_chunks):
        retriever = TfidfRetriever()
        retriever.fit(sample_chunks)
        with pytest.raises(ValueError):
            retriever.query("anything", top_k=0)
        with pytest.raises(ValueError):
            retriever.query("anything", top_k=-1)

    def test_blank_query_returns_empty(self, sample_chunks):
        retriever = TfidfRetriever()
        retriever.fit(sample_chunks)
        assert retriever.query("") == []
        assert retriever.query("    ") == []

    def test_query_with_no_vocabulary_overlap_returns_empty(self, sample_chunks):
        retriever = TfidfRetriever()
        retriever.fit(sample_chunks)
        # Gibberish with no overlap with any indexed chunk's vocabulary
        # should produce zero cosine similarity everywhere.
        results = retriever.query("zzxxqqjjvvbbkk wwyyuuoo")
        assert results == []

    def test_returned_scores_are_between_zero_and_one(self, sample_chunks):
        retriever = TfidfRetriever()
        retriever.fit(sample_chunks)
        results = retriever.query("package publishing PyPI twine wheel")
        for r in results:
            assert 0.0 < r.score <= 1.0 + 1e-9

    def test_query_returns_retrieved_chunk_instances(self, sample_chunks):
        retriever = TfidfRetriever()
        retriever.fit(sample_chunks)
        results = retriever.query("cli exit codes")
        assert all(isinstance(r, RetrievedChunk) for r in results)
