# `bitmask` versus `astropy.nddata`: defining and using bit masks

**Purpose.** This compares the `BitMask` and `BitMaskArray` classes of this package with the
way `astropy.nddata` defines and uses bit masks, so that the strengths and weaknesses of each
approach can be weighed. It sets out pros and cons and does not make a recommendation.

**Compared against:**

- the `astropy.nddata.bitmask` module and its documentation, `docs/nddata/bitmask.rst`:
  - `BitFlagNameMap` and `extend_bit_flag_map`, which map names to flag values;
  - `interpret_bit_flags`, which turns a list of flags into a single integer;
  - `bitfield_to_boolean_mask`, which turns an integer array into a boolean mask;
- how `NDData` and `CCDData` hold masks and flags and write them to FITS, from
  `docs/nddata/ccddata.rst`, `nddata/ccddata.py` and `nddata/compat.py`.

**Versions.** Python 3.13.14, numpy 2.5.5, astropy 8.0.3 and `bitmask` 0.1.dev5 (commit
`9e7d4f7`). The `astropy` checkout at `~/Work/packages/astropy` is 9.0.0.dev, but its
`bitmask.py` differs from 8.0.3 only in docstring typos.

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
`ImageDQ`, also in `masks.py`. It gives each flag its *value*, a power of two, where `BitMask`
gives it a *position*.

```python
>>> import numpy as np
>>> from bitmask import BitMask, BitMaskArray
>>> from astropy.nddata.bitmask import BitFlagNameMap, bitfield_to_boolean_mask
>>> class ImageBitMask(BitMask):
...     prefix = 'MASK'
...     bits = {
...         'NODATA': 'Pixel has no data',
...         'BPM': 'Pixel marked as bad by instrument team',
...         'MINCOUNTS': 'Pixel below instrument minimum value',
...         'SATURATED': 'Pixel is saturated',
...         'COSMICRAY': 'Pixel is affected by a cosmic ray',
...         'NOTFINITE': 'Pixel value is not finite',
...         'USER': 'Pixel masked by user',
...     }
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

**`bitmask`.** A `BitMask` subclass is the definition of the mask, and it carries every
operation on it as a class method:
- names and positions;
- testing, setting, clearing and toggling bits;
- listing the bits set in a value;
- choosing the integer type;
- writing and checking FITS header cards.

`BitMaskArray` pairs an integer array with its `BitMask`.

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
| `bitmask` | The definition and its operations live in one place, and so do the checks (§2, §7). It is mostly self-contained (numpy only). | There's more interface to learn and maintain. It doesn't fit into the `NDData` design on its own (§8). |
| `astropy` | Its interface is small and stays general: it works on any integer array, whoever defined the bits. It comes with astropy. | It covers only the read side. Setting bits, keeping track of the definitions and recording them in files are left to the user. |

---

## 2. Declaring flags

The two declare a flag differently:
- **`bitmask`:** a flag's value is its position in the `bits` dict, counted from 0.
- **`astropy`:** a flag's value is given explicitly, as a power of two.

```python
>>> ImageBitMask.bit('SATURATED'), 1 << ImageBitMask.bit('SATURATED')
(3, 8)
>>> int(ImageDQ.SATURATED)
8

```

**Descriptions.**

- **`bitmask`:** the description is the dict value, and `info()` prints a table generated from
  the class.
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
>>> ImageDQ.SATURATED.__doc__
'Pixel is saturated'
>>> [k for k in dir(ImageDQ) if not k.startswith('_')]
['BPM', 'COSMICRAY', 'MINCOUNTS', 'NODATA', 'NOTFINITE', 'SATURATED', 'USER']

```

**What each one checks when a class is declared** (run by
[`edge_cases.py`](bitmask_vs_nddata/edge_cases.py)):

| Declaration | `bitmask` | `astropy` |
|---|---|---|
| More than 64 flags, or a flag above bit 63 | `BitMaskCodingError` | Accepted: `1 << 64` is stored, and dropped without a warning when used |
| A value that isn't a power of two | Can't happen | `InvalidBitFlag` |
| Two names for the same bit | Can't happen | Accepted (an alias) |
| The same name twice in one declaration | The last one wins without a warning (a Python `dict`) | The last one wins without a warning (a Python class body) |
| A subclass redefining a name | Allowed: the subclass replaces `bits` | `AttributeError`, ignoring case |
| A bad header prefix | `BitMaskCodingError` | Not applicable: no FITS keywords |

