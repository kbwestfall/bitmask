# Implementation log: preparing `bitmask` for an astropy APE

This tracks the implementation of [`bitmask_to_astropy_plan.md`](bitmask_to_astropy_plan.md)
(revision 15). The plan isn't changed during implementation: every deviation from it is
recorded and discussed here, in the section for the phase where it arose, and listed in the
summary table at the end.

Paths follow the plan's convention: files in `claude/` are named relative to it, and every
other path is relative to the top of the repository, where commands are run.

## Status

| Phase | Status |
|---|---|
| 0. Astropy's conventions and dependency floors | In progress |
| 1. Correctness, robustness, the mask instance and selectors | Not started |
| 2. Definitions and output | Not started |
| 3. Replacing astropy's functions | Not started |
| 4. Documentation | Not started |
| 5. The astropy branch | Not started |
| 6. The APE | Not started |

## Phase 0: astropy's conventions and dependency floors

Started 2026-12-15, from commit `0f4c7cb`.

| Item (plan §3) | Status |
|---|---|
| 1. Formatting and linting | Done; awaiting its own commit |
| 2. One module | Not started |
| 3. Dependencies | Not started |
| 4. Tests | Not started |
| 5. Licensing | Not started |
| 6. `AGENTS.md` | Not started |
| 7. Keeping things running | Ongoing |

### Item 1: formatting and linting

**What was done.**
- **The configuration is copied from astropy `main`** (`4570def0d4`, 2026-12-15), in the same
  two parts:
  - `pyproject.toml` `[tool.ruff]`: astropy's `lint.extend-select`, its permanent
    `lint.ignore`, and its `flake8-annotations`, `flake8-comprehensions`, `isort` and
    `pydocstyle` (`convention = "numpy"`) settings. This replaces the old lint-only
    configuration (`E501`, `W505`).
  - `.ruff.toml`, which extends `pyproject.toml`: astropy's temporary `lint.ignore` list and
    `lint.unfixable`, copied verbatim, the import-alias convention, and the per-file ignores
    that apply here. `src/bitmask/*` gets astropy's `astropy/nddata/*` exclusion
    (`PLC0415`).
- **`.pre-commit-config.yaml`** has astropy's two ruff hooks (`ruff-check --fix
  --show-fixes`, `ruff-format`).
- **Lint fixes, applied by ruff:** import sorting (`I001`, 8), sorted `__all__` (`RUF022`,
  3), a blank line after class docstrings (`D204`, 7), redundant `pass` statements
  (`PIE790`, 3), and parentheses around implicit string concatenations in lists (`ISC004`,
  9, in the comparison scripts; ruff calls this fix unsafe, but it doesn't change any
  value).
- **`ruff format`** over the whole repository: 11 files.
- **Checks:** `ruff check` and `ruff format --check` are clean; the 111 tests pass; the
  comparison document's doctests pass; all five `bitmask_vs_nddata/` scripts run.

**The opening `"""` (Q-B).** As the plan expected, neither ruff's rules nor its formatter
moves it: every docstring still opens with `"""` alone on its line.

**Deviations, and why.**
- **D1. The formatter skips Markdown.** Ruff 0.17 also formats the Python blocks in Markdown
  files. Its first run rewrote five examples in the plan (removing their aligned comments and
  switching to double quotes) and one in `AGENTS.md`. Both files were restored from git, and
  `[tool.ruff.format] exclude = ["*.md"]` was added, which astropy's configuration doesn't
  have. The plan must not change, and the hand-aligned examples in `claude/` read better as
  they are. The README isn't affected either way: its examples are doctests, which the
  formatter leaves alone.
- **D2. `astropy` is listed as first-party for import sorting**, with `bitmask`
  (`known-first-party = ["astropy", "bitmask"]`; astropy lists `astropy` and
  `extension_helpers`). Inside astropy, `astropy` imports are first-party and sorted into
  their own block; listed as third-party here, they would be sorted in with `numpy`, and the
  file would no longer be identical in both places.
- **D3. Two per-directory exclusions astropy doesn't need:** `INP001` (implicit namespace
  package) for `tests/*`, which sits outside the package and isn't one, and for
  `claude/bitmask_vs_nddata/*`, a directory of scripts. Adding a `tests/__init__.py` instead
  would have changed how pytest imports the tests. Astropy's own `exclude` list and its
  per-file ignores for paths that don't exist here were left out.
- **D4. `minimum_dtype` carries `# noqa: PLR0911`** (seven `return` statements; the limit is
  six, and astropy doesn't exempt `nddata`). Restructuring it would have put a code change
  into the formatting change, and Phase 1 rewrites the function for `signed=` anyway (plan
  §4.5). The `noqa` is to be removed then.
- **D5. Lint fixes are in the same change as the reformat.** The plan asks for the reformat
  to be "one change with nothing else in it". The fixes above are part of adopting astropy's
  rule set (the same plan item) and change no behavior, so they're in the same change, which
  still contains nothing else.
- **D6. The pre-commit hook's ruff is `v0.17.7`,** this repository's version, not astropy's
  `v0.17.6`. `pre-commit` itself isn't added as a dependency (that would need agreement); the
  file only takes effect for someone who runs `pre-commit install`.

## Deviations from the plan

| # | Phase | Item | Deviation | Status |
|---|---|---|---|---|
| D1 | 0 | 1 | `ruff format` excludes Markdown (`*.md`) | Done |
| D2 | 0 | 1 | `astropy` is first-party for import sorting | Done |
| D3 | 0 | 1 | `INP001` excluded for `tests/*` and `claude/bitmask_vs_nddata/*` | Done |
| D4 | 0 | 1 | `# noqa: PLR0911` on `minimum_dtype`, until Phase 1 | Temporary |
| D5 | 0 | 1 | Lint fixes share the reformat's change | Done |
| D6 | 0 | 1 | Pre-commit uses ruff `v0.17.7`; `pre-commit` isn't a dependency | Done |
