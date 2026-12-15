# Plan: preparing `bitmask` for an astropy APE

**Status:** approved for implementation, revision 15 (2026-12-15). Nothing has been
implemented yet; Phase 0 is next. §11 records the decisions, and §12 the questions left open.

**Where things are.** This plan, `bitmask_development.md`, `bitmask_vs_nddata.md` and the
`bitmask_vs_nddata/` scripts are in `claude/`, and are named here relative to it. Every other
path (`src/`, `tests/`, `README.md`, `AGENTS.md`, …) is relative to the top of the repository,
which is also where commands are run.

## 1. Goal and constraints

The end product is an Astropy Proposal for Enhancement (APE) that:

1. gives brief examples of how `bitmask` is used;
2. sets out its benefits;
3. shows how it replaces the current bit-mask handling in `astropy.nddata`;
4. describes a deprecation period for what it replaces.

**Two goals that the code has to meet at the same time:**

- **A self-contained package.** `bitmask` remains an independent package that other code (for
  example `dc3`) can install and use now, and that stays useful if the APE is rejected. It
  depends on astropy as an ordinary installed package and on nothing else of astropy's. It's
  still installed from GitHub and versioned with `setuptools_scm`.
- **A drop-in file.** `src/bitmask/bitmask.py` can be copied over `astropy/nddata/bitmask.py`
  as it is. So it follows astropy's conventions and imports only public astropy names
  (`astropy.utils.decorators`, `astropy.utils.exceptions`, `astropy.table`,
  `astropy.io.fits`). Those imports work the same inside and outside astropy.

**The two goals meet in the deprecated wrappers.**
- The file contains astropy's current functions (`bitfield_to_boolean_mask` and the others),
  re-implemented on top of `BitMask` and marked deprecated.
- In the stand-alone package they're compatibility shims that warn and point to `BitMask`. In
  astropy, they carry the APE's deprecation period.
- If the APE is rejected, they can be dropped from the package, or kept for anyone migrating.

**Deprecation within this repository.** Breaking changes are made here directly, with no
deprecation warnings. `dc3` is left alone, and is updated later as needed.

**What APE 1 and APE 2 require of the proposal:**
- **APE 1** strongly recommends a prototype, ideally as a draft pull request to
  `astropy/astropy`. Phase 5 produces it.
- **APE 2** sets the rules for the deprecation:
  - warnings must be visible for at least a year before an API change;
  - a deprecation starts in a major or minor release;
  - removals happen only in a major release;
  - exception and warning types count as API.

## 2. Weaknesses and gaps

| # | Weakness or gap | Phase |
|---|---|---|
| W1 | `flagged` goes over the array once per flag, so it is 4–16× slower | 1 |
| W2 | A Python list of values raises numpy's `TypeError` | 1 |
| W3 | `bits` can be changed at run time | 1 |
| W4 | Bit names aren't checked | 1 |
| W5 | Signed is the default, and the comment that FITS can't write `int8` is out of date | 1 |
| W6 | Flag attributes (today on `BitMaskArray`) compute a new array on every access, aren't discoverable, and can't be assigned to (§5) | 1 |
| W7 | No object for a selection of bits, and no public way to get the combined integer for a set of flags (§4.8) | 1 |
| W8 | Bits can't be declared at chosen positions, so tables with gaps can't be written as they are | 2 |
| W9 | Retired bits aren't counted when reading, and the retirement marker is a description prefix | 2 |
| W10 | Undeclared bits set in a file are ignored without a warning | 2 |
| W11 | No `invert` option | 2 |
| W12 | `info()` only prints | 2 |
| W13 | No configuration-string helper | 2 |
| W14 | No way to convert to or from `BitFlagNameMap`, and no compatible versions of astropy's functions | 3 |
| W15 | `NDData.mask` can't be a bit mask | 5 |
| W16 | `flags` and `FlagCollection` duplicate what a bit mask in `mask` would do | 5 |

## 3. Phase 0: adopt astropy's conventions and dependency floors

1. **Formatting and linting.**
   - Adopt astropy's `ruff format` (88 columns, double quotes) and its `ruff check` rule set:
     `lint.extend-select`, the ignores in `.ruff.toml`, and the `astropy/nddata/*` per-file
     ignores. Add a `.pre-commit-config.yaml` with `ruff-check` and `ruff-format`.
   - Reformat the whole repository in one change with nothing else in it.
   - **The opening `"""` stays alone on its own line (Q-B).** Astropy sets
     `convention = "numpy"` for pydocstyle, which turns off both D212 and D213. So neither
     placement is enforced, and `ruff format` doesn't move it. Astropy's own `bitmask.py`
     already has module docstrings that open this way.
2. **One module.** Merge `exceptions.py` into `bitmask.py`. `__init__.py` re-exports from it.
3. **Dependencies (Q-G).**
   - Follow astropy `main`: `requires-python >= 3.12` and `numpy >= 2.0`.
   - astropy becomes a required dependency, with a floor at the oldest release the code is
     tested with. The `fits` extra is removed, astropy leaves the `dev` group, and the lazy
     imports of astropy in the FITS methods move to the top of the module.
   - The install instructions in the README drop the `[fits]` extra.
   - The floors are tested with `uv run --resolution lowest-direct pytest`. That way, the floors
     record versions that have actually been tested, not just what happened to be installed.
   - `.python-version` stays at 3.13, which is inside the range.
4. **Tests.**
   - Rewrite `tests/test_bitmask.py` in astropy's style: the conversion only, testing the
     current API. From Phase 1 on, the tests change with the API. By Phase 5 the file should
     be copyable into `astropy/nddata/tests/` (as a new file, §9) with only the import line
     changed.
   - astropy's own `test_bitmask.py` is copied in Phase 3, when there are wrappers for it to
     test (§7).
5. **Licensing.** Add `licenses/ASTROPY_LICENSE.md`, and an attribution note for the code taken
   from astropy.
