# Changelog

All notable changes to `bitmask` are recorded here. Versions are git tags; see
`README.md`.

## [Unreleased]

- Ported `BitMask`, `BitMaskArray` and `RETIRED_BIT_PREFIX` from
  `dc3/core/bitmask.py`, with its tests.
- Added the `BitMaskError` and `BitMaskCodingError` exceptions, replacing
  `DC3BitMaskError` and `DC3CodingError`.
- Requires Python 3.12, `numpy` 2.0 and `astropy` 6.1, or later. `astropy` is
  a required dependency, and the `fits` extra is gone.
- Moved the exceptions into the `bitmask.bitmask` module; `bitmask.exceptions`
  no longer exists.
- Adopted astropy's code style, checked by `ruff check` and `ruff format`.
- Added CI on GitHub Actions, run through tox as in astropy: the tests on
  Python 3.12–3.14, at the oldest supported dependencies, and on macOS and
  Windows, plus the style checks.
- Added the BSD 3-Clause license.
- Added usage documentation to `README.md`, with its examples run as doctests.
- Fixed: the limit of 64 bits is now checked when a `BitMask` subclass is
  declared. `nbits` and `max_value` are now class attributes.
- Fixed: bit 63 of a signed 64-bit mask can now be set, cleared and tested.
- Fixed: `flagged_bits` now reports the bits of a negative value.
- Fixed: `minimum_dtype(asuint=True)` now returns `uint8`, `uint16` or `uint32`
  for exactly 8, 16 or 32 bits, rather than the next larger type.
- Using a bit that doesn't fit in the value's integer type, or a non-integer
  value, now raises `BitMaskError`.
- Header keywords now always use a two-digit bit number (`PIXBIT00`, not
  `PIXBIT0`), so they don't change as bits are added. Headers written with
  unpadded numbers still validate.
- Fixed: `prefix` must now be 1 to 6 characters, each an upper-case letter,
  digit, hyphen or underscore, checked when the class is declared and when a
  prefix is passed to a header method. Longer prefixes made `astropy` write
  HIERARCH cards.
- Added `fingerprint()`, a hash of the bit names and descriptions, which
  `to_header` writes as `{prefix}H`. `validate_header` issues the new
  `BitMaskWarning` if the names match but the fingerprint doesn't.
