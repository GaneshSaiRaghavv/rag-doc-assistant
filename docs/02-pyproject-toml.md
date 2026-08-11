# Writing pyproject.toml

`pyproject.toml` is the single configuration file modern Python packaging tools read. It
replaced the older combination of `setup.py`, `setup.cfg`, and `MANIFEST.in` for the vast
majority of projects. This guide covers the `[project]` table (PEP 621, the
tool-independent metadata format) with `setuptools` as the build backend, since that is
the most common and most portable choice for a new project in 2026.

## Minimal working example

```toml
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "my-project"
version = "0.1.0"
description = "A short, one-sentence description of what this package does."
readme = "README.md"
requires-python = ">=3.9"
license = { text = "MIT" }
authors = [
    { name = "Your Name", email = "you@example.com" }
]
dependencies = [
    "requests>=2.31",
]

[project.urls]
Homepage = "https://github.com/yourname/my-project"
Repository = "https://github.com/yourname/my-project"
Issues = "https://github.com/yourname/my-project/issues"

[tool.setuptools.packages.find]
where = ["src"]
```

## Field-by-field notes

**`name`** — the distribution name on PyPI. Lowercase, hyphens allowed. This is
case-insensitive and normalizes hyphens/underscores/dots as equivalent on PyPI, so
`My-Project` and `my_project` would collide with `my-project`.

**`version`** — follow [Semantic Versioning](https://semver.org/): `MAJOR.MINOR.PATCH`.
Increment `MAJOR` for breaking changes, `MINOR` for backward-compatible features, `PATCH`
for backward-compatible bug fixes. Start new projects at `0.1.0`, not `1.0.0` — reserve
`1.0.0` for the point where you're committing to API stability.

**`requires-python`** — the minimum Python version you support. Setting this accurately
matters: PyPI and pip use it to prevent installing your package on incompatible
interpreters. Don't just copy a value from another project; test on your stated minimum.

**`dependencies`** — runtime dependencies, each as a
[PEP 508](https://peps.python.org/pep-0508/) requirement string. Pin a *lower* bound
(`requests>=2.31`) when you rely on a feature introduced in that version. Avoid pinning
exact versions (`requests==2.31.0`) in a *library's* dependencies — that forces every
downstream consumer to match your exact pin and causes dependency resolution conflicts.
Exact pins belong in application `requirements.txt` files (deployable apps), not in
library packaging metadata.

**`[project.optional-dependencies]`** — extras that aren't needed for core functionality:

```toml
[project.optional-dependencies]
dev = ["pytest>=7", "black", "mypy"]
docs = ["sphinx"]
```

Installed with `pip install my-project[dev]`.

## Dynamic version from a single source

Hardcoding the version string in two places (`pyproject.toml` and `__init__.py`) means
they will eventually drift. Use `setuptools`'s dynamic version support to read it from
one place:

```toml
[project]
name = "my-project"
dynamic = ["version"]

[tool.setuptools.dynamic]
version = { attr = "my_package.__version__" }
```

Now `my_package/__init__.py`'s `__version__ = "0.1.0"` is the single source of truth, and
`pyproject.toml` reads from it at build time.

## Entry points (CLI commands)

If your package should install a command-line tool (so `pip install my-project` makes
`my-cli` available on the user's `PATH`), declare it under `[project.scripts]`:

```toml
[project.scripts]
my-cli = "my_package.cli:main"
```

This means: after installation, running `my-cli` in a shell calls the `main()` function in
`my_package/cli.py`. See the CLI design doc in this knowledge base for how to structure
that entry point.

## Common mistakes

- **Forgetting `[tool.setuptools.packages.find]`** when using the src layout — without it,
  setuptools may not find your package under `src/`, and you get an installed package with
  no modules in it.
- **Listing test/dev tools as runtime `dependencies`** instead of `optional-dependencies`
  — this forces every user of your library to install `pytest` just to use it.
- **Not testing an actual build** before publishing — always run `python -m build` and
  inspect the resulting wheel's contents before uploading (see the publishing doc).
