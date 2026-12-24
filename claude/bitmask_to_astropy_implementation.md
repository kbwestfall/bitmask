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
| 0. Astropy's conventions and dependency floors | Done; committed through `070fdc1` |
| 1. Correctness, robustness, the mask instance and selectors | Done; committed as `1eb7505` and `0614a38`; CI passes on GitHub |
| 2. Definitions and output | Done; committed as `8a9b845`; CI passes on GitHub |
| 3. Replacing astropy's functions | Done; committed as `141339c`; CI passes on GitHub |
| 4. Documentation | Done; committed as `99bd7df` and `220fd4b`; CI passes on GitHub |
| 5. The astropy branch | Done; committed as `e0f318c4d7` on the `bitmask` branch of the astropy fork; the draft PR is next |
| 6. The APE | In progress: first draft in `ape_draft.md` |

## Phase 0: astropy's conventions and dependency floors

Started 2026-12-15, from commit `0f4c7cb`.

| Item (plan §3) | Status |
|---|---|
| 1. Formatting and linting | Done; committed as `376e818` |
| 2. One module | Done; committed as `809c549` |
| 3. Dependencies | Done; committed as `809c549` |
| 4. Tests | Done; committed as `809c549` |
| 5. Licensing | Done; committed as `809c549` |
| 6. `AGENTS.md` | Done; committed as `809c549` |
| 7. Keeping things running | Ongoing |
| 8. Continuous integration (added; D12) | Done; committed as `ee70901` and `070fdc1`; CI passes on GitHub |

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

## Phase 1: correctness, robustness, the mask instance and selectors

Started 2026-12-15, from commit `070fdc1`. It covers plan §4 items 1–8, Design A in §5, and
the class's side of §8 items 1–6.

| Item (plan §4) | Status |
|---|---|
| 1. One pass for every operation (W1) | Done; D19 |
| 2. Array-like input (W2) | Done |
| 3. Lock the definitions (W3, Q-Z5) | Done |
| 4. Check names when a class is declared (W4) | Done; D22, D23 |
| 5. Unsigned by default (W5) | Done; D4 closed |
| 6. Array API readiness (Q-S) | Done, except D19 |
| 7. One class (W6, Design A, §8 items 1–6) | Done; D20, D21, D24–D28, D30, D31 |
| 8. `BitSelector` (W7, Q-W, Q-Z1) | Done; D18, D29 |
| Q-Z2 review (§14) | Decided 2026-12-16: bit operators work on bits (D30) |

**What was done.** `src/bitmask/bitmask.py` was rewritten, and `tests/test_bitmask.py` with
it.
- **One class.** `BitMaskArray` is gone. A `BitMask` instance holds its integers as `.array`
  (`BitMask(raw)` or `BitMask(shape=..., signed=...)`), and the class keeps every operation
  on raw values. Each operation exists in two forms, with the same name (D18):
  `ImageBitMask.flagged(raw, flag=...)` on the class, and `mask.flagged(flag=...)` on an
  instance. The writing methods on an instance (`turn_on`, `turn_off`, `toggle`,
  `consolidate`) work in place and take `select=`, a boolean array or index saying where.
- **Bits as attributes** (§5, options 1 and 2). `__init_subclass__` adds a descriptor per
  bit, with the description as its docstring. On the class it gives a `BitSelector`; on an
  instance, a lazy `BitPlane`. `mask.SATURATED[region]` tests only the region,
  `mask.SATURATED[region] = True` sets the bit there, and `mask.SATURATED = selection` sets
  it everywhere `selection` is True and clears it elsewhere.
- **`BitSelector`**, with `any_of`, `without`, `none_of`, `select(...)`, `to_dict()`,
  `from_value(...)`, `|` between selectors, the `repr`, `int()`, equality, hashing and
  pickling described in item 8. `exclude=` and `and_not=` are gone.
- **The mask as data** (§8 items 1–6, as changed by the Q-Z2 decision, D30): `__array__`,
  `__array_ufunc__`, `__array_function__`, the operators through `NDArrayOperatorsMixin`,
  `__getitem__`, `__setitem__`, `shape`, `ndim`, `size`, `dtype`, `any`, `all`, `sum`,
  `copy`, `__len__`, `__iter__`, `identical` and `__repr__`. There is no `astype`.
- **The one-pass `flagged`** (item 1), and `np.asarray` for array-like input (item 2).
- **The lock** (item 3): `bits` is a `MappingProxyType` of a copy, and `BitMaskMeta` refuses
  reassigning or deleting `bits`, `prefix` and every bit attribute, inherited ones included.
- **Name checks** (item 4): an identifier, at most 68 characters, and not a public attribute
  of `BitMask`.
- **Unsigned by default** (item 5): `minimum_dtype(signed=False)` and `signed=` replace
  `asuint`. The signed rule is now the same for every width: a signed type holds one bit
  fewer than its width, except that 64 bits use `int64`, as before. The `noqa` of D4 is
  gone with the rewrite.
- `README.md`'s Usage section was rewritten for the new interface; `CHANGELOG.md` and
  `AGENTS.md` (the merge) were updated.
- The `bitmask_vs_nddata/` scripts were moved to the new interface: `ImageMask` and
  `BitMaskArray` are replaced by `ImageBitMask` instances, `exclude` by `without`, and
  `and_not` by `none_of`. `edge_cases.py` no longer changes `ImageBitMask.bits`, which the
  lock now refuses; its "Redefining a flag" row shows that refusal.

**Timing** (`uv run python claude/bitmask_vs_nddata/timing.py`; Python 3.13.18, numpy 2.5.5,
astropy 8.0.3, x86_64 Darwin). The target was within 1.5× of astropy.

| Task | Before (ratio) | `bitmask` (ms) | astropy (ms) | Ratio |
|---|---:|---:|---:|---:|
| Any flag set | 14.8 | 4.7 | 4.3 | 1.1 |
| One flag (`SATURATED`) | 1.8 | 4.7 | 4.4 | 1.1 |
| One flag, by attribute | 1.7 | 4.6 | 4.6 | 1.0 |
| Two flags | 4.1 | 4.8 | 4.6 | 1.0 |
| Any flag except `USER` | 13.0 | 4.6 | 4.8 | 1.0 |
| Set `USER` everywhere | 2.0 | 4.0 | 4.0 | 1.0 |

The first version of the one-pass `flagged`, `(array & any_of) != 0`, was about 1.8× slower
than astropy, because it allocates an integer array before the comparison. Astropy's way,
`np.bitwise_and(array, any_of, out=boolean, casting="unsafe")`, writes the result into a
boolean array directly, and brought every row to 1.0–1.1× (D19).

**Deviations.**
- **D18. Each class form lives on `BitMaskMeta`.** The plan doesn't say how one name can be
  both a class method taking raw values and an instance method. The instance forms are
  defined on `BitMask` with astropy's `sharedmethod`, which, when called on the class,
  calls the metaclass method of the same name. So the class forms are defined on
  `BitMaskMeta`. Each docstring documents its own form fully and points to the other.
  *Superseded by R9 (before Phase 5):* each method is now defined once on `BitMask`, with one
  docstring for both forms.
- **D19. `flagged` uses numpy's `out=` and `casting="unsafe"`** (item 1 against item 6).
  Neither is in the Array API standard. It is the only way found to reach the timing target,
  and it is astropy's own method. The plain expression is kept for Python and numpy scalars.
  A port to the Array API would replace it with the plain expression, at the cost measured
  above.
- **D20. Retired bits** (§6.3 is Phase 2, but the selectors needed a rule now). A retired bit
  can be named, tested and cleared (`turn_off`), but not set: `turn_on`, `toggle`,
  `consolidate`'s target and a plane assignment that sets it all raise `BitMaskError`. With
  no `flag`, a selection still means `keys()`, which leaves retired bits out, as before. Any
  change to that waits for Phase 2.
