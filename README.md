# rag-doc-assistant

A small, dependency-light command-line tool that does Retrieval-Augmented Generation
(RAG) over a local folder of Markdown documents. Retrieval is pure TF-IDF via
scikit-learn — no embedding model to download, so indexing and searching work fully
offline. Only the final answer-generation step calls out to the Claude API.

The included knowledge base (`docs/`) is a practical guide to Python packaging and
publishing to PyPI, written specifically for this project so the retrieval and
generation demo has real, useful content to answer questions about.

## Architecture

```
 docs/*.md
     │
     │  1. ingest  (ragcli.cli.cmd_ingest)
     ▼
 ┌─────────────┐
 │  chunking.py │  split each document into overlapping ~800-char chunks
 └─────┬───────┘
       │
       ▼
 .ragcli_cache/chunks.json     (cached chunk list — no re-chunking on every ask)
       │
       │  2. ask "<question>"  (ragcli.cli.cmd_ask)
       ▼
 ┌─────────────┐
 │ retriever.py │  TfidfVectorizer.fit_transform(chunks) + cosine_similarity(query)
 └─────┬───────┘
       │  top-k most relevant chunks
       ▼
 ┌─────────────┐
 │ generator.py │  build_prompt(question, chunks) → grounded prompt with [1] [2] citations
 └─────┬───────┘
       │
       ▼
   Claude API (anthropic SDK)
       │
       ▼
  answer text + cited sources printed to stdout
```

Each stage is a plain, importable module with no hidden state:

- **`ragcli/chunking.py`** — splits raw text into overlapping chunks. Pure functions,
  no I/O.
- **`ragcli/retriever.py`** — wraps `sklearn.feature_extraction.text.TfidfVectorizer`
  and cosine similarity to rank chunks against a query.
- **`ragcli/generator.py`** — builds a grounded prompt from retrieved chunks and calls
  the Anthropic Messages API. The actual API call (`call_claude`) is a small, injectable
  function so `generate_answer` can be tested with a mock and no network access.
- **`ragcli/cli.py`** — argument parsing and the `ingest` / `ask` subcommands. Delegates
  all real work to the modules above.

## Setup

```bash
git clone https://github.com/GaneshSaiRaghavv/rag-doc-assistant.git
cd rag-doc-assistant
python -m venv .venv
source .venv/bin/activate      # on Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -e .
```

Set your Anthropic API key (only needed for the `ask` command's generation step —
`ingest` and retrieval work entirely offline):

```bash
export ANTHROPIC_API_KEY="sk-ant-..."     # on Windows (PowerShell): $env:ANTHROPIC_API_KEY="sk-ant-..."
```

## Usage

### 1. Build the index

```bash
$ ragcli ingest docs/
Ingested 5 document(s) into 36 chunk(s). Cache written to .ragcli_cache/chunks.json
```

This reads every `.md` file in `docs/`, splits it into overlapping chunks, and caches
the chunk list to `.ragcli_cache/chunks.json` so subsequent `ask` calls don't need to
re-read and re-chunk the documents.

### 2. Ask a question

```bash
$ ragcli ask "How do I authenticate with PyPI when uploading with twine?"
Retrieved sources:
  - 04-publishing-to-pypi.md (score=0.212)
  - 02-pyproject-toml.md (score=0.186)
  - 03-building-and-testing.md (score=0.185)
  - 04-publishing-to-pypi.md (score=0.170)

To authenticate with PyPI when uploading with twine, use an API token rather
than your username and password [1]. Generate a token from Account Settings →
API tokens on pypi.org, then set the username to the literal string
`__token__` and the password to the token itself, either via environment
variables (TWINE_USERNAME and TWINE_PASSWORD) or in a ~/.pypirc file [1]. For
CI/CD pipelines such as GitHub Actions, PyPI's Trusted Publishing via OpenID
Connect is recommended instead, since it avoids storing any long-lived token
at all [1].

Sources: 04-publishing-to-pypi.md
```

### Options

```bash
ragcli ask "<question>" [--top-k N] [--model MODEL_ID] [--cache-dir DIR]
ragcli ingest <docs_dir> [--cache-dir DIR]
```

- `--top-k` (default 4) — number of chunks retrieved for grounding.
- `--model` — override the Claude model used for generation (default: `claude-sonnet-5`).
- `--cache-dir` — where the chunk cache is read from/written to (default: `.ragcli_cache`).

## Running the tests

```bash
pip install -r requirements.txt
pytest
```

`chunking.py` and `retriever.py` are tested with real logic and no mocks — chunk
boundaries, overlap, and TF-IDF ranking are all exercised directly. `generator.py`'s
tests mock the Anthropic API call (`call_claude` is injected via the `call_fn`
parameter of `generate_answer`), so the entire suite runs with **zero network access
and no API key required**.

## Project layout

```
rag-doc-assistant/
├── docs/                    # sample knowledge base (Python packaging guide)
├── ragcli/
│   ├── chunking.py          # text -> overlapping chunks
│   ├── retriever.py         # TF-IDF index + cosine-similarity search
│   ├── generator.py         # grounded prompt + Claude API call
│   └── cli.py                # `ragcli ingest` / `ragcli ask`
├── tests/
│   ├── test_chunking.py
│   ├── test_retriever.py
│   ├── test_generator.py    # Anthropic API call mocked
│   └── test_cli.py
├── requirements.txt
├── LICENSE
└── README.md
```

## License

MIT — see [LICENSE](LICENSE).
