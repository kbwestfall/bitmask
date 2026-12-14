# Changelog

All notable changes to `bitmask` are recorded here. Versions are git tags; see
`README.md`.

## [Unreleased]

- Ported `BitMask`, `BitMaskArray` and `RETIRED_BIT_PREFIX` from
  `dc3/core/bitmask.py`, with its tests.
- Added the `BitMaskError` and `BitMaskCodingError` exceptions, replacing
  `DC3BitMaskError` and `DC3CodingError`.
- Made `astropy` an optional dependency (the `fits` extra), needed only to
  create a FITS header. Without it, `to_header` explains how to install it.
- Added the BSD 3-Clause license.
- Added usage documentation to `README.md`, with its examples run as doctests.