| | Pros | Cons |
|---|---|---|
| `bitmask` | Values can't collide or skip. The order of declaration is the layout, so it reads like the table it produces. It checks the 64-bit limit. | Order is part of the data model: insert a bit anywhere but the end and every later bit is renumbered (§3). |
| `astropy` | Each value is written where you can see it, so it can be checked by eye against an instrument's data-quality table (WFC3, WFPC2 and so on), including tables with gaps. Reordering the lines changes nothing. | Values above bit 63 and aliases are accepted. There's no ordered listing or generated table. The description is optional. |

---

## 3. Changing a definition over time

**Adding a flag.**
- **`bitmask`:** subclass, and extend `bits` at the end. The new flag takes the next position.
- **`astropy`:** three ways: subclass, call `extend_bit_flag_map`, or use `+`. With `+`, the
  name of the new class is generated.

```python
>>> class HotImageBitMask(ImageBitMask):
...     bits = {**ImageBitMask.bits, 'HOT': 'Pixel is hot'}
>>> HotImageBitMask.bit('HOT')
7
>>> HotDQ = ImageDQ + [('HOT', 128)]
>>> HotDQ, int(HotDQ.HOT)
(<BitFlagNameMap 'ImageDQ_HOT'>, 128)

```

**Removing a flag.**
- **`bitmask`:** a bit can't be deleted without renumbering the bits after it, so it's
  *retired* instead. Its description starts with `[RETIRED]`. It keeps its position, it's
  dropped from `keys()`, and using it raises an error.
- **`astropy`:** there's no mechanism, and none is needed: values are explicit, so a new map
  written without the flag leaves a gap and changes no other value. A subclass can't drop a
  flag it inherited, though.

```python
>>> class RetiredImageBitMask(ImageBitMask):
...     bits = {**ImageBitMask.bits,
...             'MINCOUNTS': '[RETIRED] Pixel below instrument minimum value'}
>>> RetiredImageBitMask.keys()
['NODATA', 'BPM', 'SATURATED', 'COSMICRAY', 'NOTFINITE', 'USER']
>>> RetiredImageBitMask.flagged(m, flag='MINCOUNTS')
Traceback (most recent call last):
...
bitmask.exceptions.BitMaskError: Retired bits of RetiredImageBitMask cannot be used: ...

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

**Locking the definition.**
- **`astropy`:** its metaclass makes a map read-only. Assigning a flag again, or deleting one,
  raises `AttributeError`.
- **`bitmask`:** `bits` is an ordinary `dict` that can be changed at run time. Nothing stops
  it, and `nbits`, `max_value` and the fingerprint quietly go out of step with it (see the last
  row of `edge_cases.py`).

| | Pros | Cons |
|---|---|---|
| `bitmask` | Retirement keeps the old files readable and stops the retired bit from being used. The fingerprint is computed, not maintained by hand, and it is checked when a file is read (§9). | Appending is the only safe change, which you have to remember. `bits` isn't locked. |
| `astropy` | Explicit values make removing and reordering flags safe. A map can't be changed by accident. | Nothing marks a removed flag as reserved, so its value can be reused without anyone noticing. `__version__` is maintained by hand, and nothing checks it. |

---

## 4. Looking up names

| | `bitmask` | `astropy` |
|---|---|---|
| Access | `ImageBitMask.bit('SATURATED')` gives the position. Operations take the name as a string. | `ImageDQ.SATURATED` and `ImageDQ['SATURATED']` give the value. |
| Case | Exact match only | Case is ignored: `ImageDQ.saturated` and `ImageDQ['Saturated']` both work |
| Unknown name | `BitMaskError`, listing the valid names | `AttributeError: Flag 'HOT' not defined` |

```python
>>> int(ImageDQ.saturated), int(ImageDQ['Saturated'])
(8, 8)
>>> ImageBitMask.bit('saturated')
Traceback (most recent call last):
...
bitmask.exceptions.BitMaskError: saturated is not a bit of ImageBitMask.  Valid bits are: ...

