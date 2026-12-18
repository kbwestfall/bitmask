# bitmask — working notes for agents

`bitmask` provides `BitMask`, with `BitSelector` and `BitPlane`, extracted from
`dc3/core/bitmask.py`, which was itself adapted from PypeIt (BSD-3); the original `BitMask`
is `mangadap/util/bitmask.py` in the MaNGA DAP (BSD-3), and PypeIt added `BitMaskArray`. `BitMaskArray`, its
former array class, was merged into `BitMask` in Phase 1 of the plan.
`claude/bitmask_development.md` describes the module as it was extracted, the defects to fix,
and the decisions that were open then.

These conventions combine the agent notes of PypeIt, `pipnick` and `dc3`. The code follows
astropy's style, so that `src/bitmask/bitmask.py` can move into `astropy.nddata`;
`claude/bitmask_to_astropy_plan.md` is the plan for that move.

## Working with the user

- **Commits.** Outside Auto mode, the user makes every commit: leave changes in the working
  tree for review, and never run `git commit` or `git commit --amend`. The one exception is a
  rebase, when one is needed and agreed. In Auto mode, the agent may commit, provided the
  message follows the rules below: a single short subject line, with no attribution or
  co-author trailers.
- **Edits must be viewable in VS Code.** Outside Auto mode, make every file change with the
  editor's file tools (Edit, Write), so the change shows as a diff in VS Code for the user to
  review. Don't change files through the shell (`sed -i`, heredocs, `python -c`, redirection).
  In Auto mode, shell edits are allowed where they are simpler.
- **Ask before adding a dependency.** Once it is agreed, add it with `uv add` and note it in
  `CHANGELOG.md`.
- **Two places record a change, and they don't overlap:**

  | Where | What goes there |
  |---|---|
  | Commit message | Very short: a single subject line. **No attribution or co-author trailers.** |
  | `CHANGELOG.md` | Brief, simple statements of the work completed, under `## [Unreleased]` until the next tag. No rationale. |

  This differs from PypeIt and `dc3`: there is no `doc/releases/` directory.
- **All user documentation goes in `README.md`, for now**: installation, usage and examples.
  There is no `doc/` directory and no Sphinx build. Update `README.md` with any change a
  user would notice. Its `>>>` examples run as doctests with `uv run pytest`, so write each
  one in that form, show its real output, and leave a blank line before the closing fence (or
  doctest reads the fence as expected output).

## Environment

**Development is on macOS.** Shell commands must work with the BSD userland, not the GNU one.
The differences that actually bite:

| Tool | Watch for |
|---|---|
| `sed` | No `\b` word boundary, and `-i` requires an explicit backup suffix (`sed -i ''`). For anything beyond a literal substitution, use Python instead. |
| `grep` | Use `-E` for extended regular expressions; `\b` is unreliable. |
| `date`, `stat`, `readlink` | Different flags from the GNU versions. |

**The interactive shell aliases `mv`, `cp` and `rm`** to `mv -i`, `cp -i` and `rm -i`, so they
prompt before overwriting or deleting, and a command run by an agent waits forever for an
answer. In shell commands and scripts, call the binaries directly with the force flag
(`/bin/mv -f`, `/bin/cp -f`, `/bin/rm -f`), or use Python (`pathlib`, `shutil`) instead.

Python itself is installed via Homebrew.

### uv

uv manages this project's packaging and environment.

- **The environment is `./.venv`, uv's default location.** This project is a deliberate
  exception to the user's global rule that environments live in `$ENVS_HOME`
  (`~/.virtualenvs`). Leave it where it is, and don't set `UV_PROJECT_ENVIRONMENT`. A
  dot-named `.venv` can't collide with the `bitmask` package directory, which was the reason
  for the global rule.
- **Run everything through uv; don't activate `.venv`.** `uv run` brings `.venv` up to date
  with `uv.lock` (and rebuilds the project after a new commit or tag) before running the
  command, so there is no separate sync step to remember. This applies to agents too.

  | Task | Command |
  |---|---|
  | Run the tests | `uv run pytest` |
  | Format the code | `uv run ruff format` |
  | Lint the code | `uv run ruff check` |
  | Run Python | `uv run python ...` |
  | Run the tests as CI does | `uv run tox` (see below) |
  | Add or remove a dependency | `uv add <pkg>`, `uv remove <pkg>` (dev tools: `--dev`; test dependencies: `--group test`) |
  | Sync `.venv` with `uv.lock` explicitly | `uv sync` |
  | Build the sdist and wheel | `uv build` |

- **Never `pip install` into `.venv`.** uv doesn't put pip in the environments it creates, so
  `pip` would resolve to some other Python. Even `uv pip install` leaves an environment that
  `uv.lock` no longer describes. Change dependencies with `uv add` and `uv remove`.
- **`uv sync` is exact; `uv run` is not.** `uv sync` removes anything not in the selected
  groups and extras, while `uv run` only adds what is missing. By default both install the
  `dev` group but no extras.
