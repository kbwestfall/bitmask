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
| 0. Astropy's conventions and dependency floors | Done; items 2–6 awaiting commit |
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
| 1. Formatting and linting | Done; committed as `376e818` |
| 2. One module | Done; awaiting commit |
| 3. Dependencies | Done; awaiting commit |
| 4. Tests | Done; awaiting commit |
| 5. Licensing | Done; awaiting commit |
| 6. `AGENTS.md` | Done; awaiting commit |
| 7. Keeping things running | Ongoing |
| 8. Continuous integration (added; D12) | Done locally; awaiting commit and first CI run |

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

### Item 2: one module

**What was done.** `BitMaskError`, `BitMaskCodingError` and `BitMaskWarning` moved into
`src/bitmask/bitmask.py`, after `RETIRED_BIT_PREFIX`, and joined its `__all__`.
`src/bitmask/exceptions.py` is deleted (with `git rm`, so the deletion is staged), and
`__init__.py` imports everything from `.bitmask`. The module's attribution note now also names
`dc3/pkg/exceptions.py` and `pypeit/pkg/exceptions.py`, and `licenses/README.md` was updated
to match.

**Deviations, and why.**
- **D7. Two tracebacks in `bitmask_vs_nddata.md` were edited.** The exceptions are now
  `bitmask.bitmask.BitMaskError`, not `bitmask.exceptions.BitMaskError`, and doctest compares
  the module path, so the document's doctests failed. The plan leaves the document as a
  record until Phase 4, but its doctests are part of the verification, so only the module
  path in those two lines changed.

### Item 3: dependencies

**What was done.**
- `pyproject.toml`: `requires-python = ">=3.12"`, and `dependencies` are `astropy>=6.1` and
  `numpy>=2.0`. The `fits` extra is gone, and astropy has left the `dev` group. `uv.lock` was
  regenerated.
- `from astropy.io import fits` is at the top of `bitmask.py`. `BitMask.to_header` no longer
  catches `ImportError`, its docstrings no longer say that a new header needs astropy, and the
  module docstring no longer calls astropy optional. The test of the missing-astropy message
  (`test_to_header_without_astropy_says_how_to_install_it`) is removed with the behavior.
- README: the `[fits]` install command and the note that FITS headers need the extra are
  removed, and the requirements now read Python 3.12, numpy 2.0 and astropy 6.1.
- `CHANGELOG.md`: the unreleased entry that made astropy optional was replaced, not
  contradicted by a new one. Entries were also added for the module merge and for adopting
  astropy's style (item 1).

**The floors were tested.** With `--resolution lowest-direct` on Python 3.12, uv installed
numpy 2.0.0 and astropy 6.1.0, and all the tests pass (also with `-W error`). Astropy 6.1 is
the floor because it is the first release that supports numpy 2.0; 6.0 was built against
numpy 1.

**Deviations, and why.**
- **D8. The floors are tested on Python 3.12, in a throwaway environment.** The plan's command
  is `uv run --resolution lowest-direct pytest`. Run as written, it would use the pinned 3.13,
  for which numpy 2.0.0 has no wheels (3.13 support arrived in numpy 2.1), and it would
  downgrade `.venv`. It also rewrites `uv.lock` to the lowest versions. The command used is:

  ```
  UV_PROJECT_ENVIRONMENT=<scratch dir> uv run --python 3.12 --resolution lowest-direct pytest
  ```

  followed by restoring `uv.lock`. `AGENTS.md` now records this recipe (item 6).

### Item 4: tests

**What was done.** `tests/test_bitmask.py` was converted to astropy's style, testing the same
API:
- astropy's license comment opens the file;
- array comparisons use `numpy.testing.assert_array_equal`, with the assert message passed as
  `err_msg` (11 `np.array_equal` checks and 6 `np.all(value == n)` checks);
- the loop over 1 to 64 bits in `test_minimum_dtype_holds_every_bit` is now a
  `pytest.mark.parametrize`, which is why the count went from 110 tests to 236;
- `pytest.raises(AttributeError)` has a `match`;
- `ruff format` was rerun on the file.

Astropy runs its tests with warnings turned into errors (`filterwarnings = ["error"]`), and
the suite passes with `uv run pytest -W error`, on the current versions and at the floors.

**Deviations, and why.**
- **D9. The license comment points to `LICENSE.md`**, this repository's license file, rather
  than astropy's `LICENSE.rst`. So in Phase 5 that line changes along with the import line,
  which is one more line than the plan's "only the import line changed".
- **D10. The `recwarn` checks stay.** Five tests check that nothing warned with
  `assert len(recwarn.list) == 0`. Astropy has no single idiom for this: it mostly relies on
  its global warnings-as-errors setting, and uses `recwarn` and
  `warnings.simplefilter("error")` a handful of times each. Keeping `recwarn` keeps the
  messages on the asserts that `AGENTS.md` requires.

