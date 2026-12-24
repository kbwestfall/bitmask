<!--
Drafting notes, to remove before submission:
- Convert to reStructuredText as APE<n>.rst, from astropy-APEs/APEtemplate.rst.
- Fill in the draft pull request, and its number in the changelog fragments.
- Confirm the release numbers in "Backward compatibility" once the target release is known.
- Before submitting: post to astropy-dev, and link the discussion; survey who uses the APIs
  being deprecated; report the specutils integer-mask bug and link it below.
- The examples run as a doctest against the astropy branch:
  python -m doctest -o ELLIPSIS -o NORMALIZE_WHITESPACE claude/ape_draft.md
-->

# Named bit masks for `astropy.nddata`

author: Kyle Westfall

date-created: 2026 December 23 <replace with the submission date>

date-last-revised: 2026 December 23

date-accepted: <to be filled in>

type: Standard Track

status: Discussion

## Abstract

This APE proposes a refactor of the infrastructure provided for creation,
manipulation, interpretation, and storage of bitmasks in `astropy.nddata`.  Two
key aspects of this refactor are (1) a focus on bit names, not values, and (2)
providing a more object-oriented approach that directly connects the bitmask
interpreter and the array of bit values.  The new code provides a base class
called `BitMask`, and subclasses are used to provide the metadata for each
unique bit set.  A `BitMask` subclass tests, sets, and selects bits by name, and
it can be serialized into a FITS header so that stored masks can be checked
against the Python implementation when it is parsed. An instance of the class
holds an integer array and can be the `mask` of an `NDData` object.  This allows
the reason each pixel is masked to survive slicing, arithmetic, and a round trip
through a FITS file.

`BitMask` replaces the bit-mask utilities of `astropy.nddata.bitmask`
(`bitfield_to_boolean_mask`, `interpret_bit_flags`, `BitFlagNameMap` and
`extend_bit_flag_map`), and the `flags` attribute of `NDDataArray` and
`CCDData`, together with `FlagCollection` and the `hdu_flags` argument of
`CCDData`'s FITS methods. All of these are deprecated and removed after the
minimum period required by APE 2.

## Detailed description

### Motivation

It is extremely useful to track *why* a pixel is flagged during data reduction
and analysis pipelines using bitmasks, and this approach has been common
practice for large surveys for some time (e.g., SDSS, DESI, etc.).  Ultimately,
these bitmasks enable science-focused end users to define appropriate
data-quality selection criteria needed to meet their science goals.

I originally wrote the first iteration of the `BitMask` class when developing
the SDSS-IV/MaNGA Data Analysis Pipeline (mangadap; circa 2015;
`mangadap/util/bitmask.py`).  Along with its generalized FITS I/O utilities, I
was primarily motivated by the fact that I wanted (1) abstracted utility
functions that handle all the necessary bit logic and (2) the ability to deal
only with bit names, not bit values.  This was driven both by my own
development/coding preferences and by the aim of providing useful utilities
for end users.  I had seen examples of users incorrectly checking for flags by
testing by integer value instead of performing the bit logic, and I wanted to
provide an intuitive interface that would help avoid that problem.

