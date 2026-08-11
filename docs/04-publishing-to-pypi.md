# Publishing to PyPI

This document covers the actual upload process, authentication, and versioning discipline
once you've built and verified your package (see the previous doc in this series).

## Creating a PyPI account and API token

1. Register at `https://pypi.org/account/register/`. Enable two-factor authentication —
   PyPI has required 2FA for new accounts and for maintainers of popular packages for
   some time, and it's good practice regardless.
2. Generate an **API token** rather than using your username/password for uploads:
   Account Settings → API tokens → "Add API token." Scope the token to a single project
   where possible (you can create a project-scoped token immediately after your first
   upload, once the project exists on PyPI).
3. Store the token securely. A token looks like `pypi-AgEIcHlwaS5vcmc...`. Never commit it
   to version control, and never paste it into a chat log, issue, or public gist.

## Authenticating with twine

The recommended approach is to store credentials in `~/.pypirc` or, better, use
environment variables so nothing touches disk in plaintext longer than necessary:

```bash
export TWINE_USERNAME=__token__
export TWINE_PASSWORD=pypi-AgEIcHlwaS5vcmc...   # your actual token
python -m twine upload dist/*
```

Note that the username is literally the string `__token__` when authenticating with an
API token — this is not a placeholder, it's what PyPI expects.

For CI/CD (e.g., GitHub Actions), store the token as a repository secret and reference it
in your workflow rather than hardcoding it. Even better, modern PyPI supports **Trusted
Publishing** via OpenID Connect, which lets a GitHub Actions workflow publish without any
long-lived token at all — configure it under your PyPI project's "Publishing" settings by
linking the specific GitHub repository and workflow file. This is the most secure option
for automated releases and eliminates an entire category of token-leak risk.

## The upload itself

```bash
python -m build
python -m twine upload dist/*
```

`twine upload` validates your package metadata before sending it (catching some
`README.md` rendering issues, missing required fields, etc.) and uses HTTPS with your
token for authentication.

## Versioning discipline

You cannot re-upload a file for a version number that already exists — PyPI rejects it
outright, even if you delete the local file and try again with different contents. This
means:

- **Always bump the version before publishing**, even for a tiny fix. There is no "just
  fix it and re-upload" path.
- If you truly published something broken, use `twine`'s support for
  [yanking a release](https://pypi.org/help/#yanked) (via the PyPI web UI: project →
  "Manage" → find the release → "Options" → "Yank release"). A yanked release stays
  installable by explicit version pin (so nobody's exact requirements file breaks) but is
  excluded from normal dependency resolution (so new installs won't pick it up).
- Consider adopting a pre-release convention for anything you're not fully confident in:
  `0.2.0rc1`, `0.2.0.dev3`. These sort correctly per PEP 440 and won't be installed by a
  bare `pip install my-project` unless the user passes `--pre`.

## After publishing

- Verify the install works from the real index (not just TestPyPI):
  `pip install my-project==0.1.0` in a clean environment.
- Tag the release in git (`git tag v0.1.0 && git push --tags`) so the PyPI version and
  the git history stay traceable to each other.
- If you have a GitHub repository, consider creating a matching GitHub Release with
  release notes — this is a separate step from PyPI publishing but is what most users
  actually read when deciding whether to upgrade.

## What to do differently for a first release vs. a mature project

A brand-new package can be relatively loose about process — you're the only user, and
mistakes are cheap. Once other projects depend on yours, tighten up:

- Automate the build-test-publish sequence in CI so it's not a manual, error-prone
  sequence of commands run from memory.
- Never publish from a dirty working directory (uncommitted changes) — tag the exact
  commit you're releasing.
- Write a `CHANGELOG.md` entry as part of the same commit/PR that bumps the version, not
  as an afterthought.