### Item 5: licensing

**What was done.** `licenses/ASTROPY_LICENSE.md` is a copy of astropy's `LICENSE.rst`, and
`licenses/README.md` says what came from astropy: so far only the `ruff` configuration in
`pyproject.toml` and `.ruff.toml`, each of which says so in a comment. No astropy code has been
adapted yet; that starts in Phase 3, and each module that adapts it gets its own attribution
note. `license-files = ["LICENSE.md", "licenses/*"]` already ships the new file.

### Item 6: `AGENTS.md`

**What was done, as the plan describes:**
- The formatting rules (99/79 columns, hand wrapping, quotes, no `ruff format`) are replaced
  by astropy's style, applied with `ruff format` and `ruff check`.
- The notes on the `fits` extra, on astropy being in two places, and on importing astropy
  lazily are removed. The Python and numpy floors are updated.
- "No nested functions" is now a preference, and the 79-column docstring limit is gone
  (Q-B).
- Everything else stays, including the `"""` on its own line, no NaN, explicit condition
  checks, `None` first, keyword arguments, `pathlib`, sorted listings and assert messages.

**Deviations, and why.**
- **D11. `AGENTS.md` gained a few rules the plan doesn't list:**
  - docstrings, comments and strings are wrapped by hand to 88 columns, because astropy
    turns off `E501` and the formatter doesn't wrap them;
  - `ruff check --fix` is allowed, but `--unsafe-fixes` only after looking at each fix;
  - the Markdown exclusion (D1) and the pre-commit note (D6);
  - the recipe for testing the floors (D8);
  - astropy's test style: `assert_array_equal` with `err_msg`, `parametrize` rather than
    loops, `match` on `raises` and `warns`, and passing with `-W error`.

  Each of these records a Phase 0 decision, so that later phases follow it.

### Verification at the end of Phase 0

- `uv run ruff check`: all checks pass. `uv run ruff format --check`: 8 files already
  formatted.
- `uv run pytest`: 236 passed, including the README doctests; also with `-W error`.
- The doctests of `bitmask_vs_nddata.md`: 1 passed.
- All five `bitmask_vs_nddata/` scripts run.
- The floors (D8): 236 passed with numpy 2.0.0 and astropy 6.1.0 on Python 3.12, with
  `-W error`.

**Left open, now closed.** `pyproject.toml` had the placeholder `description = "Add your
description here"`, which the plan doesn't mention. The user has since filled it in.

### Item 8 (added): continuous integration

**Why it was added (D12).** The plan has no CI. The user asked for GitHub Actions that run
the tests on every supported Python version, modeled on astropy's CI, to simplify the
eventual move. It belongs in Phase 0:
- it is a convention adopted from astropy;
- it checks the floors that item 3 set, on every push, instead of relying on someone running
  the D8 command;
- it is then in place for Phases 1–3, which rewrite most of the code.

Phase 5 needs no CI of its own, because astropy's CI takes over there.

**How astropy does it** (astropy `main`, `4570def0d4`):
- **The test runs are defined in `tox.ini`.** Astropy uses tox with the `tox-uv` plugin, and
  an environment's name lists its settings: `py312-test-oldestdeps` means Python 3.12, the
  test dependencies, and the oldest allowed versions of everything.
- **The workflow is short.** `.github/workflows/ci_workflows.yml` calls OpenAstronomy's shared
  `tox.yml` workflow (`v3.2.2`, pinned by commit), and lists which environments to run on
  which operating systems. The shared workflow installs uv, and checks out the full git
  history (`fetch-depth: 0`), which `setuptools_scm` needs.
- **The oldest-dependencies run** uses `uv_resolution = lowest`, which also lowers the
  dependencies' own dependencies, and doesn't treat warnings as errors.
- **Tests run from `.tmp/{envname}`,** so they test the installed package, not the source
  tree.
- **Code style** is checked by pre-commit.ci, a GitHub app outside the workflows.

**Decisions** (the user, 2026-12-16):
1. **The test dependencies go in a `test` dependency group,** which `dev` includes
   (`{include-group = "test"}`), not in a `test` extra as in astropy. Tox installs them with
   `dependency_groups = test`. The test dependencies don't move to astropy, so matching
   astropy here gains nothing, and the published package stays free of extras.
2. **Code style is checked by a `codestyle` tox environment** that runs pre-commit, as a CI
   job. pre-commit.ci, which is an external service, may be added later. `pre-commit` is
   installed by tox for that environment only, so D6 still holds: it isn't a project
   dependency.