```

| | Pros | Cons |
|---|---|---|
| `bitmask` | It's strict: a typo or wrong case fails, and the error lists the valid names. | Names are passed as strings, so editors can't complete them. |
| `astropy` | Attribute access gets editor completion. Ignoring case is forgiving for names typed into configuration files. | `ImageDQ.saturated` and `ImageDQ.SATURATED` are the same flag, so the code can spell the same flag inconsistently. |

---

## 5. Selecting flags to make a boolean mask

This is the operation the astropy page is about, and the one both sides support fully. Each
pair below gives the same array. [`selection.py`](bitmask_vs_nddata/selection.py) runs the same
eight tasks and checks that each pair agrees.

The first two calls each select only `SATURATED` or `COSMICRAY`. The rest of the block checks
other tasks against this result, or against each other:

```python
>>> ImageBitMask.flagged(m, flag=['SATURATED', 'COSMICRAY']).astype(int)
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
>>> # The same, from a list of names, or from the number 8 + 16 = 24
>>> np.array_equal(
...     bitfield_to_boolean_mask(
...         m, ignore_flags=['SATURATED', 'COSMICRAY'], flip_bits=True,
...         flag_name_map=ImageDQ
...     ),
...     ImageBitMask.flagged(m, flag=ImageBitMask.flagged_bits(24))
... )
True
>>> # Any flag at all
>>> np.array_equal(ImageBitMask.flagged(m), bitfield_to_boolean_mask(m))
True
>>> # Any flag except USER
>>> np.array_equal(
...     ImageBitMask.flagged(m, exclude='USER'),
...     bitfield_to_boolean_mask(m, ignore_flags='USER', flag_name_map=ImageDQ)
... )
True
>>> # SATURATED but not COSMICRAY: astropy needs two calls
>>> np.array_equal(
...     ImageBitMask.flagged(m, flag='SATURATED', and_not='COSMICRAY'),
...     bitfield_to_boolean_mask(m, ignore_flags='~SATURATED', flag_name_map=ImageDQ)
...     & ~bitfield_to_boolean_mask(m, ignore_flags='~COSMICRAY', flag_name_map=ImageDQ)
... )
True
>>> # Good pixels, True where nothing is flagged
>>> np.array_equal(~ImageBitMask.flagged(m), bitfield_to_boolean_mask(m, good_mask_value=True))
True
>>> # A 0/1 integer result
>>> bitfield_to_boolean_mask(m, dtype=np.uint8)[3]
array([1, 1, 1, 1], dtype=uint8)

```

**How each side expresses a selection:**

- **`bitmask`:**
  - One function with three keywords that say what they do: `flag` (any of these), `exclude`
    (all but these) and `and_not` (but not where these are set). The default is "any flag".
  - Flags are only ever names.
- **`astropy`:**
  - One parameter, `ignore_flags`. Its meaning is reversed by a `~` written at the start of a
    string or by `flip_bits=True` for an integer or a list, and the two can't be combined. So
    "only `SATURATED`" is written as "ignore everything but `SATURATED`".
  - It accepts several forms: an integer, a list of integers or names, or a string of numbers
    or names joined by `,`, `+` or `|`, optionally in parentheses. It also has
    `good_mask_value` and an output `dtype`.
  - There is no direct `and_not`.
  - A string can't mix names and numbers: `'SATURATED,16'` raises
    `AttributeError: Flag '16' not defined` (from `edge_cases.py`).

| | Pros | Cons |
|---|---|---|
| `bitmask` | Calls read as what they mean. `and_not` covers a common pipeline rule in one call. | Flags can only be given as Python names. To use a selection from a configuration file or a number from a data-quality table, it has to be converted first (`.split(',')` or `flagged_bits(24)`). |
| `astropy` | A single string such as `'~(SATURATED,COSMICRAY)'` or `'~24'` can come straight from a configuration file or a command line. `good_mask_value` and `dtype` save a step. | "Only these" is written as an inversion of "ignore". `flip_bits` and `~` are two ways to say the same thing, and only one is allowed for each input form. There's no `and_not`. |

---

## 6. Setting, clearing and reading bits

`bitmask` provides `turn_on`, `turn_off`, `toggle` and `consolidate`, and `BitMaskArray` adds
`turn_on` and `turn_off` with a selection. astropy provides none of these: bits are set with
ordinary numpy operators on the flag values. With numpy 2's rules for Python integers
(NEP 50), the obvious way to clear a bit fails on an unsigned array, because `~64` is the
Python integer `-65`:

```python
>>> m & ~ImageDQ.USER
Traceback (most recent call last):
...
OverflowError: Python integer -65 out of bounds for uint8
>>> (m & ~np.uint8(ImageDQ.USER))[3]
array([ 0, 24,  2, 63], dtype=uint8)
>>> ImageBitMask.turn_off(m, 'USER')[3]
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
| `bitmask` | Writing is supported, and named. The bit is built in the array's own type, so it neither overflows nor is dropped (§7). | Every operation is an extra function call where an operator would do. |
| `astropy` | There's nothing to learn beyond numpy. | It doesn't help with writing masks at all. Writing them by hand runs into numpy's type rules, as shown above. |

