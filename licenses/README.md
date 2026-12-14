# Licenses

This directory holds the licenses of third-party code that `bitmask`
incorporates.

## Adapted code

**PypeIt** (`PYPEIT_LICENSE.md`): BSD 3-Clause. https://github.com/pypeit/PypeIt

`src/bitmask/bitmask.py` is adapted from `pypeit/core/bitmask.py` and
`pypeit/images/bitmaskarray.py`, and `src/bitmask/exceptions.py` from
`pypeit/pkg/exceptions.py`. Both came by way of `dc3`
(`dc3/core/bitmask.py` and `dc3/pkg/exceptions.py`), where they were first
adapted. Each module carries an attribution note in its docstring.

The BSD 3-Clause License permits redistribution with attribution, so the
adapted code may be shipped in the `bitmask` wheel.
