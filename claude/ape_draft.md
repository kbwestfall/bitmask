<!--
Drafting notes, to remove before submission:
- Convert to reStructuredText as APE<n>.rst, from astropy-APEs/APEtemplate.rst.
- Fill in the draft pull request, and its number in the changelog fragments.
- Confirm the release numbers in "Backward compatibility" once the target release is known.
- Before submitting: post to astropy-dev; survey who uses the APIs being deprecated; report
  the specutils integer-mask bug and link it below (D56).
- The examples run as a doctest against the astropy branch:
  python -m doctest -o ELLIPSIS -o NORMALIZE_WHITESPACE claude/ape_draft.md
-->

# Named bit masks for `astropy.nddata`

author: Kyle Westfall

date-created: 2026 December 18 <replace with the submission date>

date-last-revised: 2026 December 18

date-accepted: <to be filled in>

type: Standard Track

status: Discussion

## Abstract

This APE proposes a `BitMask` class for `astropy.nddata`, for integer masks whose bits have
names. A subclass of `BitMask` declares what each bit means; the class tests, sets and
selects bits by name, and records its definitions in a FITS header so that a stored mask can
be checked against them when it is read back. An instance holds an integer array and can be
the `mask` of an `NDData` object, so that the reason each pixel is masked survives slicing,
arithmetic and a round trip through a FITS file.

`BitMask` replaces the bit-mask utilities of `astropy.nddata.bitmask`
(`bitfield_to_boolean_mask`, `interpret_bit_flags`, `BitFlagNameMap` and
`extend_bit_flag_map`), and the `flags` attribute of `NDDataArray` and `CCDData`, with
`FlagCollection` and the `hdu_flags` argument of `CCDData`'s FITS methods. All of these are
deprecated, and removed after the period APE 2 requires.

## Detailed description

### The problem

Most astronomical data pipelines track *why* a pixel is bad, not only *whether* it is: a
saturated pixel, a cosmic ray and a pixel with no data are treated differently downstream. The
usual representation is an integer array in which each bit is one condition. Astropy supports
this only partly.

**`astropy.nddata.bitmask` covers only reading.** `BitFlagNameMap` translates names into
flag values, and `bitfield_to_boolean_mask` turns an integer array into a boolean mask by
ignoring some of the flags. There is no way to set or clear a bit by name, to list the bits
set in a value, to choose an integer type that holds every flag, or to record the definitions
with the data. A map is not attached to any array, and nothing checks that the array was
written under the same definitions. Flags are declared by value (`SATURATED = 8`), so a map's
positions are implicit, and its string syntax gives `~` a meaning ("only these flags") that
differs from Python's.

**`NDData` keeps a mask as booleans.** `NDDataArray` and `CCDData` convert any mask to a
boolean array when it is set, so the bits are lost as soon as an integer mask is attached to
the data. The base `NDData` stores any object, but its arithmetic combines masks with
`numpy.logical_or`, which also gives a boolean. `CCDData.write` writes the mask as 0 and 1.

**The `flags` attribute duplicates the mask without its meaning.** `NDDataArray` and
`CCDData` accept a separate `flags` array, or a `FlagCollection` of named arrays, beside the
mask. Arithmetic, slicing and the rest of `NDData` ignore it, `CCDData.write` stores it as
an extra image extension, one per flag for a `FlagCollection`, and nothing records what its
values mean.

