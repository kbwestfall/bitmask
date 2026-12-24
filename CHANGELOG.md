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
- Attributed `BitMask` to its original implementation in the MaNGA DAP
  (`mangadap/util/bitmask.py`), and added its license to `licenses/`, beside
  PypeIt's.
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
- `BitMaskArray` is merged into `BitMask`: an instance, `ImageBitMask(array)`,
  `ImageBitMask(shape=...)` or `ImageBitMask()`, holds the integer values as
  `.array`. `flagged`, `flagged_bits`, `turn_on`, `turn_off`, `toggle`,
  `consolidate` and `unpack` work on raw values when called on the class and
  on `.array` when called on an instance, where the changing ones work in
  place and return `None`.
- `|`, `&`, `^` and `~` between masks of the same class work on the bits and
  return a mask of that class, and their in-place forms write into the
  existing array. `~` inverts only the declared bits. These operators and
  `==` refuse masks of another class, boolean arrays and raw integers.
  `np.bitwise_or.reduce`, `accumulate` and `outer` also return masks.
- Every other `numpy` function treats a mask instance as its integer array. A
  mask has no conversion to an array without a type, so `data[mask]` raises;
  use `mask.flagged()` or `mask.array`.
- Added `BitSelector`: `ImageBitMask.SATURATED` is a selector, not an integer,
  and `any_of`, `without`, `none_of`, `select`, `from_value` and `|` build
  them. `flag=` takes a name, a list or a selector; the `exclude` and
  `and_not` keywords are gone.
- Reading a bit attribute on an instance gives a lazy `BitPlane`, which can
  be indexed and assigned to; assigning to the attribute sets the bit.
- `flagged` goes over the values once, whatever the number of bits, and
  accepts any array-like input.
- `bits`, `prefix` and the bit attributes can't be changed once a class is
  declared, and bit names are checked when it is.
- `minimum_dtype` returns an unsigned type unless `signed=True`, which
  replaces `asuint`; signed types now include `int8`. New masks are unsigned.
- A retired bit can be named to test or clear it, but not set.
- Fixed: a 68-character bit name no longer makes `to_header` warn.
- Bits are declared as a list of `Bit(name, position, description,
  retired=False)` objects: `bits = [Bit('NODATA', 0, 'Pixel has no data'),
  ...]`. Positions are always explicit, and may leave reserved gaps. After the
  class is created, `bits` is a read-only mapping of name to `Bit`. The
  dictionary-of-descriptions form is gone.
- Bits are retired with `Bit(..., retired=True)`. `RETIRED_BIT_PREFIX` is
  removed, and a description starting with `[RETIRED]` is ordinary text.
- A retired bit now counts when reading: `flagged()` with no `flag`,
  `any_of()`, `flagged_bits` and `unpack` include it.
- A mask given values with undeclared bits issues a `BitMaskWarning`, and
  `undeclared()` finds them.
- Added `flagged(..., invert=True)`.
- Added `info(format='table')`, which returns an `astropy.table.Table`.
- Added `parse()`, which builds a selector from a string of bit names.
- Added `BitMask.from_flag_name_map()` and `to_flag_name_map()`, which convert
  from and to astropy's `BitFlagNameMap`.
- Added astropy's `bitfield_to_boolean_mask`, `interpret_bit_flags`,
  `BitFlagNameMap`, `extend_bit_flag_map` and `InvalidBitFlag` to
  `bitmask.bitmask`, copied from `astropy.nddata.bitmask` with astropy's
  tests, and deprecated with `AstropyDeprecationWarning`.
- Added a guide to migrating from `astropy.nddata.bitmask` to `README.md`.
- Fixed: a bit name can no longer begin with an underscore, which let a bit
  replace a private attribute of `BitMask`.
- Added "Interface choices", "Methods of your own" and "Masks in `NDData`"
  sections to `README.md`.
- A `flag` that isn't a name, a selector or a list of them, such as a number
  or a boolean array, now raises `BitMaskError` saying what it was.
- `parse()` now reads selection strings: logical expressions over bit names
  with `|`, `&`, `^`, `&!` (none of), `-` (without), `*` (any bit) and
  parentheses, with no operator precedence. `,`, `+`, `~` and integers are no
  longer accepted.
- Added `all_of` and `odd_of`, which select elements where every term, or an
  odd number of terms, is true. Selectors given as terms to `any_of`,
  `all_of`, `odd_of`, `none_of` and `|` are now sub-expressions, so selections
  nest.
- `str(selector)` gives a selection string that `parse()` reads back.
- A selection that selects nothing, such as `without` removing every bit or
  `from_value(0)`, now raises `BitMaskError`.
- Removed `BitMask.to_dict()`; `to_header()` writes the keywords itself.
- Renamed `Bit` to `BitDef`.
- Fixed: the deprecation warning of `interpret_bit_flags` no longer suggests the
  removed `BitMask.select`.
- Removed `select()` and `BitSelector.to_dict()`; use `parse()` and
  `str(selector)`.
- Fixed: a header `prefix` can no longer be the stem of standard FITS keywords
  that end in a number (`NAXIS`, `CTYPE`, `TTYPE`, `PC1_`, ...), which
  `parse_header` read as bit definitions.
- Fixed: the error for an unknown bit name now lists every declared bit,
  marking retired ones, which can still be named.
- Using a selector of another class now raises `BitMaskError`, as a mask of
  another class does, rather than `TypeError`. Both give the same message.
- The `BitSelector` constructor takes `all_of` and `odd_of`, as well as
  `any_of`. `all_of`, `odd_of` and `none_of` are keyword-only.
- Each shared method (`flagged`, `turn_on`, ...) is now defined once on
  `BitMask`, with one docstring for its class and instance forms; the class
  forms are no longer methods of `BitMaskMeta`. `select` is keyword-only.
- Added `mask_or`, which combines two masks, keeping the bits of two masks of
  the same class; it can be the `handle_mask` of `NDData` arithmetic.
- `flagged` and `consolidate` accept a selection string as `flag`. `turn_on`,
  `turn_off`, `toggle`, `unpack` and the bit `consolidate` sets refuse one, and
  a list of bits refuses a selection string as an item.
- `README.md` leads with selection strings; `BitSelector` is described after
  them.