3. **Six test jobs:**
   - Python 3.12, 3.13 and 3.14 on Linux;
   - Python 3.12 with the oldest dependencies, on Linux;
   - Python 3.14 on macOS;
   - Python 3.14 on Windows.

   Left out:
   - a weekly scheduled run;
   - a run against the development versions of numpy and astropy (it needs the nightly
     indexes);
   - Python 3.15 (in astropy's environment list but not in its CI);
   - coverage and Codecov, the ARM run, and the stub, typing, build and publish jobs.
4. **The oldest run uses astropy's `lowest` resolution.** If that fails, it falls back to
   `lowest-direct`, which is recorded as a deviation, rather than adding minimum versions for
   packages that aren't direct dependencies.
5. **`tox` and `tox-uv` join the `dev` group,** so that the same environments run locally
   with `uv run tox -e <env>`. `tox-uv` is the plugin that makes tox use uv, and is what
   provides `uv_resolution`.


**What was done.**
- `pyproject.toml`: a `test` group (`pytest>=9.2.0`); `dev` includes it and adds `ruff`,
  `tox>=4.69.1` and `tox-uv>=1.39.3` (added with `uv add --dev`). `uv.lock` was regenerated.
- `tox.ini`, cut down from astropy's: the environments `py{312,313,314}-test{,-oldestdeps}`
  and `codestyle`. Astropy's comments are kept where they still apply.
- `.github/workflows/ci_workflows.yml`: a `codestyle` job and a `tests` job with the six
  environments, both through OpenAstronomy's `tox.yml` at astropy's pinned commit
  (`1285b95`, `v3.2.2`). Astropy's `initial_checks` job is dropped, since its only step is
  for `astropy/astropy`. Its `lowest-tree-check` job and its `ARCH_ON_CI` and `IS_CRON`
  variables are dropped too.
- `.gitignore`: `.tox/` and `.tmp/`.
- `AGENTS.md`: the tox environments and CI, replacing the D8 command; the test dependency
  group; warnings as errors through the configuration.
- `CHANGELOG.md`: one line.

**Results.** Run locally with `uv run tox`, which runs all five environments:

| Environment | numpy | astropy | pyerfa | Result |
|---|---|---|---|---|
| `py312-test` | 2.5.5 | 8.0.3 | 2.0.1.5 | 236 passed |
| `py313-test` | 2.5.5 | 8.0.3 | 2.0.1.5 | 236 passed |
| `py314-test` | 2.5.5 | 8.0.3 | 2.0.1.5 | 236 passed |
| `py312-test-oldestdeps` | 2.0.0 | 6.1.0 | 2.0.1.5 | 236 passed (after D17) |
| `codestyle` | | | | `ruff check` and `ruff format` pass |

Astropy's `lowest` resolution passed locally, but failed in the first CI run, so the
decision-4 fallback to `lowest-direct` was made (D17). The macOS and Windows jobs can only
be checked on GitHub.

**Deviations, and why.**
- **D13. The pytest configuration turns warnings into errors** (`filterwarnings =
  ["error"]`), as astropy's does. Without it, the `oldestdeps` override in astropy's
  `tox.ini` would have nothing to override, and the other environments wouldn't treat
  warnings as errors. Plain `uv run pytest` now does too, which replaces the separate
  `-W error` check from item 4.
- **D14. Code style runs as a CI job, through the same OpenAstronomy workflow.** Astropy
  doesn't do this (it uses pre-commit.ci), so its workflow has no precedent for it, and two
  settings were needed:
  - `pytest: false`, because the workflow otherwise passes pytest flags after `--`, which
    would replace pre-commit's arguments;
  - `posargs` giving `--all-files` and the rest explicitly, because the workflow always runs
    `tox -e <env> --`. An empty `--` makes tox drop `tox.ini`'s default arguments, so CI
    would run a bare `pre-commit run`, which checks nothing in a fresh checkout and passes.

    This was found by running `uv run tox -e codestyle --` locally.

    The first CI run of this job failed before running tox, because a comment explaining
    this sat inside the `envs: |` block. The workflow pastes that block into a
    double-quoted shell argument, so the comment's double quotes broke it. The comment
    now sits above `envs:`, where the shell never sees it. Nothing in an `envs` block may
    contain a double quote.

  `tox.ini`'s `codestyle` environment stays as astropy has it.
- **D15. The `tox` and `tox-uv` floors are the installed versions** (4.69.1 and 1.39.3),
  which `uv add` wrote and which have been tested, not astropy's (4.33 and 1.35). Only
  development uses them.
- **D16. `envlist` names the oldest-dependencies run on 3.12 only.** Astropy's
  `py{...}-test{,-oldestdeps}` pattern also expands to `py313-test-oldestdeps` and
  `py314-test-oldestdeps`, which try to build numpy 2.0 from source and fail. Astropy's CI
  never runs them, but a plain `uv run tox` does, so the list names exactly the environments
  that work.
- **D17. The oldest run lowers only the direct dependencies (`lowest-direct`),** as
  decision 4 allows, not every dependency (`lowest`) as in astropy. In the first CI run,
  `lowest` installed PyYAML 3.13 (2018), the floor that astropy 6.1 declares. On the Linux
  runner it tried to compile its C extension, which fails against Python 3.12's headers
  (`longintrepr.h`). Locally it had installed without failing, probably because no `libyaml`
  is installed here, so PyYAML built without the extension. Astropy avoids this because its
  own floors are newer. Floors for packages that aren't direct dependencies are astropy's to
  test, not ours. With `lowest-direct`, the run gets numpy 2.0.0 and astropy 6.1.0, and their
  own dependencies at current versions; 236 passed.

**Steps (as planned).**
1. `pyproject.toml`:
   - a `test` group (`pytest`);
   - `dev` includes `test` and adds `ruff`, `tox` and `tox-uv`;
   - floors set as `AGENTS.md` requires, then `uv lock`.
2. A `tox.ini` cut down from astropy's:
   - `envlist = py{312,313,314}-test{,-oldestdeps}` and `codestyle`;
   - `requires` names `tox-uv`;
   - `changedir = .tmp/{envname}`, with pytest given `{toxinidir}/tests` and
     `{toxinidir}/README.md`;
   - `oldestdeps: uv_resolution = lowest` (later `lowest-direct`, D17), and the `_PYTEST_FLAGS` override so that
     warnings stay warnings in that run;
   - the `codestyle` environment as in astropy.
3. `.github/workflows/ci_workflows.yml`, astropy's structure cut down:
   - astropy's triggers, `concurrency` and `permissions: contents: read`;
   - astropy's `initial_checks` job is dropped, because its only step applies to
     `astropy/astropy`;
   - a `tests` job calling the OpenAstronomy workflow at astropy's pinned commit, with the
     six environments above;
   - a `codestyle` job that runs the `codestyle` tox environment the same way.
4. `.gitignore` gets `.tox/` and `.tmp/`.
5. Check it locally:

   ```
   uv run tox -e py312-test,py313-test,py314-test,py312-test-oldestdeps,codestyle
   ```

   Make the decision-4 fallback here if the oldest run fails.
6. Docs:
   - `AGENTS.md`: the tox commands, which replace the D8 command for the floors, and the
     note that CI installs from the version ranges in `pyproject.toml`, not from `uv.lock`;
   - `CHANGELOG.md`: one line;
   - this log: results and any further deviations.
7. The user pushes, and the first GitHub run is checked. This is the one step that can't be
   verified locally.

## Deviations from the plan

| # | Phase | Item | Deviation | Status |
|---|---|---|---|---|
| D1 | 0 | 1 | `ruff format` excludes Markdown (`*.md`) | Done |
| D2 | 0 | 1 | `astropy` is first-party for import sorting | Done |
| D3 | 0 | 1 | `INP001` excluded for `tests/*` and `claude/bitmask_vs_nddata/*` | Done |
| D4 | 0 | 1 | `# noqa: PLR0911` on `minimum_dtype`, until Phase 1 | Temporary |
| D5 | 0 | 1 | Lint fixes share the reformat's change | Done |
| D6 | 0 | 1 | Pre-commit uses ruff `v0.17.7`; `pre-commit` isn't a dependency | Done |
| D7 | 0 | 2 | Module path in two tracebacks in `bitmask_vs_nddata.md` updated | Done |
| D8 | 0 | 3 | Floors tested on Python 3.12 in a throwaway environment | Done |
| D9 | 0 | 4 | Test license comment points to `LICENSE.md`; changes in Phase 5 | Phase 5 |
| D10 | 0 | 4 | `recwarn` checks kept for "no warning" tests | Done |
| D11 | 0 | 6 | `AGENTS.md` records the Phase 0 decisions beyond the plan's list | Done |
| D12 | 0 | 8 | Item added: CI with tox and GitHub Actions, modeled on astropy's | Done |
| D13 | 0 | 8 | `filterwarnings = ["error"]` in the pytest configuration | Done |
| D14 | 0 | 8 | Code style runs as a CI job, with `pytest: false` and explicit arguments | Done |
| D15 | 0 | 8 | `tox` and `tox-uv` floors at the installed versions, not astropy's | Done |
| D16 | 0 | 8 | `envlist` names the oldest-dependencies run on 3.12 only | Done |
| D17 | 0 | 8 | Oldest run uses `lowest-direct`, not astropy's `lowest` | Done |
