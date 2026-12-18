# `bitmask` versus `astropy.nddata`: defining and using bit masks

**Purpose.** This compares the `BitMask` class of this package, and its instances, with the way
`astropy.nddata` defines and uses bit masks, so that the strengths and weaknesses of each
approach can be weighed. It sets out pros and cons and does not make a recommendation.

It was first written for the design extracted from `dc3`, and was rewritten in Phase 4 of
[`bitmask_to_astropy_plan.md`](bitmask_to_astropy_plan.md) for the design that came out of
Phases 1 to 3: bits declared as `BitDef` objects with explicit positions, selectors, mask
instances with bit operators, retired and undeclared bits. The first version is in the git
history.

**Compared against:**

- the `astropy.nddata.bitmask` module and its documentation, `docs/nddata/bitmask.rst`:
  - `BitFlagNameMap` and `extend_bit_flag_map`, which map names to flag values;
  - `interpret_bit_flags`, which turns a list of flags into a single integer;
  - `bitfield_to_boolean_mask`, which turns an integer array into a boolean mask;
- how `NDData` and `CCDData` hold masks and flags and write them to FITS, from
  `docs/nddata/ccddata.rst`, `nddata/ccddata.py` and `nddata/compat.py`.

The astropy side is astropy as released. `bitmask` also carries a deprecated copy of
astropy's functions, and converters to and from `BitFlagNameMap` (see the migration guide in
`README.md`), but this document doesn't use them.

**Versions.** Python 3.13.18, numpy 2.5.5, astropy 8.0.3, and `bitmask` as of Phase 4 (on
top of commit `be81952`). The `astropy` checkout at `~/Work/packages/astropy` is 9.0.0.dev,
but its `bitmask.py` differs from 8.0.3 only in docstring typos.

**Reproducing it.**

- The `>>>` examples run as doctests, from the top of the repository:
  `uv run pytest --doctest-glob=bitmask_vs_nddata.md claude/bitmask_vs_nddata.md`.
- The longer results come from the scripts in [`bitmask_vs_nddata/`](bitmask_vs_nddata/). Each
  section names the script for its results. Run them from the top of the repository with
  `uv run python claude/bitmask_vs_nddata/<script>.py`.

---

## 0. The example mask, declared both ways

`ImageBitMask`, declared in [`masks.py`](bitmask_vs_nddata/masks.py), holds seven bad-pixel
flags for a CCD image. In astropy, the equivalent is a `BitFlagNameMap` subclass, here called
`ImageDQ`, also in `masks.py`. `BitMask` gives each flag its *position*; astropy gives it its
*value*, a power of two.

```python
>>> import numpy as np
>>> from bitmask import BitDef, BitMask
>>> from astropy.nddata.bitmask import BitFlagNameMap, bitfield_to_boolean_mask
>>> class ImageBitMask(BitMask):
...     prefix = 'MASK'
...     bits = [
...         BitDef('NODATA', 0, 'Pixel has no data'),
...         BitDef('BPM', 1, 'Pixel marked as bad by instrument team'),
...         BitDef('MINCOUNTS', 2, 'Pixel below instrument minimum value'),
...         BitDef('SATURATED', 3, 'Pixel is saturated'),
...         BitDef('COSMICRAY', 4, 'Pixel is affected by a cosmic ray'),
...         BitDef('NOTFINITE', 5, 'Pixel value is not finite'),
...         BitDef('USER', 6, 'Pixel masked by user'),
...     ]
>>> class ImageDQ(BitFlagNameMap):
...     NODATA = 1, 'Pixel has no data'
...     BPM = 2, 'Pixel marked as bad by instrument team'
...     MINCOUNTS = 4, 'Pixel below instrument minimum value'
...     SATURATED = 8, 'Pixel is saturated'
...     COSMICRAY = 16, 'Pixel is affected by a cosmic ray'
...     NOTFINITE = 32, 'Pixel value is not finite'
...     USER = 64, 'Pixel masked by user'

```

The examples use a fixed 4×4 mask, built with `turn_on` by `example_mask()` in `masks.py`:

