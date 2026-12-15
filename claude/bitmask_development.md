# `BitMask` and `BitMaskArray`: Development Report

**Purpose.** This report covers where `dc3/core/bitmask.py` stands, as groundwork for moving it
into a stand-alone package. It sets out what was built and why, how the module is tied to `dc3`,
the defects found on review, and what the extraction needs decided. It summarizes
[`dc3-python-implementation.md`](dc3-python-implementation.md) (Phase 1, `dc3/core/bitmask.py`,
and the change-log entries for 2026-09-17), which remains the record of decisions.

**Written** 2026-12-11. The suite passes with **571 tests**.

---

## 1. Status at a glance

| Item | State |
|---|---|
| `dc3/core/bitmask.py` (791 lines) | ✅ Complete for `dc3`'s current needs. Unchanged in design since 2026-09-17 |
| Tests | `dc3/tests/test_bitmask.py`: 24 test functions, one of them parametrized over 7 × 8 name and description lengths |
| Only consumer | `dc3/spectra.py`: `SpectrumBitMask` (prefix `SPCBIT`, 10 bits) and `SpectrumMask` |
| Datamodel | Not yet written. Nothing in `dc3` writes a mask to a file, so the header path is exercised only by tests |

`SpectrumBitMask` has grown from 7 bits to 10. `UNMATCHED`, `SAMP_JUMP`, `RES_JUMP` and
`TPL_MASKED` were each appended at the end, as the ordering rule requires (§2.2).

---

## 2. What was built

### 2.1 Origin

The module is adapted from PypeIt's `pypeit/core/bitmask.py` and
`pypeit/images/bitmaskarray.py` (BSD-3). The module docstring and `licenses/README.rst` both say
so. The plan (Phase 1, "Bitmasks") asked for both classes: `BitMask` for the definitions, and
`BitMaskArray` so that flags read by name (`mask.CR`) rather than through
`flagged(arr, flag='CR')`.

### 2.2 Design

**`BitMask` holds the definitions and works on raw integers.**

- **Bits are declared as a class-level mapping** of name to description:
  `bits = {'NODATA': '...', ...}`. PypeIt passes parallel lists to the constructor instead,
  which must be kept in step. This mirrors how `ParSet` declares its fields.
- **A bit's value is its position in the mapping.** Order is part of the datamodel: inserting a
  bit anywhere but the end renumbers every later bit, and changes the meaning of every mask
  already written.
- **Every operation is a class method.** A `BitMask` holds no instance state, so it is never
  instantiated in practice. The operations:
  - `bit`, `keys`, `all_keys`, `is_retired`;
  - `flagged(value, flag, exclude, and_not)`, `flagged_bits`;
  - `turn_on`, `turn_off`, `toggle`, `consolidate`, `unpack`;
  - `minimum_dtype`, `info`.
- **FITS header support:**
  - `to_dict` gives keyword → name;
  - `to_header` writes one card per bit, `{prefix}{nn}` = name, with the description as the
    card comment;
  - `parse_header` reads them back;
  - `validate_header` checks them.

**`BitMaskArray` pairs an integer array with its `BitMask`.** A subclass sets
`bitmask = SomeBitMask`.

- Attribute access returns a boolean array: `mask.NODATA`.
- `turn_on(flag, select)` and `turn_off(flag, select)` modify the array in place.
- `flagged`, `flagged_bits`, `__getitem__`/`__setitem__`, `shape`, `dtype` and `to_header`
  pass through to the array or the `BitMask`.

### 2.3 Decisions and their reasons

These are the parts of the module that are not in PypeIt, and the reasons for them.

- **`BitMaskArray` is a plain wrapper, not a `DataContainer`.** In PypeIt it is one, which would
  have tied adopting it to the still-open datamodel decision. Here it holds an array and knows
  what its bits mean, and writing it to a file is left to the datamodel. This makes it easy to
  extract: it has no I/O base class.