---

## 7. Integer types and edge cases

These results are from [`edge_cases.py`](bitmask_vs_nddata/edge_cases.py), which prints every
case with its full message.

| Case | `bitmask` | `astropy` |
|---|---|---|
| Choosing a type | `minimum_dtype()` gives `int16`, or `uint8` with `asuint=True` | Not provided |
| Bit 8 tested in a `uint8` array | `BitMaskError`: the bit doesn't fit in the type | `False` everywhere, without a warning: `~ignore_mask` is cast to `uint8` with `casting='unsafe'`, which drops the bit |
| Bit 63 in `int64` and in `uint64` | Correct | Correct |
| A negative value (`int16` −1) | Every bit is reported set | Treated as flagged |
| Float values | `BitMaskError` | `TypeError` |
| A Python list of values | `TypeError` from numpy, not `BitMaskError` | Accepted (passed through `np.asarray`) |
| The same flag twice | Accepted, without a warning | Accepted, with a warning |

| | Pros | Cons |
|---|---|---|
| `bitmask` | It fails loudly when a bit doesn't fit the array's type, and helps you choose a type. | It doesn't accept a plain Python list: the error comes from numpy and doesn't mention `BitMask`. |
| `astropy` | It accepts anything array-like. | A flag wider than the array's type is dropped without a warning, so a selection can quietly match nothing. |

---

## 8. Keeping the mask with its data

**`bitmask`.** `BitMaskArray` holds the integer array and knows its definition, so flags read as
attributes:

```python
>>> class ImageMask(BitMaskArray):
...     bitmask = ImageBitMask
>>> mask = ImageMask(m.copy())
>>> mask.SATURATED[2:]
array([[ True, False, False, False],
       [False,  True, False,  True]])
>>> mask.flagged_bits((3, 1))
['SATURATED', 'COSMICRAY']

```

It is a plain wrapper. It isn't an `NDData`, and it doesn't carry an image, an uncertainty or a
WCS.

**`astropy`.** There are two attributes for this, and neither knows what the bits mean:

- **`mask`:** whether each pixel is masked.
  - `NDData` keeps whatever it's given, including an integer mask.
  - `CCDData` (through `NDDataArray`) converts it to a boolean array when it's set, so the
    individual bits are lost immediately.
  - Arithmetic combines masks with `np.logical_or` by default, which also turns an integer mask
    into a boolean one. `handle_mask=np.bitwise_or` keeps the bits.
- **`flags`:** an array of any type, or a `FlagCollection`, a `dict` holding one array per flag
  name. It's stored and written, but not used when combining masks.

```python
>>> from astropy.nddata import CCDData, NDDataRef
>>> CCDData(np.zeros((4, 4)), unit='adu', mask=m).mask.dtype
dtype('bool')
>>> a = NDDataRef(np.ones((4, 4)), mask=m)
>>> b = NDDataRef(np.ones((4, 4)), mask=np.zeros_like(m))
>>> a.add(b).mask.dtype
dtype('bool')
>>> a.add(b, handle_mask=np.bitwise_or).mask[3]
array([ 64,  24,  66, 127], dtype=uint8)

```

**Using the two together.** Give `CCDData` the boolean mask and keep the integer mask as
`flags`:

```python
>>> ccd = CCDData(
...     np.zeros((4, 4)), unit='adu', mask=ImageBitMask.flagged(m), flags=m,
...     meta=ImageBitMask.to_header()
... )
>>> ImageBitMask.flagged_bits(ccd.flags[3, 2])
['BPM', 'USER']

```