- **Row 0:** no flags.
- **Row 1:** `NODATA`, `BPM` and `MINCOUNTS`, one per pixel, then a pixel with none.
- **Row 2:** `SATURATED`, `COSMICRAY` and `NOTFINITE`, one per pixel, then a pixel with none.
- **Row 3:** four pixels:
  - `USER` alone;
  - `SATURATED` and `COSMICRAY`;
  - `BPM` and `USER`;
  - every flag.

```python
>>> m = np.array(
...     [[0, 0, 0, 0], [1, 2, 4, 0], [8, 16, 32, 0], [64, 24, 66, 127]], dtype=np.uint8
... )

```

---

## 1. Scope and design

**`bitmask`.** A `BitMask` subclass is the definition of the mask. Called on the class, its
methods work on raw integer values:
- names, positions and descriptions;
- testing, setting, clearing and toggling bits;
- listing the bits set in a value;
- choosing the integer type;
- writing and checking FITS header cards.

An instance holds an integer array and reads and sets its bits by name, with the same methods.
The bit operators `|`, `&`, `^` and `~` work on the bits of two masks of the same class and
return a mask; every other numpy function sees the integers.

**`astropy.nddata.bitmask`.** It is a set of conversion utilities. `BitFlagNameMap` translates
names into flag values. `bitfield_to_boolean_mask` performs one operation:

```
boolean_mask = (bitfield & ~ignore_mask) != 0
```

It has options to invert either the ignore mask or the result. The module doesn't set bits,
pair a mask with its definition, or record the definition in a file. The `NDData` classes hold
masks and flags (§8 and §9) but never use a `BitFlagNameMap`.

| | Pros | Cons |
|---|---|---|
| `bitmask` | The definition and its operations live in one place, and so do the checks (§2, §7). A mask instance carries its definition with its values. | There's more interface to learn and maintain. `NDData` accepts an instance but doesn't yet know what it is (§8). |
| `astropy` | Its interface is small and stays general: it works on any integer array, whoever defined the bits. | It covers only the read side. Setting bits, keeping track of the definitions and recording them in files are left to the user. |

---

## 2. Declaring flags

Both now give each flag explicitly, in different units:
- **`bitmask`:** a `BitDef` gives the flag's position, from 0 to 63. A position no bit declares is
  reserved.
- **`astropy`:** a flag's value is given as a power of two.

The `int` of a `bitmask` selector is the flag's value:

```python
>>> ImageBitMask.bit('SATURATED'), int(ImageBitMask.SATURATED)
(3, 8)
>>> int(ImageDQ.SATURATED)
8

```

**Descriptions.**

- **`bitmask`:** a description is required, and `info()` prints a table generated from the
  class, in position order. `info(format='table')` returns it as an `astropy.table.Table`.
- **`astropy`:** the description is the optional second element of the tuple, and is kept as
  the flag's `__doc__`. There's no public way to list a map's flags in order. `dir()` lists
  them alphabetically, mixed in with Python's own attributes.

```python
>>> ImageBitMask.info()
         Bit: NODATA = 0
 Description: Pixel has no data
<BLANKLINE>
         Bit: BPM = 1
...
>>> ImageBitMask.bits['SATURATED']
BitDef('SATURATED', 3, 'Pixel is saturated')
>>> ImageDQ.SATURATED.__doc__
'Pixel is saturated'
>>> [k for k in dir(ImageDQ) if not k.startswith('_')]
['BPM', 'COSMICRAY', 'MINCOUNTS', 'NODATA', 'NOTFINITE', 'SATURATED', 'USER']

```

**What each one checks when a class is declared** (run by
[`edge_cases.py`](bitmask_vs_nddata/edge_cases.py)):

| Declaration | `bitmask` | `astropy` |
|---|---|---|
| A flag above bit 63 | `BitMaskCodingError` | Accepted: `1 << 64` is stored, and dropped without a warning when used |
| A value that isn't a power of two | Can't happen | `InvalidBitFlag` |
| Two names for the same bit | `BitMaskCodingError` | Accepted (an alias) |
| The same name twice in one declaration | `BitMaskCodingError` | The last one wins without a warning (a Python class body) |
| A subclass redefining a name | Allowed: a subclass declares its own list of bits | `AttributeError`, ignoring case |
| A name beginning with `_` | `BitMaskCodingError` | Silently not a flag |
| A bad header prefix | `BitMaskCodingError` | Not applicable: no FITS keywords |

