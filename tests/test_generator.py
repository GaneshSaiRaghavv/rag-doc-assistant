"""Tests for ragcli.generator.

The Anthropic API call is mocked throughout -- these tests run with zero
network access and require no ANTHROPIC_API_KEY.
"""

from __future__ import annotations

import os
from unittest.mock import MagicMock, patch

import pytest

from ragcli.chunking import Chunk
from ragcli.generator import (
    GeneratedAnswer,
    build_prompt,
    call_claude,
    generate_answer,
)
from ragcli.retriever import RetrievedChunk


def make_retrieved(text: str, source: str, score: float = 0.9) -> RetrievedChunk:
    chunk = Chunk(
        text=text, source=source, chunk_index=0, start_char=0, end_char=len(text)
    )
    return RetrievedChunk(chunk=chunk, score=score)


class TestBuildPrompt:
    def test_prompt_includes_question(self):
        prompt = build_prompt("What is TF-IDF?", [])
        assert "What is TF-IDF?" in prompt

    def test_empty_retrieved_list_produces_no_context_message(self):
        prompt = build_prompt("What is TF-IDF?", [])
        assert "No relevant context" in prompt

    def test_prompt_includes_chunk_text_and_source(self):
        retrieved = [make_retrieved("TF-IDF stands for term frequency.", "tfidf.md")]
        prompt = build_prompt("What is TF-IDF?", retrieved)
        assert "TF-IDF stands for term frequency." in prompt
        assert "tfidf.md" in prompt

    def test_prompt_numbers_multiple_sources(self):
        retrieved = [
            make_retrieved("first excerpt", "a.md"),
            make_retrieved("second excerpt", "b.md"),
        ]
        prompt = build_prompt("question", retrieved)
        assert "[1]" in prompt
        assert "[2]" in prompt
        assert "a.md" in prompt
        assert "b.md" in prompt


class TestGenerateAnswerWithMockedCallFn:
    def test_generate_answer_uses_call_fn_not_network(self):
        retrieved = [make_retrieved("some content", "doc.md")]
        mock_call = MagicMock(return_value="This is the generated answer.")

        result = generate_answer("a question", retrieved, call_fn=mock_call)

        assert isinstance(result, GeneratedAnswer)
        assert result.answer == "This is the generated answer."
        mock_call.assert_called_once()

    def test_generate_answer_collects_unique_sources_in_order(self):
        retrieved = [
            make_retrieved("chunk 1", "b.md"),
            make_retrieved("chunk 2", "a.md"),
            make_retrieved("chunk 3", "b.md"),  # duplicate source
        ]
        mock_call = MagicMock(return_value="answer text")

        result = generate_answer("question", retrieved, call_fn=mock_call)

        assert result.sources == ["b.md", "a.md"]

    def test_generate_answer_with_no_retrieved_chunks(self):
        mock_call = MagicMock(return_value="I don't have enough information.")
        result = generate_answer("obscure question", [], call_fn=mock_call)
        assert result.sources == []
        assert result.answer == "I don't have enough information."

    def test_generate_answer_passes_system_and_prompt_to_call_fn(self):
        retrieved = [make_retrieved("relevant text", "doc.md")]
        captured = {}

        def fake_call(system: str, prompt: str) -> str:
            captured["system"] = system
            captured["prompt"] = prompt
            return "ok"

        generate_answer("my question", retrieved, call_fn=fake_call)

        assert "context" in captured["system"].lower() or "cite" in captured["system"].lower()
        assert "my question" in captured["prompt"]
        assert "relevant text" in captured["prompt"]

    def test_generate_answer_records_model_name(self):
        mock_call = MagicMock(return_value="answer")
        result = generate_answer(
            "q", [], call_fn=mock_call, model="claude-sonnet-5"
        )
        assert result.model == "claude-sonnet-5"


class TestCallClaudeRaisesWithoutApiKey:
    def test_raises_runtime_error_when_no_api_key_available(self, monkeypatch):
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        with pytest.raises(RuntimeError):
            call_claude("system prompt", "user prompt", api_key=None)


class TestCallClaudeMockedSdk:
    def test_call_claude_returns_text_from_mocked_client(self, monkeypatch):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-test-key-not-real")

        fake_text_block = MagicMock()
        fake_text_block.type = "text"
        fake_text_block.text = "mocked response text"

        fake_response = MagicMock()
        fake_response.content = [fake_text_block]

        fake_client = MagicMock()
        fake_client.messages.create.return_value = fake_response

        fake_anthropic_module = MagicMock()
        fake_anthropic_module.Anthropic.return_value = fake_client

        with patch.dict("sys.modules", {"anthropic": fake_anthropic_module}):
            result = call_claude("system", "user prompt")

        assert result == "mocked response text"
        fake_client.messages.create.assert_called_once()
        _, kwargs = fake_client.messages.create.call_args
        assert kwargs["system"] == "system"
        assert kwargs["messages"] == [{"role": "user", "content": "user prompt"}]

    def test_call_claude_returns_empty_string_when_no_text_block(self, monkeypatch):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-test-key-not-real")

        fake_non_text_block = MagicMock()
        fake_non_text_block.type = "tool_use"

        fake_response = MagicMock()
        fake_response.content = [fake_non_text_block]

        fake_client = MagicMock()
        fake_client.messages.create.return_value = fake_response

        fake_anthropic_module = MagicMock()
        fake_anthropic_module.Anthropic.return_value = fake_client

        with patch.dict("sys.modules", {"anthropic": fake_anthropic_module}):
            result = call_claude("system", "user prompt")

        assert result == ""