- **D21. Deferred to Phase 2.**
  - The undeclared-bit check on `__setitem__` (§8 item 5, Q-Y): it uses the same
    `BitMaskWarning` as the check at creation, which is Phase 2 (§6.4). Both are added
    together.
  - `invert=` (item 8 says it "stays", and §8 item 3 has `~mask` return
    `flagged(invert=True)`): `flagged` never had it. Since D30, `~mask` inverts bits
    instead. `invert=` is added in Phase 2, if it is still wanted.
  - `parse` (item 8's last point): it doesn't exist until Phase 2, so it isn't yet reserved.
    The reserved names are computed from `BitMask`'s public attributes, so it will be once
    it's added.
- **D22. More declaration checks** than item 4 lists: Python keywords are refused (they
  can't be attribute names); a bit whose name is also defined in the class body is refused
  (the descriptor would replace it); descriptions must be strings; and `bits` must be a
  mapping.
- **D23. A FITS comment fix.** With a 68-character name, `_fits_comment` asked for a comment
  of negative length, and astropy warned that the card was truncated. It now gives no
  comment when there is no room.
- **D24. Bits dropped by a subclass.** A subclass that declares `bits` without some of its
  base's bits inherits their descriptors; using one raises `AttributeError`.
- **D25. More is public.** `BitMaskMeta`, `BitSelector` and `BitPlane` are exported, and
  `BitSelector(cls, any_of=..., none_of=...)` is a public constructor (the plan only builds
  selectors from the class).
- **D26. The class-form `consolidate` doesn't change its input** and returns the new values,
  like the other class forms. Its third argument is `flag`, not `flag_set`.
- **D27. Other interface details the plan leaves open:**
  - the class forms accept an instance of the same class in place of raw values;
  - `mask.array = None` is allowed, giving a mask with no array, as `BitMask()` does;
  - the writing methods called with no `flag` raise `BitMaskError` ("Name the bits to
    change"), where `flagged` reads no `flag` as every bit;
  - `unpack` with a selector refuses a "none of" part;
  - `from_value` reads a negative numpy signed integer as its bits (as
    `ImageBitMask.flagged` does), and refuses a negative Python `int`;
  - the in-place operators are covered by D30.
- **D28. `timing.py`'s "by attribute" row** times `np.asarray(mask.SATURATED)`, since the
  attribute now returns a lazy plane and computes nothing by itself.
- **D29. `bitmask_vs_nddata.md`'s doctests now fail**, on its `BitMaskArray` import. The
  document is kept as a record, as the plan says, and is rewritten in Phase 4.
- **D30. Q-Z2 decided: bit operators work on bits** (see the Q-Z2 section below). This
  reverses the conclusion of §8, that to `numpy` a mask is the boolean array `flagged()`
  (Q-C), and changes §8 items 1–4 and 6, and Q-V:
  - item 1: `__array__` with no type raises, and `dtype=bool` gives "any bit set", not
    `flagged()`;
  - items 2 and 3: `&`, `^` and `~` work on the bits and return a mask, and every operator
    refuses booleans and raw integers; other ufuncs see the integers, not the boolean view;
  - item 4: one element gives its integer value, not whether it is flagged;
  - item 6 and Q-V: `dtype`, `any`, `all` and `sum` follow the integers; `==` compares
    values, and refuses anything but a mask of the same class.

  **Consequences for Phases 5 and 6**, which the APE must state:
  - `data[ccd.mask]` raises for a `BitMask` mask, in astropy and downstream; the code must
    say `ccd.mask.flagged()`. This is loud, not silent.
  - `ccd1.mask & ccd2.mask`, with both masks of the same class, silently becomes bitwise: a
    pixel flagged `SATURATED` in one and `COSMICRAY` in the other has no bits in the result.
    With a boolean mask on either side it raises.
  - `np.ma.array(data, mask=ccd.mask)` keeps working, but masks wherever any bit is set,
    including undeclared and retired bits, which `flagged()` would leave out.
  - `NDData`'s default `handle_mask=np.logical_or` returns a plain boolean array; Phase 5
    already planned to combine masks of the same class with `bitwise_or`.
- **D31. Details of D30 the decision left open:**
  - `__array_function__` is defined, so numpy functions that aren't ufuncs
    (`np.count_nonzero`, `np.where`, `np.concatenate`, …) see the integer array, as the
    decision asks, instead of raising through the missing default conversion;
  - a ufunc other than the bit operators can't write into a mask (`mask += 1` raises);
  - for the bit operators, `reduce`, `accumulate` and `outer` work on the bits (at first
    they raised; changed at the user's request, 2026-12-16). An array result is a mask of the
    same class and a reduction to one value a plain integer, as indexing one element is;
    `outer` takes only masks of the same class; a `dtype=` that would lose bits is refused.
    `at` stays refused, since its values are raw integers, and so is `initial=`, a raw
    value;
  - `mask == None` and other comparisons with non-masks raise, like any other operand;
  - a `BitPlane` defers to a mask in a mixed operation, so `mask.CR | mask` gives the same
    error as `mask | mask.CR`; a plane still can't be the target of an in-place operator.

### Verification at the end of Phase 1

- `uv run ruff check`: all checks pass. `uv run ruff format --check`: 8 files already
  formatted.
- `uv run pytest`: 386 passed, including the README doctests (after D30 and D31).
- `uv run tox`: all five environments pass. `py312-test-oldestdeps` ran with numpy 2.0.0 and
  astropy 6.1.0.
- All five `bitmask_vs_nddata/` scripts run, and `selection.py` agrees with astropy on all 8
  tasks.
- `timing.py`: within 1.1× of astropy on every row (above); 0.9–1.1× when re-run after
  D30, which doesn't touch `flagged`.

### Q-Z2, revisited with the user (2026-12-16)

**As first implemented**, following §8 items 2–3: `|` between masks of the same class
combined bits and returned a mask; `&`, `^`, `~`, every other operator and ufunc, and any
mix with a boolean array used the boolean view (`flagged()`) and returned booleans; and
`np.asarray(mask)` and `data[mask]` gave the boolean view.

**The decision.** The user judged that mix, where some operators act on bits and others
don't, to be non-intuitive in the long run, and chose that bit operators on a `BitMask` act
as bit operators, accepting that this complicates adoption into `NDData` and `CCDData`. Four
follow-up choices were made at the same time, each as recommended. The result is D30.

| Expression | Result |
|---|---|
| `a \| b`, `a & b`, `a ^ b`, same class | A mask of that class; the wider integer type of the two |
| `~a` | A mask; toggles the declared, non-retired bits only |
| `a \|= b`, `a &= b`, `a ^= b`, same class | In place, in `a.array`; refused if `b`'s type is wider |
| Any of these with another class, a boolean array, raw integers or a `BitPlane` | `BitMaskError` |
| `np.bitwise_or.reduce(a, axis=0)`, `accumulate`, `outer` | A mask; a full reduction gives an integer |
| `np.bitwise_or.at(a, ...)`, `initial=` | `BitMaskError` |
| `a == b`, `a != b`, same class | Boolean array, element by element on the values |
| `==`, `!=` with anything else | `BitMaskError` (`TypeError` for a selector) |
| `np.logical_or(a, x)`, `a + 1`, `a < b`, other ufuncs | As for `a.array`; plain results |
| `np.count_nonzero(a)`, `np.concatenate`, other numpy functions | As for `a.array` |
| `np.asarray(a)`, `data[a]` | `BitMaskError`; say `a.array` or `a.flagged()` |
| `np.asarray(a, dtype=bool)`, `np.ma.array(data, mask=a)` | True wherever any bit is set |
| `a.dtype`, `a[i, j]`, `a.any()`, `a.all()`, `a.sum()`, `bool(a)`, iteration | As for `a.array` |

## Phase 2: definitions and output

Started 2026-12-16, from commit `c8fccae`. It covers plan §6 items 2–7, and the Phase 1 items
deferred to it (D20, D21).

| Item (plan §6) | Status |
|---|---|
| 1. `BitSelector` | Moved to Phase 1 by the plan |
| 2. Explicit positions and reserved bits (W8, Q-Z4) | Done, in a revised form; D33, D34, D38, D39 |
| 3. Retired bits (W9, Q-F) | Done; D32; closes D20 |
| 4. Undeclared bits (W10, Q-F, Q-Y) | Done; D35; closes D21's first point |
| 5. `invert` (W11) | Done; closes D21's second point |
| 6. `info(format=...)` (W12, Q9) | Done; D36 |
| 7. `parse(spec)` (W13, Q-A, Q-Z3) | Done; D37; closes D21's third point |

**Questions settled with the user before starting** (2026-12-16):
- `undeclared()` returns a boolean array, True where an element has a bit set outside the
  declaration, and doesn't warn (recommended).
- A description starting with `[RETIRED]` is ordinary text, and `RETIRED_BIT_PREFIX` is
  removed (the user's choice; the recommendation was to raise at declaration).
- `np.asarray(mask, dtype=bool)`, and so `np.ma.array(data, mask=mask)`, stays True wherever
  any bit is set, as D30 made it, rather than following `flagged()` (recommended).

**Revised during the phase** (2026-12-16, before committing). The user proposed a `Bit`
that carries its own name, with a class factory taking a class name and a list of `Bit`
objects. After discussion (a factory-made class loses its class body, and doesn't pickle
unless the factory sets its module), they chose the class-body form instead: `bits` is
declared as a list of `Bit(name, position, description, retired=False)`, with the first
three required, and becomes the `{name: Bit}` mapping when the class is created. No
factory. `Bit` checks only its arguments' types; the class checks the names. This replaces
the plan's form of item 2 (D33).

**What was done.**
- **`Bit`** (item 2): `Bit(name, position, description, retired=False)`, exported. It is
  immutable, compares and hashes by value, pickles, and checks its arguments' types.
- **Declarations** (item 2): `bits` is a list (or tuple) of `Bit` objects, in any order.
  Positions may leave gaps, which are reserved. When the class is created it becomes a
  read-only mapping of name to `Bit`, in position order. A subclass that declares no `bits`
  keeps its base's; one that extends them writes `[*Base.bits.values(), Bit(...)]`.
- **Retired bits** (item 3): declared with `retired=True`. When reading they count:
  `flagged()` with no `flag`, `any_of()` with no bits, `select()` without `any_of`,
  `flagged_bits` and `unpack` include them. When writing they still can't be set. `keys()`
  and `all_keys()` keep their meanings. `~mask` still toggles `keys()` only.
- **Undeclared bits** (item 4): `undeclared()`, a shared method like the others. An
  instance warns, with a `BitMaskWarning` giving the number of values and the bit
  positions, when it is made from an array, when `mask.array` is replaced, and when
  integers are assigned with `mask[...] = ...`. Writing into `mask.array` isn't checked.
- **`invert`** (item 5): `flagged(..., invert=True)` on the class and on an instance.
- **`info(format='long' | 'table')`** (item 6). `'long'`, the default, prints as before and
  marks retired bits; `'table'` returns an `astropy.table.Table`.
- **`parse(spec)`** (item 7): names joined by `,`, `+` or `|`, returning a selector.
- **Headers:** a retired bit's comment starts with `[RETIRED]`; a reserved position has no
  card.
- Tests: every declaration moved to a list of `Bit` objects, and the existing tests to
  retired bits counting when reading; new ones cover each item above. `README.md` (declaring with positions,
  `info(format='table')`, `parse`, retiring, a new "Undeclared bits" section), the module
  docstring and `CHANGELOG.md` were updated.

**Timing.** `timing.py` is unchanged, at 1.0–1.1× of astropy. The undeclared-bit check adds
about 1 ms to making a mask from a 4096×4096 `uint8` array, against about 5 ms for one
`flagged()` call: one `np.bitwise_or.reduce` pass settles the usual case of no undeclared
bits, and only a mask that has some pays for a second pass to count them.

**Deviations.**
- **D32. The old retirement prefix is plain text** (item 3 says only that the prefix is
  removed). A class declaring `"[RETIRED] ..."` gets an active bit with that description, so
  code moved from `dc3` must switch to `Bit(..., retired=True)` by hand; nothing warns. The
  user chose this over raising at declaration. The FITS comment still marks a retired bit
  with `[RETIRED]`, for people reading the header.
- **D33. Bits are declared as a list of self-describing `Bit` objects, with required
  positions** (the user's revision, above). This replaces item 2's
  `Bit(description, *, position=None, retired=False)` in a `{name: Bit or description}`
  mapping, and the all-or-none rule for positions (Q-Z4): every position is explicit, so the
  order of a declaration no longer carries meaning. A dictionary, or a plain description,
  is refused. `Bit.position` is always the real position, and `bit(name)` reads it.
- **D34. `nbits`, `max_value` and `minimum_dtype` with gaps.** The plan doesn't say. `nbits`
  stays the number of declared bits; `max_value` is the value with every declared bit set
  (no longer `2**nbits - 1`); `minimum_dtype` follows the highest position.
- **D35. Details of the undeclared-bit check:**
  - it isn't repeated for masks made from a mask already checked: slices, the results of
    the bit operators, `copy()`, and a mask made from another of the same class;
  - it runs before the values are stored or assigned, so with the warning turned into an
    error the mask is left unchanged;
  - the class forms, on raw values, never warn;
  - in a signed mask, a negative value has the sign bit set, which is undeclared unless the
    class declares bit 63 of an `int64`;
  - as decided with the user, the boolean conversion still includes undeclared bits, so
    `np.ma.array(data, mask=mask)` masks elements that `flagged()` ignores. The APE should
    state this with the rest of D30.
  - **The APE must present how undeclared bits count as an open question** (the user,
    2026-12-16, after Phase 4), with the arguments on both sides and the possible middle
    grounds, and ask the astropy community for feedback. `README.md` ("Interface choices")
    already does.
- **D36. `info` details:** `'long'` returns None, as before, and adds "(retired)" to a
  retired bit's line; the table's `value` column is `uint64`, so that bit 63 fits; reserved
  positions have no row; an unknown `format` raises `BitMaskError`.
- **D37. `parse` details:** the three separators can be mixed; spaces around names are
  ignored; an empty string, an empty name between separators, and anything that isn't a
  string raise `BitMaskError`; an integer is anything `int(text, 0)` reads, so `'0x10'`
  counts.
- **D38. More declaration checks:** two bits with the same name or position are refused.
  `Bit` raises `BitMaskCodingError` for a name or description that isn't a string, a
  position that isn't an integer from 0 to 63, or a `retired` that isn't a `bool`. Since
  positions stop at 63, a 65th bit fails there, and the separate "at most 64 bits" check is
  gone.
- **D39. The fingerprint is unchanged:** it still hashes the names and descriptions in bit
  order, not the positions, which `validate_header` already checks. Existing fingerprints
  keep their values, and retiring a bit still doesn't change one.
- **D40. `astropy.table` is imported** by the module, for `info(format='table')`. It is
  already a dependency through `astropy`, but adds about 0.12 s to importing `bitmask`
  (about 0.5 s in all, measured with `python -X importtime`). It could be imported inside
  `info` instead, against the convention that imports go at the top.

### Verification at the end of Phase 2

- `uv run ruff check` and `uv run ruff format --check` are clean.
- `uv run pytest`: 428 passed, including the README doctests.
- `uv run tox`: all five environments pass, the oldest with numpy 2.0.0 and astropy 6.1.0.
- All four functional `bitmask_vs_nddata/` scripts run, also with `-W error`; `masks.py`
  and `edge_cases.py` declare their masks as lists of `Bit` objects.
- `timing.py`: within 1.1× of astropy on every row.

## Phase 3: replacing astropy's functions

Started 2026-12-16, from commit `8a9b845`. It covers plan §7.

| Item (plan §7) | Status |
|---|---|
| 1. `from_flag_name_map` and `to_flag_name_map` | Done; D45, D47 |
| 2. Deprecated wrappers, and astropy's tests | Done, copied rather than built on `BitMask`; D41–D44 |
| 3. Migration guide in `README.md` | Done; D46 |

**Findings before starting.** Item 2 asks for two things that can't both hold. Its criterion
is that astropy's `test_bitmask.py` passes, and that file uses the module's private names:
`bitmask._is_bit_flag`, `bitmask._is_int`, `bitmask.BitFlag`, and
`monkeypatch.setattr(bitmask, "_ENABLE_BITFLAG_CACHING", ...)`, which switches the maps'
look-up cache off. It also tests `BitFlagNameMap`'s locking, `__version__`, `+` and `repr`,
which have no counterpart in `BitMask`. Wrappers built on `BitMask` would have to reimplement
all of that, so they wouldn't be "built on" it in any useful sense. Separately,
`astropy/nddata/__init__.py` does `from .bitmask import *`, so deprecating the names through
a module-level `__getattr__` would warn on every `import astropy.nddata`: the warnings have
to come when the names are used.

**Questions settled with the user before starting** (2026-12-16; all four as recommended):
- The wrappers are astropy's code, copied into `bitmask.py` with attribution, with only the
  deprecation warnings added, and exempt from the conventions in `AGENTS.md` (D41).
- `since` is `"9.0"`, from one private module constant, to be corrected in Phase 5 (D42).
- The copied tests ignore the deprecation warnings with one `pytestmark` line; our own tests
  check that the warnings are issued (D43).
- `from_flag_name_map` takes `module=`; the README documents what pickling needs (D45).

**What was done.**
- **The copied interface** (item 2): everything in astropy's `astropy/nddata/bitmask.py`
  after its `__all__`, from astropy `main` (`9.0.dev`, last changed in `b5d0542379`; the
  installed 8.0.3 differs only in docstring typos and a `ruff` comment), appended to
  `src/bitmask/bitmask.py` under a banner naming its source and the lines changed. The five
  public names are added to the module's `__all__`, which already lists `bitmask`'s own.
  `numbers`, `deprecated` and `AstropyDeprecationWarning` are imported. The module docstring's
  attribution note and `licenses/README.md` name the copy.
- **The converters** (item 1): `BitMask.from_flag_name_map(flag_name_map, *, name=None,
  prefix="BIT", module=None)` and `BitMask.to_flag_name_map(*, name=None)`, class methods.
- **Tests:** `tests/test_astropy_bitmask.py` is astropy's test file, with its import changed
  and a `pytestmark` line added (122 tests, all passing). `tests/test_bitmask.py` has 26
  new tests: each deprecated path warns exactly once, at the caller; the converters, a
  round trip, pickling with and without `module=`, and their errors; and nine cases checking
  that each replacement in the README's migration table gives the same boolean mask as
  `bitfield_to_boolean_mask`.
- **The migration guide** (item 3): a new "Migrating from `astropy.nddata.bitmask`" section
  in `README.md`. It rewrites every example of astropy's `docs/nddata/bitmask.rst`,
  including Table 1, as a doctest, shows the old function giving the same result where it
  helps, and ends with the table of old arguments and their replacements that item 3 asks
  for.
- **In passing:** the module docstring's attribution note still described bits as "a
  class-level mapping of name to description", which went stale in Phase 2. It now
  describes the list of `Bit` objects.

**Deviations.**
- **D41. The wrappers are astropy's code, copied, not built on `BitMask`** (the user's
  choice, from the findings above). The criterion of item 2, astropy's tests passing, is met
  exactly, and the behavior is astropy's by construction, including its private helpers
  (`BitFlag`, `BitFlagNameMeta`, `_is_bit_flag`, `_is_int`, `_ENABLE_BITFLAG_CACHING`,
  `_SUPPORTED_FLAGS`). The copy keeps astropy's style, not ours: truthiness tests, nested
  conditions and so on are left alone, so that it can be compared line by line with the
  original. It passes our `ruff` configuration unchanged, since that is astropy's. The cost
  is about 730 lines, most of them docstrings, that `BitMask` doesn't use, until the copy is
  removed with the deprecation.
- **D42. How the warnings are issued.** All are `AstropyDeprecationWarning`, and each
  deprecated use issues exactly one, pointing at the user's line:
  - `bitfield_to_boolean_mask`, `interpret_bit_flags` and `extend_bit_flag_map` carry
    astropy's `@deprecated(_DEPRECATED_SINCE, alternative=...)`;
  - defining a `BitFlagNameMap` subclass warns in `BitFlagNameMeta.__new__`, since maps are
    used as classes and never instantiated. The base class (no bases) and a map built by
    `extend_bit_flag_map`, which has already warned and passes astropy's own
    `_locked=False`, don't warn;
  - adding to a map with `+` warns in `__add__` itself, which then calls the undecorated
    `extend_bit_flag_map.__wrapped__`; through the decorated function, the warning pointed
    into `bitmask.py`;
  - `bitfield_to_boolean_mask` calls `interpret_bit_flags.__wrapped__`, so that one call
    doesn't warn twice;
  - `InvalidBitFlag` isn't deprecated, since only the deprecated code raises it.

  `_DEPRECATED_SINCE = "9.0"` stands for the astropy version that would deprecate the
  interface, and is to be corrected in Phase 5. Each change to the copy is marked with a
  comment.
- **D43. The copied tests' warnings.** `filterwarnings = ["error"]` would turn every
  deprecation warning into a failure, so the copy adds
  `pytestmark = pytest.mark.filterwarnings("ignore::...AstropyDeprecationWarning")`. Its
  `pytest.warns(UserWarning)` checks are unaffected, since `AstropyDeprecationWarning` isn't
  a `UserWarning`. Apart from that line, the import (`from bitmask import bitmask`) and a
  comment naming the source, the file is astropy's, so the plan's D9 (the test license
  comment) doesn't apply to it: it keeps astropy's own.
- **D44. The deprecated names aren't exported from the top-level package.** They are in
  `bitmask.bitmask.__all__`, matching astropy's module, so `from bitmask.bitmask import
  bitfield_to_boolean_mask` works, but `bitmask.__init__` exports only `bitmask`'s own
  names. New code finding them at the top level would be steered towards an interface that
  is already deprecated. The plan doesn't say.
- **D45. Converter details** (the plan gives only the two names):
  - the new class is a subclass of the class `from_flag_name_map` is called on, so a base
    adding methods but no bits can be used;
  - the flags are found in the class dictionaries along the map's MRO, nearest class first,
    which gives the names in their original case (the map's own look-up is
    case-insensitive), skipping everything that starts with an underscore, including the
    map's `_locked`, `__version__` and `_cache`;
  - a flag's description is its own comment, `vars(flag).get("__doc__")`, since
    `flag.__doc__` falls back to `BitFlag`'s docstring; a flag without one gets `""`;
  - the map's `__version__` is dropped, having no counterpart;
  - a flag beyond bit 63 raises `BitMaskError`; a name that can't be a bit name (such as
    `keys`) or an invalid `prefix` raises `BitMaskCodingError` from the class declaration;
  - without `module=`, the class records `bitmask.bitmask` as its module, and its masks
    don't pickle; with `module=__name__` and a module-level name equal to `name`, they do;
  - `to_flag_name_map` includes retired bits as ordinary flags, and refuses (with
    `BitMaskError`) names that differ only in case, which a map can't tell apart. (A bit
    name starting with an underscore, which a map wouldn't treat as a flag, is refused by
    the declaration; see D47.) It builds the
    map as `extend_bit_flag_map` does, but without the warning, so that it can be used at
    import time under `filterwarnings = ["error"]`.
- **D46. The migration guide's examples use their own class.** astropy's examples test
  values with bits that their own `ST_DQ` map doesn't name (2, 16, 128), which
  `bitfield_to_boolean_mask` counts and `BitMask.flagged` ignores. The guide declares an
  eight-bit `StDQ`, naming every bit the examples use, so that each gives astropy's result;
  the table's notes state the difference. The guide turns off `AstropyDeprecationWarning`
  with `warnings.simplefilter` to show the old functions, which lasts for the rest of the
  README's doctest (it is the last section that runs code); pytest restores the filters
  after it.

- **D47. Bit names can't begin with an underscore** (found during the phase; fixed at the
  user's request, 2026-12-16). `__init_subclass__` reserved only the public names of
  `BitMask`, so a bit could take the name of a private attribute and replace it:
  `Bit("_wrap", 0, "...")` made `|` between masks fail with
  `TypeError: 'BitSelector' object is not callable`. This dated from Phases 1 and 2.
  `_name_problem` now refuses every name beginning with an underscore, with
  `BitMaskCodingError`, which also covers private attributes added later and those of
  subclasses. `to_flag_name_map` no longer needs its own refusal of such names. The plan
  doesn't say.

### Verification at the end of Phase 3

- `uv run ruff check` and `uv run ruff format --check` are clean, including the copied code
  and tests.
- `uv run pytest`: 577 passed, including the 122 copied astropy tests and the README
  doctests.
- `uv run tox`: all five environments pass, the oldest with numpy 2.0.0 and astropy 6.1.0.
- The four functional `bitmask_vs_nddata/` scripts run, also with `-W error`.
- Every `bitmask.rst` example has a doctested equivalent in `README.md`.

## Phase 4: documentation

Started 2026-12-16, from commit `be81952`. It covers plan §9's Phase 4 list.

| Item (plan §9, Phase 4) | Status |
|---|---|
| 1. The README, the docstrings and `CHANGELOG.md` | Done; D50, D51 |
| 2. `bitmask_vs_nddata/` re-run and `bitmask_vs_nddata.md` updated | Done; D49; closes D29 |
| 3. The usage guide for Design A and the migration guide | Done; D48 |
| 4. "Interface choices" | Done |

No questions needed settling before starting: the plan lists what each item covers.

**What was done.**
- **"Interface choices"** (item 4): a new top-level section of `README.md`, before the
  migration guide, with a doctested example for each point the plan lists: bits are named,
  never compared by value (equality misses elements with a second bit, so a selector isn't an
  integer); `without` (not tested) against `none_of` (rejected), which replace `dc3`'s
  `exclude` and `and_not`; `flagged(invert=True)` against `~mask`, which differ as soon as
  more than one bit is selected; why `~` flips only declared bits that can be set; and
  undeclared bits, ignored by the methods after the warning but counted by the boolean
  conversion (D35).
- **The usage guide** (item 3): two new subsections of "Usage": "Methods of your own", a
  selection named as a method of the mask class, and "Masks in `NDData`" (D48). The
  migration guide from Phase 3 needed no change.
- **The docstrings** (item 1): checked against the design. The module docstring gains a
  "Bit flag name maps" section pointing at the converters and the deprecated functions; its
  attribution paragraph and the `BitMaskMeta` docstring were rewrapped to 88 columns. Nothing
  else was stale.
- **`bitmask_vs_nddata/`** (item 2): `edge_cases.py` replaces its dictionary declaration of a
  65th bit with a `Bit` above position 63, gives `bitmask` results for "two names for one bit"
  and "redefining a flag" (now refused, and now through the class rather than the mapping),
  and adds "the same name twice in one declaration" and "a value with an undeclared bit".
  `selection.py` uses `invert=True` for the good pixels and adds a row with `parse`. All five
  scripts run, the four functional ones with `-W error`.
- **`bitmask_vs_nddata.md`** (item 2): rewritten for the current design (D49), with the same
  thirteen sections and the plan's rule of pros and cons with no recommendation. Its doctests
  pass again, closing D29.
- `CHANGELOG.md` records the README sections.

**Deviations.**
- **D48. A README section on masks in `NDData` as astropy stands.** The plan doesn't ask for
  one, but checking the comparison's §8 showed that a mask instance already works as an
  `NDData` mask: `NDData` keeps it, slicing keeps it, and `handle_mask=np.bitwise_or`
  arithmetic returns a mask of the same class. The default arithmetic and `CCDData` reduce it
  to a boolean array, True wherever any bit is set. The section documents this, doctested,
  and is to be rewritten when Phase 5 changes `CCDData` and the arithmetic.
- **D49. `bitmask_vs_nddata.md` is rewritten in place**, not kept as a record beside a new
  version; the first version is in the git history, which the document says. Its
  comparisons now reflect the current design, so several conclusions reverse: declarations
  are explicit on both sides and `bitmask` refuses every collision; both lock their
  definitions; `bitmask` has attribute access; `flagged` is as fast as astropy (1.0× on every
  row, against up to 16× before Phase 1); astropy is required. The astropy side is astropy
  as released, not the deprecated copy in `bitmask`. The changes to the scripts' cases are
  listed above.

- **D50. Message strings rewrapped to 88 columns** (found during the phase; fixed at the
  user's request, 2026-12-16). About 45 lines of exception and warning messages in
  `bitmask.py`, from every phase, ran to 89–97 columns, against `AGENTS.md`, which asks for
  strings to be wrapped by hand since `ruff format` doesn't and `E501` is off. Each was split
  at a space outside any f-string field, by a script that checked that the module's AST,
  without positions, was unchanged, so no message changed. The copied astropy code was left
  alone (D41).
- **D51. A `flag` of the wrong type raises `BitMaskError`** (found during the phase; fixed
  at the user's request, 2026-12-16). Passing a boolean array where a selector belongs, as
  `self.flagged(flag=self.NODATA | self.SATURATED)` does on an instance, where the bit
  attributes are planes, failed inside `_names` with
  `TypeError: 'numpy.bool' object is not iterable`. `_names` now expands only iterables that
  can hold names (lists, tuples, sets, arrays of strings or objects), and raises
  `BitMaskError` for anything else, describing what was given. A boolean array, a plane or a
  bool adds that selectors come from the class (`ImageBitMask.NODATA`); an integer points to
  `from_value()`. Not in the plan.

### Verification at the end of Phase 4

- `uv run ruff check` and `uv run ruff format --check` are clean.
- `uv run pytest`: 584 passed, including the README doctests.
- `uv run pytest --doctest-glob=bitmask_vs_nddata.md claude/bitmask_vs_nddata.md`: passes.
- `uv run tox`: all five environments pass, the oldest with numpy 2.0.0 and astropy 6.1.0.
- All five `bitmask_vs_nddata/` scripts run, the four functional ones with `-W error`.
- `timing.py`: 1.0× of astropy on every row, in two runs.

## Before Phase 5: items to settle

Recorded 2026-12-17, to be picked up when Phase 5 starts.

**Ready.**
- The astropy fork's `main` was merged with upstream again on 2026-12-18, and the `bitmask`
  branch rebased onto it, at `~/Work/packages/astropy/astropy` (`859c5de848`, 0 commits
  ahead of or behind upstream `main`). All astropy development happens on that branch.
- Upstream hasn't changed `nddata/bitmask.py`, `nddata/tests/test_bitmask.py`,
  `docs/nddata/bitmask.rst`, `ndarithmetic.py`, `compat.py` or `ccddata.py` since the version
  copied in Phase 3 (`b5d0542379`); the only `nddata` change is a docs fix in
  `docs/nddata/nddata.rst`.
- The development environment, `~/.virtualenvs/astropy`, has the branch installed in
  editable mode with the `dev` dependency group (`pip install -e . --group dev`: `dev` is a
  PEP 735 group in astropy, not an extra): astropy 9.0.0.dev89, numpy 2.5.5, Python 3.13.
- Baseline before any change: `python -m pytest astropy/nddata docs/nddata` gives 1338
  passed, 2 skipped.
- The checkout has an untracked `tmp` file of the user's, which stays out of every commit.

**First: selection strings (D52), now done.** Before Phase 5, and in this repository, so that the
migration to the astropy branch stays minimal: replace `parse` with the string syntax in
[`bitmask_selection_rules.md`](bitmask_selection_rules.md) (revision 2, which records the
decisions of 2026-12-17), and give `BitSelector` what that syntax needs:
- pixel logic over bit names, with `|`, `&`, `^`, `&!`, `-`, `*` and parentheses, and no
  precedence: one operator per level of parentheses;
- the new class methods `all_of` (for `&`) and `odd_of` (for `^`, an odd number of terms), each
  taking at least two different terms;
- selectors accepted as terms (sub-expressions) by `any_of`, `all_of`, `odd_of` and `none_of`;
  lists are still flattened;
- a selection, or any part of one, that can be shown to select nothing raises, in strings and
  methods alike (a change in behavior, to be documented);
- `str(selector)` gives a canonical string that parses back to an equal selector;
- no integers, `~`, `,` or `+` in strings: a clean break from astropy's syntax, which survives
  only in the deprecated interface;
- no new Python operators on selectors; `|` and `select` stay.

Settled during implementation: whether `to_dict` and `select` are extended to nested
selectors, kept for today's form only, or removed in favor of `parse` and `str()`; and how
"selects nothing" is proven when a string uses `*`. The README (with quoted strings, and the
quoting requirement), the migration guide, `bitmask_vs_nddata.md` and its `selection.py`, and
`CHANGELOG.md` are updated with the code.

### Items to settle for Phase 5

This is the one list of what Phase 5 needs decided. It merges the items recorded here on
2026-12-17 (plan §8 was written before D30, so parts of it assume the old design; D30 lists the
items it changed) with the points raised by the review of `ccdproc` and `specutils` in
[`bitmask_to_astropy_downstream.md`](bitmask_to_astropy_downstream.md), whose evidence is
not repeated here. Each item gives its sources, what is known, and what needs deciding.

**Masks in `astropy.nddata`**

- **S1. The scope of the conversion audit** (earlier item 1; downstream point 2). §8 assumed
  that numpy would see a mask as boolean by default, so that only explicit integer conversions
  (`.astype(...)`, `dtype=`) needed auditing. Under D30 every untyped use raises
  `BitMaskError`. The forms seen so far:
  - `np.asarray(mask)` or `np.array(mask)` with no type, including in a mask setter;
  - indexing with a mask, `data[mask]`, and with its inverse, `data[~mask]` (`~` returns a
    mask);
  - comparison with a number, `mask != 0`;
  - `np.array` of a list of masks;
  - a mask as a Table column;
  - array methods a mask lacks, such as `mask.reshape` and `mask.astype`.

  To decide: that the audit of `astropy/nddata` looks for all of these, and that the APE lists
  them as what downstream code meets.
  *Decided (2026-12-18), D57:* yes. The audit looks for all of these, in `astropy/nddata` and
  also in `ccdproc` and `specutils`, whose uses become examples for a migration guide for
  packages that depend on `NDData`. For now the goal is to list the results in the APE; some
  may later be dealt with by changes to `bitmask` or to the astropy branch.
- **S2. Mask arithmetic, `handle_mask`** (earlier item 2; downstream point 4). §8's default
  combines two instances of the same class with `bitwise_or`, and everything else with
  `logical_or`. Two cases fall outside it:
  - **`handle_mask=np.bitwise_or` given explicitly, with a mask instance on one side and a
    boolean or integer mask on the other**, raises `BitMaskError` under the operator rules of
    D30 (an operand with no mask works). To decide: whether `NDArithmeticMixin` refuses, falls
    back to booleans with a warning, or wraps the integers.
  - **`handle_mask=np.logical_or` given explicitly**, as `ccdproc` always does, returns a
    boolean whatever the default does. To decide: whether two masks of the same class combine
    bitwise under an explicit `logical_or` as well, or only under the default.

  *Decided (2026-12-18), D54:* an explicit `handle_mask` is done as requested, with guards
  only where the request cannot be performed. So an explicit `np.bitwise_or` with a mask
  instance and a boolean or integer mask is refused, and an explicit `np.logical_or` combines
  two masks of the same class logically, giving a boolean. The rationale: the code does what
  its author asked, even where the developers expect the request is wrong. It follows that two
  masks of different classes under an explicit `logical_or` give a boolean without the
  `BitMaskWarning` §8 planned for the default, since the result is what was asked.

  The default is `handle_mask=np.logical_or` itself (`ndarithmetic.py`, line 175), so it
  cannot be told apart from an explicit `logical_or`. *Decided (2026-12-18):* the default
  becomes a sentinel meaning "masks of the same class combine with `bitwise_or`, everything
  else with `logical_or`", which is today's behavior for every existing kind of mask. The
  signatures and docstrings of `add`, `subtract`, `multiply` and `divide` change with it. The
  sentinel's name is chosen in Phase 5. (Rejected: keeping `np.logical_or` as the default and
  dropping §8's bitwise default, under which default arithmetic would turn two `BitMask` masks
  into a boolean.)
- **S3. The array API** (downstream point 3). `ccdproc`'s mask setter,
  `xp.asarray(value, dtype=xp.bool, device=...)`, is meant as a draft for astropy itself. A
  `BitMask` is numpy-only (D19), and `array_api_compat` does not treat it as an array. To
  decide: the position the APE takes, for example that a `BitMask` mask stays in numpy, on
  the host, whatever the namespace of the data; and whether Phase 5 does anything about it.
  *Decided (2026-12-18):* the short-term goal is to integrate `bitmask` into `NDData` as
  `NDData` is now, and that is the APE's main position. The APE notes the limits of the
  `bitmask` design with respect to the array API, and the options for further development,
  without taking a position on, or recommending, an array-API integration. Phase 5 does
  nothing about it.
- **S4. What counts as "masked" when a mask becomes boolean** (earlier item 5; downstream point
  5). How undeclared bits count is an open question for the community (D35), not a Phase 5
  decision. What is known: a boolean conversion (`dtype=bool`) means "any bit set",
  undeclared bits included, not `flagged()`, and it is what `ccdproc`, and any code that
  converts that way, sees. To decide: that Phase 5's `CCDData` changes (`mask_bitmask=` on
  reading, the boolean conversion) do not settle the question by accident, and that the APE
  states this behavior as a fact beside the open question.
  *Decided (2026-12-18):* yes. The behavior must be clear, particularly where it differs from
  the current behavior, and these design decisions are highlighted in the APE; how is worked
  out in Phase 6.

**Deprecations**

- **S5. Deprecations under warnings-as-errors** (downstream point 6). The deprecations of
  `flags` (on `NDData(flags=...)`, `.flags`, `FlagCollection` and `hdu_flags`) and of
  `bitfield_to_boolean_mask` make `ccdproc`'s tests fail as soon as they are released, since
  they turn warnings into errors: every `combine` reads `ccd.flags`, one test sets `flags=`,
  and `ccdproc` exports a wrapper of `bitfield_to_boolean_mask`. To decide: whether Phase 5
  deprecates all of these as planned, and that the APE lists the affected uses so that they
  can be changed during the deprecation period.
  *Decided (2026-12-18):* Phase 5 deprecates all of these, as planned. The APE says so, and
  sets out the implications for `ccdproc`. Discussion of the APE may lead to a different path,
  but deprecation is the initial approach.

**Downstream packages**

- **S6. Packages with their own mask setters** (earlier item 6; downstream point 1). Phase 5
  changes the setter of `NDDataArray`, which neither package uses: `ccdproc`'s `_set_mask`
  converts every mask to booleans, and `Spectrum`'s setter raises on a `BitMask`. `ndcube`
  keeps a `BitMask` (except in `rebin`). To decide: that the APE names the three packages and
  what each would change; whether Phase 5 includes anything for them (issues or draft
  changes); and whether to report upstream the bug the review found in `specutils` today,
  where an integer mask breaks the `flux[~mask]` selections.
  *Decided (2026-12-18), D56:* the APE names the three packages and discusses how the proposed
  changes affect them. Phase 5 includes no issues or draft changes for `ccdproc`, `ndcube` or
  `specutils`, beyond the text of the APE. The `specutils` bug is reported upstream, at the
  time the APE is submitted: a step added to Phase 6.

**The astropy branch**

- **S7. The test file names clash** (earlier item 3). §9 adds this repository's
  `tests/test_bitmask.py` "beside astropy's own `test_bitmask.py`", which is the same name.
  Proposed: `astropy/nddata/tests/test_bitmask_class.py`, or similar.
  *Decided (2026-12-18), D55:* as with `bitmask.py`, the two files are combined into one
  `astropy/nddata/tests/test_bitmask.py`. As far as possible, the tests that go when the
  deprecated code is removed form one coherent block in the file.
- **S8. New names in `astropy.nddata`** (earlier item 4). `astropy/nddata/__init__.py` does
  `from .bitmask import *`, so `Bit`, `BitMask`, `BitMaskCodingError`, `BitMaskError`,
  `BitMaskMeta`, `BitMaskWarning`, `BitPlane` and `BitSelector` join the namespace. `Bit` is
  a generic name there. To decide: whether to keep it; the APE should justify the names.
  *Decided (2026-12-18), D53:* `Bit` is renamed `BitDef`, the class used to define a bit.
  Alternatives considered: `BitDefinition` (clear, but long when repeated in a class body),
  `MaskBit`, `BitSpec` ("spec" reads as spectrum), `FlagDef`, `BitFlag` (taken by astropy's
  deprecated class) and `Flag`, as well as nesting it as `BitMask.Bit` or leaving it out of
  `astropy.nddata`'s exports. *Done:* in the code, tests, README, `bitmask_vs_nddata.md` and
  its scripts, and the downstream probes; earlier entries of this log keep the old name.

### D52: selection strings, as implemented

Implemented 2026-12-17, as the rules document describes; committed as `f53fe6d`, and CI passes
on GitHub. Decided during the work:
- **`select` and `BitSelector.to_dict` are removed** (the user's choice, from four options:
  drop both, drop only `to_dict`, keep both for the flat form, or extend both to nesting).
  `parse` and `str(selector)` are the configuration interface. `BitMask.to_dict`, the header
  keyword map, is unaffected.
- **Proving "selects nothing":** decided directly for selectors of names only; otherwise by
  evaluating every combination of the bits referred to, holding bits the "none of" part names
  directly at zero, when at most 16 bits are left. A larger nested selector is accepted
  unchecked.

Changes in behavior that follow from the decisions, beyond what the rules document lists:
- `|` between selectors now accepts a selector with a "none of" part, as a sub-expression; it
  raised `TypeError` before.
- `BitSelector(B)`, `from_value(0)` and `flagged(values, flag=[])` raise `BitMaskError`, since
  each selects nothing. `flagged` with no `flag` on a class that declares no bits still returns
  all False.
- `int()`, `turn_on`, `turn_off`, `toggle`, `consolidate` and `unpack` take only a plain set of
  bit names; anything else raises, saying it is "not a set of bit names".
- `repr` is unchanged for a set of names with an optional "none of" set of names, and is
  `<ImageBitMask: string>` for anything else. The `(no bits)` form is gone.
- `all_of` and `odd_of` became reserved bit names, since bit names can't be `BitMask`
  attributes.

**For the migration and the APE.** Converting an astropy integer `ignore_flags` mechanically
now needs two cases handled apart: 0 (nothing ignored), where `from_value(0)` raises, and a
mask of every bit (nothing tested), where `without` raises. The README's Table 1 example uses
`without(B.flagged_bits(ignore))`, which handles 0, and states that the all-bits row (255)
flags nothing, as `ignore_flags=None` does. The deprecated astropy functions copied in Phase 3
are unaffected: they don't use selectors.

**Implementation.** A selector holds a kind (`any`, `all` or `odd`), terms (bit names or
selectors) and a "none of" tuple, normalized as R10 describes, and `flagged` evaluates the
tree. A set of names, with or without a "none of" set, still takes the single-pass path, so
`timing.py` is unchanged. The parser is three module-level helpers (`_parse_expression`,
`_parse_term`, `_unexpected_token`) over the tokens of `re.findall(r"&!|\w+|\S", spec)`;
`parse` prefixes every error with `Cannot parse '...':`.

**Tests.** 62 more (646 in all). They cover `all_of` and `odd_of`; six nested selectors on
arrays, scalars and `invert`, and pickled; normalization and structural equality; thirteen
refused selections; the 16-bit proof on the 64-bit class; fifteen strings against the
equivalent methods, with round trips; canonical strings; twenty-four malformed strings; and
500 seeded random strings checked against numpy's logical operators on the bit planes. Tests
of `select`, `to_dict`, the old `parse` syntax and empty selectors were replaced.

**Verification.**
- `uv run ruff check` and `uv run ruff format --check` are clean.
- `uv run pytest`: 646 passed, including the README doctests.
- `uv run pytest --doctest-glob=bitmask_vs_nddata.md claude/bitmask_vs_nddata.md`: passes.
- `uv run tox`: all five environments pass.
- The four functional `bitmask_vs_nddata/` scripts run with `-W error`; `selection.py` has
  three more tasks (twelve), all agreeing with astropy.
- `timing.py`: 1.0× of astropy on every row but one (1.1×, "Any flag set", within the noise
  between runs).

### Code review before Phase 5

Recorded 2026-12-17, after `f53fe6d`: a review of lines 1–3,830 of `src/bitmask/bitmask.py`
(the copied astropy interface after them was not reviewed). Coverage was measured with a
throwaway `pytest-cov` (`uv run --with pytest-cov`; no dependency added): 97% of lines and
branches, 1,204 statements. Each bug below was confirmed by running it. Nothing has been
changed yet; the user decides which items to take on.

**Bugs.**
- **R1. Header prefixes can collide with FITS indexed keywords.** `prefix = "NAXIS"` passes
  `_prefix_problem`, and `parse_header` then reads `NAXIS1 = 100` and `NAXIS2 = 200` as bit
  definitions, so `validate_header` reports a mismatch. `CRPIX`, `CDELT`, `CTYPE`, `TTYPE`,
  `TFORM` and other indexed families are the same. Options: refuse those prefixes, or read only
  two-digit suffixes 00–63 with string values.
  *Done:* `_prefix_problem` refuses a prefix that is the stem of such a family: those of the
  FITS standard (array axes, table columns, random groups), of the WCS papers (image headers,
  binary tables and pixel lists, including the `PCi_j` forms) and of SIP (`A_p_q`). It applies
  at declaration (`BitMaskCodingError`) and to a prefix passed to a header method
  (`BitMaskError`). Reading only string values was not enough on its own, since `CTYPE1` and
  `CUNIT1` hold strings. Tests: eleven refused stems, six near misses accepted beside such
  keywords, and a header holding `NAXIS1`/`NAXIS2` that validates.
- **R2. "Valid bits are: ..." omits retired bits,** which can be named; the list comes from
  `keys()`. In `bit`, `is_retired` and `BitMask._terms`.
  *Done:* the list comes from a new `_bit_list()`, every declared bit in bit order, retired ones
  marked: `Valid bits are: NODATA, CR, OLDFLAG (retired), LOWSNR.` The two wordings ("X is not
  a bit of ..." and "Unrecognized bits for ...") are kept. Tested by the full message, for
  `bit`, `is_retired` and a selection.

**Consolidation.**
- **R3. The two forms of each shared method.** Eight methods are written on `BitMaskMeta` (318
  lines) and again on `BitMask` (199 lines). The copies have drifted: the instance `flagged`
  docstring predates D52 ("where any of the selected bits is set"), and the instance `unpack`
  doesn't say a selector must be a plain set. See R9.
  *Docstrings done:* the instance `flagged` and both `consolidate` docstrings now speak of where
  the selection is met, and the instance `unpack` says a selector must be a plain set. The
  duplication itself waits for R9.
- **R4. The integer-type check** (`dtype.kind not in "iu"`) is written six times (`_values`,
  `_set_array`, `__setitem__`, `_bit_value`, `__array__`, `_bit_operation`), with differently
  worded messages.
  *Done:* `_require_integer_type(values)` replaces the four that refuse a non-integer type
  (`_values`, `_set_array`, `__setitem__`, `_bit_value`), with one message. The checks in
  `__array__` (a conversion target) and `_bit_operation` (a result type) test something else
  and are kept.
- **R5. The other-class check** is written nine times, raising `TypeError` for selectors and
  `BitMaskError` for masks. The user agreed (2026-12-17) that selectors raise `BitMaskError`
  too.
  *Done:* `_require_same_class(bitmask, item)` replaces eight of them (selector `|`,
  `_flatten_terms`, `_selector`, `_values`, `_set_array`, `__setitem__`, `_mask_operands`) and
  raises `BitMaskError` with one message, "... cannot be used with X: they are different bit
  definitions." The check on `out=` in `_bit_operation` also refuses non-masks and keeps its
  own message. Tested by one parametrized test over ten paths.
- **R6. Bit lookup** ("is this a declared bit") is in `bit`, `is_retired` and `BitMask._terms`;
  one helper returning the `Bit` would also fix R2.
  *Done with R2:* `bit` and `is_retired` share `_declared_bit(flag)`, which returns the `Bit`.
  `BitMask._terms` checks many names at once and keeps its own check, with the shared list.
- **R7. The single-integer check** is in `flagged_bits` and `from_value`.
  *Done:* both call `_require_single_integer(value)`.
- **R8. `undeclared`** repeats `_any_set`'s single-pass `out=` test inline.
  *Done:* it calls `_any_set`.
- (Not proposed: `BitPlane` and `BitMask` share `shape`, `ndim`, `size`, `dtype`, `len`,
  `any`, `all` and `sum`, but with different meanings, so they stay separate.)

**Structure.**
- **R9. Shared methods split across the metaclass and the class** (D18). The class forms are on
  `BitMaskMeta`, the instance forms on `BitMask`, and their helpers are classmethods of
  `BitMask`, so each method is documented twice and the class form is found under
  `BitMaskMeta`. Proposal: generate the instance forms (three patterns: pass-through, `_change`,
  index) so each method has one docstring describing both forms.
  *Decided (2026-12-17):* each method has one docstring describing both forms.
  *Done:* a module-level descriptor, `_SharedMethod`, replaces
  `astropy.utils.decorators.sharedmethod`, which this module no longer uses. Each method
  is written once on `BitMask`, as its class form, and decorated by `_reads_array` (`flagged`,
  `unpack`, `undeclared`), `_changes_array` (`turn_on`, `turn_off`, `toggle`, `consolidate`) or
  `_reads_element` (`flagged_bits`), which build the instance form. On the class, the method
  is the class form bound to the class; on an instance, the generated form, which carries the
  same docstring and its own signature, so `inspect.signature` and `help()` show the right
  arguments for each. `BitMaskMeta` now only fixes the definition, and `BitMask._change` is
  gone. This reverses the placement chosen in D18 (Design A), though not its behavior.
  `select` became keyword-only: a positional one now raises a `TypeError` that says so
  (every caller already gave it by keyword). Tested by the signatures and docstrings of both
  forms of all eight methods.
- **R10. `BitMask._terms` (a classmethod that flattens arguments) and `BitSelector._terms` (a
  selector's terms)** share a name; rename the first, for example `_flatten_terms`.
  *Done:* renamed `_flatten_terms`.
- **R11. `_writable_selector` also serves `unpack`,** which writes nothing; rename, for example
  `_set_of_names`.
  *Done:* renamed `_set_of_names`.
- **R12. `BitMask` and `BitSelector` use each other's private attributes** (`_terms`,
  `_is_set`, `_matches`; `_combined_value`, `_bit_value`). The user decided (2026-12-17) to
  separate them cleanly even though they share a module: each class reaches the other only
  through a small, deliberate set of methods, not its internal attributes.
  *Interface, agreed 2026-12-17:*
  - Neither class reads the other's attributes (`_terms`, `_kind`, `_none_of`, `_bitmask`).
  - What both need moves to module-level functions that take the mask class and use only its
    public interface (`bits`, `bit()`, its name): `_bit_value`, `_combined_value` (typed bit
    values), `_flatten_terms`, `_names` (argument handling) and `_bit_list` (the "Valid bits"
    list). `BitMask` calls them too.
  - `BitMask` builds selectors with the public constructor, which gains keyword-only `all_of`
    and `odd_of` beside `any_of` (the user's choice, over keeping `BitSelector._create` as a
    private seam). Only one of the three may be given.
  - `BitMask` uses two private selector methods: `_matches(values)`, to evaluate, and a new
    `_bit_names()`, which returns the names of a plain set or None, in place of `_is_set()`
    plus reading `_terms`.
  - `_set_of_names` returns names, not a selector; `_require_same_class` reads the public
    `selector.bitmask`.
  - A comment in each class states its side of the interface.

  *Done:* as agreed. `_is_set()` is gone, since `_bit_names()` covers its one other use
  (`__int__`). `BitSelector._create` remains for the selector's own use (its operators,
  `without`, `none_of`, unpickling). `none_of` became keyword-only with the new keywords, so
  `BitSelector(B, x, y)` now raises `TypeError`. No other behavior or message changes. Tested
  by a new test comparing the constructor with the class methods; `README.md` shows the
  constructor.
- **R13. `BitMask.to_dict`** is now the only `to_dict`, and its name doesn't say it maps header
  keywords to bit names. To be weighed with item 4 of "To settle" (new names in
  `astropy.nddata`, now S8): for example `header_keywords()`, or private.
  *Decided (2026-12-17):* removed, so it no longer needs a name. It was two lines, one of them
  (resolving the prefix) repeated in `to_header`, its only caller. `to_header` now builds each
  keyword itself, and its docstring takes over the two-digit numbering and the note on retired
  bits. The test of stable keywords reads them from `to_header`.
- **R14. Module size:** about 3,800 lines of our code plus about 700 copied. A single module
  is the plan (§2) and is kept; R3–R9 would remove roughly 200–300 lines.

**Test coverage.** Lines not run by any test:
- **R15.** `flagged` with no `flag` on a class that declares no bits (1789–1791, added in
  D52); `consolidate` on a scalar (1960); `mask.array = None` (3132–3133); a class method given
  an instance of another class (2725–2730); `_bit_value` with a non-integer numpy scalar
  (2774); `BitPlane`'s `ndim`, `size`, iteration, `bool()`, `all()`, `nonzero()`, `copy=False`
  and `out=` naming a plane (1308–1386); `==` with `out=` naming a mask (3276); `Bit.__eq__`
  with a non-`Bit` (323).
  *Done:* a test for each, plus three more lines not run by then: `BitSelector` given a
  non-class, deleting a plain class attribute, and a mask's `ndim` and `size`. Every line and
  branch of our code is now run (99% of the module; the one line left, 4151, is astropy's
  copied `BitFlagNameMap.__iadd__`, kept as astropy wrote it).
- **R16.** Gaps a line count misses: nested selectors (`all_of`, `odd_of`, nested `none_of`) on
  signed `int64` values with bit 63 (they work, but are untested); a selector left unchecked
  because more than 16 bits remain; and the full text of the most common error messages, since
  short `match` strings let R2 pass.
  *Done:* seven nested selections over every combination of bits 0, 1, 62 and 63, as `int64`
  and as `uint64`; a selection that selects nothing refused over 16 bits and accepted
  unchecked over 18; and twelve common errors matched in full. Writing these found one
  message to fix: the other-class error read "A OtherBitMask mask", now "A mask of
  OtherBitMask".

**Proposed order.** (1) R1 and R2, with tests; (2) R4–R8, R10, R11 and the drifted docstrings
of R3; (3) R12: separate `BitMask` and `BitSelector`, with the interface between them proposed
to the user before it is implemented; (4) R15 and R16; (5) decide on R9 before Phase 5; (6) add
R13 to item 4 of "To settle" (now S8). All six are done; step 6 became R13's removal of `to_dict`.

## Phase 5: the astropy branch

Started 2026-12-18, on the `bitmask` branch at `~/Work/packages/astropy/astropy`
(`859c5de848`). The changes are left uncommitted for the user.

### Step 1: the module and its tests

- **`astropy/nddata/bitmask.py`** is `src/bitmask/bitmask.py` at `7b8febe`, with these
  changes:
  - astropy's license line at the top;
  - the attribution note points to `licenses/MANGADAP_LICENSE.rst` and
    `licenses/PYPEIT_LICENSE.rst`, added to astropy's `licenses/` (copies of the files in
    this repository's `licenses/`; D59);
  - the note on the deprecated interface and the comment where it begins now describe
    it as this module's earlier content, not a copy;
  - the change markers read "Added for the deprecation" and "Changed for the deprecation"
    rather than "in bitmask";
  - three `~bitmask.` references read `~astropy.nddata.`;
  - `__doctest_skip__` (D58).

  The deprecated section was compared with upstream's `bitmask.py`: it differs only by the
  marked changes. `_DEPRECATED_SINCE` stays `"9.0"`, the version in development.
- **`astropy/nddata/tests/test_bitmask.py`** combines the two files (D55): this
  repository's `tests/test_bitmask.py`, importing from `astropy.nddata`, followed by
  astropy's original tests, in the last block, which begins with this repository's tests
  of the deprecated interface. In place of the module-level `pytestmark`, each of astropy's
  32 original tests is marked `@ignore_deprecation`, so the mark goes with the block. The one
  other change is the module name expected by `test_from_flag_name_map`
  (`astropy.nddata.bitmask`). 717 tests, as here.
- **The copies are made by two scripts** in `claude/bitmask_to_astropy_scripts/`, run from
  any directory: `copy_module.py` writes `astropy/nddata/bitmask.py`, and `combine_tests.py`
  writes `astropy/nddata/tests/test_bitmask.py`. Each applies its changes as exact
  replacements, and stops before writing anything if one doesn't match once. With
  `--check`, each only reports whether the astropy file already matches.
- **`docs/nddata/bitmask.rst`** gets a `.. deprecated:: 9.0` note pointing to `BitMask`,
  and a hidden doctest that ignores the deprecation warnings for the page (D58).
- **Checks:** `python -m pytest astropy/nddata docs/nddata` gives 1929 passed, 6 skipped
  (the baseline's 2, plus the 4 deprecated docstrings); `ruff check` and
  `ruff format --check` (0.17.7, astropy's configuration) are clean on both files.

### Step 2: `NDData`, arithmetic, `CCDData` and the deprecations

All in the astropy branch, uncommitted.

- **`NDDataArray`'s mask setter** (`compat.py`), inherited by `CCDData`, keeps a `BitMask`
  instance. One with no array raises `ValueError`, as does one whose shape differs from the
  data's. Everything else is converted to booleans, as before. The base `NDData` is
  unchanged. The `mask` parameters of both classes document it.
- **The arithmetic default** (`mixins/ndarithmetic.py`) is a public function, `mask_or`,
  defined in `bitmask.py` and exported from `astropy.nddata` (D60):
  - two masks of the same class are combined with `np.bitwise_or`;
  - two masks of different classes are combined with `np.logical_or`, with a
    `BitMaskWarning` that the bits were dropped;
  - every other pair uses `np.logical_or`.

  S2 called for a sentinel. A function meets the same need: it is a different object from
  `np.logical_or`, so an explicit `logical_or` can still be told apart. It is also a
  callable, the type `handle_mask` already documents, so `_arithmetic` needs no special
  case, and code can pass it explicitly.

  It was first `combine_masks`, in `mixins/ndarithmetic.py`. That name is already public as
  `astropy.utils.masked.combine_masks`, which takes a sequence of masks, and every rule the
  function applies is about `BitMask`. As `mask_or`, after `numpy.ma.mask_or(m1, m2)`, it
  sits beside `BitMask` in `bitmask.py`, and so is also in `src/bitmask/bitmask.py`, with
  its tests in `tests/test_bitmask.py`; the arithmetic tests stay in
  `test_ndarithmetic.py`.

  An explicit `handle_mask=np.logical_or` gives a boolean with no warning, and an explicit
  `np.bitwise_or` with a mixed pair raises `BitMaskError` from the operator itself (D54).
  `add`, `subtract`, `multiply` and `divide` document the new default with a
  `versionchanged`. Collapse operations (`sum`, `mean`, `min`, `max`) go through
  `astropy.utils.masked`, as before, so their mask is boolean.
- **`CCDData` and FITS** (`ccddata.py`):
  - `to_hdu` (and so `write`) writes a `BitMask` mask as its integers, with
    `type(mask).to_header()` in the mask extension's header;
  - `fits_ccddata_reader` takes `mask_bitmask=`. If it is given, it validates the cards
    (`validate_header`) and returns `mask_bitmask(raw)`. A file without cards raises
    `BitMaskError`, and an argument that isn't a `BitMask` subclass raises `TypeError`.
    Without it, the mask is boolean, as before.

  The round trip keeps the bits and the integer type (`uint8`, `int16`, `uint16`, `int32`,
  `int64`; signed types come back big-endian, as FITS stores them).
- **The audit of mask conversions in `astropy/nddata`** (S1, D57), over every code line that
  mentions a mask:

  | Where | Form | With a `BitMask` | Change |
  |---|---|---|---|
  | `compat.py`, mask setter | `np.asarray(value, dtype=bool)` | would drop the bits | `BitMask` branch first |
  | `ccddata.py`, `to_hdu` | `mask.astype(np.uint8)` | `AttributeError` | `BitMask` branch first |
  | `nduncertainty.py`, `_get_err_at_extremum` | `mask.reshape(...)` | `AttributeError` | converted to booleans first |
  | `compat.py`, `__array__` and `__array_wrap__`; `nduncertainty.py`, collapse | `np.ma.masked_array(x, mask)` | works (booleans) | none |
  | `nddata.py`, `__repr__`; `ndarithmetic.py`, collapse | `Masked(data, mask=mask)` | works (booleans) | none |
  | `ndarithmetic.py`, collapse with `operation_ignores_mask` | `np.ma.masked_array` | works (booleans) | none |
  | `ndslicing.py`, `_slice_mask` | `mask[item]` | a mask of the same class | none |
  | `nddata.py`, `__init__`; `ndarithmetic.py`, one mask or `first_found` | `deepcopy(mask)` | works | none |
  | `compat.py`, `convert_unit_to` | `mask.copy()` | works | none |
  | `decorators.py`, `support_nddata` | passes `mask` through | works | none |

  `utils.py` (`Cutout2D`), `blocks.py` and `covariance.py` don't touch masks. Indexing data
  with a `BitMask` mask (`nd[nd.mask]`, as in a doctest of `ndslicing.py` with a boolean mask)
  raises, as D30 intends. The `ccdproc` and `specutils` side of the audit is recorded in
  [`bitmask_to_astropy_downstream.md`](bitmask_to_astropy_downstream.md).
- **The deprecations** (S5), each issuing one `AstropyDeprecationWarning` per call that
  points to a `BitMask` mask:
  - `NDDataArray(flags=...)` and `CCDData(flags=...)`, and reading or setting `.flags`. The
    constructor and the FITS reader set the flags through a new private `_set_flags`, so they
    don't warn a second time. Flags carried over from an `NDDataArray` given as the data
    don't warn;
  - `FlagCollection`, through astropy's `deprecated` decorator;
  - `hdu_flags` in `to_hdu` (so in `write`) and in `fits_ccddata_reader`; the reader builds
    its `FlagCollection` without a second warning;
  - `support_nddata` reads `flags` with the warning suppressed, since it reads every
    supported property whether the function uses it or not.

  The deprecated functions of `bitmask.py` were already deprecated in step 1.
- **Documentation.** `docs/nddata/ccddata.rst` gets a short `BitMask` example (a mask
  class, `CCDData`, `write`, and `read` with `mask_bitmask`), a `.. deprecated:: 9.0` note on
  flags, and a hidden doctest that ignores the deprecation warnings of the flags examples
  (D61). The parameter docstrings carry `versionadded`, `versionchanged` and `deprecated`
  notes.
- **Tests.**
  - The existing tests of flags (9 in `test_compat.py` and `test_ccddata.py`) are marked
    `@ignore_flags_deprecation`, a filter on the three deprecation messages, and
    `test_flag_collection.py` filters the `FlagCollection` warning for the module.
  - New tests: in `test_compat.py`, the setter, slicing, `np.ma`, copies and the flags
    warnings; in `mixins/tests/test_ndarithmetic.py`, the default, each `handle_mask` case
    and collapse operations; in `test_ccddata.py`, `to_hdu`, the round trip for five
    integer types, reading without a class, the refusals, and the `flags`,
    `FlagCollection` and `hdu_flags` warnings.
- **Found upstream, not changed.** `min` or `max` along an axis with
  `propagate_uncertainties=True` raises `AttributeError` when the data have **no** mask
  (`_get_err_at_extremum` reshapes `None`). It is independent of this work; the fix above
  only covers a `BitMask` mask. It is reproduced with astropy 8.0.3, so it predates this
  branch. *To do:* fix it in a separate small astropy PR from upstream `main`, so that it
  can be backported; this branch's changelog has no entry for it.
- **Changelog fragments** in `docs/changes/nddata/`, named `XXXXX.*` until the PR has a
  number: two `feature` entries (`BitMask` and its classes; `NDDataArray`, `CCDData`,
  `mask_or` and FITS) and four `api` entries (the default `handle_mask`, a mask that is
  no longer always boolean, the deprecated bitmask functions, and the deprecated flags).
  The `nduncertainty.py` fix has none: it fixes a failure that only this branch's
  `BitMask` masks can cause.
- **Checks:**
  - `python -m pytest astropy/nddata docs/nddata`: 1962 passed, 6 skipped (1969 with the
    `mask_or` tests);
  - `convolution`, `io/fits`, `io/registry`, `modeling`, `table` and `wcs`, the other
    subpackages that import `astropy.nddata`: 10029 passed, 192 skipped, 134 xfailed;
  - `ruff check` and `ruff format --check` are clean on `astropy/nddata` and `docs/nddata`.

### The original implementation is attributed (D59)

The user pointed out (2026-12-18) that `BitMask` was first written as
`mangadap/util/bitmask.py` in the MaNGA Data Analysis Pipeline (`~/Work/packages/mangadap`,
BSD 3-Clause, copyright SDSS), and that its license was not carried into PypeIt or `dc3`. So
`BitMask` is now attributed to the MaNGA DAP, whose license is added as
`licenses/MANGADAP_LICENSE.md` here and `licenses/MANGADAP_LICENSE.rst` in the astropy branch.
PypeIt's license stays: `BitMaskArray` (`pypeit/images/bitmaskarray.py`), which became the
`BitMask` instance, and the exceptions (`pypeit/pkg/exceptions.py`) were PypeIt's own. The
module docstring, `licenses/README.md`, `README.md`, `AGENTS.md` and `bitmask_vs_nddata.md`
give both sources.

### The commit

- **astropy's pre-commit hooks** found two things on the first attempt to commit:
  - codespell rewrote `DELT` and `NAM` in `_prefix_problem`'s keyword stems (`CDELTi`,
    `TCNAMn`, `iCNAMn`). The words are kept with `# codespell:ignore delt` and
    `# codespell:ignore nam` on their lines, in this repository's module too, as astropy
    does elsewhere, rather than in the project-wide `ignore-words-list`;
  - the changelog fragments need a number in their names, so they stay out of the commit
    until the draft PR exists, and are then renamed after it.
- **Committed** as `e0f318c4d7` on the `bitmask` branch, pushed to the fork, and level with
  upstream `main` (`859c5de848`, nothing newer as of 2026-12-18).
- **Checks on the commit:** `astropy/nddata` and `docs/nddata`, 1969 passed, 6 skipped;
  the subpackages that import `astropy.nddata`, 10029 passed, 191 skipped, 134 xfailed;
  `copy_module.py --check` and `combine_tests.py --check` report both files in step with
  this repository. Here: `uv run pytest`, 725 passed; ruff clean; the `bitmask_vs_nddata`
  scripts run; `tox -e py312-test-oldestdeps,codestyle` passes.
- **Left for later:** the draft PR (the user's step), the changelog fragments renamed with
  its number, and the separate PR for the `min`/`max` failure with no mask.

## Phase 6: the APE

Started 2026-12-18. The draft is [`ape_draft.md`](ape_draft.md), in Markdown for now; it
becomes `APE<n>.rst` in the `astropy-APEs` repository, from its `APEtemplate.rst`.

- **Its structure** follows the template and plan §10: abstract; detailed description (the
  problem, usage, benefits, the mask as `NDData.mask`, interface choices, open questions,
  future work); branches and pull requests; implementation; backward compatibility
  (deprecations, changes in behavior, effects on `ccdproc`, `specutils` and `ndcube`);
  alternatives; decision rationale.
- **It describes the design as built**, not plan §8, which predates D30.
- **The decisions it carries:** undeclared bits (D35) and reserved names (Q-O) as open
  questions, each with both sides; the Array API noted without a position (S3); the changes in
  behavior stated beside the open question (S4); the deprecations and their effect on
  `ccdproc` (S5); the three downstream packages (S6, D56, D57). The alternatives add the
  boolean-view design that D30 replaced.
- **Its examples** use `astropy.nddata` and run as a doctest against the astropy branch
  (`python -m doctest -o ELLIPSIS -o NORMALIZE_WHITESPACE claude/ape_draft.md`, with the
  branch's environment): all pass, also with `-W error`.
- **A documentation page for `BitMask`**, which the branch lacked, is drafted in the astropy
  branch (uncommitted), adapted from `README.md`: the declaration, raw values, selectors and
  strings, instances, undeclared bits, FITS headers, `NDData`, methods of your own, and
  migration from the deprecated functions. At the user's request it replaces the content of
  `docs/nddata/bitmask.rst` (label `nddata_bitmask`), so the familiar URL shows the current
  interface, and the old page's content follows at the end, unchanged but for its headings,
  demoted one level, in a section titled "Deprecated: ..." with a `deprecated` directive
  (label `bitmask_details`, so existing references still resolve). Its doctests pass, and
  sphinx-lint and codespell are clean; Sphinx itself is not yet built (the local docs build
  fails, still to be looked at).
- **The docs build.** `make html` failed because `docs/api/` held pages generated in April
  2025, among them `astropy.cosmology.connect`, a module removed upstream since
  (`822e56dbca`); Sphinx never deletes generated pages, and the theme's edit-link hook
  failed on the missing module. `make clean`, then `make html`, builds. The branch then gave
  seven warnings, which Read the Docs (`fail_on_warning`, nitpicky) would treat as errors:
  `:func:` for `bool` (now `:class:`) and for `numpy.bitwise_or` and `numpy.logical_or`
  in `mask_or` (now `:data:`, as elsewhere in the module), fixed here and copied over; and
  a link to `CCDData.write` in `bitmask.rst`, which has no API entry (now a literal). The
  build now gives only upstream's `astropy.samp` deprecation warning.
- **Review pass** (2026-12-18). The downstream section is now self-contained, with the
  changes each package would need, rather than a link to
  `bitmask_to_astropy_downstream.md` (the user's choice). Corrected: arithmetic belongs to
  the mixin, not the base `NDData`; indexing with an index array copies; `flagged()` does
  test retired bits, so only undeclared bits differ from the boolean conversion; the
  `specutils` integer-mask bug selects the wrong pixels, not only raises. Added that the
  author implements and maintains the proposal (APE 1).
- **Selection strings as `flag`** (2026-12-23). At the user's request the examples now lead
  with selection strings, and the code accepts them directly (D62): `flagged`, and
  `consolidate` for its selection, read a `flag` string that is not a single word with
  `parse`; `turn_on`, `turn_off`, `toggle`, `unpack` and the bit `consolidate` sets refuse
  one, suggesting the list of names to give; a list of bits refuses a selection string as an
  item. A single word is still a name, so an unknown one is still reported as unrecognized.
  Copied to the astropy branch; both test suites pass, and the draft's doctest passes as
  written.
- **Two more open questions** (2026-12-23), added at the user's request and, like the first,
  with the case on each side and no recommendation:
  - **3. Should `NDDataArray` and `CCDData` give an empty mask its array?** Checked first: the
    mask setter (`compat.py`) raises `ValueError` for a `BitMask` with no array or of the
    wrong shape, from the constructor and on assignment, for both classes; the base `NDData`
    checks neither, which the draft now says. The question weighs filling the mask with a zero
    array of the data's shape against raising as now, with accepting the class itself
    (`mask=PixelBitMask`) as a middle ground.
  - **4. Should `BitMask` itself, or a class with no bits, have instances?** `BitMask` is not
    abstract: it is a class with no bits, and so instantiable. Checked: such an instance
    warns that every set bit is undeclared, `flagged()` is never true while the boolean
    conversion is, and a class with no bits cannot validate its own header (`to_header()`
    writes only the fingerprint, which `validate_header` refuses as recording no
    definitions). The question lists the uses (placeholders, keeping integers of unknown
    meaning on `NDDataArray`, generic code) against the objections, with options from
    allowing every instance, as now, to refusing instances of any class with no bits. The
    code is unchanged.
- **Claims re-checked** (2026-12-23), after the user's full read, in scratch clones and a
  scratch environment, leaving the forks and the user's environments untouched:
  - **Speed.** `timing.py` gives 0.9 to 1.2 times `bitfield_to_boolean_mask`, about 5 ms on
    4096 × 4096 `uint8`, but times only sets of bits. Selection strings with logic take
    longer: `"SATURATED & COSMICRAY"` 8.6 ms, `"(SATURATED | COSMICRAY) &! NODATA"` 15.9 ms;
    `parse` 0.03 ms. The draft's "any number of bits takes one pass" now says sets of bits,
    with these numbers.
  - **`ccdproc`** at upstream `bce929a`, run against the astropy branch itself (not the
    simulated setter): the mask survives copies and slices; `rebin`, `ccd_process` with
    `bad_pixel_mask`, `cosmicray_lacosmic` and `wcs_project` raise `TypeError`; `sigma_func`
    given a `CCDData` raises `BitMaskError`. The `flags` and `bitfield_to_boolean_mask` uses,
    and warnings as errors, are as stated. Its Array API work is on `main` for the
    unreleased 2.6.0 (2.5.1 is the latest release).
  - **`specutils`**, unchanged upstream since `733aaf2`: the nine `flux[~mask]` functions,
    the three writers (two FITS and the asdf converter) and the integer DQ masks of the JWST
    and `wcs1d` readers are as stated. `move_spectral_axis` is an argument of `Spectrum`, not
    a function; the draft now says so.
  - **`ndcube`** at upstream `4bfb030` (many commits since 2.4.3, including a `rebin` fix):
    same results; `rebin` still raises `AttributeError` at `ndcube.py:1329`.
  - **APE 2** (deprecation visible for at least a year, changes in major releases), **9.0 at
    the earliest** (8.1.0 at rc2, `main` at 9.0.dev) and the **PypeIt paths** (3.0.1, the
    latest release) are as stated. Upstream astropy `main` is still at the branch's base
    (2026-12-18), so the Phase 5 audit of `astropy.nddata` stands.
- **The astropy docs page leads with selection strings** (2026-12-23), as the draft does
  (uncommitted in the astropy branch). "Selecting Bits" now opens with `flagged(flag="...")`
  examples, the string syntax table, its rules, `"* - X"` against `"* &! X"`, and the refusal
  by the methods that change bits; `BitSelector` follows in a "Selectors" subsection. The
  introduction, the methods table, the instance example, "Methods of Your Own" and the
  migration section use strings too, and `validate_header` is described as refusing any
  change of name or position. The page's doctests, pre-commit and a nitpicky Sphinx build
  pass (only upstream's `astropy.samp` warning).
- **`README.md` leads with selection strings too** (2026-12-23), in the same arrangement as
  the astropy page: "Selecting bits" opens with strings, with `BitSelector` in a "Selectors"
  subsection, and the introduction, methods table, instance example, "Methods of your own",
  "Interface choices" and the migration guide use strings where they can. Its doctests pass.
- **Migration advice in the draft** (2026-12-23): a "Migrating from the deprecated
  interface" subsection of "Backward compatibility", after the deprecations, at the user's
  request. It converts a `BitFlagNameMap` with `from_flag_name_map`, checks two
  `bitfield_to_boolean_mask` calls against the equivalent selection strings (warnings
  suppressed in the example), maps the remaining arguments in a table, replaces `flags` with
  a `BitMask` mask, and lists the differences to watch for. The doctest passes.
- **Consistency pass on the draft** (2026-12-23), after the migration subsection was added.
  Fixed: `CCDData.write` stores `flags` only when given `hdu_flags`; the definitions travel
  with every FITS file `CCDData` writes, not every file; the syntax rules now say the left
  side of `-` must be a set of names (`"(A & B) - C"` raises, as checked); and the
  compared-by-value example is `value == 2` rather than `value == SATURATED`. Two paragraphs
  were rewrapped. The `ccdproc` claim that all four `TypeError`s come from the Array API
  check was confirmed, `rebin`'s included (`array_namespace` fails on the mask). The doctest
  passes.
- **Still open:** the draft pull request's link, the release numbers, the `specutils` report
  (D56), the astropy-dev post and the survey of users of the deprecated APIs. A comment at the
  top of the draft lists them.

## Deviations from the plan

| # | Phase | Item | Deviation | Status |
|---|---|---|---|---|
| D1 | 0 | 1 | `ruff format` excludes Markdown (`*.md`) | Done |
| D2 | 0 | 1 | `astropy` is first-party for import sorting | Done |
| D3 | 0 | 1 | `INP001` excluded for `tests/*` and `claude/bitmask_vs_nddata/*` | Done |
| D4 | 0 | 1 | `# noqa: PLR0911` on `minimum_dtype`, until Phase 1 | Done; removed in Phase 1 |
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
| D18 | 1 | 7 | Class forms on `BitMaskMeta`, through `sharedmethod` | Done |
| D19 | 1 | 1, 6 | `flagged` uses numpy's `out=` and `casting="unsafe"` | Done |
| D20 | 1 | 8 | Retired bits can be tested and cleared, not set | Closed in Phase 2 (item 3) |
| D21 | 1 | 7, 8 | Undeclared-bit check on assignment, `invert=` and `parse` deferred | Closed in Phase 2 |
| D22 | 1 | 4 | Extra declaration checks (keywords, class-body names, descriptions) | Done |
| D23 | 1 | 4 | `_fits_comment` gives no comment when there is no room | Done |
| D24 | 1 | 7 | Bits dropped by a subclass raise `AttributeError` | Done |
| D25 | 1 | 7, 8 | `BitMaskMeta`, `BitSelector` and `BitPlane` exported | Done |
| D26 | 1 | 7 | Class-form `consolidate` returns new values; `flag_set` renamed `flag` | Done |
| D27 | 1 | 7, 8 | Interface details the plan leaves open | Done |
| D28 | 1 | 1 | `timing.py` times the attribute row with `np.asarray` | Done |
| D29 | 1 | 7 | `bitmask_vs_nddata.md` doctests fail until Phase 4 | Closed in Phase 4 |
| D30 | 1 | 7; §8 | Q-Z2: bit operators work on bits; no default array conversion | Done; APE to state |
| D31 | 1 | 7 | `__array_function__`, and the edges of D30 | Done |
| D32 | 2 | 3 | A `[RETIRED]` description is plain text; `RETIRED_BIT_PREFIX` removed | Done |
| D33 | 2 | 2 | `bits` declared as a list of `Bit(name, position, description)`; positions required | Done |
| D34 | 2 | 2 | `nbits`, `max_value` and `minimum_dtype` with gaps | Done |
| D35 | 2 | 4 | Details of the undeclared-bit check; boolean conversion unchanged | Done; APE to ask as an open question |
| D36 | 2 | 6 | `info` details | Done |
| D37 | 2 | 7 | `parse` details | Done |
| D38 | 2 | 2 | Duplicate names and positions refused; `Bit` checks its arguments | Done |
| D39 | 2 | 2 | Fingerprint unchanged by positions and retirement | Done |
| D40 | 2 | 6 | `astropy.table` imported by the module | Done |
| D41 | 3 | 2 | Wrappers copied from astropy, not built on `BitMask` | Done; removed with the deprecation |
| D42 | 3 | 2 | How the deprecation warnings are issued; `since = "9.0"` | Phase 5 (`since`) |
| D43 | 3 | 2 | Copied tests ignore the warnings with `pytestmark` | Done |
| D44 | 3 | 2 | Deprecated names not exported from the top-level package | Done |
| D45 | 3 | 1 | Converter details | Done |
| D46 | 3 | 3 | Migration guide's own eight-bit class; warnings off in the README | Done |
| D47 | 3 | — | Bit names can't begin with an underscore | Done |
| D48 | 4 | 3 | README section on masks in `NDData` as astropy stands | Done; changes in Phase 5 |
| D49 | 4 | 2 | `bitmask_vs_nddata.md` rewritten in place; script cases updated | Done |
| D50 | 4 | 1 | Message strings rewrapped to 88 columns | Done |
| D51 | 4 | — | A `flag` of the wrong type raises `BitMaskError` | Done |
| D52 | Before 5 | — | Selection strings replace `parse`; `all_of`, `odd_of` and nested selectors; `select` and `BitSelector.to_dict` removed | Done |
| D53 | Before 5 | S8 | `Bit` renamed `BitDef` | Done |
| D54 | 5 | S2 | An explicit `handle_mask` is done as requested: `bitwise_or` with mixed masks refused, `logical_or` logical for masks of the same class; the default becomes a sentinel that keeps §8's bitwise default | Done; the default is a function (D60) |
| D55 | 5 | S7 | One combined `test_bitmask.py`, the deprecated code's tests in one block | Done |
| D56 | 5, 6 | S6 | No downstream issues or drafts in Phase 5; the `specutils` bug reported when the APE is submitted (a Phase 6 step) | Phase 6 |
| D57 | 5, 6 | S1 | The audit also covers `ccdproc` and `specutils`, for a downstream migration guide; results listed in the APE | Audit done in Phase 5; the APE in Phase 6 |
| D58 | 5 | 1 | The deprecated interface's doctests: docstrings skipped with `__doctest_skip__`; `docs/nddata/bitmask.rst` marked deprecated, with its warnings ignored | Done |
| D59 | 5 | — | `BitMask` attributed to the MaNGA DAP's `mangadap/util/bitmask.py`, whose license joins PypeIt's | Done |
| D60 | 5 | 2 | The default `handle_mask` is a public function, `mask_or` in `bitmask.py` (first `combine_masks` in `ndarithmetic.py`), rather than a sentinel | Done |
| D61 | 5 | 2 | `docs/nddata/ccddata.rst` gets a `BitMask` example and a deprecation note on flags | Done |
| D62 | 6 | — | `flagged` and `consolidate` accept a selection string as `flag`; the methods that change or unpack bits refuse one | Done |