| | Pros | Cons |
|---|---|---|
| `bitmask` | Bits are read and set by name on the array. The definition goes wherever the array goes. | It isn't part of the `NDData` ecosystem, so it isn't sliced, combined in arithmetic or written along with the data. That has to be arranged as above. |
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
  keywords, and `validate_header` checks them when the file is read. It raises an error if the
  names disagree, and warns if only the fingerprint does.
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
| Any flag set | 77.4 | 4.8 | 16.0 |
| One flag (`SATURATED`) | 9.3 | 5.4 | 1.7 |
| One flag, by attribute | 9.2 | 5.3 | 1.7 |
| Two flags | 20.4 | 5.0 | 4.1 |
| Any flag except `USER` | 66.6 | 4.9 | 13.5 |
| Set `USER` everywhere | 8.6 | 4.3 | 2.0 |

**Why `bitmask` is slower here:**

- **`BitMask.flagged` goes over the array once per flag.** For each flag it makes a full-size
  temporary array and ORs it into the result, so "any flag" with 7 bits costs 7 passes.
- **`bitfield_to_boolean_mask` combines the flags into one integer first.** It then makes a
  single `&` and comparison pass, whatever the number of flags.

The gap comes from how `flagged` is written, not from the design: combining the bits first
would give `bitmask` the same single pass.

| | Pros | Cons |
|---|---|---|
| `bitmask` | It's quick enough for one flag. | It's 4 to 16 times slower for several flags, and the gap grows with the number of flags. |
| `astropy` | It takes about the same time however many flags are selected. | Nothing worth noting. |

---

## 11. Dependencies and maintenance

| | `bitmask` | `astropy.nddata.bitmask` |
|---|---|---|
| Required dependencies | numpy. astropy is needed only to create a FITS header (the `fits` extra). | All of astropy |
| Maintained by | You, as a small package installed from GitHub | The astropy project. Its documentation is written around HST data-quality arrays. |
| Documentation | `README.md` and docstrings, all of it doctested | `docs/nddata/bitmask.rst` and docstrings, doctested |
| Interface stability | Pre-1.0, so it can change as needed | Stable. Changes go through astropy's deprecation process. |
| License | BSD-3 (adapted from PypeIt, also BSD-3) | BSD-3 |

| | Pros | Cons |
|---|---|---|
| `bitmask` | It's light, and you control it: fixes and changes, such as speeding up `flagged`, don't wait on anyone. | You carry the maintenance and the tests, and it has few users to find bugs. |
| `astropy` | It's widely used, it's already installed in any astropy environment, and its behavior is well tested. | It's hard to change, and it pulls in all of astropy for a few utilities. |

---

## 12. Summary

| Comparison | `bitmask`: pros | `bitmask`: cons | `astropy`: pros | `astropy`: cons |
|---|---|---|---|---|
| 1. Scope | The definition and its operations are in one place | More interface to learn and maintain | Small and general | Covers only reading masks |
| 2. Declaring | Values can't collide; the 64-bit limit is checked | Order is part of the data model | Values are explicit and match DQ tables | Accepts aliases and values above bit 63; no ordered listing |
| 3. Changing | Retirement and an automatic fingerprint | Bits can only be appended; `bits` isn't locked | Removing and reordering are safe; the map is locked | No reserved values; `__version__` is set by hand |
| 4. Names | Strict, with helpful errors | No completion; names are strings | Attribute access; case ignored | The same flag can be spelled inconsistently |
| 5. Selecting | Keywords that say what they do; `and_not` | Python names only | String forms suit configuration files; `good_mask_value`, `dtype` | Inverted meaning of "ignore"; no `and_not` |
| 6. Writing bits | Named operations that respect the type | More calls than operators | Plain numpy | No help; the NEP 50 pitfall |
| 7. Edge cases | Fails loudly when a bit doesn't fit | Rejects Python lists with an unhelpful error | Accepts anything array-like | Drops bits that don't fit without a warning |
| 8. With data | Bits by name on the array | Not part of `NDData` | Fully part of `NDData` | `mask` is boolean; `flags` has no definition |
| 9. FITS | The file describes itself and is validated | Header cards only | Whole-file read and write | Bit meanings aren't stored |
| 10. Speed | Fine for one flag | 4–16× slower for several flags (fixable) | Constant time | Nothing worth noting |
| 11. Maintenance | Light and under your control | You maintain it | Widely used and stable | Heavy dependency and hard to change |
