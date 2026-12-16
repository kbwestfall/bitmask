# bitmask

Named bit flags for integer masks. A subclass of `BitMask` declares what each
bit means; the class interprets raw integer arrays, and an instance holds one,
so that flags can be read and set by name. The bit operators work on the bits
and keep the class; everywhere else, `numpy` treats an instance as its integer
array. The bit definitions can be recorded in a FITS header and checked when a
mask is read back, so that a stored mask is never reinterpreted under
different definitions.

`bitmask` is adapted from the bitmask classes in
[PypeIt](https://github.com/pypeit/PypeIt) (BSD 3-Clause); see
`licenses/README.md`.

## Installation

Install the package directly from GitHub with pip:

```
pip install "git+https://github.com/OWNER/bitmask.git"
```

To install a specific release, append its tag, for example
`git+https://github.com/OWNER/bitmask.git@v0.1.0`.

If you use uv, run `uv add "git+https://github.com/OWNER/bitmask.git"` instead.

Requires Python 3.12 or later, `numpy` 2.0 or later and `astropy` 6.1 or
later.

## Usage

### Declaring a mask

Subclass `BitMask` and declare the bits as a list of `Bit` objects, each giving
the bit's name, position and description:

```python
>>> import numpy as np
>>> from bitmask import Bit, BitMask
>>> class PixelBitMask(BitMask):
...     prefix = 'PIXBIT'
...     bits = [
...         Bit('NODATA', 0, 'Pixel has no data'),
...         Bit('SATURATED', 1, 'Pixel is saturated'),
...         Bit('COSMICRAY', 2, 'Pixel is affected by a cosmic ray'),
...     ]
...

```

Positions run from 0 to 63, and are always given explicitly, so each line of
the declaration records one bit of the datamodel, whatever the order of the
list. A position no bit declares is reserved, for example to match an existing
table with gaps. Two bits can't share a name or a position.

> **Positions are part of the datamodel.** Changing a bit's position changes
> the meaning of every mask already written. Give new bits new positions, and
> retire bits rather than removing them (see below).

When the class is created, the list becomes `PixelBitMask.bits`, a read-only
mapping of name to `Bit`, in position order:

```python
>>> PixelBitMask.bits['SATURATED']
Bit('SATURATED', 1, 'Pixel is saturated')

```

A subclass extends a mask with `bits = [*PixelBitMask.bits.values(),
Bit(...)]`; one that declares no `bits` keeps its base's.

Each bit becomes an attribute of the class, so a bit name must be a Python
identifier of at most 68 characters, and can't be the name of a `BitMask`
attribute or method (`flagged`, `shape`, `array`, …). `prefix` is used for the
FITS header keywords (see below). It must be 1 to 6 characters, each an
upper-case letter, digit, hyphen or underscore, so that the keywords fit the
FITS limit of 8 characters. An invalid name or prefix raises
`BitMaskCodingError` when the class is defined.

The definition is fixed once the class exists: `bits` is read-only, and
`bits`, `prefix` and the bit attributes can't be reassigned. Declare a
subclass instead.

```python
>>> PixelBitMask.bit('SATURATED')
1
>>> PixelBitMask.keys()
['NODATA', 'SATURATED', 'COSMICRAY']
>>> PixelBitMask.minimum_dtype()
<class 'numpy.uint8'>
>>> PixelBitMask.info()
         Bit: NODATA = 0
 Description: Pixel has no data
...

```

`info(format='table')` returns the same as an `astropy.table.Table`, with
the columns `bit`, `value`, `name`, `description` and `retired`.

`minimum_dtype()` returns the smallest unsigned type that holds every bit;
pass `signed=True` for a signed type, which keeps its sign bit free (so `int8`
holds 7 bits). With 64 bits, a signed mask is `int64` and bit 63 is its sign
bit, so a value with that bit set is negative; it is set, tested and reported
like any other bit.

### Operating on raw values

Called on the class, the operations take raw integer values first: a single
integer, an integer array, or anything `np.asarray` turns into one. They
return new values of the same type:

```python
>>> value = np.zeros(4, dtype=PixelBitMask.minimum_dtype())
>>> value = PixelBitMask.turn_on(value, 'SATURATED')
>>> value[0] = PixelBitMask.turn_on(value[0], 'NODATA')
>>> value
array([3, 2, 2, 2], dtype=uint8)
>>> PixelBitMask.flagged(value, flag='NODATA')
array([ True, False, False, False])
>>> PixelBitMask.flagged_bits(value[0])
['NODATA', 'SATURATED']
>>> PixelBitMask.turn_off(value, 'SATURATED')
array([1, 0, 0, 0], dtype=uint8)
>>> PixelBitMask.flagged([0, 4])
array([False,  True])

```

| Method | What it does |
|---|---|
| `turn_on(array, flag)`, `turn_off(array, flag)`, `toggle(array, flag)` | Set, clear or invert one bit or several. |
| `flagged(array, flag=None, invert=False)` | True where any of the selected bits is set, or where none is with `invert=True`. With no `flag`, tests every declared bit. |
| `flagged_bits(value)` | The names of the bits set in a single value. |
| `unpack(array, flag=None)` | One boolean array per bit. |
| `consolidate(array, flag, consolidated_flag)` | Set one bit wherever any of `flag` is set. |
| `undeclared(array)` | True where a bit is set that the class doesn't declare. |

Naming a bit that isn't declared raises `BitMaskError`, and so does using a
bit that doesn't fit in the values' integer type, such as bit 9 on a `uint8`
array.

### Selecting bits

`flag` takes a name, a list of names, or a `BitSelector`. Reading a bit
attribute on the class gives a selector, and selectors combine:

```python
>>> B = PixelBitMask
>>> B.SATURATED
<PixelBitMask.SATURATED: 0b10>
>>> B.SATURATED | B.COSMICRAY
<PixelBitMask.SATURATED|COSMICRAY: 0b110>
>>> B.any_of().without(B.NODATA)
<PixelBitMask.SATURATED|COSMICRAY: 0b110>
>>> B.any_of(B.SATURATED).none_of(B.NODATA)
<PixelBitMask.SATURATED: 0b10, none of NODATA: 0b1>
>>> B.flagged(value, flag=B.any_of(B.SATURATED).none_of(B.NODATA))
array([False,  True,  True,  True])

```

The three words mean the same wherever they appear:

- `any_of`: the bits tested, of which at least one must be set. With no
  arguments, every declared bit.
- `without`: bits removed from those tested. An element with one of them set
  can still be selected for another bit.
- `none_of`: bits that must not be set. An element with one of them set is
  never selected.

The same selection can come from a dictionary, for example a table in a
configuration file, and `to_dict()` gives the dictionary back:

```python
>>> selector = B.select(any_of=['SATURATED'], none_of='NODATA')
>>> selector == B.any_of(B.SATURATED).none_of(B.NODATA)
True
>>> selector.to_dict()
{'any_of': ['SATURATED'], 'none_of': ['NODATA']}

```

A configuration string of names joined by `,`, `+` or `|` gives a selector
through `parse`:

```python
>>> B.parse('SATURATED, COSMICRAY')
<PixelBitMask.SATURATED|COSMICRAY: 0b110>

```

`parse` accepts names only: `~` and integers raise `BitMaskError`. Use `select`
for a selection with `without` or `none_of`.

A selector is deliberately not an integer: comparing or combining it with raw
values (`value == B.SATURATED`, `value & B.SATURATED`) raises `TypeError`,
because testing a mask value for equality is a common mistake. `int(selector)`
gives its combined value, and `B.from_value(6)` builds a selector from one.

### Mask instances

An instance holds an integer array, `mask.array`, and reads and sets bits by
name:

```python
>>> mask = PixelBitMask(shape=(2, 3))
>>> mask.COSMICRAY[0, 0] = True
>>> mask.turn_on('SATURATED', select=(1, 2))
>>> mask.array
array([[4, 0, 0],
       [0, 0, 2]], dtype=uint8)
>>> mask.COSMICRAY[0, 0]
np.True_
>>> mask.flagged_bits((1, 2))
['SATURATED']
>>> mask
PixelBitMask(shape=(2, 3), dtype=uint8; 2 of 6 flagged; SATURATED: 1, COSMICRAY: 1)

```

- **Making one:** `PixelBitMask(array)` wraps an existing integer array without
  copying it; `PixelBitMask(shape=...)` makes a zeroed array of
  `minimum_dtype()` (`signed=True` for a signed one); and `PixelBitMask()` has
  no array until one is set with `mask.array = ...`.
- **Bit attributes:** `mask.COSMICRAY` is a `BitPlane`, which computes
  nothing until it's used. Indexing it tests only the elements selected, and
  assigning to an index sets or clears the bit there. Assigning to the
  attribute itself (`mask.COSMICRAY = selection`) sets the bit where the value
  is True and clears it elsewhere. A plane is a live view of the mask; take a
  snapshot with `mask.COSMICRAY.copy()`.
- **The same methods as the class:** called on an instance, `flagged`,
  `flagged_bits`, `unpack`, `turn_on`, `turn_off`, `toggle` and `consolidate`
  work on `mask.array`. The ones that change values do so in place, at the
  elements `select` picks out (everywhere if omitted), and return `None`.

The bit operators `|`, `&`, `^` and `~` work on the bits, and return a mask of
the same class. `~` inverts only the declared bits, leaving retired and
undeclared bits as they are:

```python
>>> other = PixelBitMask(np.array([[1, 0, 0], [0, 0, 4]], dtype=np.uint8))
>>> (mask | other).array
array([[5, 0, 0],
       [0, 0, 6]], dtype=uint8)
>>> (mask & other).array
array([[0, 0, 0],
       [0, 0, 0]], dtype=uint8)
>>> (~mask).array
array([[3, 7, 7],
       [7, 7, 5]], dtype=uint8)
>>> np.bitwise_or.reduce(mask, axis=0).array
array([4, 0, 2], dtype=uint8)
>>> mask == other
array([[False,  True,  True],
       [ True,  True, False]])

```

- The operators, their in-place forms (`mask |= other`, which writes into
  `mask.array`) and `==` take only masks of the same class. A mask of another
  class, a boolean array or raw integers raise `BitMaskError`: use
  `mask.flagged()` for the flagged elements as booleans, or wrap integers as
  `PixelBitMask(values)`.
- `reduce`, `accumulate` and `outer` work on the bits too:
  `np.bitwise_or.reduce(mask, axis=0)` combines the bits along an axis into a
  mask, and a reduction to a single value gives an integer. `at` raises, since
  its values are raw integers.
- `mask == other` compares the values element by element;
  `mask.identical(other)` compares whole masks.
- Every other `numpy` function treats a mask as its integer array, and
  returns plain arrays: `np.logical_or(mask, other)`, `mask + 1` and
  `np.count_nonzero(mask)` see the integers. So do `mask.dtype`, `mask.sum()`,
  `mask.any()` and indexing one element.

A mask has no conversion to an array without a type, so code must say which
array it means:

```python
>>> data = np.arange(6.).reshape(2, 3)
>>> data[mask.flagged()]
array([0., 5.])
>>> data[mask]
Traceback (most recent call last):
    ...
bitmask.bitmask.BitMaskError: This PixelBitMask has no conversion to an array without a type.  Use mask.array for the integer values, or mask.flagged() for the flagged elements as booleans.
>>> np.ma.array(data, mask=mask).sum()
np.float64(10.0)
>>> np.asarray(mask, dtype=np.uint16)
array([[4, 0, 0],
       [0, 0, 2]], dtype=uint16)

```

- Asked for booleans, as `np.ma.array` asks, a mask gives True wherever any
  bit is set. Asking for an integer type gives the values; a cast that could
  lose bits raises `BitMaskError`.
- Indexing with a slice returns an instance holding a view.
- Assigning integers (`mask[0] = other.array[0]`) copies them; assigning
  `True` or `False` raises, since it doesn't say which bit to set.
- There's no `astype`: choose `mask.flagged().astype(...)` or
  `mask.array.astype(...)`.

### Retiring a bit

A bit that is no longer used must keep its position. Retire it with
`retired=True`, keeping its description:

```python
>>> class RetiredBitMask(BitMask):
...     prefix = 'PIXBIT'
...     bits = [
...         Bit('NODATA', 0, 'Pixel has no data'),
...         Bit('SATURATED', 1, 'Pixel is saturated', retired=True),
...         Bit('COSMICRAY', 2, 'Pixel is affected by a cosmic ray'),
...     ]
...
>>> RetiredBitMask.keys()
['NODATA', 'COSMICRAY']
>>> RetiredBitMask.all_keys()
['NODATA', 'SATURATED', 'COSMICRAY']
>>> RetiredBitMask.bit('COSMICRAY')
2
>>> RetiredBitMask.flagged(np.array([0, 2]))
array([False,  True])

```

A retired bit still occupies its position, so `COSMICRAY` remains bit 2.

- **Reading:** a retired bit counts like any other, since older files may
  have it set. `flagged()` with no `flag` tests it, it can be named in any
  selection, and `flagged_bits`, `unpack` and its attribute report it.
- **Writing:** it can't be set. `turn_on`, `toggle` and assigning `True`
  raise `BitMaskError`, so it never reaches a new file. It can be cleared.
- `keys()` lists the bits that can be set, and `all_keys()` every declared
  bit. A retired bit is still recorded in a header, so files written before
  the retirement still validate.

### Undeclared bits

A mask given values with bits its class doesn't declare (a reserved position,
or a bit beyond the last) warns once, saying how many values are affected and
which bits:

```python
>>> import warnings
>>> with warnings.catch_warnings(record=True) as caught:
...     warnings.simplefilter('always')
...     stray = PixelBitMask(np.array([1, 8, 0], dtype=np.uint8))
>>> print(caught[0].message)
1 of 3 values have bits set that PixelBitMask does not declare: [3].  flagged() and the other methods ignore them; undeclared() finds them.
>>> stray.undeclared()
array([False,  True, False])
>>> stray.flagged()
array([ True, False, False])

```

The check runs when a mask is made from an array, when `mask.array` is
replaced, and on integers assigned with `mask[...] = ...`. Writing into
`mask.array` directly isn't checked. After the warning, undeclared bits are
ignored: `flagged()` tests only declared bits.

### FITS headers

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
>>> hdu = fits.ImageHDU(data=mask.array, header=hdr, name='MASK')

```

- **One card per bit:** the keyword is `prefix` plus the bit number, always two
  digits (`PIXBIT00` to `PIXBIT63`), so a bit's keyword never changes as bits
  are added. The value is the bit name, and the comment is the description,
  truncated to fit the card if necessary. A retired bit's comment starts
  with `[RETIRED]`, and a reserved position has no card.
- **The fingerprint**, `{prefix}H`, is a short hash of every bit's name and
  description, returned by `fingerprint()`. Retiring a bit doesn't change it.

Pass an existing header as `hdr` to add the cards to it in place, and `prefix`
to use a prefix other than the class's own.

When reading a mask back, check its header against the class before using the
values:

```python
>>> PixelBitMask.validate_header(hdu.header)
>>> restored = PixelBitMask(hdu.data)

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

FITS stores every integer type. Unsigned types wider than 8 bits are written
with the standard `BZERO` offset, which `astropy` reads back unchanged, but
software that ignores the convention reads as floating-point values.

### Exceptions and warnings

- `BitMaskError`: an invalid flag, value or header. It is the base class of
  every exception the package raises.
- `BitMaskCodingError`: a mask class declared incorrectly, such as `bits` that
  isn't a list of `Bit` objects, a position outside 0 to 63, two bits with the
  same name or position, an invalid bit name or an invalid `prefix`.
- `BitMaskWarning`: stored definitions that may not mean what the class says,
  or values with bits the class doesn't declare.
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
