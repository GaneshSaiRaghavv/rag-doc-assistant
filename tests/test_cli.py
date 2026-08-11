"""End-to-end tests for the ragcli CLI commands (ingest + ask).

`cmd_ask` is tested with the generation call monkeypatched so these run
without network access or an API key -- generator.py's own test suite is
what exercises the Anthropic call-mocking in detail.
"""

from __future__ import annotations

from pathlib import Path

import ragcli.cli as cli_module
from ragcli.generator import GeneratedAnswer


def write_docs(tmp_path: Path) -> Path:
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    (docs_dir / "a.md").write_text(
        "Python packaging with pyproject.toml describes build metadata. " * 20,
        encoding="utf-8",
    )
    (docs_dir / "b.md").write_text(
        "Publishing to PyPI requires building a wheel and using twine. " * 20,
        encoding="utf-8",
    )
    return docs_dir


class TestCmdIngest:
    def test_ingest_creates_cache_file(self, tmp_path):
        docs_dir = write_docs(tmp_path)
        cache_dir = tmp_path / ".cache"

        exit_code = cli_module.cmd_ingest(str(docs_dir), cache_dir=str(cache_dir))

        assert exit_code == 0
        cache_file = cache_dir / cli_module.INDEX_FILE_NAME
        assert cache_file.exists()
        assert cache_file.stat().st_size > 0

    def test_ingest_missing_dir_returns_error_code(self, tmp_path):
        exit_code = cli_module.cmd_ingest(
            str(tmp_path / "does_not_exist"), cache_dir=str(tmp_path / ".cache")
        )
        assert exit_code == 1

    def test_ingest_empty_dir_returns_error_code(self, tmp_path):
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()
        exit_code = cli_module.cmd_ingest(
            str(empty_dir), cache_dir=str(tmp_path / ".cache")
        )
        assert exit_code == 1

    def test_ingest_cache_contains_chunks_from_both_docs(self, tmp_path):
        docs_dir = write_docs(tmp_path)
        cache_dir = tmp_path / ".cache"
        cli_module.cmd_ingest(str(docs_dir), cache_dir=str(cache_dir))

        chunks = cli_module._chunks_from_json(
            (cache_dir / cli_module.INDEX_FILE_NAME).read_text(encoding="utf-8")
        )
        sources = {c.source for c in chunks}
        assert sources == {"a.md", "b.md"}


class TestCmdAsk:
    def test_ask_without_prior_ingest_returns_error_code(self, tmp_path):
        exit_code = cli_module.cmd_ask(
            "any question", cache_dir=str(tmp_path / ".no_cache")
        )
        assert exit_code == 1

    def test_ask_calls_generate_answer_and_prints_result(self, tmp_path, monkeypatch, capsys):
        docs_dir = write_docs(tmp_path)
        cache_dir = tmp_path / ".cache"
        cli_module.cmd_ingest(str(docs_dir), cache_dir=str(cache_dir))

        fake_result = GeneratedAnswer(
            answer="Use twine to upload your package.",
            sources=["b.md"],
            model="claude-sonnet-5",
        )
        monkeypatch.setattr(
            cli_module, "generate_answer", lambda *a, **kw: fake_result
        )

        exit_code = cli_module.cmd_ask(
            "How do I publish to PyPI?", cache_dir=str(cache_dir)
        )

        assert exit_code == 0
        captured = capsys.readouterr()
        assert "Use twine to upload your package." in captured.out
        assert "b.md" in captured.out

    def test_ask_propagates_runtime_error_as_exit_code_one(self, tmp_path, monkeypatch):
        docs_dir = write_docs(tmp_path)
        cache_dir = tmp_path / ".cache"
        cli_module.cmd_ingest(str(docs_dir), cache_dir=str(cache_dir))

        def raise_runtime_error(*args, **kwargs):
            raise RuntimeError("No Anthropic API key found.")

        monkeypatch.setattr(cli_module, "generate_answer", raise_runtime_error)

        # Use a question that actually overlaps the indexed vocabulary so
        # retrieval returns results and generate_answer is reached.
        exit_code = cli_module.cmd_ask(
            "How do I publish a package to PyPI?", cache_dir=str(cache_dir)
        )
        assert exit_code == 1


class TestArgParser:
    def test_ingest_subcommand_parses(self):
        parser = cli_module.build_parser()
        args = parser.parse_args(["ingest", "some/docs"])
        assert args.command == "ingest"
        assert args.docs_dir == "some/docs"

    def test_ask_subcommand_parses(self):
        parser = cli_module.build_parser()
        args = parser.parse_args(["ask", "what is this?"])
        assert args.command == "ask"
        assert args.question == "what is this?"
        assert args.top_k == cli_module.DEFAULT_TOP_K

    def test_ask_subcommand_with_options(self):
        parser = cli_module.build_parser()
        args = parser.parse_args(
            ["ask", "question", "--top-k", "10", "--model", "claude-opus-5"]
        )
        assert args.top_k == 10
        assert args.model == "claude-opus-5"