| | Pros | Cons |
|---|---|---|
| `bitmask` | Each position is written where you can see it, so it can be checked against an instrument's data-quality table, including tables with gaps, and reordering the lines changes nothing. Every collision is refused when the class is declared. Descriptions are required, and the table is generated. | Positions, not values: a table given in values (8, 16, …) has to be converted, although `int(ImageBitMask.SATURATED)` gives the value back. |
| `astropy` | Each value is written where you can see it, and matches tables given in values. | Values above bit 63, aliases and repeated names are accepted. There's no ordered listing or generated table. The description is optional. |

---

## 3. Changing a definition over time

**Adding a flag.**
- **`bitmask`:** subclass, listing the base's bits and the new one, at a position of its own.
- **`astropy`:** three ways: subclass, call `extend_bit_flag_map`, or use `+`. With `+`, the
  name of the new class is generated.

```python
>>> class HotImageBitMask(ImageBitMask):
...     bits = [*ImageBitMask.bits.values(), BitDef('HOT', 7, 'Pixel is hot')]
>>> HotImageBitMask.bit('HOT')
7
>>> HotDQ = ImageDQ + [('HOT', 128)]
>>> HotDQ, int(HotDQ.HOT)
(<BitFlagNameMap 'ImageDQ_HOT'>, 128)

```

**Removing a flag.**
- **`bitmask`:** a bit is *retired* with `retired=True`. It keeps its position, so nothing can
  reuse it. When reading, it counts like any other bit, since older files may have it set;
  when writing, it can't be set, so it never reaches a new file.
- **`astropy`:** a new map written without the flag leaves a gap and changes no other value.
  Nothing marks the gap as reserved, and a subclass can't drop a flag it inherited.

```python
>>> class RetiredImageBitMask(ImageBitMask):
...     bits = [
...         BitDef(b.name, b.position, b.description, retired=b.name == 'MINCOUNTS')
...         for b in ImageBitMask.bits.values()
...     ]
>>> RetiredImageBitMask.keys()
['NODATA', 'BPM', 'SATURATED', 'COSMICRAY', 'NOTFINITE', 'USER']
>>> RetiredImageBitMask.flagged(m, flag='MINCOUNTS')[1]
array([False, False,  True, False])
>>> RetiredImageBitMask.turn_on(m, 'MINCOUNTS')
Traceback (most recent call last):
...
bitmask.bitmask.BitMaskError: ...

```

**Recording which version of the definition was used.**
- **`bitmask`:** `fingerprint()` is computed from the names and descriptions, in order. It
  ignores retirement, so that files written before a bit was retired still match. It is
  recorded in the FITS header (§9).
- **`astropy`:** `__version__` is a string you set by hand. It's empty unless you set it, and it
  isn't written anywhere.

```python
>>> ImageBitMask.fingerprint()
'7e0bfe5a87d4db90'
>>> RetiredImageBitMask.fingerprint() == ImageBitMask.fingerprint()
True
>>> ImageDQ.__version__
''

```

**Locking the definition.** Both lock it. astropy's metaclass makes a map read-only;
`BitMaskMeta` refuses to reassign `bits`, `prefix` or a bit attribute, and `bits` is a
read-only mapping.

```python
>>> ImageBitMask.USER = 'Changed'
Traceback (most recent call last):
...
AttributeError: ImageBitMask.USER cannot be reassigned: ...

```

| | Pros | Cons |
|---|---|---|
| `bitmask` | Retirement reserves the position, keeps old files readable and stops new files from using the bit. The fingerprint is computed, not maintained by hand, and it is checked when a file is read (§9). | Extending a mask means listing the base's bits again (`[*Base.bits.values(), ...]`). |
| `astropy` | Explicit values make removing and reordering flags safe. | Nothing marks a removed flag as reserved, so its value can be reused without anyone noticing. `__version__` is maintained by hand, and nothing checks it. |