So pipelines write their own bit-mask classes. `BitMask` is one of them, generalized: it was
written for the MaNGA Data Analysis Pipeline (`mangadap/util/bitmask.py`), extended in
PypeIt (`pypeit/core/bitmask.py` and `pypeit/images/bitmaskarray.py`), and has been rewritten
for this APE in a stand-alone package, [`bitmask`](https://github.com/kbwestfall/bitmask),
which follows astropy's conventions and can be copied into `astropy/nddata/bitmask.py`
unchanged.

### Usage

**Declaring a mask.** A subclass declares each bit with its name, its position and a
description:

```python
>>> import numpy as np
>>> from astropy.nddata import BitDef, BitMask
>>> class PixelBitMask(BitMask):
...     prefix = "PIXBIT"
...     bits = [
...         BitDef("NODATA", 0, "Pixel has no data"),
...         BitDef("SATURATED", 1, "Pixel is saturated"),
...         BitDef("COSMICRAY", 2, "Pixel is affected by a cosmic ray"),
...     ]
...
>>> PixelBitMask.bit("SATURATED")
1
>>> PixelBitMask.minimum_dtype()
<class 'numpy.uint8'>

```

Positions are explicit, so each line records one bit of the data model whatever the order of
the list, and positions no bit declares are reserved. The definition is checked when the
class is created (names, positions, the 64-bit limit and the FITS keyword prefix) and cannot
be changed afterward. A bit that is no longer used is retired with `retired=True`: it keeps
its position, still counts when reading, and can no longer be set. `PixelBitMask.info()`
prints the bit table, and `info(format="table")` returns it as a `Table`.

**Working on raw values.** Called on the class, the methods take integer values and return
new ones:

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

**Selecting bits.** A bit attribute of the class is a `BitSelector`, and selectors combine:

```python
>>> B = PixelBitMask
>>> B.SATURATED | B.COSMICRAY
<PixelBitMask.SATURATED|COSMICRAY: 0b110>
>>> B.flagged(value, flag=B.any_of(B.SATURATED).none_of(B.NODATA))
array([False,  True,  True,  True])

```

The same selections can be written as strings, for example in a configuration file, and
`str(selector)` writes a string that reads back into an equal selector:

```python
>>> B.parse("(SATURATED | COSMICRAY) &! NODATA")
<PixelBitMask.SATURATED|COSMICRAY: 0b110, none of NODATA: 0b1>
>>> B.parse("SATURATED & COSMICRAY") == B.all_of(B.SATURATED, B.COSMICRAY)
True

```

**A mask instance.** An instance holds an integer array, `mask.array`, and reads and sets
bits by name:

```python
>>> mask = PixelBitMask(shape=(2, 3))
>>> mask.COSMICRAY[0, 0] = True
>>> mask.turn_on("SATURATED", select=(1, 2))
>>> mask.array
array([[4, 0, 0],
       [0, 0, 2]], dtype=uint8)
>>> mask
PixelBitMask(shape=(2, 3), dtype=uint8; 2 of 6 flagged; SATURATED: 1, COSMICRAY: 1)
>>> data = np.arange(6.0).reshape(2, 3)
>>> data[mask.flagged()]
array([0., 5.])

```

**In `NDData` and `CCDData`.** An instance is kept as the mask, through slicing and
arithmetic, and `CCDData` writes it to FITS with its definitions and reads it back:

```python
>>> from astropy.nddata import CCDData
>>> ccd = CCDData(data, unit="adu", mask=mask)
>>> other = PixelBitMask(np.array([[1, 0, 0], [0, 0, 4]], dtype=np.uint8))
>>> total = ccd.add(CCDData(data, unit="adu", mask=other))
>>> total.mask.array
array([[5, 0, 0],
       [0, 0, 6]], dtype=uint8)
>>> total[1:].mask
PixelBitMask(shape=(1, 3), dtype=uint8; 1 of 3 flagged; SATURATED: 1, COSMICRAY: 1)
>>> total.write("image.fits", overwrite=True)
>>> restored = CCDData.read("image.fits", mask_bitmask=PixelBitMask)
>>> restored.mask.identical(total.mask)
True

```

The mask extension's header holds one card per bit, plus a fingerprint of the names and
descriptions:

```python
>>> PixelBitMask.to_header()
PIXBIT00= 'NODATA  '           / Pixel has no data
PIXBIT01= 'SATURATED'          / Pixel is saturated
PIXBIT02= 'COSMICRAY'          / Pixel is affected by a cosmic ray
PIXBITH = '63aad72ed2471d4d'   / Fingerprint of the bit definitions

```

`CCDData.read` checks the cards against the class given as `mask_bitmask`, and raises
`BitMaskError` if a bit was inserted, removed or renamed since the file was written, or if
the file records no definitions. A changed description with unchanged names issues a
`BitMaskWarning`. Without `mask_bitmask`, the mask is read as booleans, as it is today.

### Benefits

- **The meaning of a mask travels with it.** A mask instance knows its class, so its bits
  can be read by name wherever it goes, and the class's definitions are written to, and
  checked against, every file it is stored in.
- **Mistakes fail at the line that makes them.** Undeclared names, bits that do not fit the
  integer type, casts that would lose bits, selections that can select nothing, and mixing
  masks of different definitions all raise, where raw integer code would continue with wrong
  values (see [Interface choices](#interface-choices)).
- **Writing as well as reading.** Bits are set, cleared, toggled and consolidated by name, on
  the whole array or on a selection of elements.
- **One mask instead of a mask and flags.** The reasons for masking are in the mask itself,
  so `flags` and `FlagCollection` are no longer needed.
- **Speed.** Selecting any number of bits takes one pass over the array, as
  `bitfield_to_boolean_mask` does. On a 4096 × 4096 `uint8` mask, on one machine, `flagged`
  and `bitfield_to_boolean_mask` take the same time, about 5 ms, for every selection compared.
- **A stand-alone package meanwhile.** The [`bitmask`](https://github.com/kbwestfall/bitmask)
  package works with current astropy releases, and its documentation includes a guide to
  migrating from `astropy.nddata.bitmask`, with every example of the current documentation
  rewritten.

### A mask instance as `NDData.mask`

To `numpy`, a mask instance is its integer array, except where that would be ambiguous or
would lose the bits:

| Expression | Result |
|---|---|
| `a \| b`, `a & b`, `a ^ b`, `~a`, and their in-place forms, with `a` and `b` of the same class | A mask of that class, computed on the bits; `~` flips only the declared bits that can be set |
| Any of these with a mask of another class, a boolean array or raw integers | `BitMaskError` |
| `a == b`, `a != b`, same class | A boolean array, element by element on the values |
| `np.asarray(a, dtype=bool)`, `np.ma.array(data, mask=a)`, `Masked(data, mask=a)` | `True` wherever any bit is set |
| `np.asarray(a, dtype=<integer type>)` | The values, if the type can hold them; otherwise `BitMaskError` |
| `np.asarray(a)` or `data[a]`, with no type | `BitMaskError`, which asks for `a.array` or `a.flagged()` |
| `a[1:]`, `a[index_array]` | A mask of the same class, holding a view |
| `a[i, j]`, `a.sum()`, `np.count_nonzero(a)`, other ufuncs and numpy functions | As for `a.array`; plain results |
| `a.astype(...)`, `a.reshape(...)` | Not defined: say `a.array` or `a.flagged()` |

The bit operators act on bits because that is what they mean for integers, and a mix in which
some operators act on bits and others on a boolean view would be hard to predict. A mask has
no conversion without a type because the two obvious answers, the integers and the booleans,
are both plausible: `data[mask]` with integers is fancy indexing, which raises or, worse,
selects the wrong elements.

The changes to `astropy.nddata`:

- **`NDDataArray` and `CCDData`** keep a `BitMask` instance given as the mask; one with no
  array, or with a shape that differs from the data's, raises `ValueError`. Any other mask is
  converted to booleans, as it is today, so a plain integer array still becomes a boolean.
  The base `NDData` is unchanged: it already stores any object.
- **Arithmetic.** The default `handle_mask` of `add`, `subtract`, `multiply` and `divide`
  becomes `astropy.nddata.mask_or`, a function that combines two masks of the same
  `BitMask` subclass bit by bit, two masks of different classes as booleans with a
  `BitMaskWarning` that the bits were dropped, and every other pair with `numpy.logical_or`.
  An explicit `handle_mask` is done as requested: `numpy.logical_or` gives a boolean even
  for two masks of the same class, and `numpy.bitwise_or` with a `BitMask` and a boolean
  raises. Operations that collapse an axis (`sum`, `mean`, `min`, `max`) give a boolean mask,
  as they do today.
- **`CCDData` and FITS.** `CCDData.write` and `to_hdu` write a `BitMask` mask as its integers,
  with `to_header()`'s cards in the mask extension. `CCDData.read` takes a new argument,
  `mask_bitmask`, the class to read the mask as.
- **The deprecations** listed under [Backward compatibility](#backward-compatibility).

New public names in `astropy.nddata`: `BitMask`; `BitDef`, one bit of a declaration;
`BitSelector`, a selection of bits; `BitPlane`, the view of one bit of an instance returned
by `mask.SATURATED`; `BitMaskMeta`, the metaclass that checks declarations; `mask_or`; and
the exceptions `BitMaskError` (invalid flags, values or headers), `BitMaskCodingError` (an
invalid declaration, a subclass of `BitMaskError`) and the warning `BitMaskWarning`.

### Interface choices

These choices are deliberate, and each prevents a mistake that is easy to make with raw
integer masks:

- **Bits are named, never compared by value.** A value equals a bit's value only when no
  other bit is set, so `value == SATURATED` misses every element with a second flag. A
  selector is therefore not an integer, and comparing one with values raises.
- **Not testing a bit differs from rejecting the elements that have it.** `without` removes a
  bit from those tested; `none_of` rejects every element that has it, whatever else is set.
- **`flagged(flag, invert=True)` is not `~mask`.** The first is where the selection is not
  met; the second is a new mask with each declared bit flipped.
- **A selection that selects nothing is an error**, in strings and methods alike, since it is
  almost never what was meant.
- **Selection strings have no operator precedence.** `"A | B & C"` reads differently to
  different readers, so it is refused and parentheses are required. `~` is not used in
  strings, since astropy's current syntax gives it a different meaning from Python's.
- **Retired bits are read but never written.** Older files may have them set, so they count
  when testing, but they cannot be set.

### Open questions for the community

**1. How should undeclared bits count?** A bit is undeclared if the class gives no name to
its position: a reserved gap, or a bit beyond the last. At present a mask instance warns,
once, when it is given values with undeclared bits; `flagged()` and the other methods test
only declared bits; and a conversion to booleans, which is what `np.ma.array` and code
written for boolean masks use, is `True` wherever *any* bit is set. So the same values give
different answers depending on how they are read:

```python
>>> import warnings
>>> with warnings.catch_warnings():
...     warnings.simplefilter("ignore")
...     stray = PixelBitMask(np.array([1, 8, 0], dtype=np.uint8))
...
>>> stray.flagged()
array([ True, False, False])
>>> np.asarray(stray, dtype=bool)
array([ True,  True, False])

```

*For ignoring undeclared bits*, as `flagged()` does:
- The class is the definition of the mask. A bit it does not name has no meaning to select
  on, and "any bit" in a selector means any declared bit.
- A position may be reserved because other software, or a later version of the definition,
  uses it. Data written under a newer definition, read with an older class, should not
  suddenly have every such element flagged.
- The warning tells the user when it happens, and `undeclared()` finds the elements.

*For counting them*, as `bitfield_to_boolean_mask` does:
- An unknown bit may well mean bad data. Treating the element as good is a failure without
  an error, and the class's methods, given raw values, do not warn.
- Definitions of other people's data are often incomplete, so undeclared bits are common
  exactly where the user knows least.
- Code moving from `bitfield_to_boolean_mask` expects every set bit to count, and the boolean
  conversion already counts them, so `flagged()` disagrees with both.

Possible middle grounds include warning from the class's methods too; counting undeclared
bits in `flagged()` with no selection, but not in explicit selections; making the boolean
conversion follow `flagged()`; or a class attribute choosing between ignoring, counting and
raising.

**2. Which names should a bit be unable to take?** Each bit is an attribute of its class
(`PixelBitMask.SATURATED`, `mask.SATURATED`), so a bit cannot be named after a `BitMask`
attribute or method (`flagged`, `shape`, `array`, ...), and that is checked when the class is
created. Adding a method to `BitMask` in a later release could therefore collide with a bit
someone has already declared. The options:
- reserve only the class's own names, as now, and treat a new method as a breaking change;
- also reserve the public names of `numpy.ndarray` (70 in numpy 2.5, of which only `T` is
  upper case), at the cost of a rule tied to numpy;
- also reserve the array attributes of the Array API standard (`dtype`, `device`, `mT`,
  `ndim`, `shape`, `size`, `T`, `to_device`), which are library-neutral but few;
- recommend upper-case bit names by convention, which avoids almost every collision without
  a rule.

### Future work: the Array API

A `BitMask` holds a `numpy` array, and `array_api_compat` does not treat an instance as an
array. This APE integrates `BitMask` with `NDData` as `NDData` is today, and takes no
position on Array API support. The questions it leaves for later include whether a `BitMask`
mask stays a `numpy` array on the host whatever the namespace of the data, whether the class
should hold an array of any namespace and implement its operations through that namespace,
and how code written against the Array API should reach the integers (`mask.array`) or the
booleans. `ccdproc`, which is moving to the Array API, is the first package where this
matters (see [Effects on packages that use `NDData`](#effects-on-packages-that-use-nddata)).

## Branches and pull requests

- The implementation: the `bitmask` branch of
  [kbwestfall/astropy](https://github.com/kbwestfall/astropy/tree/bitmask), to be opened as
  a draft pull request: <link>.
- The stand-alone package, with its documentation and migration guide:
  [kbwestfall/bitmask](https://github.com/kbwestfall/bitmask).

## Implementation

The draft pull request contains all of it:

1. `astropy/nddata/bitmask.py` gains `BitMask` and its classes. The current functions and
   classes stay in the module, unchanged except for their deprecation.
2. `astropy/nddata/tests/test_bitmask.py` gains the tests of the new classes; astropy's
   existing tests of the deprecated interface stay, as the file's last block, until the
   interface is removed.
3. `NDDataArray`'s mask setter, `NDArithmeticMixin`'s default `handle_mask`, `CCDData`'s FITS
   reader and writer, and the one place in `nduncertainty.py` that reshapes the mask
   (uncertainty propagation for `min` and `max` along an axis) accept a `BitMask`. Every
   other conversion of a mask in `astropy.nddata` was audited and works unchanged.
4. The deprecations, with the existing tests of `flags` and `FlagCollection` ignoring the
   warnings, and new tests for `BitMask` masks through slicing, arithmetic, `np.ma` and a
   FITS round trip.
5. Documentation: `docs/nddata/bitmask.rst` now describes `BitMask` and how to migrate from
   the deprecated functions, whose documentation stays at the end of the page, in a section
   marked deprecated; `docs/nddata/ccddata.rst` gains an example of a `BitMask` mask.

Removing the deprecated interface, after the deprecation period, is a separate pull request.

## Backward compatibility

### Deprecations

Each of these issues an `AstropyDeprecationWarning` from the release that includes this APE's
implementation (9.0 at the earliest), and is removed in the first major release at least a
year later, as APE 2 requires:

| Deprecated | Replacement |
|---|---|
| `bitfield_to_boolean_mask` | `BitMask.flagged` |
| `interpret_bit_flags` | `BitMask.parse`, or a `BitSelector` |
| `BitFlagNameMap` (defining a subclass, or adding to one with `+`) and `extend_bit_flag_map` | A `BitMask` subclass; `BitMask.from_flag_name_map` and `BitMask.to_flag_name_map` convert between the two |
| `NDDataArray(flags=...)`, `CCDData(flags=...)`, reading or setting `.flags` | A `BitMask` instance as the mask |
| `FlagCollection` | A `BitMask` instance as the mask |
| The `hdu_flags` argument of `CCDData.read`, `CCDData.write` and `CCDData.to_hdu` | A `BitMask` mask, written with its definitions |

`InvalidBitFlag`, raised by the deprecated functions, is removed with them.

### Changes in behavior

Apart from the deprecation warnings, no existing code changes behavior unless it receives a
`BitMask`: boolean masks, plain integer masks and masks of any other type are treated as they
are today, by the new default `handle_mask` included. Code that receives a
`BitMask` mask, from a user or from a file read with `mask_bitmask`, meets these differences:

- **The mask of `NDDataArray` and `CCDData` is no longer always a boolean array.**
- **Indexing with it raises.** `data[ccd.mask]` and `data[~ccd.mask]` raise `BitMaskError`;
  the code must say `ccd.mask.flagged()`, or `np.asarray(ccd.mask, dtype=bool)`. This
  failure is loud.
- **`&` and `^` between two masks of the same class work on the bits.** A pixel flagged
  `SATURATED` in one mask and `COSMICRAY` in the other has no bits in `mask1 & mask2`, so
  code written for boolean masks ("masked in both") silently gets a different answer. With a
  boolean mask on either side, the operators raise.
- **Conversions to booleans count every bit.** `np.ma.array(data, mask=ccd.mask)` and
  `np.asarray(ccd.mask, dtype=bool)` mask wherever any bit is set, including retired and
  undeclared bits, which `flagged()` would leave out (open question 1).
- **Conversions to an integer type give the bit values**, not 0 and 1.
- **Array methods a mask lacks** (`astype`, `reshape`) raise `AttributeError`.
- **Arithmetic keeps the bits** of two masks of the same class under the default
  `handle_mask`. Code that passes `handle_mask=np.logical_or` explicitly still gets
  booleans.
- **`CCDData.write` writes the integers** of a `BitMask` mask, with header cards, rather than
  0 and 1. Reading the file without `mask_bitmask` gives the same boolean mask as before.

### Effects on packages that use `NDData`

Three packages that build on `NDData` were checked against the implementation: every line of
`ccdproc` and `specutils` that handles a mask was read, and the paths a `BitMask` could reach
were run. Each package has its own mask handling, so none of them gains a `BitMask` mask
through this APE alone, and none breaks until a user gives it one; each would need changes to
support one.

**`ccdproc`** converts every mask to booleans with an explicit type, so most of it works,
treating any set bit as masked. Four functions raise `TypeError` because the Array API check
does not recognize a `BitMask` (`ccd_process` with `bad_pixel_mask`, `wcs_project`,
`cosmicray_lacosmic`, and the deprecated `rebin`), and `sigma_func` raises `BitMaskError` on
a conversion without a type. The deprecations affect it directly: its tests turn warnings into
errors, `combine` reads `ccd.flags`, one test sets `flags`, and `ccdproc` exports a wrapper of
`bitfield_to_boolean_mask`. These uses need to change during the deprecation period.

**`specutils`**: the `Spectrum` mask setter converts without a type, so it raises on a
`BitMask`. Past the setter, nine analysis functions select `flux[~mask]`, `collapse` compares
the mask with 0, `SpectrumCollection.from_spectra` builds an array from a list of masks, and
the three writers store the mask directly; each would raise. The `flux[~mask]` selections also
fail today for a plain integer mask, which `specutils`' own JWST and `wcs1d` readers create;
that has been reported separately (<link>).

**`ndcube`** stores a `BitMask` unchanged, through slicing, arithmetic with scalars and
`to_nddata`; `NDCube.rebin` raises `AttributeError`, since a mask has no `reshape`.

The changes each package would need are listed in the
[downstream review][downstream].

[downstream]:
    https://github.com/kbwestfall/bitmask/blob/main/claude/bitmask_to_astropy_downstream.md

## Alternatives

- **Extend `BitFlagNameMap`.** Adding writing operations, explicit positions, FITS headers
  and an instance holding the values to the existing map would keep its name, but its
  declaration by value, its case-insensitive names and its string syntax would all have to
  change or coexist with the new forms. The result would be a new class under an old name.
- **Two classes: a definition and a separate array class**, as PypeIt's `BitMask` and
  `BitMaskArray` are, or a class generated for each definition (`PixelBitMask.Array`). This
  keeps each class simpler, but doubles what users declare and import, and the array class
  still needs every method of the definition.
- **Bits in a namespace** (`mask.bit.SATURATED`) rather than as attributes. This removes the
  reserved-name question (open question 2), at the cost of a longer spelling for the most
  common operation.
- **A mask that `numpy` sees as booleans.** An earlier version of this design returned the
  boolean `flagged()` from every conversion without a type, so that `data[mask]` worked, and
  kept the bits only for `|`. It was implemented and rejected: some operators acting on bits
  and others on booleans proved hard to predict, and `&` and `^` gave answers that differed
  from integer arithmetic.
- **Fix only the edge cases** of the current functions, and leave `NDData` as it is. This
  leaves the problems described above.
- **Keep `bitmask` as a separate package**, for example an affiliated package. This remains
  viable, and the package will continue to exist for current astropy releases whatever the
  outcome of this APE. But it cannot change `NDData`, which converts its masks to booleans and
  so loses the bits, and it leaves astropy with two ways to define bit masks.

## Decision rationale

<To be filled in when the status changes, as laid out in APE 1.>
