# bitmask

Named bit flags for integer masks. `BitMask` declares what each bit means, and
`BitMaskArray` pairs an integer array with those definitions so that flags can
be read and set by name. The bit definitions can be recorded in a FITS header
and checked when a mask is read back, so that a stored mask is never
reinterpreted under different definitions.

`bitmask` is adapted from the bitmask classes in
[PypeIt](https://github.com/pypeit/PypeIt) (BSD 3-Clause); see
`licenses/README.md`.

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

Requires Python 3.11 or later and `numpy`.

## Usage

### Declaring a mask

Subclass `BitMask` and declare the bits as a mapping of name to description:

```python
>>> import numpy as np
>>> from bitmask import BitMask
>>> class PixelBitMask(BitMask):
...     prefix = 'PIXBIT'
...     bits = {
...         'NODATA': 'Pixel has no data',
...         'SATURATED': 'Pixel is saturated',
...         'COSMICRAY': 'Pixel is affected by a cosmic ray',
...     }
...

```

A bit's value is its position in the mapping: `NODATA` is bit 0, `SATURATED`
bit 1 and `COSMICRAY` bit 2. A mask can have up to 64 bits; declaring more
raises `BitMaskCodingError` when the class is defined.

> **Order is part of the datamodel.** Inserting a bit anywhere but the end
> renumbers every later bit, and changes the meaning of every mask already
> written. Add new bits at the end, and retire bits rather than removing them
> (see below).

`prefix` is used for the FITS header keywords (see below). It must be 1 to 6
characters, each an upper-case letter, digit, hyphen or underscore, so that the
keywords fit the FITS limit of 8 characters; an invalid prefix raises
`BitMaskCodingError` when the class is defined.

All the operations are class methods, so a `BitMask` is never instantiated:

```python
>>> PixelBitMask.bit('SATURATED')
1
>>> PixelBitMask.keys()
['NODATA', 'SATURATED', 'COSMICRAY']
>>> PixelBitMask.minimum_dtype()
<class 'numpy.int16'>
>>> PixelBitMask.info()
         Bit: NODATA = 0
 Description: Pixel has no data
...

```

`minimum_dtype()` never returns `int8`, because `astropy` can't write it to a
FITS file. Pass `asuint=True` for an unsigned type. With 64 bits, a signed mask
is `int64` and bit 63 is its sign bit, so a value with that bit set is
negative; it is set, tested and reported like any other bit.

### Operating on integer values

The operations work on single integers or on integer arrays, and return a new
value with the same dtype:

```python
>>> value = np.zeros(4, dtype=PixelBitMask.minimum_dtype())
>>> value = PixelBitMask.turn_on(value, 'SATURATED')
>>> value[0] = PixelBitMask.turn_on(value[0], 'NODATA')
>>> value
array([3, 2, 2, 2], dtype=int16)
>>> PixelBitMask.flagged(value, flag='NODATA')
array([ True, False, False, False])
>>> PixelBitMask.flagged(value, and_not='NODATA')
array([False,  True,  True,  True])
>>> PixelBitMask.flagged_bits(value[0])
['NODATA', 'SATURATED']
>>> PixelBitMask.turn_off(value, 'SATURATED')
array([1, 0, 0, 0], dtype=int16)

```

| Method | What it does |
|---|---|
| `turn_on(value, flag)`, `turn_off(value, flag)`, `toggle(value, flag)` | Set, clear or invert one bit or a list of bits. |
| `flagged(value, flag=None, exclude=None, and_not=None)` | True where any of `flag` is set. With no `flag`, tests every bit. `exclude` removes bits from those tested; `and_not` gives False wherever one of its bits is set. |
| `flagged_bits(value)` | The names of the bits set in a single value. |
| `unpack(value, flag=None)` | One boolean array per bit. |
| `consolidate(value, flag_set, consolidated_flag)` | Set one bit wherever any of `flag_set` is set. Unlike the others, this modifies `value` in place. |

Naming a bit that isn't declared raises `BitMaskError`, and so does using a
bit that doesn't fit in the value's integer type, such as bit 9 on a `uint8`
array.

### Mask arrays

`BitMaskArray` wraps an integer array and reads flags by name. Subclass it and
set `bitmask`:

```python
>>> from bitmask import BitMaskArray
>>> class PixelMask(BitMaskArray):
...     bitmask = PixelBitMask
...
>>> mask = PixelMask((2, 3))
>>> mask.turn_on('COSMICRAY', select=np.array([[True, False, False], [False, False, True]]))
>>> mask.COSMICRAY
array([[ True, False, False],
       [False, False,  True]])
>>> mask.flagged_bits((1, 2))
['COSMICRAY']
>>> mask.dtype, mask.shape
(dtype('int16'), (2, 3))

```

- `PixelMask(shape)` creates a zeroed array of `minimum_dtype()`. Pass an
  existing integer array instead to adopt it; it is not copied.
- `turn_on(flag, select=None)` and `turn_off(flag, select=None)` modify the
  array in place, at the elements `select` picks out, or everywhere if it is
  omitted.
- `flagged`, `flagged_bits` and `to_header` work as for `BitMask`.
- `mask.mask` is the underlying array, and indexing (`mask[0]`) reads and
  writes it directly.

### Retiring a bit

A bit that is no longer used must keep its position. Retire it by prefixing
its description with `RETIRED_BIT_PREFIX` (`'[RETIRED]'`), and keep the rest of
the description:

```python
>>> from bitmask import RETIRED_BIT_PREFIX
>>> class PixelBitMask(BitMask):
...     prefix = 'PIXBIT'
...     bits = {
...         'NODATA': 'Pixel has no data',
...         'SATURATED': f'{RETIRED_BIT_PREFIX} Pixel is saturated',
...         'COSMICRAY': 'Pixel is affected by a cosmic ray',
...     }
...
>>> PixelBitMask.keys()
['NODATA', 'COSMICRAY']
>>> PixelBitMask.all_keys()
['NODATA', 'SATURATED', 'COSMICRAY']
>>> PixelBitMask.bit('COSMICRAY')
2

```

A retired bit still occupies its position, so `COSMICRAY` remains bit 2. It is
left out of `keys()`, and naming it in any operation raises `BitMaskError`. It
is still recorded in a header, so files written before the retirement still
validate. The description is kept because those files may have the bit set.

### FITS headers

This needs `astropy`, installed with the `fits` extra.

`to_header()` records the bit definitions as one card per bit, plus a
fingerprint:

```python
>>> from astropy.io import fits
>>> hdr = mask.to_header()
>>> hdr
PIXBIT00= 'NODATA  '           / Pixel has no data
PIXBIT01= 'SATURATED'          / Pixel is saturated
PIXBIT02= 'COSMICRAY'          / Pixel is affected by a cosmic ray
PIXBITH = '63aad72ed2471d4d'   / Fingerprint of the bit definitions
>>> hdu = fits.ImageHDU(data=mask.mask, header=hdr, name='MASK')

```

- **One card per bit:** the keyword is `prefix` plus the bit number, always two
  digits (`PIXBIT00` to `PIXBIT63`), so a bit's keyword never changes as bits
  are added. The value is the bit name, and the comment is the description,
  truncated to fit the card if necessary.
- **The fingerprint**, `{prefix}H`, is a short hash of every bit's name and
  description, returned by `fingerprint()`. Retiring a bit doesn't change it.

Pass an existing header as `hdr` to add the cards to it in place, and `prefix`
to use a prefix other than the class's own.

When reading a mask back, check its header against the class before using the
values:

```python
>>> PixelBitMask.validate_header(hdu.header)
>>> restored = PixelMask(hdu.data)

```

`validate_header` returns nothing if the definitions match. It raises
`BitMaskError` if the header records no bits for the prefix, or if any bit was
inserted, removed or renamed since the file was written:

```
BitMaskError: Bit definitions in the file do not match Reordered: bit 1: file has
'SATURATED', Reordered has 'COSMICRAY'; ...
```

If the names all match but the header's fingerprint doesn't, a description has
changed while its name stayed the same. The values can still be read, so this
issues a `BitMaskWarning` rather than raising; check that each bit still means
what it did. A header without a fingerprint is checked by name only, and
headers written with unpadded bit numbers (`PIXBIT0`) are still understood.

`parse_header(hdr)` returns the recorded definitions as a dictionary of bit
number to name, and `to_dict()` gives the keyword-to-name mapping that
`to_header` writes.

### Exceptions and warnings

- `BitMaskError`: an invalid flag or header. It is the base class of every
  exception the package raises.
- `BitMaskCodingError`: a mask class declared incorrectly, such as one with
  more than 64 bits or an invalid `prefix`, or a `BitMaskArray` subclass that
  doesn't set `bitmask`.
- `BitMaskWarning`: stored definitions that may not mean what the class says.
  To treat it as an error, use
  `warnings.simplefilter('error', bitmask.BitMaskWarning)`.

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
number to edit. Changes are recorded in `CHANGELOG.md`.