6. **`AGENTS.md`.** Astropy's style replaces the formatting rules only: line length, wrapping,
   quotes, and the rule against running `ruff format`. The notes on the `fits` extra, on
   astropy being in two places, and on importing astropy lazily are removed. Everything else
   stays: the rules on structure, imports, docstrings, language and testing, and in
   particular these, which astropy doesn't enforce:
   - the `"""` on its own line;
   - no NaN;
   - explicit condition checks;
   - `None` first in conditional expressions;
   - optional arguments passed by keyword;
   - `pathlib`;
   - sorted directory listings;
   - messages on asserts.

   Q-B also drops the 79-column docstring limit, and "no nested functions" stays only as a
   preference.
7. **Keeping things running from phase to phase.** From Phase 1 on, each phase updates, along
   with the code:
   - the README, whose examples are doctests and must keep passing (as `AGENTS.md` requires);
   - `CHANGELOG.md`;
   - the `bitmask_vs_nddata/` scripts, only as far as needed to keep them running (they use
     `BitMaskArray` and `asuint`, and `selection.py` and `timing.py` use `exclude=` and
     `and_not=`).

   `bitmask_vs_nddata.md` is left as a record of the comparison as it was made, until Phase 4
   re-runs and updates it.

## 4. Phase 1: correctness, robustness, the mask instance and selectors (W1–W7)

1. **One pass for every operation (W1).** A selection (a `BitSelector`, item 8) is reduced to
   its two integers, "any of" and "none of", in the array's type, using the existing checks in
   `_bit_value`. Then `flagged` is `((array & any_of) != 0) & ((array & none_of) == 0)`, with
   the second term only when there is a "none of" part. The target is to be within 1.5× of
   astropy in `timing.py`.
2. **Array-like input (W2).** Input that isn't already a numpy array or integer goes through
   `np.asarray`, and a result that isn't an integer type raises `BitMaskError`.
3. **Lock the definitions (W3, Q-Z5).**
   - `bits` is stored as a `types.MappingProxyType` of a copy, so it can't be changed in place.
   - A small metaclass, `BitMaskMeta`, refuses to reassign or delete a bit attribute on the
     class (`ImageBitMask.SATURATED = ...`, `del ImageBitMask.SATURATED`), with an
     `AttributeError` that says why. Assignment on a class goes to the metaclass's
     `__setattr__`, so neither `__setattr__` nor `__setitem__` on `BitMask` itself can
     intercept it (checked with a prototype). Astropy's `BitFlagNameMap` locks its attributes
     the same way, with `BitFlagNameMeta`.
   - It also refuses reassigning `bits` and `prefix` after the class is created, since that
     would bypass the checks made at declaration.
   - The check covers attributes inherited from a base class, so that
     `Extended.SATURATED = ...` is refused too.
   - Assigning to a bit on an *instance* (`mask.SATURATED = selection`) is unaffected: it goes
     to the bit's descriptor, which sets the bit (§5).
4. **Check names when a class is declared (W4).**
   - A name must be a Python identifier, in any case, of at most 68 characters.
   - It must not be the name of a public attribute of `BitMask` itself, because flags are
     attributes of the class (Q-I, §5) and a flag would otherwise replace a method.
     Nothing more is reserved for now; whether to reserve more is left open for the APE (Q-O).
   - Lookups stay case-sensitive.
5. **Unsigned by default (W5).**
   - `signed=False` replaces `asuint`.
   - The signed rules are made consistent with each other.
   - The out-of-date `int8` comment is corrected (§13).
6. **Array API readiness (Q-S).** The code stays numpy-specific where `np.ma` and `NDData` need
   it (`__array__`, `__array_ufunc__`). Otherwise the integer work uses only operations the
   Array API standard also defines (`&`, `|`, `^`, `~`, `!=`, `any`, `astype`), so that a later
   port is mechanical.
7. **One class: `BitMaskArray` merges into `BitMask` (W6, Design A in §5).** This is done
   together with the class's side of the `NDData` needs in §8 (items 1–6), so that the class
   is only reshaped once. The integer
   values are held as `.array`, matching `NDUncertainty.array` (today `BitMaskArray.mask`;
   `ccd.mask.mask` would otherwise be the integer values).
