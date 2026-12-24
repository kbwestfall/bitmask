# bitmask

Named bit flags for integer masks. A subclass of `BitMask` declares what each
bit means; the class interprets raw integer arrays, and an instance holds one,
so that flags can be read and set by name, and elements selected with readable
strings such as `'(SATURATED | COSMICRAY) &! NODATA'`. The bit operators work
on the bits and keep the class; everywhere else, `numpy` treats an instance as
its integer array. The bit definitions can be recorded in a FITS header and checked when a
mask is read back, so that a stored mask is never reinterpreted under
different definitions.

`bitmask` is adapted from the `BitMask` class of the
[MaNGA Data Analysis Pipeline](https://github.com/sdss/mangadap) and the
`BitMaskArray` class of [PypeIt](https://github.com/pypeit/PypeIt) (both BSD
3-Clause); see `licenses/README.md`.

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

Subclass `BitMask` and declare the bits as a list of `BitDef` objects, each giving
the bit's name, position and description:

```python
>>> import numpy as np
>>> from bitmask import BitDef, BitMask
>>> class PixelBitMask(BitMask):
...     prefix = 'PIXBIT'
...     bits = [
...         BitDef('NODATA', 0, 'Pixel has no data'),
...         BitDef('SATURATED', 1, 'Pixel is saturated'),
...         BitDef('COSMICRAY', 2, 'Pixel is affected by a cosmic ray'),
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
mapping of name to `BitDef`, in position order:

```python
>>> PixelBitMask.bits['SATURATED']
BitDef('SATURATED', 1, 'Pixel is saturated')

```

A subclass extends a mask with `bits = [*PixelBitMask.bits.values(),
BitDef(...)]`; one that declares no `bits` keeps its base's.

Each bit becomes an attribute of the class, so a bit name must be a Python
identifier of at most 68 characters that doesn't begin with an underscore,
and can't be the name of a `BitMask` attribute or method (`flagged`, `shape`,
`array`, …). `prefix` is used for the FITS header keywords (see below). It
must be 1 to 6 characters, each an upper-case letter, digit, hyphen or
underscore, so that the keywords fit the FITS limit of 8 characters. It also
can't be the stem of standard keywords that end in a number, such as `NAXIS`
or `CTYPE`, which a header may already hold and which would be read as bits.
An invalid name or prefix raises `BitMaskCodingError` when the class is
defined.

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
| `turn_on(array, flag)`, `turn_off(array, flag)`, `toggle(array, flag)` | Set, clear or invert one bit or several, given by name or as a list of names. |
| `flagged(array, flag=None, invert=False)` | True where the selection is met, or where it isn't with `invert=True`. `flag` is a bit name or a selection string (see [Selecting bits](#selecting-bits)); with no `flag`, tests every declared bit. |
| `flagged_bits(value)` | The names of the bits set in a single value. |
| `unpack(array, flag=None)` | One boolean array per bit. |
| `consolidate(array, flag, consolidated_flag)` | Set the bit `consolidated_flag` wherever the selection `flag` is met. |
| `undeclared(array)` | True where a bit is set that the class doesn't declare. |

Naming a bit that isn't declared raises `BitMaskError`, and so does using a
bit that doesn't fit in the values' integer type, such as bit 9 on a `uint8`
array.

### Selecting bits

Which elements to select is written as a selection string: a logical
expression over bit names. `flagged` takes one as its `flag`, and so does
`consolidate` for the selection it tests, and the same string can be kept in a
configuration file or typed at a prompt:

```python
>>> B = PixelBitMask
>>> values = np.array([0, 1, 2, 3, 4, 6], dtype=np.uint8)
>>> [B.flagged_bits(v) for v in values]
[[], ['NODATA'], ['SATURATED'], ['NODATA', 'SATURATED'], ['COSMICRAY'], ['SATURATED', 'COSMICRAY']]
>>> B.flagged(values, flag='SATURATED | COSMICRAY')
array([False, False,  True,  True,  True,  True])
>>> B.flagged(values, flag='SATURATED & COSMICRAY')
array([False, False, False, False, False,  True])
>>> B.flagged(values, flag='(SATURATED | COSMICRAY) &! NODATA')
array([False, False,  True, False,  True,  True])
>>> B.flagged(values, flag='* - NODATA')
array([False, False,  True,  True,  True,  True])

```

| String | Selects elements where |
|---|---|
| `A` | bit `A` is set |
| `*` | any declared bit is set, retired ones included |
| `A \| B` | at least one term is true |
| `A & B` | every term is true |
| `A ^ B` | an odd number of terms is true: for two, exactly one |
| `S &! T` | `S` is met, and no term of `T` is true |
| `S - T` | `S` is met, with the bits of `T` no longer tested |
| `(...)` | the expression inside is one term |

A term is a bit name, `*` or a parenthesized expression, so selections nest:
`'NODATA | (SATURATED & COSMICRAY)'`. A single name is just that bit, as in
`flag='NODATA'` above. `^` is named for what it does with three or more terms:
like the bitwise `^`, it selects elements where an odd number of the terms is
true, not exactly one.

The syntax is deliberately strict, and each rule turns a likely mistake into
an error at the line that makes it:

- **No precedence.** An operator may repeat (`'A | B | C'`, `'* - A - B'`), but
  two different operators can't be mixed without parentheses, so that every
  string reads the same way to everyone:

  ```python
  >>> B.flagged(values, flag='SATURATED | COSMICRAY & NODATA')
  Traceback (most recent call last):
      ...
  bitmask.bitmask.BitMaskError: Cannot parse 'SATURATED | COSMICRAY & NODATA': '|' and '&' are mixed without parentheses.  Add parentheses to say which applies first.

  ```

- **Only names.** Names are case-sensitive, and retired bits can be named.
  Integers, `~`, `,` and `+` raise `BitMaskError`, with a hint; `&!` is a
  single token, with no space inside it. A raw integer selection comes
  through `B.from_value(n)`.
- **A selection must be able to select something.** One that can't, such as
  `'SATURATED &! SATURATED'`, or `-` removing every bit tested, raises
  `BitMaskError`, since it is almost certainly a mistake. So does any part of
  a nested selection that can't, and a name the class doesn't declare:

  ```python
  >>> B.flagged(values, flag='SATURATED &! SATURATED')
  Traceback (most recent call last):
      ...
  bitmask.bitmask.BitMaskError: Cannot parse 'SATURATED &! SATURATED': SATURATED &! SATURATED selects nothing: no element can match it.

  ```

  The check is exact when a selection refers to at most 16 bits, apart from
  bits it rejects directly; a larger nested selection is accepted unchecked.
- **`-` works on sets of bit names**: `*`, a name, or names joined by `|`.
- **`*` is every bit the class declares**, retired ones included. It follows
  the class, so a string with `*` selects more once bits are added; `str()` of
  a selector spells the names out, so a recorded selection doesn't change.
- **Quote every selection string** where it is written. `*`, `&`, `|` and `!`
  are special in YAML (an alias, an anchor, a block scalar and a tag) and in
  shells:

  ```yaml
  mask:
    reject: "(* - SATURATED) &! COSMICRAY"
  ```

**`-` is not `&!`.** `'* - COSMICRAY'` removes `COSMICRAY` from the bits
tested, so an element with `COSMICRAY` and another bit is still selected for
the other; `'* &! COSMICRAY'` rejects every element that has `COSMICRAY`,
whatever else is set (see [Interface choices](#interface-choices)):

```python
>>> both = np.array([2, 4, 6], dtype=np.uint8)
>>> B.flagged(both, flag='* - COSMICRAY')
array([ True, False,  True])
>>> B.flagged(both, flag='* &! COSMICRAY')
array([ True, False, False])

```

**Strings select elements; bits are changed by name.** A selection string says
which elements to test, so it's accepted only where elements are tested. The
methods that change or unpack bits, `turn_on`, `turn_off`, `toggle`, `unpack`
and the bit `consolidate` sets, take a name or a list of names, and refuse a
selection string:

```python
>>> B.consolidate(values, 'SATURATED & COSMICRAY', 'NODATA')
array([0, 1, 2, 3, 4, 7], dtype=uint8)
>>> B.turn_on(values, ['SATURATED', 'COSMICRAY'])
array([6, 7, 6, 7, 6, 6], dtype=uint8)
>>> B.turn_on(values, 'SATURATED | COSMICRAY')
Traceback (most recent call last):
    ...
bitmask.bitmask.BitMaskError: 'SATURATED | COSMICRAY' is a selection string, which says which elements to test.  Give the bits to change or unpack as a bit name or a list of names, such as ['SATURATED', 'COSMICRAY'].

```

#### Selectors

Under the hood, a selection string is read into a `BitSelector`, which can
also be built and used directly. `parse` returns the selector a string
describes, and `str(selector)` gives back a string that parses to an equal
selector:

```python
>>> selector = B.parse('(SATURATED | COSMICRAY) &! NODATA')
>>> selector
<PixelBitMask.SATURATED|COSMICRAY: 0b110, none of NODATA: 0b1>
>>> selector == B.any_of(B.SATURATED, B.COSMICRAY).none_of(B.NODATA)
True
>>> str(B.any_of(B.all_of(B.SATURATED, B.COSMICRAY), B.NODATA))
'NODATA | (SATURATED & COSMICRAY)'

```

Reading a bit attribute on the class gives a selector for that bit, and the
class's methods combine selectors, one for each operator:

```python
>>> B.SATURATED
<PixelBitMask.SATURATED: 0b10>
>>> B.SATURATED | B.COSMICRAY
<PixelBitMask.SATURATED|COSMICRAY: 0b110>
>>> B.any_of().without(B.NODATA)
<PixelBitMask.SATURATED|COSMICRAY: 0b110>
>>> B.all_of(B.SATURATED, B.COSMICRAY)
<PixelBitMask: SATURATED & COSMICRAY>

```

| Method | String |
|---|---|
| `any_of(...)` | `A \| B`, and `*` with no arguments |
| `all_of(...)` | `A & B` |
| `odd_of(...)` | `A ^ B` |
| `selector.none_of(...)` | `S &! T` |
| `selector.without(...)` | `S - T` |

A term given to these methods is a bit name, a selector, or a list of them,
and a selector given as a term is a sub-expression. `all_of` and `odd_of` need
at least two different terms. The `BitSelector` constructor builds the same
selectors, with one of `any_of`, `all_of` or `odd_of`, and optionally
`none_of`:

```python
>>> from bitmask import BitSelector
>>> BitSelector(B, all_of=['SATURATED', 'COSMICRAY'], none_of='NODATA')
<PixelBitMask: (SATURATED & COSMICRAY) &! NODATA>

```

A selector can be given as `flag` wherever a string can, and a selector that
is a plain set of bits, such as `B.SATURATED | B.COSMICRAY`, can also name the
bits to change.

A selector is deliberately not an integer: comparing or combining it with raw
values (`value == B.SATURATED`, `value & B.SATURATED`) raises `TypeError`,
because testing a mask value for equality is a common mistake. `int(selector)`
gives the combined value of a set of bits, and `B.from_value(6)` builds a
selector from one.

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
>>> mask.flagged(flag='COSMICRAY &! NODATA')
array([[ True, False, False],
       [False, False, False]])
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
  `flagged_bits`, `unpack`, `turn_on`, `turn_off`, `toggle`, `consolidate` and
  `undeclared` work on `mask.array`, which is not passed. The ones that change
  values do so in place, at the elements `select` picks out (everywhere if
  omitted; give it by keyword), and return `None`. `flagged_bits` takes the
  index of an element. Each method has one docstring describing both forms.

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

### Methods of your own

A mask class is an ordinary class, so the selections a pipeline uses can be
named as methods alongside the bits, and work on any instance:

```python
>>> class PhotometryBitMask(PixelBitMask):
...     def bad_for_photometry(self):
...         return self.flagged(flag='NODATA | SATURATED')
...
>>> PhotometryBitMask(np.array([0, 2, 4], dtype=np.uint8)).bad_for_photometry()
array([False,  True, False])

```

To build a selector in such a method instead, take it from the class,
`type(self)`: on an instance, `self.NODATA` is the `BitPlane` of the bit, not
a selector.

### Retiring a bit

A bit that is no longer used must keep its position. Retire it with
`retired=True`, keeping its description:

```python
>>> class RetiredBitMask(BitMask):
...     prefix = 'PIXBIT'
...     bits = [
...         BitDef('NODATA', 0, 'Pixel has no data'),
...         BitDef('SATURATED', 1, 'Pixel is saturated', retired=True),
...         BitDef('COSMICRAY', 2, 'Pixel is affected by a cosmic ray'),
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
`mask.array` directly isn't checked, and neither are raw values given to the
class's methods. After the warning, undeclared bits are ignored: `flagged()`
tests only declared bits. Whether that is the right behavior is an open
question; see [Interface choices](#interface-choices).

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
number to name.

FITS stores every integer type. Unsigned types wider than 8 bits are written
with the standard `BZERO` offset, which `astropy` reads back unchanged, but
software that ignores the convention reads as floating-point values.

### Masks in `NDData`

`astropy.nddata` doesn't know about `BitMask` yet, but a mask instance already
works as the `mask` of an `NDData`, which keeps it as it is, including when
the data are sliced:

```python
>>> from astropy.nddata import CCDData, NDDataRef
>>> nd = NDDataRef(data, mask=mask)
>>> nd[1:].mask
PixelBitMask(shape=(1, 3), dtype=uint8; 1 of 3 flagged; SATURATED: 1)

```

Arithmetic keeps the bits when the masks are combined with `mask_or`. It
combines two masks of the same class with `np.bitwise_or`, and any other pair
with `np.logical_or`, warning if two masks of different classes lose their
bits. The default, `np.logical_or`, always gives a boolean array, True
wherever any bit is set. `CCDData` turns any mask into a boolean array when
it's set:

```python
>>> from bitmask import mask_or
>>> nd.add(NDDataRef(data, mask=other), handle_mask=mask_or).mask.array
array([[5, 0, 0],
       [0, 0, 6]], dtype=uint8)
>>> nd.add(NDDataRef(data, mask=other)).mask
array([[ True, False, False],
       [False, False,  True]])
>>> CCDData(data, unit='adu', mask=mask).mask
array([[ True, False, False],
       [False, False,  True]])

```

### Exceptions and warnings

- `BitMaskError`: an invalid flag, value or header. It is the base class of
  every exception the package raises.
- `BitMaskCodingError`: a mask class declared incorrectly, such as `bits` that
  isn't a list of `BitDef` objects, a position outside 0 to 63, two bits with the
  same name or position, an invalid bit name or an invalid `prefix`.
- `BitMaskWarning`: stored definitions that may not mean what the class says,
  or values with bits the class doesn't declare.
  To treat it as an error, use
  `warnings.simplefilter('error', bitmask.BitMaskWarning)`.

## Interface choices

These choices are deliberate, and each prevents a mistake that is easy to make
with raw integer masks. The last, how undeclared bits count, is still open.

**Bits are named, never compared by value.** A value equals a bit's value only
when no other bit is set, so testing for equality misses every element with a
second flag. That is why a selector isn't an integer, and why
`value == B.SATURATED` raises:

```python
>>> value = np.array([2, 3], dtype=np.uint8)
>>> value == int(B.SATURATED)
array([ True, False])
>>> B.flagged(value, flag=B.SATURATED)
array([ True,  True])
>>> value == B.SATURATED
Traceback (most recent call last):
    ...
TypeError: A BitSelector cannot be used in a comparison with mask values, since comparing or combining raw values with bits by value is error-prone.  Test the values with flagged(values, flag=selector), or use int(selector) if the combined value is really needed.

```

**Not testing a bit is different from rejecting the elements that have it.**
`-` (`without`) removes a bit from those tested, so an element with that bit
and another is still selected for the other. `&!` (`none_of`) rejects every
element that has the bit, whatever else is set. (These replace the `exclude`
and `and_not` keywords of the classes `bitmask` was adapted from, whose names
didn't say which was which.)

```python
>>> both = PixelBitMask(np.array([2, 4, 6], dtype=np.uint8))
>>> both.flagged(flag='* - COSMICRAY')
array([ True, False,  True])
>>> both.flagged(flag='* &! COSMICRAY')
array([ True, False, False])

```

**Strings select elements; bits are changed by name.** A selection string
says which elements to test, so `flagged` and `consolidate` accept one.
`turn_on`, `turn_off`, `toggle` and `unpack` take a bit name or a list of
names, since a string such as `'SATURATED & COSMICRAY'` has no meaning as bits
to set.

**`invert=True` is not `~mask`.** `flagged(flag, invert=True)` is True where
the selection isn't met (for a set of bits, where none of them is set), the
opposite of `flagged(flag)`. `~mask` is a
bit operation: a new mask with each declared bit flipped, so
`(~mask).flagged(flag)` is True where *any* of the selected bits is clear:

```python
>>> pair = 'SATURATED | COSMICRAY'
>>> both.flagged(flag=pair, invert=True)
array([False, False, False])
>>> (~both).flagged(flag=pair)
array([ True,  True, False])

```

**A selection that selects nothing is an error.** `'SATURATED &! SATURATED'`,
or `-` removing every bit tested, would quietly flag no element at all, which
is almost never what was meant. Refusing it, in strings and selectors alike,
turns a silent mistake into an error at the line that made it.

**Selection strings have no operator precedence.** `'A | B & C'` reads as
`'A | (B & C)'` to anyone who knows Python and as `'(A | B) & C'` to anyone
reading left to right, so `parse` refuses it and asks for parentheses. For the
same reason `^` is `odd_of`, as the bitwise `^` is, and `~`, which means "only
these" in astropy's strings, is refused rather than given a meaning.

**`~` flips only the declared bits that can be set.** Flipping a retired bit
would set it, which a retired bit never is, and flipping an undeclared bit
would set bits the class says nothing about. So `~` leaves retired and
undeclared bits as they are, and `~~mask` is always `mask`.

**Open question: how undeclared bits should count.** This is the one choice
here with good arguments on both sides, and feedback on it is welcome. A bit
is undeclared if the class gives no name to its position: a reserved gap, or a
bit beyond the last. At present:

- a mask instance warns, once, when it's given values with undeclared bits
  (see [Undeclared bits](#undeclared-bits)), but the class's methods, given
  raw values, don't warn;
- `flagged()` and the other methods test only declared bits, so an element
  whose only set bit is undeclared counts as unflagged;
- asked for a boolean array, as `np.ma.array` and `CCDData` ask, a mask is
  True wherever *any* bit is set, declared or not.

So the same values give different answers depending on how they're read:

```python
>>> stray.flagged()
array([ True, False, False])
>>> np.asarray(stray, dtype=bool)
array([ True,  True, False])
>>> PixelBitMask.flagged(np.array([1, 8, 0], dtype=np.uint8))
array([ True, False, False])

```

*For ignoring undeclared bits*, as `flagged()` does:

- The class is the definition of the mask. A bit it doesn't name has no
  meaning to select on, and `*` in a selection string means any declared bit.
- A position may be reserved because other software, or a later version of
  the definition, uses it. Values written under a newer definition and
  handled as raw values, or read without checking the header, shouldn't
  suddenly have every such element flagged. (`validate_header` refuses a
  header whose definitions differ from the class's.)
- The warning tells the user when it happens, and `undeclared()` finds the
  elements.

*For counting them*, as astropy's `bitfield_to_boolean_mask` does:

- An unknown bit may well mean bad data. Treating the element as good is a
  failure without an error, the kind a pipeline should never have, and the
  class's methods don't even warn.
- Definitions of other people's data are often incomplete, so undeclared
  bits are common exactly where the user knows least.
- Code moving from `bitfield_to_boolean_mask` expects every set bit to count,
  and the boolean conversion already counts them, so `flagged()` disagrees
  with both.

Possible middle grounds include warning from the class's methods too;
counting undeclared bits in `flagged()` with no `flag`, but not in explicit
selections; making the boolean conversion follow `flagged()` instead; or a
class attribute choosing between ignoring, counting and raising.

## Migrating from `astropy.nddata.bitmask`

`bitmask` is intended to replace the bit-mask utilities of
`astropy.nddata.bitmask`. Those utilities are copied into `bitmask.bitmask`,
unchanged except that they're deprecated: `bitfield_to_boolean_mask`,
`interpret_bit_flags`, `extend_bit_flag_map`, defining a `BitFlagNameMap`
subclass and adding flags to one with `+` each issue an
`astropy.utils.exceptions.AstropyDeprecationWarning`. They aren't exported
from the top-level package. This section rewrites each example of astropy's
[bit mask documentation](https://docs.astropy.org/en/stable/nddata/bitmask.html)
with `BitMask`. The old functions appear below only to show that the results
match, with their warnings turned off:

```python
>>> import warnings
>>> from astropy.utils.exceptions import AstropyDeprecationWarning
>>> warnings.simplefilter('ignore', AstropyDeprecationWarning)
>>> from bitmask.bitmask import bitfield_to_boolean_mask

```

### Declaring the flags

astropy declares each flag by its value, a power of 2; `BitMask` declares
each bit by its position, so the flag `2**k` is the bit at position `k`. A
flag's comment becomes the bit's description, which `BitMask` requires. The
examples below use this class, which declares a name for each of the 8 bits
astropy's examples use:

```python
>>> class StDQ(BitMask):
...     bits = [
...         BitDef('CR', 0, 'Cosmic ray'),
...         BitDef('GHOST', 1, 'Optical ghost'),
...         BitDef('CLOUDY', 2, 'Cloudy'),
...         BitDef('RAINY', 3, 'Dome closed'),
...         BitDef('WARM', 4, 'Warm pixel'),
...         BitDef('HOT', 5, 'Hot pixel'),
...         BitDef('DEAD', 6, 'Dead pixel'),
...         BitDef('SATURATED', 7, 'Pixel is saturated'),
...     ]
...
>>> B = StDQ

```

astropy extends a map by subclassing it, with `extend_bit_flag_map`, or with
`+`. A `BitMask` is extended only by subclassing (see
[Declaring a mask](#declaring-a-mask)):

```python
>>> class StCam1DQ(StDQ):
...     bits = [*StDQ.bits.values(), BitDef('BLEED', 8, 'Charge bleed')]
...

```

astropy looks names up without regard to case (`ST_DQ.cloudy`,
`ST_DQ['Rainy']`); `BitMask` names are case-sensitive. A flag's value is the
`int` of its selector:

```python
>>> int(StCam1DQ.CLOUDY), int(StCam1DQ.RAINY)
(4, 8)

```

An existing map converts to a mask class with `BitMask.from_flag_name_map`,
and a mask class to a map, for code that still takes `flag_name_map=`, with
`to_flag_name_map`, which issues no warning:

```python
>>> from bitmask.bitmask import BitFlagNameMap
>>> class ImageDQ(BitFlagNameMap):
...     NODATA = 1, 'Pixel has no data'
...     SATURATED = 2, 'Pixel is saturated'
...     COSMICRAY = 16
...
>>> ImageBitMask = BitMask.from_flag_name_map(
...     ImageDQ, name='ImageBitMask', prefix='MASK', module=__name__
... )
>>> list(ImageBitMask.bits.values())
[BitDef('NODATA', 0, 'Pixel has no data'), BitDef('SATURATED', 1, 'Pixel is saturated'), BitDef('COSMICRAY', 4, '')]
>>> ImageBitMask.to_flag_name_map()
<BitFlagNameMap 'ImageBitMask'>

```

Each flag, including those the map inherits, becomes a bit, in its original
case, and a flag without a comment gets an empty description. The new class
records the module given as `module=` as its own. Masks of the class can be
pickled only if they are given `module=__name__` and the class is assigned to
a module-level name equal to its `name`, as here. In the other direction,
retired bits become ordinary flags, since a map can't retire one.

### Creating boolean masks

`bitfield_to_boolean_mask(bitfield, ignore_flags=...)` is True where a bit is
set that isn't ignored. `BitMask.flagged` is True where a selected bit is set,
so an ignored bit is one removed from the selection with `-`:

```python
>>> B.flagged(217, flag='* - (WARM | DEAD)')
True
>>> bitfield_to_boolean_mask(217, ignore_flags='16,64')
array(True)

```

The rows of astropy's Table 1, each a bit field and the bit mask it ignores,
give the same results. Here the bits to ignore are integers, so the selection
is built with selectors rather than written as a string.
`B.flagged_bits(n)` names the bits of an integer, and
gives an empty list for 0, so it also serves when nothing is ignored.
`B.from_value(n)` gives a selector for the bits instead, but refuses 0, since
a selection must select something:

```python
>>> rows = [(217, 80), (217, 175), (9, 73), (9, 0)]
>>> [bool(B.flagged(field, flag=B.any_of().without(B.flagged_bits(ignore))))
...  for field, ignore in rows]
[True, True, False, True]

```

The table's last row ignores every bit (255), which leaves nothing to test:
`without` refuses to remove every bit, and nothing is flagged, as with
`ignore_flags=None` below.

astropy's other examples:

```python
>>> B.flagged(9, flag='* - (CR | RAINY | DEAD)')
False
>>> B.flagged([9, 10, 73, 217], flag='* - (CR | RAINY | DEAD)')
array([False,  True, False,  True])
>>> B.flagged([9, 10, 73, 217],
...           flag='* - (CR | RAINY | DEAD)').astype(np.uint8)
array([0, 1, 0, 1], dtype=uint8)

```

`flip_bits=True`, or a leading `~` in a string, turns the ignored flags into
the only flags tested. That is a plain selection:

```python
>>> B.flagged([9, 10, 73, 217], flag='GHOST | CLOUDY | WARM | HOT | SATURATED')
array([False,  True, False,  True])
>>> bitfield_to_boolean_mask([9, 10, 73, 217], ignore_flags='~2+4+16+32+128')
array([False,  True, False,  True])

```

`good_mask_value=True` inverts the boolean mask, as `invert=True` does:

```python
>>> B.flagged([9, 10, 73, 217], flag='* - (CR | RAINY | DEAD)', invert=True)
array([ True, False,  True, False])

```

A map made from the class works with the old function:

```python
>>> bitfield_to_boolean_mask([9, 10, 73, 217], ignore_flags='CR,RAINY,DEAD',
...                          flag_name_map=StDQ.to_flag_name_map())
array([False,  True, False,  True])

```

### Arguments and their replacements

| astropy | `bitmask` |
|---|---|
| `class ImageDQ(BitFlagNameMap): SATURATED = 8, 'Saturated'` | `class ImageBitMask(BitMask): bits = [BitDef('SATURATED', 3, 'Saturated')]` |
| `extend_bit_flag_map('New', ImageDQ, BLEED=16)`, `ImageDQ + [('BLEED', 16)]` | `class New(ImageBitMask): bits = [*ImageBitMask.bits.values(), BitDef('BLEED', 4, '...')]` |
| `ImageDQ.SATURATED`, `ImageDQ['saturated']` | `int(ImageBitMask.SATURATED)` |
| An existing map | `BitMask.from_flag_name_map(ImageDQ)`; back with `ImageBitMask.to_flag_name_map()` |
| `bitfield_to_boolean_mask(dq)`, `ignore_flags=0` | `ImageBitMask.flagged(dq)` |
| `ignore_flags=24`, `[8, 16]`, `'8,16'`, `'8+16'` or `'8\|16'` | `flag=B.any_of().without(B.from_value(24))` |
| `ignore_flags='SATURATED,BLEED'`, `flag_name_map=ImageDQ` | `flag='* - (SATURATED \| BLEED)'`, or `flag=B.any_of().without(B.SATURATED, B.BLEED)` |
| `ignore_flags=[8, 16], flip_bits=True`, `'~(8+16)'` | `flag=B.from_value(24)` |
| `ignore_flags='~(SATURATED+BLEED)'` | `flag='SATURATED \| BLEED'`, or `flag=B.SATURATED \| B.BLEED` |
| `good_mask_value=True` | `invert=True` |
| `dtype=np.uint8` | `.astype(np.uint8)` on the result |
| `ignore_flags=None`, `'None'`, `'INDEF'`, `'~0'` | `np.zeros(np.shape(dq), dtype=bool)` (nothing is flagged) |
| `interpret_bit_flags('SATURATED,BLEED', flag_name_map=ImageDQ)` | `flag='SATURATED \| BLEED'`, given directly; `int(B.parse('SATURATED \| BLEED'))` for the integer |

`B` stands for the mask class. Two differences matter when results are
compared:

- **astropy tests every bit; `flagged` tests only declared bits.** A bit the
  class doesn't declare is ignored, so declare every bit the data use, as
  `StDQ` does above. `undeclared()` finds values with other bits set, and a
  mask instance warns about them.
- **Selection strings have their own syntax**, with case-sensitive names and
  no integers (see [Selecting bits](#selecting-bits)). astropy's `,` and
  `+` become `|`; a string of flags to ignore, `'SATURATED,BLEED'`, becomes
  `'* - (SATURATED | BLEED)'`; and one with a leading `~`, which tests only
  the flags given, becomes `'SATURATED | BLEED'`. In astropy `~` means "only
  these", so `parse` refuses it rather than guess. An integer selection is
  `B.from_value(n)`.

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