---

## 4. Looking up names

| | `bitmask` | `astropy` |
|---|---|---|
| Access | `ImageBitMask.SATURATED` gives a selector, whose `int` is the value; `bit('SATURATED')` gives the position. Methods take names, lists of names or selectors. | `ImageDQ.SATURATED` and `ImageDQ['SATURATED']` give the value. |
| Case | Exact match only | Case is ignored: `ImageDQ.saturated` and `ImageDQ['Saturated']` both work |
| Unknown name | `BitMaskError`, listing the valid names; `AttributeError` for an attribute | `AttributeError: Flag 'HOT' not defined` |

```python
>>> int(ImageDQ.saturated), int(ImageDQ['Saturated'])
(8, 8)
>>> ImageBitMask.bit('saturated')
Traceback (most recent call last):
...
bitmask.bitmask.BitMaskError: saturated is not a bit of ImageBitMask.  Valid bits are: ...

```

| | Pros | Cons |
|---|---|---|
| `bitmask` | It's strict: a typo or wrong case fails, and the error lists the valid names. Attribute access gets editor completion. | Names typed into configuration files must match the case exactly. |
| `astropy` | Attribute access gets editor completion. Ignoring case is forgiving for names typed into configuration files. | `ImageDQ.saturated` and `ImageDQ.SATURATED` are the same flag, so the code can spell the same flag inconsistently. |

---

## 5. Selecting flags to make a boolean mask

This is the operation the astropy page is about, and the one both sides support fully. Each
pair below gives the same array. [`selection.py`](bitmask_vs_nddata/selection.py) runs twelve
tasks and checks that each pair agrees.

```python
>>> B = ImageBitMask
>>> B.flagged(m, flag=B.SATURATED | B.COSMICRAY).astype(int)
array([[0, 0, 0, 0],
       [0, 0, 0, 0],
       [1, 1, 0, 0],
       [0, 1, 0, 1]])
>>> bitfield_to_boolean_mask(
...     m, ignore_flags='~(SATURATED,COSMICRAY)', flag_name_map=ImageDQ
... ).astype(int)
array([[0, 0, 0, 0],
       [0, 0, 0, 0],
       [1, 1, 0, 0],
       [0, 1, 0, 1]])
>>> # The same, from a configuration string, or from the number 8 + 16 = 24
>>> np.array_equal(B.flagged(m, flag=B.parse('SATURATED | COSMICRAY')),
...                bitfield_to_boolean_mask(m, ignore_flags='~24'))
True
>>> np.array_equal(B.flagged(m, flag=B.from_value(24)),
...                bitfield_to_boolean_mask(m, ignore_flags=[8, 16], flip_bits=True))
True
>>> # Any flag at all
>>> np.array_equal(B.flagged(m), bitfield_to_boolean_mask(m))
True
>>> # Any flag except USER: USER isn't tested
>>> np.array_equal(
...     B.flagged(m, flag=B.any_of().without(B.USER)),
...     bitfield_to_boolean_mask(m, ignore_flags='USER', flag_name_map=ImageDQ)
... )
True
>>> # SATURATED but not COSMICRAY: pixels with COSMICRAY are rejected; astropy needs two calls
>>> np.array_equal(
...     B.flagged(m, flag=B.any_of(B.SATURATED).none_of(B.COSMICRAY)),
...     bitfield_to_boolean_mask(m, ignore_flags='~SATURATED', flag_name_map=ImageDQ)
...     & ~bitfield_to_boolean_mask(m, ignore_flags='~COSMICRAY', flag_name_map=ImageDQ)
... )
True
>>> # Both SATURATED and COSMICRAY, from a selection string; astropy needs two calls
>>> np.array_equal(
...     B.flagged(m, flag=B.parse('SATURATED & COSMICRAY')),
...     bitfield_to_boolean_mask(m, ignore_flags='~SATURATED', flag_name_map=ImageDQ)
...     & bitfield_to_boolean_mask(m, ignore_flags='~COSMICRAY', flag_name_map=ImageDQ)
... )
True
>>> # Good pixels, True where nothing is flagged
>>> np.array_equal(B.flagged(m, invert=True), bitfield_to_boolean_mask(m, good_mask_value=True))
True
>>> # A 0/1 integer result
>>> bitfield_to_boolean_mask(m, dtype=np.uint8)[3]
array([1, 1, 1, 1], dtype=uint8)

```