- **Bits are retired, never removed.** Removing a bit renumbers every later one. PypeIt reserves
  a position with repeated `'NULL'` keys, which a `dict` can't hold. Here, a bit is retired by
  prefixing its description with `RETIRED_BIT_PREFIX = '[RETIRED]'`.
  - The bit keeps its position.
  - It is left out of `keys()`, and raises if used.
  - **It keeps its description**, because a file written before the retirement still has the
    bit set. An earlier draft set the description to `None`, and was reversed on 2026-09-17
    because that erased what an old file's bit meant.
- **`keys()` and `all_keys()` mean different things.** `keys()` lists the bits you may *use*.
  `all_keys()` gives the *layout*, and the header records `all_keys()`. Getting this wrong
  defeats the purpose: if the header left out retired bits, every file written before a
  retirement would fail `validate_header`, which is exactly the case retirement exists to
  support. A test pins it.
- **`validate_header` replaces PypeIt's `from_header`.** Since bits are declared on the class,
  rebuilding a `BitMask` from a file is less useful than checking the file against the
  declaration. It refuses a file that disagrees, and lists each bit that differs. A mask written
  under different definitions still reads without error but means something else, which is the
  one failure that must not pass silently.
- **Long descriptions are truncated deliberately.** `_fits_comment` works out the room left on
  the 80-character card, which depends on the length of the name, and truncates with `...`.
  Otherwise astropy truncates with a warning on every write. The tests sweep name and
  description lengths.
- **`minimum_dtype` never returns `int8`**, because astropy cannot write it. For fewer than 8
  bits it returns `int16`, or `uint8` when unsigned is asked for.
- **`select=None` in `turn_on`/`turn_off` becomes `Ellipsis`.** NumPy reads `None` as `newaxis`,
  so passing it through would add an axis.

---

## 3. Ties to `dc3`

The module is already nearly independent:

| Tie | Detail | Proposed treatment |
|---|---|---|
| Exceptions | `DC3BitMaskError`, `DC3CodingError` | The package's own. Nothing in `dc3` catches them by type |
| `astropy.io.fits` | Only in the header methods | Make it an optional extra with a lazy import, or keep it if FITS is central to the package |
| `numpy` | Throughout | Required |
| Docstrings | `.. include:: ../include/links.rst`, and examples that use `dc3`'s bit names | Rewrite with neutral examples |
| Attribution | PypeIt, BSD-3 | Ship PypeIt's license and the note |

What stays in `dc3`: `SpectrumBitMask`, `SpectrumMask`, and the rule that the order of
`SpectrumBitMask.bits` is part of the datamodel.

---

## 4. Defects found on review

Each was confirmed against the current code on 2026-12-11. None affects `dc3` today: its only
mask has 10 bits and a 6-character prefix. A general-purpose package would meet all of them.

1. **The 64-bit limit is never enforced.** The check is in `BitMask.__init__`. Every operation
   is a class method and nothing instantiates a `BitMask`, so the check never runs. A class
   declaring 70 bits is accepted, and `keys()` returns all 70.
   `test_too_many_bits_is_a_coding_error` passes only because it instantiates the class
   explicitly. The check belongs in `__init_subclass__`, so it runs when the class is declared.
2. **Bit 63 of a signed mask overflows.** With 64 bits, `minimum_dtype()` returns `int64`, and
   `turn_on(array, 'B63')` raises `OverflowError: Python int too large to convert to C long`.
   `1 << 63` does not fit a signed 64-bit integer. There are three possible fixes:
   - use `uint64` once the sign bit is needed;
   - cap signed masks at 63 bits;
   - build the bit value with the array's dtype, `np.array(1, dtype) << n`.
3. **`flagged_bits` returns `[]` for any negative value.** It returns early on `value <= 0`. In a
   signed mask whose top bit is set, the value is negative, so the bits that are set are not
   reported. The early return should be `value == 0`, with the bits tested by unsigned view.
