# Project Layout for a Publishable Python Package

Before you write a line of packaging configuration, get the directory layout right. The
layout you choose affects how imports resolve during testing, how packaging tools discover
your code, and how easy it is to avoid a whole class of "works on my machine" bugs.

## The src layout (recommended)

```
my-project/
├── src/
│   └── my_package/
│       ├── __init__.py
│       ├── core.py
│       └── cli.py
├── tests/
│   ├── __init__.py
│   └── test_core.py
├── pyproject.toml
├── README.md
├── LICENSE
└── .gitignore
```

The key idea is that your importable package lives under `src/`, not at the repository
root. This is called the "src layout," as opposed to the "flat layout" where
`my_package/` sits directly next to `pyproject.toml`.

### Why src layout beats flat layout

With a flat layout, if you run `pytest` from the repository root, Python's import system
can pick up `my_package/` directly from the current working directory *without the package
ever having been installed*. This means your tests can pass locally while quietly relying
on files that would not be present in the installed wheel (a stray script, a config file
you forgot to include, a module you forgot to add to `packages=`). You only discover the
problem when a user `pip install`s your package and it breaks.

The src layout prevents this class of bug entirely: because `src/` is not on `sys.path` by
default, the only way `import my_package` succeeds during testing is if the package has
actually been installed (typically in editable mode — see below). This forces your test
environment to match what a real user experiences.

### Flat layout is still fine for simple cases

For a single-file script or a package you are not planning to distribute widely, the flat
layout is simpler and the risk described above is low. Use src layout when:

- You are publishing to PyPI.
- You have a test suite you care about.
- More than one person works on the project.

## Naming your package

- The **distribution name** (what people type into `pip install X`) can contain hyphens,
  e.g. `my-project`.
- The **import name** (what people type into `import X`) must be a valid Python
  identifier — underscores, not hyphens, e.g. `my_package`.
- These do not have to match, but users find it confusing when they don't. Prefer
  `pip install my-project` → `import my_package` (hyphen becomes underscore) over
  anything more surprising.
- Before committing to a name, check it is not already taken on PyPI
  (`https://pypi.org/project/<name>/`) and does not collide with a popular package close
  enough to cause typo-squatting confusion.

## Essential top-level files

| File | Purpose |
|---|---|
| `pyproject.toml` | Build configuration, dependencies, project metadata (see next doc) |
| `README.md` | Rendered on PyPI's project page — write it for that audience |
| `LICENSE` | A plain-text license file; also declared in `pyproject.toml` |
| `.gitignore` | Keep build artifacts, virtualenvs, and caches out of version control |
| `CHANGELOG.md` | Optional but strongly recommended once you have real users |

## What not to commit

Do not commit `build/`, `dist/`, `*.egg-info/`, `__pycache__/`, or a `.env` file with
secrets. A `.gitignore` tuned for Python projects should exclude all of these — see the
`.gitignore` shipped in this repository's own root for a working example that follows
this guide's own advice.

## A minimal `src/` package `__init__.py`

Keep `__init__.py` intentionally small. A common mistake is importing half the package's
internals into `__init__.py` "for convenience," which creates import-order fragility and
slows down `import my_package` for users who only need one submodule. Prefer:

```python
"""my_package: one-line description of what this package does."""

__version__ = "0.1.0"
```

Anything beyond a docstring and a version string should have a specific reason to be
there — e.g., re-exporting a small, stable public API surface that you are committed to
keeping backward compatible.