Since that original implementation, I introduced the `BitMask` class into PypeIt
(`pypeit/core/bitmask.py`) and extended it to directly host an underlying mask
array (`pypeit/images/bitmaskarray.py`).  The class has been rewritten for this
APE in a stand-alone package,
[`bitmask`](https://github.com/kbwestfall/bitmask), which follows Astropy's
conventions and can be copied into `astropy/nddata/bitmask.py` with only minor
adjustments (PR XXXX); i.e., this APE is aimed at upstreaming this utility.  Of
course I'm biased, but, compared to the existing `astropy.nddata.bitmask`
module, I find this implementation more intuitive and user-friendly.

### Limitations of the current Astropy bitmask module

**`astropy.nddata.bitmask` covers only reading.** `BitFlagNameMap` translates
names into flag values, and `bitfield_to_boolean_mask` turns an integer array
into a boolean mask by ignoring some of the flags. There is no way to set or
clear a bit by name, to list the bits set in a value, to choose an integer type
that holds every flag, or to record the definitions with the data. A map is not
attached to any array, and nothing checks that the array was written under the
same definitions. Flags are declared by value (`SATURATED = 8`), so a map's
positions are implicit, and its string syntax gives `~` a meaning ("only these
flags") that differs from Python's.

**`NDData` keeps a mask as booleans.** `NDDataArray` and `CCDData` convert any
mask to a boolean array when it is set, so the bits are lost as soon as an
integer mask is attached to the data. The base `NDData` stores any object, but
the arithmetic of `NDDataRef`, `NDDataArray`, and `CCDData` combines masks with
`numpy.logical_or`, which also gives a boolean. `CCDData.write` writes the mask
as 0 and 1.

**The `flags` attribute duplicates the mask without its meaning.** `NDDataArray`
and `CCDData` accept a separate `flags` array, or a `FlagCollection` of named
arrays, beside the mask. Arithmetic, slicing and the rest of `NDData` ignore it,
`CCDData.write` stores it, when given `hdu_flags`, as an extra image extension,
one per flag for a `FlagCollection`, and nothing records what its values mean.

### Usage

Data reduction and analysis packages that use `BitMask` to generate and store
bitmasks would define their own subclasses.  These subclasses could then either
be imported by end users or re-implemented in their own code.

**Declaring a mask.** A subclass (e.g., `PixelBitMask`) declares each bit
(using `BitDef`) with its name, its position, and a description:

```python
>>> import numpy as np
>>> from astropy.nddata import BitDef, BitMask
>>> class PixelBitMask(BitMask):
...     prefix = "PIXBIT"
...     bits = [
...         BitDef("NODATA", 0, "Pixel has no data"),
...         BitDef("SATURATED", 1, "Pixel is saturated"),
...         BitDef("COSMICRAY", 3, "Pixel is affected by a cosmic ray"),
...     ]
...
>>> PixelBitMask.bit("SATURATED")
1
>>> PixelBitMask.minimum_dtype()
<class 'numpy.uint8'>

```

Bits are given unique names and identified by their position, instead of by
their value (i.e., by `x` when their value is `2**x`).  Each provided `BitDef`
in the `bits` list defines one bit of the data model whatever the order of the
list, and any missing positions are reserved (e.g., bit 2 in the example above).
The `prefix` is used for FITS I/O (see below).

The class definition is checked when it is created (names, positions, the 64-bit
limit, and the FITS keyword prefix) and immutable afterward.  A bit that is no
longer used can be retired using the `retired=True` option in `BitDef`: it keeps
its position, still counts when reading, and can no longer be set.
`PixelBitMask.info()` prints the bit table, and `info(format="table")` returns
it as a `Table`.  The latter is useful for automating documentation of the bits
(as done in PypeIt).

**Working on raw values.** The class itself can be used to parse values provided
directly.  For example:

```python
>>> value = np.zeros(4, dtype=PixelBitMask.minimum_dtype())
>>> value = PixelBitMask.turn_on(value, "SATURATED")
>>> value[0] = PixelBitMask.turn_on(value[0], "NODATA")
>>> value
array([3, 2, 2, 2], dtype=uint8)
>>> PixelBitMask.flagged(value, flag="NODATA")
array([ True, False, False, False])
>>> PixelBitMask.flagged_bits(value[0])
['NODATA', 'SATURATED']

```

Bits are set, cleared and toggled by name, one bit or a list of them
(`turn_on(value, ["SATURATED", "COSMICRAY"])`).

**Selecting bits with strings.** Which elements to select is written as a
selection string: a logical expression over bit names. Any method that tests
elements takes one as its `flag`, and the same string can be kept in a
configuration file or typed at a prompt:

```python
>>> B = PixelBitMask
>>> values = np.array([0, 1, 2, 3, 8, 10], dtype=np.uint8)
>>> [B.flagged_bits(v) for v in values]
[[], ['NODATA'], ['SATURATED'], ['NODATA', 'SATURATED'], ['COSMICRAY'], ['SATURATED', 'COSMICRAY']]
>>> B.flagged(values, flag="SATURATED | COSMICRAY")
array([False, False,  True,  True,  True,  True])
>>> B.flagged(values, flag="SATURATED & COSMICRAY")
array([False, False, False, False, False,  True])
>>> B.flagged(values, flag="(SATURATED | COSMICRAY) &! NODATA")
array([False, False,  True, False,  True,  True])
>>> B.flagged(values, flag="* - NODATA")
array([False, False,  True,  True,  True,  True])

```

| String | Selects elements where |
|---|---|
| `A` | bit `A` is set |
| `*` | any declared bit is set |
| `A \| B` | at least one term is true |
| `A & B` | every term is true |
| `A ^ B` | an odd number of terms is true: for two, exactly one |
| `S &! T` | `S` is met, and no term of `T` is true |
| `S - T` | `S` is met, with the bits of `T` no longer tested |
| `(...)` | the expression inside is one term |

A term is a bit name, `*`, or a parenthesized expression, so selections nest:
`"NODATA | (SATURATED & COSMICRAY)"`. The syntax is deliberately strict, and
each rule turns a likely mistake into an error at the line that makes it:

- **No operator precedence.** An operator may repeat (`"A | B | C"`), but two
  different operators cannot be mixed without parentheses, since `"A | B & C"`
  reads differently to different readers.
- **Names, not values.** Integers are refused: bits are referred to by name.
- **A selection must be able to select something.** `"SATURATED &! SATURATED"`,
  which no element can match, raises, as does a bit name the class does not
  declare.
- **Removing bits works on sets of names.** The left side of `-` is `*`, a
  name, or names joined by `|`, so `"(A & B) - C"` raises.

A selection string says which *elements* to test, so it is accepted where
elements are tested (`flagged` and the selection given to `consolidate`).
Methods that change bits (`turn_on`, `turn_off`, `toggle`) and `unpack` take a
bit name or a list of names.

**The same selections in Python.** The goal of the string-based selection
approach is to provide a clear and readable interface for users.  However, under
the hood, these strings are parsed into a Python structure that can instead be
used directly, called a `BitSelector`.  Its methods are `any_of` (`|`, and `*`
with no arguments), `all_of` (`&`), `odd_of` (`^`), `none_of` (`&!`) and
`without` (`-`); and each bit attribute of the class, such as `B.SATURATED`, is
a selector for that bit. A selector can be given wherever a string can, and a
selector that is a plain set of bits, such as `B.SATURATED | B.COSMICRAY`, can
also name the bits to change.  The `parse` method returns the selector a string
describes, and `str(selector)` gives back a string that parses to an equal
selector:

```python
>>> selector = B.parse("(SATURATED | COSMICRAY) &! NODATA")
>>> selector
<PixelBitMask.SATURATED|COSMICRAY: 0b1010, none of NODATA: 0b1>
>>> selector == B.any_of(B.SATURATED, B.COSMICRAY).none_of(B.NODATA)
True
>>> str(B.any_of(B.all_of(B.SATURATED, B.COSMICRAY), B.NODATA))
'NODATA | (SATURATED & COSMICRAY)'

```

**A mask instance.** An instance holds an integer array, `mask.array`, and reads
and sets bits by name:

```python
>>> mask = PixelBitMask(shape=(2, 3))
>>> mask.COSMICRAY[0, 0] = True
>>> mask.turn_on("SATURATED", select=(1, 2))
>>> mask.array
array([[8, 0, 0],
       [0, 0, 2]], dtype=uint8)
>>> mask
PixelBitMask(shape=(2, 3), dtype=uint8; 2 of 6 flagged; SATURATED: 1, COSMICRAY: 1)
>>> mask.flagged(flag="COSMICRAY &! NODATA")
array([[ True, False, False],
       [False, False, False]])
>>> data = np.arange(6.0).reshape(2, 3)
>>> data[mask.flagged()]
array([0., 5.])

```

**In `NDDataArray` and `CCDData`.** An instance is kept as the mask, through
slicing and arithmetic, and `CCDData` writes it to FITS with its definitions and
reads it back:

```python
>>> from astropy.nddata import CCDData
>>> ccd = CCDData(data, unit="adu", mask=mask)
>>> other = PixelBitMask(np.array([[1, 0, 0], [0, 0, 8]], dtype=np.uint8))
>>> total = ccd.add(CCDData(data, unit="adu", mask=other))
>>> total.mask.array
array([[ 9,  0,  0],
       [ 0,  0, 10]], dtype=uint8)
>>> total[1:].mask
PixelBitMask(shape=(1, 3), dtype=uint8; 1 of 3 flagged; SATURATED: 1, COSMICRAY: 1)
>>> total.write("image.fits", overwrite=True)
>>> restored = CCDData.read("image.fits", mask_bitmask=PixelBitMask)
>>> restored.mask.identical(total.mask)
True

```

The mask extension's header holds one card per bit, plus a fingerprint of the
names and descriptions:

```python
>>> PixelBitMask.to_header()
PIXBIT00= 'NODATA  '           / Pixel has no data
PIXBIT01= 'SATURATED'          / Pixel is saturated
PIXBIT03= 'COSMICRAY'          / Pixel is affected by a cosmic ray
PIXBITH = '63aad72ed2471d4d'   / Fingerprint of the bit definitions

```

`CCDData.read` checks the cards against the class given as `mask_bitmask`, and
raises `BitMaskError` if any bit's name or position differs from the file's (a
bit added, removed, moved, or renamed since the file was written), or if the
file records no definitions. A changed description with unchanged names issues
a `BitMaskWarning`. Without `mask_bitmask`, the mask is read as booleans, as it
is today.

### Benefits

- **The meaning of a mask travels with it.** A mask instance knows its class, so
  its bits can be read by name wherever it goes, and the class's definitions are
  written to, and checked against, every FITS file `CCDData` writes it to.

- **Mistakes fail at the line that makes them.** Undeclared names, bits that do
  not fit the integer type, casts that would lose bits, selections that can
  select nothing, and bit operators between masks of different definitions all
  raise, where raw integer code would continue with wrong values
  (see [Interface choices](#interface-choices)).  Arithmetic on masks of
  different definitions keeps only the booleans, with a warning that the bits
  were dropped.

- **Selections are readable strings.** One small syntax over bit names covers
  every selection, from `"SATURATED"` to `"(SATURATED | COSMICRAY) &! NODATA"`.
  The string reads as what it selects, can be kept in a configuration file, and
  is checked against the class when it is used.

- **Writing as well as reading.** Bits are set, cleared, toggled and
  consolidated by name, on the whole array or on a selection of elements.

- **One mask instead of a mask and flags.** The reasons for masking are in the
  mask itself, so `flags` and `FlagCollection` are no longer needed.

- **Speed.** Selecting any set of bits takes one pass over the array, as
  `bitfield_to_boolean_mask` does. On a 4096 × 4096 `uint8` mask, on one
  machine, both take about 5 ms for every set of bits compared. A selection
  using `&`, `^` or `&!`, which the current function cannot express, takes
  longer, roughly a pass per term: about 9 ms for `"SATURATED & COSMICRAY"`
  and 16 ms for `"(SATURATED | COSMICRAY) &! NODATA"`. Parsing the string takes
  a few hundredths of a millisecond.

- **A stand-alone package meanwhile.** The
  [`bitmask`](https://github.com/kbwestfall/bitmask) package works with current
  Astropy releases, and its documentation includes a guide to migrating from
  `astropy.nddata.bitmask`, with every example of the current documentation
  rewritten.

### A `BitMask` subclass instance as `NDData.mask`

The behavior of an instance of a `BitMask` subclass is meant to be intuitive
but also prohibit use that may be ambiguous.  The following table provides the
current behavior of two instances of a subclass of `BitMask` (`a` and `b`) for
specific operations:

| Expression | Result |
|---|---|
| `a \| b`, `a & b`, `a ^ b`, `~a`, and their in-place forms, with `a` and `b` of the same class | A mask of that class, computed on the bits; `~` flips only the declared bits that can be set |
| Any of these with a mask of another class, a boolean array or raw integers | `BitMaskError` |
| `a == b`, `a != b`, same class | A boolean array, element by element on the values |
| `np.asarray(a, dtype=bool)`, `np.ma.array(data, mask=a)`, `Masked(data, mask=a)` | `True` wherever any bit is set |
| `np.asarray(a, dtype=<integer type>)` | The values, if the type can hold them; otherwise `BitMaskError` |
| `np.asarray(a)` or `data[a]`, with no type | `BitMaskError`, which asks for `a.array` or `a.flagged()` |
| `a[1:]`, `a[index_array]` | A mask of the same class (holding a view, for a slice) |
| `a[i, j]`, `a.sum()`, `np.count_nonzero(a)`, other ufuncs and numpy functions | As for `a.array`; plain results |
| `a.astype(...)`, `a.reshape(...)` | Not defined: say `a.array` or `a.flagged()` |

The bit operators act on bits because that is what they mean for integers, and a
mix in which some operators act on bits and others on a boolean view would be
hard to predict. A mask has no conversion without a type because the two obvious
answers, the integers and the booleans, are both plausible: `data[mask]` with
integers is fancy indexing, which raises or, worse, selects the wrong elements.

Related changes to `astropy.nddata` include:

- **`NDDataArray` and `CCDData`** keep a `BitMask` instance given as the mask;
  one with no array (open question 3), or with a shape that differs from the
  data's, raises `ValueError`.  Any other mask is converted to booleans, as it
  is today, so a plain integer array still becomes a boolean.  The base `NDData`
  is unchanged: it already stores any object, and it does not check the mask, so
  it accepts a `BitMask` with no array or of the wrong shape.

- **Arithmetic.** The default `handle_mask` of `add`, `subtract`, `multiply` and
  `divide` becomes `astropy.nddata.mask_or`, a function that combines two masks
  of the same `BitMask` subclass bit by bit, two masks of different classes as
  booleans with a `BitMaskWarning` that the bits were dropped, and every other
  pair with `numpy.logical_or`.  An explicit `handle_mask` is done as requested:
  `numpy.logical_or` gives a boolean even for two masks of the same class, and
  `numpy.bitwise_or` with a `BitMask` and a boolean raises. Operations that
  collapse an axis (`sum`, `mean`, `min`, `max`) give a boolean mask, as they do
  today.

- **`CCDData` and FITS.** `CCDData.write` and `to_hdu` write a `BitMask` mask as
  its integers, with `to_header()`'s cards in the mask extension. `CCDData.read`
  takes a new argument, `mask_bitmask`, the class to use when reading the mask.

- **The deprecations** listed under [Backward
  compatibility](#backward-compatibility).

New public names in `astropy.nddata`:

- `BitMask`;
- `BitDef`, one bit of a declaration;
- `BitSelector`, a selection of bits;
- `BitPlane`, the view of one bit of an instance returned by `mask.SATURATED`;
- `BitMaskMeta`, the metaclass that checks declarations;
- `mask_or`, the new default `handle_mask` for arithmetic;
- and the exceptions `BitMaskError` (invalid flags, values or headers),
  `BitMaskCodingError` (an invalid declaration, a subclass of `BitMaskError`)
  and the warning `BitMaskWarning`.

### Interface choices

These choices are deliberate and prevent mistakes that are easy to make with raw
integer masks:

- **Bits are named, never compared by value.** A value equals a bit's value only
  when no other bit is set, so `value == 2` misses every element with a second
  flag as well as `SATURATED`. So `B.SATURATED` is a selector, not an integer,
  and comparing it with values raises.

- **Not testing a bit differs from rejecting the elements that have it.**
  `"* - COSMICRAY"` removes `COSMICRAY` from the bits tested, so an element with
  `COSMICRAY` and another bit is still selected for the other;
  `"* &! COSMICRAY"` rejects every element that has `COSMICRAY`, regardless of
  what else is set.

- **Strings with logic can be used to select elements; bits can only be changed
  by name.**  A selection string says which elements to test, so it is accepted
  where elements are tested.  However, `turn_on`, `turn_off`, `toggle` and
  `unpack` take a bit name or a list of names; a selection string like
  `"SATURATED & COSMICRAY"` has no meaning as bits to set or unpack.

- **`flagged(flag, invert=True)` is not `~mask`.** The first is where the
  selection is not met; the second is a new mask in which each declared bit
  that can be set, that is, each one not retired, is flipped.

- **Selection strings are strict.** They have no operator precedence, since
  `"A | B & C"` reads differently to different readers; they refuse integers,
  since bits are named; and a selection that selects nothing is an error, since
  it is almost never what was meant. `~` is not used, since Astropy's current
  syntax gives it a different meaning from Python's.

- **Retired bits are read but never written.** Older files may have them set, so
  they count when testing, but they cannot be set.

### Open questions for the community

**1. How should undeclared bits count?** A bit is undeclared if the class gives
no name to its position: a reserved gap, or a bit beyond the last. At present a
mask instance warns once when it is given values with undeclared bits;
`flagged()` and the other methods test only declared bits; and a conversion to
booleans, which is what `np.ma.array` and code written for boolean masks use, is
`True` wherever *any* bit is set.  So the same values give different answers
depending on how they are read.  Here the second value sets only bit 2, which
`PixelBitMask` reserves:

```python
>>> import warnings
>>> with warnings.catch_warnings():
...     warnings.simplefilter("ignore")
...     stray = PixelBitMask(np.array([1, 4, 0], dtype=np.uint8))
...
>>> stray.flagged()
array([ True, False, False])
>>> np.asarray(stray, dtype=bool)
array([ True,  True, False])

```

*For ignoring undeclared bits*, as `flagged()` does:

- The class is the definition of the mask. A bit it does not name has no meaning
  to select on and `*` in a selection string means any *declared* bit.

- A position may be reserved because other software, or a later version of the
  definition, uses it. Values written under a newer definition and handled as
  raw values, or read without checking the header, should not suddenly have
  every such element flagged. (`CCDData.read` with `mask_bitmask` refuses a
  file whose definitions differ from the class's.)

- The warning tells the user when it happens and `undeclared()` finds the
  elements.

*For counting them*, as `bitfield_to_boolean_mask` does:

- An unknown bit may well mean bad data. Treating the element as good is a
  failure without an error and the class's methods, given raw values, do not
  warn.

- Definitions of other people's data are often incomplete, so undeclared bits
  are common exactly where the user knows least.

- Code moving from `bitfield_to_boolean_mask` expects every set bit to count,
  and the boolean conversion already counts them, so `flagged()` disagrees with
  both.

Possible middle grounds include warning from the class's methods too; counting
undeclared bits in `flagged()` with no selection, but not in explicit
selections; making the boolean conversion follow `flagged()`; or a class
attribute choosing between ignoring, counting and raising.

**2. Which names should a bit be unable to take?** Each bit is an attribute of
its class (`PixelBitMask.SATURATED`, `mask.SATURATED`), so a bit cannot be named
after a `BitMask` attribute or method (`flagged`, `shape`, `array`, ...), and
that is checked when the class is created. Adding a method to `BitMask` in a
later release could therefore collide with a bit someone has already declared.
The options:

- reserve only the class's own names, as now, and treat a new method as a
  breaking change;

- also reserve the public names of `numpy.ndarray` (70 in numpy 2.5, of which
  only `T` is upper case), at the cost of a rule tied to numpy;

- also reserve the array attributes of the Array API standard (`dtype`,
  `device`, `mT`, `ndim`, `shape`, `size`, `T`, `to_device`), which are
  library-neutral but few;

- recommend upper-case bit names by convention, which avoids almost every
  collision without a rule.

**3. Should `NDDataArray` and `CCDData` give an empty mask its array?** A
`BitMask` instance made without values has no array (`mask.array` is None) until
one is set. At present, giving one as the mask of `NDDataArray` or `CCDData`
raises; an empty mask of the right size is made with `shape`:

```python
>>> CCDData(data, unit="adu", mask=PixelBitMask())
Traceback (most recent call last):
    ...
ValueError: The PixelBitMask given as the mask has no array.
>>> ccd = CCDData(data, unit="adu", mask=PixelBitMask(shape=data.shape))
>>> ccd.mask.array
array([[0, 0, 0],
       [0, 0, 0]], dtype=uint8)

```

The alternative is for the mask setter to give such an instance a zero array of
the data's shape, of the class's smallest unsigned type, so that
`mask=PixelBitMask()` is enough.

*For giving it an array*:

- The data already fix the shape, so asking for it again is repetition, and the
  mask cannot have any other shape.

- It reads as "a mask of this class, with nothing flagged yet", which is what
  pipelines usually start from before setting bits on `ccd.mask`.

*For raising, as now*:

- The setter would change the caller's object, giving it an array, or would
  store a new instance, so that `ccd.mask is mask` is no longer true.

- An instance with no array may be a mistake, such as values that were never
  loaded. A zero array would treat every element as unflagged, with no error.

- The integer type would be chosen without being asked for: a signed type, which
  `shape` allows with `signed=True`, could not be requested this way.

- `PixelBitMask(shape=data.shape)` is already short and says exactly what is
  made, and the base `NDData`, which does not check the mask, would still behave
  differently.

A possible middle ground is to accept the class itself, `mask=PixelBitMask`, as
the request for an empty mask of the data's shape. That changes no caller's
object and cannot be confused with forgotten values, but it is a second way to
say what `shape` already says.

**4. Should `BitMask` itself, or a class with no bits, have instances?**
`BitMask` is not an abstract base class: it is a class that declares no bits,
and it can be instantiated like any subclass. A subclass may also declare no
bits. In an instance of such a class every set bit is undeclared, so the
instance warns when given values, `flagged()` is never true, and the conversion
to booleans is true wherever a bit is set. Its header records no definitions, so
the class cannot check its own header, and a mask written with it cannot be read
back with `mask_bitmask`:

```python
>>> with warnings.catch_warnings():
...     warnings.simplefilter("ignore")
...     unknown = BitMask(np.array([0, 1, 4], dtype=np.uint8))
...
>>> unknown.flagged()
array([False, False, False])
>>> np.asarray(unknown, dtype=bool)
array([False,  True,  True])
>>> class StageBitMask(BitMask):
...     prefix = "STAGE"
...     bits = []
...
>>> StageBitMask.validate_header(StageBitMask.to_header())
Traceback (most recent call last):
    ...
astropy.nddata.bitmask.BitMaskError: Header records no bit definitions with the prefix STAGE, ...

```

A class with no bits is useful as a class: it can hold the `prefix`, methods and
documentation shared by a family of masks, each of which declares its own bits.
The question is whether its instances are useful too.

*For allowing instances*:

- A placeholder class, for an instrument or a stage that has no flags yet, lets
  code always receive a `BitMask` mask, with nothing flagged, and gain bits
  later.

- `BitMask(values)` is the only way to keep an integer mask whose definitions
  are unknown on `NDDataArray` or `CCDData`, which convert plain integers to
  booleans; the boolean conversion still masks every set bit, and `undeclared()`
  finds them.

- Generic code, such as `mask_or` and the support in other packages, should
  treat a class with no bits as one more class, with no special case.

*For refusing them*:

- An instance with values carries bits that no name describes, which is what the
  class exists to prevent, and `flagged()` reporting nothing flagged where the
  boolean conversion reports bits is a silent trap.

- Two unrelated masks held as `BitMask` count as the same class, so `mask_or`
  combines their bits as if they meant the same thing.

- A placeholder cannot be written to FITS and read back, as shown above.

The options include allowing instances of every class, as now; refusing
instances of `BitMask` itself but not of a subclass with no bits; refusing
instances of any class with no bits; and, if placeholders are kept, letting a
class with no bits accept a header that records only its fingerprint.

### Future work: the Array API

A `BitMask` holds a `numpy` array, and `array_api_compat` does not treat an
instance as an array. This APE integrates `BitMask` with `NDData` as `NDData` is
today, and takes no position on Array API support. The questions it leaves for
later include whether a `BitMask` mask stays a `numpy` array on the host
whatever the namespace of the data, whether the class should hold an array of
any namespace and implement its operations through that namespace, and how code
written against the Array API should reach the integers (`mask.array`) or the
booleans. `ccdproc`, which is moving to the Array API, is the first package
where this matters (see [Effects on packages that use
`NDData`](#effects-on-packages-that-use-nddata)).

## Branches and pull requests

- The implementation: the `bitmask` branch of
  [kbwestfall/astropy](https://github.com/kbwestfall/astropy/tree/bitmask), to
  be opened as a draft pull request: <link>.

- The stand-alone package, with its documentation and migration guide:
  [kbwestfall/bitmask](https://github.com/kbwestfall/bitmask).

## Implementation

The draft pull request contains all of it:

1. `astropy/nddata/bitmask.py` gains `BitMask` and its classes. The current
   functions and classes stay in the module, unchanged except for their
   deprecation.

2. `astropy/nddata/tests/test_bitmask.py` gains the tests of the new classes;
   Astropy's existing tests of the deprecated interface stay, as the file's last
   block, until the interface is removed.

3. `NDDataArray`'s mask setter, `NDArithmeticMixin`'s default `handle_mask`,
   `CCDData`'s FITS reader and writer, and the one place in `nduncertainty.py`
   that reshapes the mask (uncertainty propagation for `min` and `max` along an
   axis) accept a `BitMask`. Every other conversion of a mask in
   `astropy.nddata` was audited and works unchanged.

4. The deprecations, with the existing tests of `flags` and `FlagCollection`
   ignoring the warnings, and new tests for `BitMask` masks through slicing,
   arithmetic, `np.ma` and a FITS round trip.

5. Documentation: `docs/nddata/bitmask.rst` now describes `BitMask` and how to
   migrate from the deprecated functions, whose documentation stays at the end
   of the page, in a section marked deprecated; `docs/nddata/ccddata.rst` gains
   an example of a `BitMask` mask.

Removing the deprecated interface, after the deprecation period, is a separate
pull request.  The author can carry out every step and help maintain `BitMask`
in `astropy.nddata`.

## Backward compatibility

### Deprecations

Each of these issues an `AstropyDeprecationWarning` from the release that
includes this APE's implementation (9.0 at the earliest), and is removed in the
first major release at least a year later, as APE 2 requires:

| Deprecated | Replacement |
|---|---|
| `bitfield_to_boolean_mask` | `BitMask.flagged` |
| `interpret_bit_flags` | A selection string, given as `flag`; `BitMask.parse` returns the `BitSelector` it describes |
| `BitFlagNameMap` (defining a subclass, or adding to one with `+`) and `extend_bit_flag_map` | A `BitMask` subclass; `BitMask.from_flag_name_map` and `BitMask.to_flag_name_map` convert between the two |
| `NDDataArray(flags=...)`, `CCDData(flags=...)`, reading or setting `.flags` | A `BitMask` instance as the mask |
| `FlagCollection` | A `BitMask` instance as the mask |
| The `hdu_flags` argument of `CCDData.read`, `CCDData.write` and `CCDData.to_hdu` | A `BitMask` mask, written with its definitions |

`InvalidBitFlag`, raised by the deprecated functions, is removed with them.

### Migrating from the deprecated interface

**Declaring the flags.** A `BitFlagNameMap` declares each flag by its value, a
power of 2; a `BitMask` declares each bit by its position, so the flag `2**k`
is the bit at position `k`. An existing map converts directly, and
`to_flag_name_map` goes the other way for code that still needs a map:

```python
>>> from astropy.utils.exceptions import AstropyDeprecationWarning
>>> from astropy.nddata.bitmask import BitFlagNameMap, bitfield_to_boolean_mask
>>> with warnings.catch_warnings():
...     warnings.simplefilter("ignore", AstropyDeprecationWarning)
...     class ImageDQ(BitFlagNameMap):
...         NODATA = 1, "Pixel has no data"
...         SATURATED = 2, "Pixel is saturated"
...         COSMICRAY = 8, "Pixel is affected by a cosmic ray"
...
>>> ImageBitMask = BitMask.from_flag_name_map(ImageDQ, name="ImageBitMask", prefix="IMG")
>>> list(ImageBitMask.bits.values())
[BitDef('NODATA', 0, 'Pixel has no data'), BitDef('SATURATED', 1, 'Pixel is saturated'), BitDef('COSMICRAY', 3, 'Pixel is affected by a cosmic ray')]

```

**Creating boolean masks.** `bitfield_to_boolean_mask` is true where a bit is
set that is not ignored; `flagged` is true where the selection is met. So the
flags to ignore become bits removed from `*` with `-`, and a leading `~` (or
`flip_bits=True`), which tests only the flags given, becomes a plain
selection:

```python
>>> raw = np.array([0, 1, 2, 3, 8, 10])
>>> with warnings.catch_warnings():
...     warnings.simplefilter("ignore", AstropyDeprecationWarning)
...     ignored = bitfield_to_boolean_mask(
...         raw, ignore_flags="NODATA", flag_name_map=ImageDQ
...     )
...     only = bitfield_to_boolean_mask(
...         raw, ignore_flags="~(SATURATED+COSMICRAY)", flag_name_map=ImageDQ
...     )
...
>>> np.array_equal(ignored, ImageBitMask.flagged(raw, flag="* - NODATA"))
True
>>> np.array_equal(only, ImageBitMask.flagged(raw, flag="SATURATED | COSMICRAY"))
True

```

The other arguments map as follows, with `B` the mask class:

| Deprecated | Replacement |
|---|---|
| `ignore_flags="A,B"`, `"A+B"` or `"A\|B"`, with `flag_name_map` | `flag="* - (A \| B)"` |
| `ignore_flags="~(A+B)"`, or `flip_bits=True` | `flag="A \| B"` |
| `ignore_flags` as integers (`24`, `[8, 16]`, `"8,16"`) | `flag=B.any_of().without(B.from_value(24))`, since strings hold only names |
| `ignore_flags=0` (the default) | `flag=None` (the default): any declared bit |
| `ignore_flags=None`, `"None"` or `"INDEF"` | Nothing is flagged: `np.zeros(shape, dtype=bool)` |
| `good_mask_value=True` | `invert=True` |
| `dtype=np.uint8` | `.astype(np.uint8)` on the result |
| `interpret_bit_flags("A,B", flag_name_map=...)` | The string `"A \| B"`, given as `flag`; `int(B.parse("A \| B"))` for the integer |

**Replacing `flags`.** Code that keeps a boolean mask and the reasons in
`flags`, or in a `FlagCollection` of one array per reason, keeps both in one
`BitMask` mask instead, with one bit per reason. The boolean comes from
`flagged`:

```python
>>> dq = np.array([[1, 0, 0], [0, 0, 8]], dtype=np.uint8)
>>> ccd = CCDData(data, unit="adu", mask=ImageBitMask(dq))
>>> ccd.mask.flagged(flag="COSMICRAY")
array([[False, False, False],
       [False, False,  True]])

```

where the deprecated form was `CCDData(data, unit="adu", mask=dq != 0,
flags=dq)`. `CCDData.write` then records the definitions with the mask, in
place of a separate extension written with `hdu_flags`, and `CCDData.read`
with `mask_bitmask` reads it back. A file written with `hdu_flags` can still
be read during the deprecation period, and its flags wrapped as a `BitMask`
of the matching class.

**Differences to watch for.**

- `bitfield_to_boolean_mask` counts every set bit, while `flagged` tests only
  the bits the class declares (open question 1). Declare every bit the data
  use; `undeclared()` finds elements with any other bit set.
- Names in a selection string are case-sensitive, where a `BitFlagNameMap`
  ignores case, and the strings refuse integers, `~`, `,` and `+`.
- Code that indexes with the mask (`data[ccd.mask]`) must say
  `ccd.mask.flagged()` once the mask is a `BitMask` (see [Changes in
  behavior](#changes-in-behavior)).

The stand-alone package's documentation rewrites every example of the current
`astropy.nddata.bitmask` documentation in this way.

### Changes in behavior

Apart from the deprecation warnings, no existing code changes behavior unless it
receives a `BitMask`: boolean masks, plain integer masks and masks of any other
type are treated as they are today, by the new default `handle_mask` included.
Code that receives a `BitMask` mask, from a user or from a file read with
`mask_bitmask`, meets these differences:

- **The mask of `NDDataArray` and `CCDData` is no longer always a boolean
  array.**

- **Indexing with it raises.** `data[ccd.mask]` and `data[~ccd.mask]` raise
  `BitMaskError`; the code must say `ccd.mask.flagged()`, or
  `np.asarray(ccd.mask, dtype=bool)`. This failure is loud.

- **`&` and `^` between two masks of the same class work on the bits.** A pixel
  flagged `SATURATED` in one mask and `COSMICRAY` in the other has no bits in
  `mask1 & mask2`, so code written for boolean masks ("masked in both") silently
  gets a different answer. With a boolean mask on either side, the operators
  raise.

- **Conversions to booleans count every bit.**
  `np.ma.array(data, mask=ccd.mask)` and `np.asarray(ccd.mask, dtype=bool)` mask
  wherever any bit is set, including undeclared bits, which `flagged()` leaves
  out (open question 1).

- **Conversions to an integer type give the bit values**, not 0 and 1.

- **Array methods a mask lacks** (`astype`, `reshape`) raise `AttributeError`.

- **Arithmetic keeps the bits** of two masks of the same class under the default
  `handle_mask`. Code that passes `handle_mask=np.logical_or` explicitly still
  gets booleans.

- **`CCDData.write` writes the integers** of a `BitMask` mask, with header
  cards, rather than 0 and 1. Reading the file without `mask_bitmask` gives the
  same boolean mask as before.

### Effects on packages that use `NDData`

Three packages that build on `NDData` were checked against the implementation:
every line of `ccdproc` and `specutils` that handles a mask was read, and the
paths a `BitMask` could reach were run. Each package has its own mask handling,
so none of them meets a `BitMask` mask until a user gives it one, and each would
need changes to support one. Only the deprecations affect them without a
`BitMask` in sight.

**`ccdproc`** converts every mask to booleans with an explicit type, so most of
it works, treating any set bit as masked. Four functions raise `TypeError`
because the Array API check does not recognize a `BitMask` (`ccd_process` with
`bad_pixel_mask`, `wcs_project`, `cosmicray_lacosmic`, and the deprecated
`rebin`), and `sigma_func` raises `BitMaskError` on a conversion without a type.
The deprecations affect it directly: its tests turn warnings into errors,
`combine` reads `ccd.flags`, one test sets `flags`, and `ccdproc` exports a
wrapper of `bitfield_to_boolean_mask`. To support a `BitMask`, and to meet the
deprecations, `ccdproc` would:

- give the conversion in `sigma_func` a type;

- convert a mask with a type before its Array API helpers see it, in
  `wcs_project` and `cosmicray_lacosmic`, and accept a `BitMask` as
  `ccd_process`'s `bad_pixel_mask`;

- copy the image with its own helper in the deprecated `rebin`, as its other
  functions do;

- decide whether its mask setter keeps a `BitMask`, at least for `numpy` data,
  rather than reducing every mask to "any bit set";

- replace its uses of `flags` and `bitfield_to_boolean_mask` within the
  deprecation period.

**`specutils`**: the `Spectrum` mask setter converts without a type, so it
raises on a `BitMask`. Past the setter, nine analysis functions select
`flux[~mask]`, `collapse` compares the mask with 0,
`SpectrumCollection.from_spectra` builds an array from a list of masks, and the
three writers store the mask directly; each would raise. `excise_regions` and
the `move_spectral_axis` argument of `Spectrum` work, but return plain integers
through `np.delete` and `np.swapaxes`.  The `flux[~mask]` selections are already
wrong today for a plain integer mask, which `specutils`' own JWST and `wcs1d`
readers create: `~` is then a bitwise NOT, and its result indexes the flux,
which selects the wrong pixels or raises `IndexError`. That has been reported
separately (<link>).
`specutils` would:

- keep a `BitMask` in the `Spectrum` mask setter, or convert it with
  `np.asarray(value, dtype=bool)`, and check `SpectrumCollection`'s mask the
  same way;

- select with `~np.asarray(mask, dtype=bool)`, or `~mask.flagged()`, rather than
  `~mask`, at the nine analysis sites, which also fixes the integer-mask bug;

- replace `mask != 0` in `collapse`, and give `from_spectra`'s `np.array` a
  type;

- rewrap the results of `np.delete` and `np.swapaxes` as `type(mask)(...)`;

- write `mask.array` with `type(mask).to_header()`, or a boolean, in the three
  writers.

**`ndcube`** stores a `BitMask` unchanged, through slicing, arithmetic with
scalars and `to_nddata`; `NDCube.rebin` raises `AttributeError`, since a mask
has no `reshape`. It would convert the mask with a type before reshaping it in
`rebin`, or combine a `BitMask`'s bits within each bin.

## Alternatives

- **Extend `BitFlagNameMap`.** Adding writing operations, explicit positions,
  FITS headers and an instance holding the values to the existing map would keep
  its name, but its declaration by value, its case-insensitive names and its
  string syntax would all have to change or coexist with the new forms. The
  result would be a new class under an old name.

- **Two classes: a definition and a separate array class**, as PypeIt's
  `BitMask` and `BitMaskArray` are, or a class generated for each definition
  (`PixelBitMask.Array`). This keeps each class simpler, but gives users a
  second class to declare or import, and the array class still needs every
  method of the definition.

- **Bits in a namespace** (`mask.bit.SATURATED`) rather than as attributes. This
  removes the reserved-name question (open question 2), at the cost of a longer
  spelling for the most common operation.

- **A mask that `numpy` sees as booleans.** An earlier version of this design
  returned the boolean `flagged()` from every conversion without a type, so that
  `data[mask]` worked, and kept the bits only for `|`. It was implemented and
  rejected: some operators acting on bits and others on booleans proved hard to
  predict, and `&` and `^` gave answers that differed from integer arithmetic.

- **Fix only the edge cases** of the current functions, and leave `NDData` as it
  is. This leaves the problems described above.

- **Keep `bitmask` as a separate package**, for example an affiliated package.
  This remains viable, and the package will continue to exist for current
  Astropy releases whatever the outcome of this APE. But it cannot change
  `NDData`, which converts its masks to booleans and so loses the bits, and it
  leaves Astropy with two ways to define bit masks.

## Decision rationale

<To be filled in when the status changes, as laid out in APE 1.>