4. **Header keywords can exceed 8 characters, and nothing checks.** The keyword is the prefix
   plus a zero-padded index. A 7-character prefix with more than 10 bits gives 9-character
   keywords. astropy then writes HIERARCH cards and emits one `VerifyWarning` per bit (64 for
   the test case). `ParSet` documents and test-checks `card_prefix` ≤ 7; `BitMask.prefix` has
   neither.
   - The limit is `len(prefix) + len(str(nbits - 1)) ≤ 8`.
   - It should be checked when the class is declared, alongside item 1.
   - It isn't only about a long prefix: adding bits can push the index from one digit to two.
5. **`minimum_dtype(asuint=True)` is one bit too cautious.** It tests `nbits < 8`, so exactly 8
   bits get `uint16` where `uint8` fits. The signed branch is unaffected, since it never uses
   `int8`. This is harmless, but a stand-alone package should use `<=` for the unsigned types.

Smaller points, not defects:

- `consolidate` modifies its argument in place and also returns it. Every other operation on raw
  values returns a new value. This should be documented, or changed.
- `BitMaskArray` adopts an existing array without copying it and without checking that its dtype
  is wide enough for the declared bits.
- Reading a retired bit as an attribute (`mask.OLDBIT`) raises `DC3BitMaskError`, not
  `AttributeError`. That is arguably right, but it means `hasattr` raises instead of returning
  False.
- `BitMaskArray` has no `__repr__` and no `__array__`. It cannot be passed directly to NumPy
  functions; you go through `.mask`.

---

## 5. Open questions

- **The datamodel.** How a mask is written (one extension per mask array, header cards from
  `to_header`, and `validate_header` on read) is unsettled until the datamodel decision is made
  (record, "The datamodel decision"). The plan says that, if the split I/O/validation design
  wins, `BitMaskArray` "should sit on the I/O layer". As a plain wrapper it can sit anywhere.
- **Generated bitmask documentation.** The plan requires bitmask documentation to be generated
  by reflection, as PypeIt's `build_datacontainer_datamodels.py` does. Nothing generates it yet.
  `info()` prints to the terminal only. A `to_rst_table()` like `ParSet`'s would be the obvious
  addition, and belongs in the package.
- **Recording a version in the header.** `validate_header` compares names and positions, which
  catches insertion, removal and renaming. It cannot catch a bit whose *meaning* changed while
  its name stayed the same. Whether a declared version or a hash of the descriptions should also
  be recorded is open.

---

## 6. Toward a stand-alone package

**Proposed contents.** `BitMask`, `BitMaskArray`, `RETIRED_BIT_PREFIX` and `_fits_comment`, with
`test_bitmask.py` carried across almost unchanged. It is the smallest and least coupled of the
three candidates. It could also sit beside `ParSet` in one "declarative metadata" package rather
than standing alone, since both share the class-declaration style, FITS-header round trips and
generated documentation.

**Dependencies.** `numpy` is required. `astropy` is optional, for headers.

**Before extraction.**

- Move the bit-count and keyword-length checks to class declaration (§4 items 1 and 4).
- Fix the sign-bit handling (items 2 and 3).
- Add `to_rst_table`.

Each is small and testable.

**Migration in `dc3`.** Change the import in `dc3/spectra.py` and the exception types in tests.
Nothing else in `dc3` touches the module.

**Decisions for you.**

1. A package of its own, or shared with `ParSet`.
2. Whether signed masks stay the default, as they are in PypeIt. FITS stores unsigned integers
   only through the `BZERO` offset convention, which astropy handles. Unsigned by default would
   remove items 2 and 3.
3. Whether retirement by description prefix is kept, or replaced by an explicit marker such as a
   `Retired('description')` value wrapper. The prefix is simple and readable in the header, but
   it is a convention inside a string.
4. Whether to record a definition version in the header (§5).

---

## Change log

- **2026-12-11** — Created, at the user's request, as one of three reports preparing the
  extraction of `dc3` components into stand-alone packages. The five defects in §4 were
  confirmed against the code with a scratch script; no code was changed.
