# Building and Testing Before You Publish

Publishing a broken package to PyPI is more painful than most mistakes in software
development, because **you cannot overwrite or delete a published version**. Once
`my-project==1.2.0` is uploaded, that exact file is permanently associated with that
version number — you can only "yank" it (mark it as not-recommended without fully
removing it) and publish a new version. This makes pre-publish verification worth the
extra ten minutes.

## Step 1: Install in editable mode and run your test suite

```bash
python -m venv .venv
source .venv/bin/activate      # on Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
```

`pip install -e .` ("editable install") links the installed package back to your source
tree, so changes to your code are immediately reflected without reinstalling — but,
critically, it exercises the *same* package-discovery logic that a real install does. If
your `pyproject.toml` packaging configuration is broken (missing package, wrong
`packages.find` `where`), an editable install often surfaces it immediately as an
`ImportError` when your tests try to import the package.

Run the full test suite at this point, not just a smoke test. If your tests import from
the installed package name (`from my_package import core`) rather than a relative path,
you get real assurance that packaging is correct.

## Step 2: Build the actual distribution artifacts

```bash
python -m pip install --upgrade build
python -m build
```

This produces two files in `dist/`:

- A **wheel** (`.whl`) — a pre-built, platform-appropriate (or "pure Python," which is
  the common case) binary distribution. This is what `pip install` uses by default when
  available.
- A **source distribution** (`.tar.gz`, "sdist") — the raw source, used as a fallback when
  no compatible wheel exists, and used by some downstream tools that need to inspect or
  rebuild from source.

## Step 3: Inspect what actually went into the wheel

This step catches the single most common publishing mistake: **shipping an incomplete or
bloated package.**

```bash
python -m zipfile -l dist/my_project-0.1.0-py3-none-any.whl
```

Check that:

- Every module you expect is present (no missing files due to a packaging misconfiguration).
- No test files, `.env` files, notebooks, or large data files are present that shouldn't
  ship to users. A wheel that accidentally includes your `tests/` directory or a stray
  `.ipynb_checkpoints/` folder is a common and avoidable embarrassment.
- The package's actual importable name matches what you documented.

## Step 4: Test-install the built artifact in a clean environment

Don't trust `pip install -e .` alone — it can mask packaging bugs because it's linking to
your working directory, not testing the built artifact. Test the real wheel in an isolated
environment:

```bash
python -m venv /tmp/test-install
source /tmp/test-install/bin/activate
pip install dist/my_project-0.1.0-py3-none-any.whl
python -c "import my_package; print(my_package.__version__)"
my-cli --help    # if you declared a console script entry point
deactivate
```

If this step fails, something is wrong with your `pyproject.toml` packaging
configuration — better to find out now than after publishing.

## Step 5: Publish to TestPyPI first

TestPyPI (`https://test.pypi.org/`) is a separate, fully functional instance of PyPI meant
exactly for this: a dry run before your first real release, or before any release you're
unsure about.

```bash
python -m pip install --upgrade twine
python -m twine upload --repository testpypi dist/*
pip install --index-url https://test.pypi.org/simple/ --no-deps my-project
```

`--no-deps` is important here: TestPyPI often doesn't have your dependencies available
(it's a separate index from real PyPI), so a normal install will fail on dependency
resolution even though your package itself is fine.

## A pre-publish checklist worth keeping nearby

- [ ] Tests pass against the installed package, not just relative imports.
- [ ] `python -m build` completes without warnings you don't understand.
- [ ] The wheel contents match what you expect (Step 3).
- [ ] Version number is bumped and does not already exist on PyPI.
- [ ] `README.md` renders correctly (PyPI renders it as the project description — check
      for broken relative links to images or other files, which work on GitHub but not on
      PyPI unless you use absolute URLs).
- [ ] `CHANGELOG.md`, if you maintain one, is updated.
- [ ] A test-install of the built wheel in a clean virtual environment succeeds.
