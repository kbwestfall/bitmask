# bitmask

Named bit flags for integer masks: `BitMask` declares what each bit means, and
`BitMaskArray` pairs an integer array with those definitions so that flags can
be read by name.

## Installation

Install the package directly from GitHub with pip:

```
pip install "git+https://github.com/OWNER/bitmask.git"
```

To include the optional FITS header support, which requires `astropy`:

```
pip install "bitmask[fits] @ git+https://github.com/OWNER/bitmask.git"
```

To install a specific release, append its tag, for example
`git+https://github.com/OWNER/bitmask.git@v0.1.0`.

If you use uv, run `uv add "git+https://github.com/OWNER/bitmask.git"` instead.

Requires Python 3.11 or later.

## Development

The project is managed with [uv](https://docs.astral.sh/uv/). Run commands
through `uv run`, which creates and updates the environment in `.venv` as
needed; there is no need to activate it:

```
git clone https://github.com/OWNER/bitmask.git
cd bitmask
uv run pytest
uv run ruff check
```

The package version comes from the git tags through `setuptools_scm`. To make a
release, tag the commit (for example, `git tag v0.1.0`); there is no version
number to edit.