**How each side expresses a selection:**

- **`bitmask`:**
  - A selector is a logical expression over a pixel's bits: any of them (`any_of`, by default
    every bit), all of them (`all_of`), or an odd number (`odd_of`), with bits left out
    (`without`) and terms that reject a pixel (`none_of`). Selectors nest, and are built from
    the bit attributes and these methods, from a selection string with `parse` (for example
    `'(* - USER) &! COSMICRAY'`), or from a number with `from_value`.
  - `flagged(..., invert=True)` gives the good pixels.
  - Bits are named, never compared by value: a selector isn't an integer, and comparing one
    with raw values raises `TypeError`.
- **`astropy`:**
  - One parameter, `ignore_flags`. Its meaning is reversed by a `~` written at the start of a
    string or by `flip_bits=True` for an integer or a list, and the two can't be combined. So
    "only `SATURATED`" is written as "ignore everything but `SATURATED`".
  - It accepts several forms: an integer, a list of integers or names, or a string of numbers
    or names joined by `,`, `+` or `|`, optionally in parentheses. It also has
    `good_mask_value` and an output `dtype`.
  - There is no way to reject pixels that have a flag, or to require two flags at once, in
    the same call.
  - A string can't mix names and numbers: `'SATURATED,16'` raises
    `AttributeError: Flag '16' not defined` (from `edge_cases.py`).

| | Pros | Cons |
|---|---|---|
| `bitmask` | Selections read as what they mean, and "not tested" and "rejected" are different words. `none_of` and `all_of` cover common pipeline rules in one call, from code or from a selection string. A selection that selects nothing is an error. | Selection strings have their own syntax, so astropy strings must be rewritten (`'~(A,B)'` is `'A \| B'`, and `'A,B'` is `'* - (A \| B)'`), and numbers go through `from_value`. There's no output `dtype`. |
| `astropy` | A single string such as `'~(SATURATED,COSMICRAY)'` or `'~24'` can come straight from a configuration file or a command line. `good_mask_value` and `dtype` save a step. | "Only these" is written as an inversion of "ignore". `flip_bits` and `~` are two ways to say the same thing, and only one is allowed for each input form. Rejecting pixels, or requiring two flags, takes two calls. |

---

## 6. Setting, clearing and reading bits

`bitmask` provides `turn_on`, `turn_off`, `toggle` and `consolidate`. Called on the class, they
return new values; called on an instance, they change its array in place, at the elements
`select` picks out. A bit attribute of an instance can also be assigned to. astropy provides
none of these: bits are set with ordinary numpy operators on the flag values. With numpy 2's
rules for Python integers (NEP 50), the obvious way to clear a bit fails on an unsigned array,
because `~64` is the Python integer `-65`:

```python
>>> m & ~ImageDQ.USER
Traceback (most recent call last):
...
OverflowError: Python integer -65 out of bounds for uint8
>>> (m & ~np.uint8(ImageDQ.USER))[3]
array([ 0, 24,  2, 63], dtype=uint8)
>>> ImageBitMask.turn_off(m, 'USER')[3]
array([ 0, 24,  2, 63], dtype=uint8)
>>> mask = ImageBitMask(m.copy())
>>> mask.USER[3] = False
>>> mask.array[3]
array([ 0, 24,  2, 63], dtype=uint8)

```

Reading which bits are set in one value works the same way: `bitmask` has `flagged_bits` and
`unpack`, while astropy users have to write the loop themselves.

```python
>>> ImageBitMask.flagged_bits(m[3, 2])
['BPM', 'USER']
>>> [k for k in dir(ImageDQ) if not k.startswith('_') and m[3, 2] & ImageDQ[k]]
['BPM', 'USER']

```

