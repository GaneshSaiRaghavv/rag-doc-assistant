# Designing a Good CLI Entry Point and Maintaining Backward Compatibility

A package that ships a command-line interface is judged on more than whether the
underlying library code works — the CLI is often the first thing a new user touches. This
document covers CLI structure conventions and how to evolve a public interface (CLI or
library API) without breaking your users.

## Choosing a CLI framework

For a small-to-medium CLI, two reasonable choices dominate:

- **`argparse`** — part of the standard library, zero extra dependencies. Best when you
  want to minimize your package's dependency footprint, or when the CLI is a secondary
  feature of a library that's primarily used programmatically.
- **`click`** — a third-party dependency, but meaningfully nicer ergonomics for
  multi-command CLIs (subcommands, automatic `--help` generation with better formatting,
  composable decorators, built-in support for prompts and progress bars).

Either is a fine choice; don't reach for a heavier framework unless you have a specific
need (very complex nested subcommands, plugin architecture, etc.).

## Structuring subcommands

Whichever framework you choose, the entry-point function should do argument parsing and
dispatch only — not business logic. Put business logic in the library modules so it's
independently testable and usable without going through the CLI at all.

```python
# ragcli/cli.py — sketch, not the actual implementation
def main():
    args = parse_args()
    if args.command == "ingest":
        do_ingest(args.docs_dir)
    elif args.command == "ask":
        do_ask(args.question)
```

`do_ingest` and `do_ask` should be plain functions that don't touch `sys.argv` — that way
they're testable with ordinary function calls and reusable if you ever add a second
interface (a web API, for instance) around the same library.

## `--help` text is documentation

Every subcommand and every argument should have a `help=` string. Users decide whether
your tool does what they need by skimming `--help` output before reading any external
docs. Treat it as seriously as you'd treat a docstring.

## Exit codes

Return (or `sys.exit()` with) a non-zero exit code on failure. Scripts and CI pipelines
that call your CLI rely on this to detect errors — a CLI that always exits `0` even after
printing an error message is broken for any automated caller, even if it "looks" fine to
a human running it interactively.

## Caching expensive setup between invocations

If your CLI has an expensive one-time step (building an index, downloading a model,
compiling something), split it into an explicit subcommand (`mytool build-index`) rather
than doing it implicitly and silently on every invocation of every other subcommand. This
gives users control over when the expensive work happens and makes it obvious in profiling
or debugging when that step is the bottleneck. Cache the result to disk (e.g., in a
`.mytool_cache/` directory or a well-documented location) and have subsequent commands
load the cached artifact, invalidating it only when the underlying inputs change (compare
a hash or timestamp of the source data against what was cached).

## Backward compatibility once you have users

Once your CLI or library API has real users, breaking changes have a cost you don't pay
alone — every downstream user pays it too. Practical rules:

- **Deprecate before removing.** Add a `DeprecationWarning` (library) or a printed
  deprecation notice (CLI) for at least one minor version before actually removing
  something.
- **Additive changes are (usually) safe.** Adding a new optional CLI flag, a new
  subcommand, or a new optional function parameter with a sensible default rarely breaks
  existing callers.
- **Renaming is a breaking change**, even if the new name is objectively better. If you
  must rename, keep the old name working as an alias for at least one deprecation cycle.
- **Changing a default value's behavior** is a subtle but real breaking change — a user
  who never passed that argument explicitly is affected without touching their own code.
  Consider this every time you're tempted to "just improve the default."
- Follow semantic versioning strictly enough that users can trust the version number:
  bump `MAJOR` for any breaking change, no exceptions, even a "small" one.

## Testing CLIs

Test the underlying functions directly (fast, precise, easy to assert on). For an
end-to-end smoke test of the actual entry point, most frameworks provide a test runner
that invokes your CLI in-process and captures stdout/stderr/exit code without spawning a
real subprocess — much faster than shelling out, and still exercises the real argument
parsing path. Reserve a small number of true subprocess-level tests (actually invoking the
installed console script) for verifying the packaging's `[project.scripts]` entry point
itself works, since that's the one thing an in-process test can't verify.