8. **`BitSelector`: selecting bits (W7, Q-W, Q-Z1).** A `BitSelector` says which bits a
   method tests or sets. It replaces the `exclude=` and `and_not=` keywords, and the `value=`
   keyword and `BitMask.value()` that this plan had proposed earlier.
   - **Why an object.** Users should refer to bits by name and never by value: testing
     `raw == value` instead of using bit logic is a common mistake that the design should
     prevent. A selector carries names, can be combined, and isn't an integer.
   - **What it holds:** its `BitMask` class, an "any of" set of bits, and a "none of" set.
     Checked over every combination of `ImageBitMask`'s seven bits, this pair reproduces
     today's `flagged` exactly: `exclude` only removes bits from the "any of" set
     (`F & ~E`), but `and_not` needs the second set. No single integer can express it, since
     the "any of" test can only become True as more bits are set, and `and_not` can turn it
     False.
   - **Where selectors come from:**
     - each bit's class attribute, `ImageBitMask.SATURATED` (Q-W2);
     - building them by chaining or from a dictionary (the vocabulary below, Q-W4);
     - `parse(spec)` (§6.7), from a configuration string;
     - a constructor from a raw integer, for example `ImageBitMask.from_value(24)`, which
       refuses undeclared bits.
   - **Its behavior, prototyped with numpy 2.5:**
     - `repr` shows names and bits: `<ImageBitMask.SATURATED|COSMICRAY: 0b11000>`;
     - `int(selector)` gives the combined value (24), for migration and interfacing. It
       raises `TypeError` for a selector with a "none of" part, which has two values;
     - it defines no `__index__`, so Python never uses it silently as an integer (`bin()`
       raises, `bin(int(...))` works);
     - `__array_ufunc__ = None`, so numpy hands operations back to the selector:
       `raw == ImageBitMask.SATURATED` raises `TypeError` with a message pointing to
       `flagged(flag=...)`, and `raw & ImageBitMask.SATURATED` raises too;
     - two selectors are equal when they have the same class and the same sets; comparing
       with an integer or an array raises; comparing with anything else is `False`;
     - it's hashable, and pickles by class and names;
     - combining selectors of two different classes raises `TypeError`;
     - Python's `enum.Flag` and `enum.IntFlag` were considered and rejected:
       `raw == Flag.SATURATED` is silently all `False`, `raw == IntFlag.SATURATED` silently
       misses pixels with other bits set, and a generated enum can't be pickled.
   - **The method signatures (option (a), Q-W3).** A method's selection argument is `flag=`,
     which takes a name, a list of names, or a `BitSelector`. `exclude=`, `and_not=` and
     `value=` are not provided. `invert=` stays, since it applies to the result.
     - The writing methods (`turn_on`, `turn_off`, `toggle`) refuse a selector with a "none
       of" part. `turn_on` and `toggle` also refuse retired bits; `turn_off` accepts them,
       since clearing a retired bit is allowed (§6.3, Q-J).
     - With no `flag`, `flagged()` tests every declared bit, as now.
   - **`Bit` stays separate** (Q-W): `Bit` declares one bit in a class body (§6.2), and
     `BitSelector` is built from the declared bits.
   - **The vocabulary (Q-W4): chaining and a dictionary, with the same three words.**

     ```python
     B = ImageBitMask
     # Chained, for code
     B.SATURATED | B.COSMICRAY                            # saturated or cosmic ray
     B.any_of().without(B.USER)                           # any declared bit except USER
     B.any_of(B.SATURATED, B.BPM).none_of(B.COSMICRAY)    # ... but not a cosmic ray

     # From a dictionary, for configuration
     B.select(any_of=['SATURATED', 'BPM'], none_of='COSMICRAY')
     B.select(without='USER')
     B.select(**config['bad_pixels'])                     # a TOML table
     ```

     - **The three words** mean the same in both forms:
       - `any_of`: the bits tested, of which at least one must be set. With no arguments, or
         when not given to `select`, every declared bit, as `flagged()` with no `flag` does;
       - `without`: bits removed from those tested. A pixel with one of them set can still
         be selected for another bit (today's `exclude`);
       - `none_of`: bits that must not be set. A pixel with one of them set is never
         selected (today's `and_not`).

       The words differ from today's keywords on purpose: "exclude" was easily read as
       rejecting the pixels that have the bit, which is what `and_not` did.
     - **Arguments.** Each word takes a name, a `BitSelector` without a "none of" part, or a
       list of either. Unknown names raise `BitMaskError`; unknown keys to `select` raise
       `TypeError`.
     - **The chain starts with `any_of`** (or a bit attribute). There is no `B.none_of(...)`
       on the class: with nothing to test, "none of `X`" alone selects nothing, which is
       never what's meant.
     - **`without` and `none_of`** can be called in any order and more than once; each call
       adds to its set.
     - **`|`** joins selectors without a "none of" part, and raises `TypeError` otherwise,
       since the result can't be held as a pair of sets. `any_of(X, Y)` and `X | Y` give the
       same selector.
     - **The two forms are interchangeable:** a chain and the equivalent `select(...)` give
       equal selectors, and `selector.to_dict()` returns the dictionary that rebuilds it with
       `select(**...)`, for writing a selection back to a configuration file.
     - `any_of`, `select`, `from_value` and `parse` become names a bit can't take (§4.4).

## 5. One class, and flags as attributes (W6)

**The current design.** `BitMaskArray.__getattr__` catches names that aren't real attributes
and returns `flagged(self.mask, flag=name)`. This has four drawbacks:
- each access goes over the whole array and allocates a new boolean array, even if only one
  pixel is used, as in `mask.SATURATED[3, 1]`;
- the flags are invisible to `dir()`, tab completion and `help()`;
- `mask.SATURATED = ...` silently creates an ordinary attribute instead of setting the bit;
- names that collide with methods (`shape`, `copy`, …) can't be used.

**What can't be changed.** numpy has no bit-level view, since its smallest element is a byte.
So a boolean array for one bit always has to be computed. A design can only choose *when* it's
computed, and *over how much of the array*.

**Options, which can be combined:**

1. **Generated descriptors.**
   - `__init_subclass__` adds one property per bit, with the bit's description as its
     docstring.
   - Flags then appear in `dir()`, tab completion and `help()`.
   - `__getattr__` and its magic go away.
   - A property can also have a setter: `mask.SATURATED = selection` turns the bit on where
     `selection` is True, and off elsewhere.
2. **A lazy bit plane.**
   - The property returns a small `BitPlane(owner, bit)` object, without computing anything.
   - It computes only when used:
     - **Indexing first:** `mask.SATURATED[3, 1]` or `mask.SATURATED[region]` tests only the
       pixels selected. This is the real saving over today.
     - **As an array:** `np.asarray(plane)`, a ufunc, `.any()`, `.sum()` and `data[plane]`
       compute the whole plane once, through `__array__`.
     - **Writing:** `mask.SATURATED[region] = True` (or `False`) turns the bit on (or off)
       in that region only.
   - Each read is still recomputed. Caching would need to know when the integer array changes,
     which isn't possible once a caller writes to `.array` directly. The proposal is no cache.
3. **A namespace instead of direct attributes.**
   - Flags are reached as `mask.bit.SATURATED`, in the way pandas groups string methods under
     `.str`.
   - Names can then never collide with methods, so the shadowing rule in Phase 1 isn't needed,
     and any identifier can be a bit name (Q2).
   - The cost is four extra characters at every use.
4. **Name indexing**, such as `mask['SATURATED']`, is rejected: it is ambiguous with array
   indexing.

**Decided (Q-I):** options 1 and 2 together, with direct attributes. Usage:

```python
mask = ImageBitMask(raw)         # warns if undeclared bits are set (Phase 2)
mask.SATURATED[3, 1]             # one pixel tested
mask.SATURATED[region] = True    # turn the bit on in a region
bad = data[mask.COSMICRAY]       # whole plane computed once, as a boolean index
mask.USER = user_selection       # on where True, off elsewhere
```

**The design in detail:**

- **The property** is generated per bit, with the bit's description as its docstring.
  - Getting it on an instance returns a new `BitPlane(owner, bit)`, which costs no
    computation. Getting it on the class returns a `BitSelector` for the bit (see Design A
    below, and §4.8).
  - Setting it with a boolean array (or anything `np.asarray` turns into one, a `BitPlane`
    included) turns the bit on where the value is True and off elsewhere. A scalar `True` or
    `False` sets or clears the bit everywhere. The value must broadcast to the mask's shape.
  - A retired bit: getting works, setting raises `BitMaskError` if any value is True, and
    clearing is allowed (Q-J).
- **`BitPlane`** holds only a reference to the owning mask instance and the bit's value.
  - `plane[item]` returns `(owner.array[item] & value) != 0`: a numpy `bool` for one element,
    a boolean `ndarray` otherwise. It never returns another `BitPlane`.
  - `plane[item] = True` or `False` (or a boolean array) sets or clears the bit at `item`
    only.
  - `__array__` computes the whole plane. With `numpy.lib.mixins.NDArrayOperatorsMixin` and
    `__array_ufunc__`, every ufunc and operator (`~plane`, `plane | other_plane`, `plane &
    data_ok`) works on the computed plane and returns an ordinary boolean `ndarray`.
  - `shape`, `ndim`, `size`, `dtype` (always `bool`), `__len__`, `__iter__`, `any()`, `all()`,
    `sum()`, `nonzero()` and `copy()` (which returns an `ndarray`), plus a `__repr__` that
    names the bit and shows the computed plane.
  - `__bool__` behaves as numpy's: an error for more than one element.
  - **It is a live view** (Q-P), not a snapshot: it reads `owner.array` each time it's used,
    so a change to the mask after the plane was taken is seen, as with a numpy view. A
    snapshot is `mask.SATURATED.copy()` or `np.asarray(mask.SATURATED)`. The docstrings and
    the README say so.

### Design A: the class interprets, the instance holds the data

`BitMask` and `BitMaskArray` become one class. The distinction between the interpreter and the
data is kept, as the distinction between a class and its instances:
- **the class** (`ImageBitMask`) is the interpreter: the bits, the prefix, the header cards,
  and every operation on raw arrays, exactly as today;
- **an instance** (`ImageBitMask(raw)`) is the data: an integer array that knows its
  interpreter through its type.

```python
class ImageBitMask(BitMask):
    prefix = 'MASK'
    bits = {'NODATA': 'Pixel has no data', ..., 'USER': 'User-defined'}

    def bad_for_photometry(self):        # custom methods go in the definition itself
        return self.flagged(flag=['NODATA', 'SATURATED', 'COSMICRAY'])

ImageBitMask.flagged(raw, flag='SATURATED')   # the interpreter, on a raw array
ImageBitMask.SATURATED                        # a BitSelector, <ImageBitMask.SATURATED: 0b1000>

mask = ImageBitMask(raw)                 # wraps an integer array
mask = ImageBitMask(shape=(4096, 4096))  # a zeroed array
mask = ImageBitMask()                    # no array yet
mask.SATURATED[3, 1]                     # a lazy bit plane
mask.flagged(flag='SATURATED')           # the same method, applied to mask.array
```

**The constructor:** `BitMask(array=None, *, shape=None, signed=None)`.
- `array` is wrapped as it is (not copied). Anything `np.asarray` turns into an integer
  array is accepted. Another type raises `BitMaskError`. The undeclared-bit check of
  Phase 2 runs here.
- `shape` makes a zeroed array of `minimum_dtype(signed=signed)`, unsigned unless
  `signed=True`. Giving both `array` and `shape` raises `BitMaskError`, as does `signed`
  given with `array`. (`signed` defaults to `None` here only so that this can be detected;
  `minimum_dtype` itself takes `signed=False`.)
- With neither, the instance has no array (`mask.array is None`).
- `mask.array = raw` sets or replaces the array later, with the same checks as the constructor.
- An instance with no array raises `BitMaskError` from every operation that reads or writes
  the data (`flagged`, the bit planes, `__array__`, indexing, `shape`, …), naming the two ways
  to give it one. `NDData` refuses it as a mask (§8).

**Methods shared by the class and its instances.**
- Every operation on values (`flagged`, `flagged_bits`, `turn_on`, `turn_off`, `toggle`,
  `consolidate`, `unpack`, `undeclared`) becomes an
  `astropy.utils.decorators.sharedmethod`, which is public, and is used in
  `astropy.modeling`.
- Called on the class, it takes the raw array first, as now (the argument is renamed from
  `value` to `array`, Q-W1): `ImageBitMask.flagged(raw, flag=...)`. Called on an instance,
  it uses the instance's `.array`: `mask.flagged(flag=...)`. Methods that change the values
  (`turn_on`, `turn_off`, `toggle`, `consolidate`) change `mask.array` in place and **return
  `None`**, as `list.sort()` and numpy's in-place methods do. On the class they return the
  new values, as now.
- **The instance forms keep their own extra arguments** (Q-X). On an instance, `turn_on`,
  `turn_off`, `toggle` and `consolidate` take `select=None` (a boolean array or an index;
  `None` means everywhere), as `BitMaskArray.turn_on` and `turn_off` do today, and
  `flagged_bits` takes the `index` of the element to report. So the two signatures differ by
  more than the array. `consolidate`'s bits to look for, like every other selection, are
  given as names or a `BitSelector`. `mask.SATURATED[select] = True` remains the shorter way
  to set one bit.
- Each docstring documents both forms.
- Operations on the definition (`info`, `to_header`, `fingerprint`,
  `minimum_dtype`, …) stay class methods. They work the same on an instance.

**The bit attributes.** Each bit's descriptor returns a `BitSelector` for that bit when it's
read on the class (Q-W2, §4.8), and a `BitPlane` when it's read on an instance.
`ImageBitMask.bit('SATURATED')` still gives the position, 3.

**What this settles:**
- one class per definition, so "the same definition" means the same class and the earlier
  Q-Q and Q-T disappear;
- custom methods go in the definition's body, so no second class is ever needed;
- pickling is ordinary, since there's no generated class; a test checks it anyway;
- `CCDData.read(..., mask_bitmask=ImageBitMask)` builds `ImageBitMask(raw)`.

**What it costs:**
- each shared method has two signatures, so its docstring must explain both;
- bit names can't be any method's name on the one class (§4.4, Q-O);
- the no-array form needs a guard in every data operation;
- a metaclass, `BitMaskMeta`, to keep the bit attributes from being reassigned (§4.3, Q-Z5).
  A class that also needs another metaclass (an abstract base class, for example) would have
  to combine the two;
- `BitMaskArray` disappears as a name. Inside this repo that touches the tests, the README,
  and `bitmask_vs_nddata/masks.py` and `timing.py` (§3.7). `bitmask_vs_nddata.md` keeps it
  until Phase 4. `dc3` has its own copy.
- **Extending a definition.** `class Extended(ImageBitMask)` adds bits, so an `Extended`
  instance is also an `ImageBitMask` instance, with more bits than an `ImageBitMask`
  declares. Code that reads it as an `ImageBitMask` sees the extra bits as undeclared. The
  arithmetic rule in §8 compares exact classes, so the two don't combine bit by bit.

## 6. Phase 2: definitions and output (W8–W13)

1. **`BitSelector`** was moved to Phase 1 (§4.8, Q-Z1), since Design A and the one-pass
   `flagged` both need it.
2. **Explicit positions and reserved bits (W8, Q-Z4).**
   - A bit is declared as `Bit(description, *, position=None, retired=False)`. A plain string
     stays shorthand for `Bit(description)`.
   - A bit can be given its position: `bits = {'CR': Bit('Cosmic ray', position=4), ...}`.
   - Either every bit in a class gives its position or none does. The rule applies to
     `position` only, so `retired=True` works in a class with or without positions.
   - An unnamed position is reserved.
3. **Retired bits (W9, Q-F).**
   - They're declared with `Bit('Below minimum', retired=True)` (with `position=2` in a class
     that gives positions), and the `[RETIRED]` description prefix is removed.
   - **When reading, a retired bit counts like any other bit:**
     - `flagged()` with no arguments includes it;
     - it can be named in `flag` and in any `BitSelector`;
     - `flagged_bits`, `unpack` and the `BitPlane` attributes report it.
   - **When writing, it can't be used:** `turn_on`, `toggle` and assigning `True` raise
     `BitMaskError`, so the bit never appears in a newly written file.
   - **Clearing it is allowed** (Q-J): `turn_off` and assigning `False` work, since a cleared
     bit can't reach a new file.
   - `keys()` is still the bits that can be written, and `all_keys()` every declared bit.
4. **Undeclared bits (W10, Q-F).**
   - `ImageBitMask(raw)` checks once, when it's created, for bits set outside the
     declaration. If it finds any, it issues a `BitMaskWarning` that says how many pixels are
     affected and which bits.
   - After that, undeclared bits are ignored: `flagged()` tests only declared bits, retired
     ones included.
   - `undeclared()` gives the same check: `ImageBitMask.undeclared(raw)` for a raw array,
     `mask.undeclared()` for an instance. It runs again when `mask.array` is replaced, and
     on integers assigned with `mask[...] = ...` (Q-Y). Writing into `mask.array` directly
     isn't checked.
   - The APE leaves this as an open question for discussion. Some will want an error, and some
     will want `flagged()` to mean `value != 0`.
5. **`invert`** (W11): `flagged(..., invert=True)` returns where the selection is *not* set,
   and replaces `good_mask_value`. There is no output `dtype` (Q-D).
6. **`info(format='long')`** (W12): `'table'` returns an `astropy.table.Table` with columns
   `bit`, `value`, `name`, `description` and `retired`. It's written as reStructuredText with
   `.write(..., format='ascii.rst')`.
7. **`BitMask.parse(spec)`** (W13, Q-A, Q-Z3) turns a configuration string into a
   `BitSelector`. It accepts names only, joined by `,`, `+` or `|`, and has no `~`. An integer
   raises `BitMaskError`, pointing to `from_value()`, which is the one way in for raw integers.
   The migration guide shows how to convert an astropy-style string such as `'4,8'`. It
   builds only the "any of" part; a selection with `without` or `none_of` comes from a
   dictionary through `select(**...)` (§4.8).

## 7. Phase 3: replacing astropy's functions (W14)

1. **`BitMask.from_flag_name_map(...)` and `to_flag_name_map()`** convert from and to astropy's
   `BitFlagNameMap`.
2. **Deprecated wrappers** in `bitmask.py`: `bitfield_to_boolean_mask`, `interpret_bit_flags`,
   `BitFlagNameMap`, `extend_bit_flag_map` and `InvalidBitFlag`.
   - They keep astropy's exact behavior: the full grammar with `~`, `flip_bits`,
     `good_mask_value`, and counting every set bit.
   - They're built on `BitMask` and issue `AstropyDeprecationWarning`.
   - astropy's `test_bitmask.py` (BSD-3, with attribution) is copied to
     `tests/test_astropy_bitmask.py`, importing the wrappers from `bitmask`. The criterion is
     that it passes.
3. **Migration guide** in the README: every example from astropy's `bitmask.rst`, rewritten and
   doctested, and a table pairing each old function and argument with its replacement.
   The table includes `ImageDQ.SATURATED` → `int(ImageBitMask.SATURATED)`, and each
   `ignore_flags` / `flip_bits` form → a `BitSelector`.

## 8. What a mask instance needs in order to be `NDData.mask` (Q-C)

**What `NDData` does with `mask` today**, from `astropy/nddata`:

- **Slicing:** `mask[item]`.
- **Arithmetic:** `handle_mask`, which defaults to `np.logical_or`.
- **Conversion to numpy masked arrays:** `np.ma.array(data, mask=mask)`. `ccdproc` relies on it
  heavily.
- **Building from a masked array:** `NDData(masked_array)` takes `data.mask`.
- **Writing:** `CCDData.to_hdu` writes `mask.astype(uint8)`.
- **User code:** `data[mask]`, `mask.any()` and `mask.sum()`.

**What was checked** on 2026-12-15, with numpy 2.5.5 and a stand-in class whose `__array__`
returns `flagged()` when asked for `bool`:
- When numpy is asked for a boolean (`np.asarray(m, dtype=bool)` or `np.ma.array(...,
  mask=m)`), it passes `dtype=bool` to `__array__`, so the result is `flagged()`.
- **ufuncs** (`np.logical_or`, `np.logical_not`) and **indexing** call `__array__` with no
  dtype. If that returns the integers, then `logical_or` treats any non-zero value as set,
  undeclared bits included. Worse, `data[m]` becomes *integer fancy indexing*: on the test
  array it raised `IndexError`, and for other values it would silently select the wrong
  elements.

**The conclusion.** To numpy, a mask instance has to behave as the **boolean** array
`flagged()`, the default agreed in Q-C. Its integers are reached explicitly, through `.array`
or by asking for an integer type (Q-U). Everything written for a boolean `mask` then keeps
working without change. The functionality needed:

1. **`__array__(dtype=None)`** (Q-U):
   - with no `dtype`, or `dtype=bool`, it returns `flagged()`;
   - with an integer `dtype`, it returns the bit values, cast to that type. This is what a
     developer who knows they hold a `BitMask` expects from `np.asarray(mask, dtype=int)`;
   - a cast that can't hold every value of `mask.array`'s type (`np.can_cast(...,
     casting='safe')` is False, for example `uint16` to `uint8`) raises `BitMaskError`, so
     that bits can't be lost silently;
   - any other `dtype` (floating point, complex, …) raises `BitMaskError`.

   **Why the integer case is safe enough.** The difference between
   `np.asarray(mask, dtype=bool).astype(int)` (0/1) and `np.asarray(mask, dtype=int)` (bit
   values) is clear to code that knows it holds a `BitMask`, which is all code that uses the
   package on its own. The risk is limited to code written for a boolean mask that receives a
   `BitMask` through `NDData`:
   - **astropy's own `nddata` code** is audited and changed in Phase 5 (§9), so every place
     that converts a mask with an explicit type chooses `.array` or `flagged()`;
   - **downstream code** (`ccdproc`, `photutils`, `specutils`, user scripts) that calls
     `np.asarray(ccd.mask, dtype=<integer type>)` gets bit values once a `BitMask` is stored.
     The APE states this risk (§10), so that those packages can check their code during the
     deprecation period. The two checks above turn the worst cases (narrowing, floats) into
     errors.
2. **`__array_ufunc__`:**
   - **Logical** ufuncs, and any ufunc that mixes it with ordinary arrays, receive the boolean
     view, so they return booleans.
   - `np.bitwise_or` between two instances of the same class returns an instance of that
     class (Q-Z2). Between different classes it raises `BitMaskError`; `NDData` arithmetic
     checks the classes first and falls back to a boolean instead (Q-L, below).
   - `np.bitwise_and` and `np.bitwise_xor` work on the boolean view and return a boolean, as
     they do for boolean arrays (Q-Z2).
3. **The `|` `&` `^` `~` operators** (Q-Z2, provisional: to be revisited once the code is
   written).
   - With another instance of the same class, `|` works on the bits. For `|` the bits and the
     boolean view always agree: a pixel is flagged in `a | b` exactly when it's flagged in `a`
     or in `b`.
   - `&` and `^` always work on the boolean view and return a boolean. On the bits they would
     disagree with it: a pixel with `SATURATED` in `a` and `COSMICRAY` in `b` is flagged in
     both, but its bits in `a & b` are 0. Code written for boolean masks
     (`ccd1.mask & ccd2.mask`, "masked in both") would silently get the bitwise answer.
     Bitwise `&` and `^` remain available on `.array`.
   - With a boolean array, all three work on the boolean view and return a boolean, so the
     bits are dropped (Q-C).
   - `~mask` returns `flagged(invert=True)`.
4. **`__getitem__`.**
   - A slice or an index array returns an instance of the same class, wrapping a view.
   - A single element returns a numpy `bool` (from `flagged()`), so that `if mask[i, j]:` means
     "is it flagged".
   - The integer value of an element is `mask.array[i, j]`.
5. **`__setitem__`** (Q-N).
   - A boolean value is ambiguous: which bit is it? It's refused with `BitMaskError`, whose
     message points to `mask.SATURATED[region] = True`.
   - An integer value, such as `other.array[region]`, or an instance of the same class, is
     copied as it is.
   - **Integers are checked for undeclared bits** (Q-Y), with the same `BitMaskWarning` as
     at creation (§6.4); this is cheap, since only the assigned values are tested. An
     instance of the same class isn't checked again. Writes to `mask.array` directly aren't
     checked, and the docstring of `array` says so.
6. **Properties and methods:**
   - `shape`, `ndim`, `size` and `dtype`, where `dtype` reports `bool`, the view numpy sees,
     and `array.dtype` gives the integer type;
   - `any()`, `all()` and `sum()`, which work on the boolean view;
   - `copy()` (returning an instance of the same class), `__len__` and `__iter__`;
   - **no `astype`** (Q-U). Its meaning would be ambiguous between the boolean view and the
     bit values. Code that assumes an ordinary array then fails with `AttributeError` at that
     call, where it would otherwise get silently wrong values. Callers choose explicitly:
     `mask.flagged().astype(...)` or `mask.array.astype(...)`;
   - **`==` and `!=` work element by element on the boolean view** (Q-V), through
     `NDArrayOperatorsMixin`, like every other operator, so that `np.all(ccd.mask ==
     expected)` keeps working;
   - **`identical(other)`** returns a single `bool`: whether `other` is an instance of the
     same class with equal values (`np.array_equal(self.array, other.array)`);
   - `__repr__`, showing the class and a bit summary.
7. **Building from a masked array** (`NDData(masked_array)`): a mask instance can't be
   recovered from `np.ma` (`ma.mask` is boolean). So for data with a bit mask, the documented
   path is `NDData(data, mask=ImageBitMask(raw))`.

**`NDData` changes in the astropy branch (Phase 5):**

- **`NDDataArray` and `CCDData`** (Q-K, Q-R). `NDDataArray`'s setter in `compat.py`, which
  `CCDData` inherits, keeps a `BitMask` instance and converts everything else to boolean, as
  it does now. A plain integer array is therefore converted when it's set, non-zero being
  True, so `data[mask]` can't do integer indexing. Keeping the integers means wrapping them in
  a `BitMask` instance. A `BitMask` instance with no array is refused with `ValueError`.
- **The base `NDData`** stores any object as its mask, unchecked, and is left alone. A plain
  integer mask stays integers there, as today.
- No new warning is issued. The only change users see is that a `BitMask` instance survives.
- **Default arithmetic:**
  - two instances of the same class are combined with `bitwise_or`;
  - every other combination goes through the boolean view with `logical_or`, which gives a
    boolean and drops the bits (Q-C);
  - two instances of different classes also fall back to a boolean, and issue a
    `BitMaskWarning` saying the bits were dropped (Q-L).
- **Slicing** works with no change, through `__getitem__`.
- **An audit of mask conversions (Q-U).** Every place in `astropy/nddata` that converts a mask
  with an explicit type (`.astype(...)`, `np.asarray(..., dtype=...)`, `np.array(...,
  dtype=...)`) is found and given an explicit choice of `.array` or `flagged()` for a `BitMask`
  instance. `CCDData.to_hdu`'s `self.mask.astype(np.uint8)` (`ccddata.py`, line 399) is the
  known case, and is replaced by the `write` rules below. Without `astype`, any case the audit
  misses fails with `AttributeError` in the tests, not silently.
- **`CCDData` and FITS (Q-E):**
  - `write`:
    - a boolean mask is written as 0/1;
    - a plain integer mask was already converted to boolean when it was set (Q-K), so it too
      is written as 0/1. This replaces the earlier Q-E rule that it be written as its own
      integers, and is what `CCDData` does today;
    - a `BitMask` instance is written as its integers, with the `to_header()` cards.
  - `read`:
    - a mask HDU without definition cards gives a **boolean** mask, non-zero being True, as
      now. A plain integer mask written earlier therefore reads back as a boolean, which is
      the sense `CCDData` gives a mask today;
    - with definition cards and `mask_bitmask=SomeBitMask`, the cards are validated and a
      `SomeBitMask(raw)` is returned, with the undeclared-bit check;
    - with cards but no class given, a boolean mask, as now (Q-M). The integers stay
      available by reading the HDU directly.
- **Deprecating `flags`:** `AstropyDeprecationWarning` on `NDData(flags=...)`, on reading or
  setting `.flags`, on `FlagCollection`, and on `hdu_flags`. Each points to a `BitMask`
  instance in `mask`.

## 9. Phase 4 and Phase 5

**Phase 4: documentation.**
- Update the README, the docstrings and `CHANGELOG.md`.
- Re-run `bitmask_vs_nddata/` and update `bitmask_vs_nddata.md` to compare the new design.
- Complete the README: the usage guide for Design A and the migration guide from Phase 3.
- Add an "Interface choices" section that covers `~`, `invert` against `~mask`, the
  difference between not testing a bit and rejecting pixels that have it (the old `exclude`
  and `and_not`), why bits are never compared by value, and undeclared bits.

**Phase 5: an astropy branch at `~/Work/packages/astropy/astropy`.** It contains:
- `bitmask.py` copied in;
- this repo's `tests/test_bitmask.py` added as a new file beside astropy's own
  `test_bitmask.py`, which stays to test the deprecated wrappers;
- the changes to `NDData`, `NDDataArray`, `NDArithmeticMixin` and `CCDData` listed in §8,
  including the audit of mask conversions (Q-U);
- the deprecations;
- tests: the existing `nddata` tests pass with the deprecation warnings filtered, plus new
  tests for `BitMask` instances as masks through slicing, arithmetic, `np.ma`, and a FITS
  round trip.

It becomes the APE's draft pull request.

## 10. Phase 6: the APE (outline)

It is Standard Track, `APE<n>.rst`, based on `APEtemplate.rst`.

- **Detailed description:**
  - the problems;
  - usage examples, for point (1), including the class-and-instance design (§5);
  - the benefits, for point (2);
  - the `NDData` design in §8, for point (3);
  - the interface choices.
- **Backward compatibility and deprecation**, for point (4):
  - the wrappers, `flags`, `FlagCollection` and `hdu_flags` are deprecated in release N;
  - they are removed in the first major release at least a year later;
  - the deliberate changes in behavior are listed;
  - **the remaining risk for downstream code (Q-U):** `NDDataArray.mask` and `CCDData.mask`
    are no longer always a boolean array. Code that converts a mask with an explicit integer
    type gets bit values once a `BitMask` is stored, and code that calls `mask.astype(...)`
    gets `AttributeError`. Indexing, `np.ma`, ufuncs and `dtype=bool` are unaffected.
- **Open questions for the community:**
  - the undeclared-bit policy (§6.4);
  - reserved names (Q-O): which names a bit may not take, given that flags are attributes of
    the mask class, and how the class can gain methods later without breaking existing
    definitions.
- **Future work:** Array API support (Q-S).
- **Alternatives:**
  - extend `BitFlagNameMap` instead;
  - two classes, a definition and a separate array class (the current `BitMaskArray`, or a
    generated `ImageBitMask.Array`);
  - flags in a namespace (`mask.bit.SATURATED`), which avoids reserved names;
  - only fix the edge cases;
  - keep `bitmask` as an affiliated package. This one stays viable, by the first constraint in
    §1.
- **Before submitting:** post to astropy-dev, and survey who uses the APIs being deprecated.

## 11. Decisions so far

| | Decision |
|---|---|
| Q1 | Unsigned by default. FITS is fine with this (§13). |
| Q2 | Case-sensitive, and any case allowed |
| Q3, Q-A | No `~` outside the deprecated wrappers; `parse()` returns a `BitSelector` (names only, Q-Z3) |
| Q4 | `Bit(description, retired=True)` (Q-Z4) |
| Q5 | `invert`, not `good` |
| Q6 | A drop-in file for `astropy.nddata.bitmask`, in a package that stays self-contained (§1) |
| Q7 | `mask` may be a bit mask, and `flags` is deprecated (§8) |
| Q8 | Breaking changes here directly; `dc3` is left alone for now |
| Q9 | `info(format='long' \| 'table')` |
| Q-B | Astropy's style, keeping `"""` alone on its own line and the logic conventions |
| Q-C | A mask instance is the boolean `flagged()` to numpy; combining it with a boolean gives a boolean |
| Q-D | No output `dtype` |
| Q-E | Definition cards mark a bit mask; in `NDDataArray` and `CCDData` a plain integer mask is boolean (Q-K) |
| Q-F | Retired bits count when reading; undeclared bits warn when an array is given to a mask and are ignored afterwards; open in the APE |
| Q-G | Follow astropy `main`'s floors |
| Q-H | Leave `dc3` alone |
| Q-I | Direct attributes; generated properties returning a lazy `BitPlane` (§5) |
| Q-J | A retired bit can be cleared, but not set |
| Q-K | A plain integer `mask` is converted to boolean when it's set (scope: Q-R) |
| Q-L | Different definitions in arithmetic fall back to boolean, with a `BitMaskWarning` |
| Q-M | Definition cards but no class given: read as a boolean mask |
| Q-N | `mask[region] = True` is refused; integers are copied as they are |
| Q-O | Only `BitMask`'s own names are reserved for now; the rest is an open question in the APE |
| Q-P | A `BitPlane` is a live view, documented as one |
| Q-Q, Q-T | Superseded by Design A: no generated array class, one class per definition |
| Q-R | Only `NDDataArray` (and so `CCDData`) changes; base `NDData` is left alone, with no new warning |
| Q-S | numpy only for now; integer work limited to operations the Array API standard also defines; Array API support is future work in the APE |
| Q-U | `__array__`: boolean by default, bit values for an integer type (lossy casts and other types raise); no `astype`; astropy's `nddata` conversions audited in Phase 5; the downstream risk stated in the APE |
| Q-V | `==` and `!=` work element by element on the boolean view; `identical()` compares whole masks |
| Q-W1 | The class methods' raw-array argument is renamed `array` (the `value=` keyword it made room for was then dropped by Q-W3) |
| Q-W2 | `ImageBitMask.SATURATED` is a `BitSelector`, not an integer; `int()` gives its value |
| Q-W3 | Option (a): one `flag=` argument taking names or a `BitSelector`; no `exclude`, `and_not` or `value` keywords; `int()` replaces `BitMask.value` |
| Q-W4 | Chained `any_of(...).without(...).none_of(...)` and `select(any_of=..., without=..., none_of=...)`, with the same words; `flag=` stays the argument name |
| `Bit` | `Bit` declares a bit; `BitSelector` is the separate class for selections |
| Q-X | Instance forms keep `select=` (and `flagged_bits` its `index`) |
| Q-Y | Integers assigned with `mask[...] = ...` are checked for undeclared bits; direct writes to `.array` aren't |
| Design A | One class: `ImageBitMask` interprets; `ImageBitMask(raw)`, `ImageBitMask(shape=...)` or `ImageBitMask()` holds the data; shared methods via `sharedmethod` (§5) |
| Returns | Methods that change an instance's values return `None` |
| Q-Z1 | `BitSelector` moves to Phase 1 (§4.8); the one pass uses its two integers |
| Q-Z2 | Provisional, to revisit after coding: only `\|` works on the bits between two masks of the same class; `&` and `^` use the boolean view |
| Q-Z3 | `parse()` accepts names only; `from_value()` is the one way in for integers |
| Q-Z4 | `Bit(description, *, position=None, retired=False)`; the all-or-none rule covers `position` only |
| Q-Z5 | A metaclass, `BitMaskMeta`, refuses reassigning or deleting bit attributes, `bits` and `prefix` on the class |

## 12. Open questions

None at the moment. Q-Z2 is decided provisionally, and is revisited at the end of Phase 1,
when the operators exist (§14).

**Q-O, for the APE.** This is recorded here so that the APE can present it, and isn't decided
in this repo (§4.4 reserves only `BitMask`'s own names):
- Because flags are attributes of the mask class, adding a method to `BitMask` in a later
  release could collide with a bit name someone has already declared.
- The candidates:
  - reserve only the class's own names, as now, and treat a new method as a breaking change;
  - reserve the public names of `numpy.ndarray` (70 in numpy 2.5, of which only `T` is upper
    case), at the cost of a guard tied to numpy;
  - reserve the array attributes defined by the Array API standard (`dtype`, `device`, `mT`,
    `ndim`, `shape`, `size`, `T`, `to_device`), which are library-neutral but few;
  - recommend upper-case bit names by convention, which avoids almost every collision without
    a rule.

## 13. FITS and unsigned types (the follow-up to Q1)

Checked with astropy 8.0.3 on 2026-12-15:
- **`uint8`** is stored natively (`BITPIX = 8`).
- **`uint16`, `uint32` and `uint64`** are stored with the standard `BZERO` offset. Astropy reads
  each back unchanged with its default `uint=True`.
- **`int8`** is also written and read back correctly, so the `minimum_dtype` comment is out of
  date.
- **The caveat:** a reader that ignores the unsigned convention (`uint=False`, and possibly some
  other software) gets floating-point values, and with `uint64` the high bits can be lost.

## 14. Order and verification

```
Phase 0 ─▶ Phase 1 ─▶ Phase 2 ─▶ Phase 3 ─▶ Phase 4 ─▶ Phase 5 ─▶ Phase 6
```

**After every phase:**
- `uv run pytest` passes, including the README doctests and, from Phase 3, the copied astropy
  tests;
- `uv run ruff check` and `uv run ruff format --check` are clean;
- the `bitmask_vs_nddata` scripts run.

**From Phase 0 on:** the dependency floors are also tested with
`uv run --resolution lowest-direct pytest`.

**Phase-specific checks:**
- **Phase 1:** `timing.py` shows `bitmask` within 1.5× of astropy; then revisit Q-Z2 with
  the user, using the implemented operators.
- **Phase 3:** every `bitmask.rst` example has a doctested equivalent.
- **Phase 5:** the `nddata` tests pass in the astropy branch.