| | Pros | Cons |
|---|---|---|
| `bitmask` | Writing is supported, and named. The bit is built in the array's own type, so it neither overflows nor is dropped (§7). Retired bits can't be set. | There's more to learn than numpy's operators. |
| `astropy` | There's nothing to learn beyond numpy. | It doesn't help with writing masks at all. Writing them by hand runs into numpy's type rules, as shown above. |

---

## 7. Integer types and edge cases

These results are from [`edge_cases.py`](bitmask_vs_nddata/edge_cases.py), which prints every
case with its full message.

| Case | `bitmask` | `astropy` |
|---|---|---|
| Choosing a type | `minimum_dtype()` gives `uint8`, or `int8` with `signed=True` | Not provided |
| Bit 8 tested in a `uint8` array | `BitMaskError`: the bit doesn't fit in the type | `False` everywhere, without a warning: `~ignore_mask` is cast to `uint8` with `casting='unsafe'`, which drops the bit |
| Bit 63 in `int64` and in `uint64` | Correct | Correct |
| A negative value (`int16` −1) | Every bit is reported set | Treated as flagged |
| A value with a bit nobody declared (bit 7) | Not flagged; a mask instance warns with `BitMaskWarning`, and `undeclared()` finds it | Flagged |
| Float values | `BitMaskError` | `TypeError` |
| A Python list of values | Accepted | Accepted |
| The same flag twice | Accepted, without a warning | Accepted, with a warning |

| | Pros | Cons |
|---|---|---|
| `bitmask` | It fails loudly when a bit doesn't fit the array's type, and helps you choose a type. A value with a bit the definition doesn't know about is reported. | An undeclared bit is ignored by the methods after the warning, which a reader expecting "any bit set" may not expect (`README.md`, "Interface choices"). |
| `astropy` | It accepts anything array-like, and "any bit set" means any bit. | A flag wider than the array's type is dropped without a warning, so a selection can quietly match nothing. |

---

## 8. Keeping the mask with its data

**`bitmask`.** A mask instance holds the integer array and knows its definition, so flags read
as attributes:

```python
>>> mask = ImageBitMask(m)
>>> mask.SATURATED[2:]
array([[ True, False, False, False],
       [False,  True, False,  True]])
>>> mask.flagged_bits((3, 1))
['SATURATED', 'COSMICRAY']

```

It isn't an `NDData`, and it doesn't carry an image, an uncertainty or a WCS.

**`astropy`.** There are two attributes for this, and neither knows what the bits mean:

- **`mask`:** whether each pixel is masked.
  - `NDData` keeps whatever it's given, including an integer mask.
  - `CCDData` (through `NDDataArray`) converts it to a boolean array when it's set, so the
    individual bits are lost immediately.
  - Arithmetic combines masks with `np.logical_or` by default, which also turns an integer mask
    into a boolean one. `handle_mask=np.bitwise_or` keeps the bits.
- **`flags`:** an array of any type, or a `FlagCollection`, a `dict` holding one array per flag
  name. It's stored and written, but not used when combining masks.

**A mask instance in `NDData`, as astropy stands.** `NDData` keeps the instance, also through
slicing, and `np.bitwise_or` arithmetic returns a mask of the same class, since the bit
operators work on masks. The default arithmetic and `CCDData` give a boolean array, True
wherever any bit is set:

```python
>>> from astropy.nddata import CCDData, NDDataRef
>>> nd = NDDataRef(np.ones((4, 4)), mask=mask)
>>> nd[2:].mask.flagged_bits((1, 2))
['BPM', 'USER']
>>> empty = NDDataRef(np.ones((4, 4)), mask=ImageBitMask(shape=(4, 4)))
>>> nd.add(empty, handle_mask=np.bitwise_or).mask.array[3]
array([ 64,  24,  66, 127], dtype=uint8)
>>> nd.add(empty).mask.dtype
dtype('bool')
>>> CCDData(np.zeros((4, 4)), unit='adu', mask=mask).mask.dtype
dtype('bool')

```

Phase 5 of the plan changes `CCDData` and the default arithmetic to keep a mask instance.
Until then, `CCDData` can be given the boolean mask, with the integer mask as `flags`:

```python
>>> ccd = CCDData(
...     np.zeros((4, 4)), unit='adu', mask=mask.flagged(), flags=mask.array,
...     meta=ImageBitMask.to_header()
... )
>>> ImageBitMask.flagged_bits(ccd.flags[3, 2])
['BPM', 'USER']

```

| | Pros | Cons |
|---|---|---|
| `bitmask` | Bits are read and set by name on the array, and the definition goes wherever the array goes. `NDData` already keeps an instance through slicing and bitwise arithmetic. | The default arithmetic and `CCDData` reduce it to booleans, until astropy is changed. |
| `astropy` | `mask` works with everything in `NDData`: arithmetic, slicing, `ccdproc` and writing files. `FlagCollection` keeps named planes. | `mask` is a single yes or no for each pixel, and `CCDData` loses the bits as soon as the mask is set. `flags` has no definition attached, and `FlagCollection` takes one whole array per flag. |

---

## 9. Writing to and reading from FITS

[`fits_roundtrip.py`](bitmask_vs_nddata/fits_roundtrip.py) writes the example mask in four ways,
reads each file back, and checks whether the integer mask comes back unchanged and whether
`ImageBitMask.validate_header` accepts the header. It prints the cards `to_header()` writes:

```
MASK00  = 'NODATA  '           / Pixel has no data
MASK01  = 'BPM     '           / Pixel marked as bad by instrument team
MASK02  = 'MINCOUNTS'          / Pixel below instrument minimum value
MASK03  = 'SATURATED'          / Pixel is saturated
MASK04  = 'COSMICRAY'          / Pixel is affected by a cosmic ray
MASK05  = 'NOTFINITE'          / Pixel value is not finite
MASK06  = 'USER    '           / Pixel masked by user
MASKH   = '7e0bfe5a87d4db90'   / Fingerprint of the bit definitions
```

| Approach | HDUs written | Definition cards | Integer mask back | Validates |
|---|---|---|---|---|
| 1. `bitmask` header on a mask HDU | `MASK` (uint8) | 8 | yes | yes |
| 2. `CCDData(mask=m)` | `MASK` (uint8, 0 or 1) | 0 | no: read back as `bool` | no |
| 3. `CCDData(mask=..., flags=m, meta=to_header())` | `MASK`, `FLAGS` (uint8) | 8 | yes | yes |
| 4. `CCDData(flags=FlagCollection)` | 7 HDUs, `FLAGS_NODATA` to `FLAGS_USER` | 0 | yes, but only because the script knows each name's position | no |

What the results show:

- **No `CCDData` approach records what the bits mean.**
  - `CCDData` writes `mask` as 0 or 1 and reads it back as a boolean array.
  - It writes `flags` exactly as they are, but with nothing to say what the bits mean.
  - A `FlagCollection` keeps the names, as extension names, but drops the descriptions and the
    bit positions, and it takes seven times the storage.
- **`bitmask` records the definitions.** `to_header()` writes them as standard 8-character
  keywords, including retired bits and leaving reserved positions out, and `validate_header`
  checks them when the file is read. It raises an error if the names disagree, and warns if
  only the fingerprint does.
- **Approach 3 works with `CCDData` as it is.** It keeps everything, but it relies on the user
  remembering to pass `hdu_flags='FLAGS'` both when writing and when reading.

| | Pros | Cons |
|---|---|---|
| `bitmask` | The file describes itself, and the definitions are checked when it's read. Old files with single-digit keywords still validate. | It writes header cards only. Which HDU holds the mask, and pairing it with the data, are left to the caller. |
| `astropy` | `CCDData.write` and `CCDData.read` handle the whole file: data, mask, uncertainty, flags, WCS and PSF. | The meaning of the bits isn't stored. Integer bits put in `mask` are lost. |

---

## 10. Speed

This is a snapshot from [`timing.py`](bitmask_vs_nddata/timing.py) on one x86_64 Mac, using
the versions above. The mask is a seeded 4096×4096 `uint8` array with values from 0 to 127, and
each time is the best of 7 runs of 5 calls.