- **tox runs the tests the way CI does,** each Python version in its own environment
  (under `.tox/`), installed from the version ranges in `pyproject.toml`, not from `uv.lock`.
  `tox.ini` is cut down from astropy's and keeps its environment names:

  | Environment | What it runs |
  |---|---|
  | `py312-test`, `py313-test`, `py314-test` | The tests on that Python, with the newest allowed versions |
  | `py312-test-oldestdeps` | The tests with the oldest allowed version of each direct dependency (`lowest-direct`); warnings stay warnings |
  | `codestyle` | The pre-commit hooks (`ruff check`, `ruff format`) on every file |

  Run them with `uv run tox -e <env>[,<env>...]`, or all of them with `uv run tox`. The
  oldest run is how the dependency floors are tested: it is on Python 3.12 because numpy 2.0
  has no wheels for 3.13. Every Python in the list must be installed (Homebrew); tox doesn't
  download one.
- **CI** (`.github/workflows/ci_workflows.yml`, cut down from astropy's) runs those
  environments on every push to `main` and every pull request, on Linux, plus `py314-test` on
  macOS and Windows, through the same OpenAstronomy workflow as astropy. Keep the workflow and
  `tox.ini` in step: a new environment goes in both. Never put a double quote, even in a
  comment, inside an `envs: |` block: the workflow pastes the block into a double-quoted
  shell argument.

- `.python-version` pins the development interpreter (3.13) to a Homebrew Python. Don't let uv
  download its own Python builds: pass `--no-python-downloads`, or set
  `UV_PYTHON_DOWNLOADS=never`.
- `requires-python` in `pyproject.toml` (`>=3.12`) is the range of Python versions the package
  supports. It is separate from the pin. It follows astropy `main`, as does the `numpy` floor
  (2.0).
- `numpy` and `astropy` are both required. There are no extras.

### Distribution

- **For now, users install the package from the GitHub repository, not from PyPI**, with
  pip or uv. They don't need uv: pip builds the package from source and fetches the build
  backend (`setuptools`, `setuptools_scm`) itself. The install commands for users are in
  `README.md`. `uv publish` isn't used.
- **The ranges in `pyproject.toml` are what users get.** pip ignores `uv.lock`, which pins the
  development environment only (it is still committed). Keep `requires-python` and every
  dependency's lower bound at versions the code has actually been tested with. `uv add`
  writes the version current at the time as the lower bound, which is usually stricter than
  needed: loosen it once the code has been tested with an older version.
- **The version comes from git, through `setuptools_scm`.** `pyproject.toml` declares
  `dynamic = ["version"]` and has no `version` to edit. A release is just a git tag
  (`v0.1.0`), and commits after a tag get development versions such as
  `0.1.1.dev3+g1a2b3c4`. Users pin to a tag: `git+https://…/bitmask.git@v0.1.0`.
- **`src/bitmask/version.py` is generated at build time** and isn't tracked. Never edit it or
  commit it. `bitmask.__version__` reads it.
- **uv rebuilds the project, and so rewrites `version.py`, after a new commit or tag**, on the
  next `uv run` or `uv sync`: `[tool.uv] cache-keys` makes uv watch git as well as
  `pyproject.toml`. The code itself is installed in editable mode, so it's always current.
- **The build backend is `setuptools` with `setuptools_scm`, deliberately**, not uv's own
  `uv_build`, which can't take a version from git. Don't switch it back. setuptools finds the
  package under `src/` by itself, and setuptools_scm puts every file tracked by git into the
  sdist.

## Coding conventions

Code ported from `dc3` is brought into line with these conventions as it is moved.

### Formatting

- **The code follows astropy's style, and `ruff` applies it.** The configuration is copied
  from astropy: `pyproject.toml` has its `ruff format` settings (88 columns, double quotes)
  and its rule set, and `.ruff.toml` its exclusions. Run `uv run ruff format` and
  `uv run ruff check` before handing back any change; both must be clean. `ruff check --fix`
  is fine (the pre-commit hook runs it), but review what it changes, and don't use
  `--unsafe-fixes` without looking at each fix.
- **`ruff format` decides layout,** so don't hand-format code against it. It doesn't wrap
  strings, docstrings or comments, and astropy turns off the line-length check (`E501`), so
  wrap those by hand to fit within 88 columns.
- **`ruff format` skips Markdown files** (`*.md`), so the examples in documents stay as
  written.
- `.pre-commit-config.yaml` runs the same `ruff` hooks as astropy. `pre-commit` isn't a
  dependency; install it separately to use the hooks.

### Logic and numerics

- **Never use NaN intentionally.**
  - A value that is invalid, missing or to be ignored is flagged with a mask, never by setting
    it to NaN. A NaN always signifies a computational error.
  - Don't write NaN as a placeholder, a fill value, an "undefined" result, or a gap in a
    plotted line.
  - The one exception: astropy's FITS writer stores a masked float column in a binary table as
    NaN (the FITS null for floats), and `Table.read` masks it again. The code still uses masked
    columns and never writes NaN itself.
- **Always use explicit condition checks.** Never rely on the truthiness or falsiness of a
  non-boolean object: write `if x is None`, `if len(x) == 0` or `if x != 0`, not `if not x` or
  `if x`. Truthiness on an actual `bool` is fine.
- **In a conditional expression with a `None` branch, put `None` first:**
  `None if x is None else f(x)`, not `f(x) if x is not None else None`.
- **Pass optional arguments by keyword.** When a call sets a parameter that has a default in
  the function definition, pass it as `name=value` wherever it falls in the signature, for
  example `np.sort(arr, kind="stable")` and not `np.sort(arr, "stable")`. Required arguments
  may be passed positionally.
- **Use `pathlib`, not `os.path`,** for paths and file-system operations.
- **Always sort directory listings.** The order of the files returned by `Path.glob`,
  `Path.rglob` and `Path.iterdir` depends on the platform and file system, so wrap them in
  `sorted(...)`. The only exception is when the order can't matter, for example when counting
  the files or deleting all of them.

### Structure and imports

- **Prefer module-level helpers to nested function definitions.** A helper belongs at module
  level, private by a leading underscore if it is not part of the interface, and is passed
  the values it needs explicitly. This is a preference, not a rule: a nested function is fine
  where it is clearly simpler, and in test code a closure over the fixture under test is often
  the clearest way to express a check.
- **Keep module-level globals to a minimum.** Don't define a global constant unless (1) it is
  used in many different functions, or (2) it is in test code. Otherwise compute the value
  where it is used and explain it in that function's docstring.
- **Imports go at the top of the file.**
- **Never import private names into other modules.** A function, class or variable with a
  leading underscore is private to its module. Don't import it elsewhere, or call it as
  `module._name`. If another module needs it, make it public by removing the underscore, and
  document it as part of the interface. The exception is test code, which may exercise private
  helpers directly.
- **Avoid `import ... as`.** Industry-standard aliases (`import numpy as np`) are fine.
  Otherwise import the module or name directly.
- **Adapted code must have a license compatible with BSD-3.** It carries an attribution note in
  its module docstring naming the source project and file, and the source's license ships in
  `licenses/`. Never copy code whose license prohibits redistribution: add the dependency and
  import it instead.
- Configuration files, if any, are **TOML**, read with the standard-library `tomllib`.

### Docstrings and language

- Docstrings are **NumPy style**.
- **The opening `"""` is alone on its line.** The docstring text starts on the next line.
  Astropy doesn't enforce either placement, so `ruff` leaves it alone.
- **Any docstring containing a backslash is an r-string** (`r"""`), so that LaTeX in `:math:`
  roles reads as written rather than being double-escaped.
- **References to objects in other packages take an explicit role**, such as
  `` :class:`numpy.ndarray` `` or `` :func:`astropy.io.fits.getheader` ``. Don't rely on the
  default role. Bare package names in prose are literals: ``` ``astropy`` ```. There is no
  Sphinx build yet, but docstrings are written so that one could be added without rewriting
  them.
- **`ln` is the natural logarithm and `log` the base-10 logarithm** in docstrings, comments
  and the documentation (for example, in `:math:` roles).
- **Write in American English** in names, comments, docstrings, messages and the
  documentation: `color`, `behavior`, `labeled`, `normalize`, `center`, `catalog`. The
  exception is quoted text, which keeps its original spelling.
- **A mask's bit table is generated from its class** (for example, by `BitMask.info`), never
  written out by hand, so that it can't drift from the declaration. Keep that property.
- Every function and class, except tests, has a docstring that explains its purpose, its
  arguments and what it returns.

## Testing

- Test code goes in `tests/`, and test data in `tests/data/`. Both sit outside the package, so
  neither is installed with it. (This differs from PypeIt, `pipnick` and `dc3`, which keep
  their tests inside the package and their test data in `<pkg>/data/tests/`.)
- Tests are plain module-level functions, not `TestX` classes with `setup_class`. Use
  module-level constants or pytest fixtures for shared setup, and `pytest.mark.parametrize`
  rather than a loop for cases that repeat.
- **Write the tests in astropy's style,** so that `tests/test_bitmask.py` can be copied into
  `astropy/nddata/tests/` with only its imports changed. Compare arrays with
  `numpy.testing.assert_array_equal`, and give `pytest.raises` and `pytest.warns` a `match`.
  As in astropy, the pytest configuration turns warnings into errors (`filterwarnings`); a
  test that expects a warning catches it with `pytest.warns`. Only the oldest-dependencies
  run lets warnings be warnings.
- **Every `assert` in a test carries a message describing the expected behavior.** A bare
  assertion reports only that a comparison failed. The message is what tells the next reader
  what was supposed to happen. With `assert_array_equal`, pass the message as `err_msg`.
- Tests are deterministic: every random-number generator uses a fixed seed.
