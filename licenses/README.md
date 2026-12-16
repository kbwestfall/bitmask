# Licenses

This directory holds the licenses of third-party code that `bitmask`
incorporates.

## Adapted code

**PypeIt** (`PYPEIT_LICENSE.md`): BSD 3-Clause. https://github.com/pypeit/PypeIt

`src/bitmask/bitmask.py` is adapted from `pypeit/core/bitmask.py`,
`pypeit/images/bitmaskarray.py` and `pypeit/pkg/exceptions.py`. They came by
way of `dc3` (`dc3/core/bitmask.py` and `dc3/pkg/exceptions.py`), where they
were first adapted. The module carries an attribution note in its docstring.

**Astropy** (`ASTROPY_LICENSE.md`): BSD 3-Clause. https://github.com/astropy/astropy

The `ruff` configuration in `pyproject.toml` and `.ruff.toml` is copied from
astropy's `pyproject.toml` and `.ruff.toml`, so that the code follows
astropy's style. Each file says so in a comment where the copied section
begins. Code adapted from astropy carries an attribution note in its module
docstring.

Both licenses permit redistribution with attribution, so the adapted code may
be shipped in the `bitmask` wheel.