| Task | `bitmask` (ms) | `astropy` (ms) | `bitmask` / `astropy` |
|---|---:|---:|---:|
| Any flag set | 4.8 | 4.6 | 1.0 |
| One flag (`SATURATED`) | 4.7 | 4.7 | 1.0 |
| One flag, by attribute | 4.7 | 4.6 | 1.0 |
| Two flags | 4.7 | 4.7 | 1.0 |
| Any flag except `USER` | 4.7 | 4.7 | 1.0 |
| Set `USER` everywhere | 4.1 | 4.2 | 1.0 |

Both now make one pass over the array whatever the number of flags: `flagged` combines the
selected bits into one value first, as `bitfield_to_boolean_mask` does. (In the design as
extracted, `flagged` made one pass per flag and was up to 16 times slower; Phase 1 fixed it.)
A mask instance checks its values for undeclared bits when it's made, which costs about 1 ms
for this array.

| | Pros | Cons |
|---|---|---|
| `bitmask` | It's as fast as astropy, whatever the number of flags. | Making an instance costs an extra pass, for the undeclared-bit check. |
| `astropy` | It takes about the same time however many flags are selected. | Nothing worth noting. |

---

## 11. Dependencies and maintenance

| | `bitmask` | `astropy.nddata.bitmask` |
|---|---|---|
| Required dependencies | numpy and astropy (for FITS headers, `info(format='table')` and its deprecation machinery) | All of astropy |
| Maintained by | You, as a small package installed from GitHub, until it moves into astropy as the plan proposes | The astropy project. Its documentation is written around HST data-quality arrays. |
| Documentation | `README.md` and docstrings, all of it doctested, with a migration guide from astropy | `docs/nddata/bitmask.rst` and docstrings, doctested |
| Interface stability | Pre-1.0, so it can change as needed | Stable. Changes go through astropy's deprecation process. |
| License | BSD-3 (adapted from the MaNGA DAP and PypeIt, also BSD-3) | BSD-3 |

| | Pros | Cons |
|---|---|---|
| `bitmask` | You control it: fixes and changes don't wait on anyone. It already follows astropy's style and runs astropy's tests of the functions it replaces. | You carry the maintenance and the tests, and it has few users to find bugs. |
| `astropy` | It's widely used, it's already installed in any astropy environment, and its behavior is well tested. | It's hard to change. |

---

## 12. Summary

| Comparison | `bitmask`: pros | `bitmask`: cons | `astropy`: pros | `astropy`: cons |
|---|---|---|---|---|
| 1. Scope | The definition, its operations and the values in one place | More interface to learn and maintain | Small and general | Covers only reading masks |
| 2. Declaring | Explicit positions; every collision refused; descriptions required | Positions, not values | Values are explicit and match DQ tables | Accepts aliases, repeats and values above bit 63; no ordered listing |
| 3. Changing | Retirement reserves a position; automatic fingerprint; locked | Extending repeats the base's bits | Removing and reordering are safe; locked | No reserved values; `__version__` is set by hand |
| 4. Names | Strict, with helpful errors; attribute access | Case must match in configuration files | Attribute access; case ignored | The same flag can be spelled inconsistently |
| 5. Selecting | Selectors that say what they do; `none_of`, `all_of`; selection strings; `invert` | astropy strings must be rewritten | String forms suit configuration files; `good_mask_value`, `dtype` | Inverted meaning of "ignore"; rejecting or requiring two flags takes two calls |
| 6. Writing bits | Named operations that respect the type, in place on an instance | More to learn than operators | Plain numpy | No help; the NEP 50 pitfall |
| 7. Edge cases | Fails loudly when a bit doesn't fit; reports undeclared bits | Undeclared bits ignored after the warning | Accepts anything array-like | Drops bits that don't fit without a warning |
| 8. With data | Bits by name on the array; kept by `NDData` | `CCDData` and default arithmetic reduce it to booleans | Fully part of `NDData` | `mask` is boolean; `flags` has no definition |
| 9. FITS | The file describes itself and is validated | Header cards only | Whole-file read and write | Bit meanings aren't stored |
| 10. Speed | As fast as astropy | An extra pass when an instance is made | Constant time | Nothing worth noting |
| 11. Maintenance | Under your control; astropy's style and tests | You maintain it, for now | Widely used and stable | Hard to change |
