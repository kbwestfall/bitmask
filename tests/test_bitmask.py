# Licensed under a 3-clause BSD style license - see LICENSE.md
"""
Tests for :class:`~bitmask.BitMask`, :class:`~bitmask.BitSelector` and
:class:`~bitmask.BitPlane`.
"""

import itertools
import pickle

import numpy as np
import pytest
from numpy.testing import assert_array_equal

from astropy.io import fits
from bitmask import (
    RETIRED_BIT_PREFIX,
    BitMask,
    BitMaskCodingError,
    BitMaskError,
    BitMaskWarning,
    BitPlane,
    BitSelector,
)


class ExampleBitMask(BitMask):
    """A mask with a retired bit, to exercise the value-stability rule."""

    prefix = "EXBIT"
    bits = {
        "NODATA": "Pixel has no data",
        "CR": "Pixel contaminated by a cosmic ray",
        "OLDFLAG": f"{RETIRED_BIT_PREFIX} Pixel was rejected by a since-removed test",
        "LOWSNR": "Pixel has low signal-to-noise",
    }


class OtherBitMask(BitMask):
    """A second definition, to check that definitions are not mixed."""

    bits = {"NODATA": "Pixel has no data", "CR": "Pixel hit by a cosmic ray"}


class ImageBitMask(BitMask):
    """The seven-bit CCD mask of the comparison scripts."""

    prefix = "MASK"
    bits = {
        "NODATA": "Pixel has no data",
        "BPM": "Pixel marked as bad by instrument team",
        "MINCOUNTS": "Pixel below instrument minimum value",
        "SATURATED": "Pixel is saturated",
        "COSMICRAY": "Pixel is affected by a cosmic ray",
        "NOTFINITE": "Pixel value is not finite",
        "USER": "Pixel masked by user",
    }


class Full64BitMask(BitMask):
    """A mask using all 64 bits, so that bit 63 is the sign bit of int64."""

    prefix = "F"
    bits = {f"B{i}": f"Bit {i}" for i in range(64)}


# ----------------------------------------------------------------------
# Declaration
# ----------------------------------------------------------------------
def test_bit_positions_follow_declaration_order():
    """The bit position is the position in the declaration."""
    assert ExampleBitMask.bit("NODATA") == 0, "First declared bit is not bit 0"
    assert ExampleBitMask.bit("CR") == 1, "Second declared bit is not bit 1"
    assert ExampleBitMask.bit("LOWSNR") == 3, (
        "A retired bit did not hold its position; the bits after it shifted"
    )


def test_retired_bits_are_excluded_but_hold_their_place():
    """
    A retired bit keeps its position so that stored masks stay interpretable.

    Removing it outright would renumber every later bit and silently
    reinterpret every mask already written to a file.
    """
    assert ExampleBitMask.keys() == ["NODATA", "CR", "LOWSNR"], (
        "Retired bit was not excluded from the bits that can be set"
    )
    assert ExampleBitMask.all_keys() == ["NODATA", "CR", "OLDFLAG", "LOWSNR"], (
        "Retired bit was dropped from the full layout rather than kept in place"
    )
    assert ExampleBitMask.nbits == 4, (
        "nbits should count the retired bit, since it still occupies a position"
    )
    assert ExampleBitMask.is_retired("OLDFLAG"), (
        "Retired bit was not recognized as retired"
    )
    assert not ExampleBitMask.is_retired("CR"), "A live bit was reported as retired"


def test_retired_bit_can_be_read_and_cleared_but_not_set():
    """
    A retired bit can be tested and cleared, but never set again.

    Files written before the retirement may have it set, so reading it must
    work; setting it would put it into a new file.
    """
    values = np.array([0, 4, 5], dtype=np.uint8)
    assert_array_equal(
        ExampleBitMask.flagged(values, flag="OLDFLAG"),
        [False, True, True],
        err_msg="A retired bit could not be tested by name",
    )
    assert_array_equal(
        ExampleBitMask.turn_off(values, "OLDFLAG"),
        [0, 0, 1],
        err_msg="A retired bit could not be cleared",
    )
    with pytest.raises(BitMaskError, match="Retired"):
        ExampleBitMask.turn_on(values, "OLDFLAG")
    with pytest.raises(BitMaskError, match="Retired"):
        ExampleBitMask.toggle(values, "OLDFLAG")
    assert_array_equal(
        ExampleBitMask.flagged(values),
        [False, False, True],
        err_msg="With no flag, a retired bit should not be tested (until Phase 2)",
    )


def test_retired_bit_keeps_its_description():
    """
    Retiring a bit must not discard what it meant.

    A mask written before the bit was retired still has it set, so reading that
    file requires knowing what the bit recorded.
    """
    descr = ExampleBitMask.bits["OLDFLAG"]
    assert descr.startswith(RETIRED_BIT_PREFIX), (
        "Retirement is not marked in the description"
    )
    assert "since-removed test" in descr, (
        "The original meaning of the bit was lost when it was retired"
    )


def test_unknown_bit_is_rejected():
    """An undeclared bit name is an error, not a silently ignored no-op."""
    with pytest.raises(BitMaskError, match="not a bit of"):
        ExampleBitMask.bit("NO_SUCH_BIT")
    with pytest.raises(BitMaskError, match="Unrecognized"):
        ExampleBitMask.flagged(np.zeros(3, dtype=int), flag="NO_SUCH_BIT")


def test_too_many_bits_fails_when_the_class_is_declared():
    """More than 64 bits cannot fit in the mask value."""
    with pytest.raises(BitMaskCodingError, match="at most 64"):

        class TooMany(BitMask):
            bits = {f"B{i}": f"Bit {i}" for i in range(65)}


def test_sixty_four_bits_are_allowed():
    """Exactly 64 bits fill a 64-bit integer and are accepted."""
    assert Full64BitMask.nbits == 64, "A 64-bit declaration did not count 64 bits"
    assert Full64BitMask.keys()[-1] == "B63", "The last of 64 bits is not bit 63"


@pytest.mark.parametrize(
    "name",
    ["1BAD", "BAD NAME", "BAD-NAME", "class", "", "B" * 69],
)
def test_invalid_bit_names_fail_when_the_class_is_declared(name):
    """
    A bit name must be an identifier of at most 68 characters.

    Each bit becomes an attribute of its class, so a name that cannot be an
    attribute would make the bit unreachable.
    """
    declared = name
    with pytest.raises(BitMaskCodingError, match="bit name"):

        class Invalid(BitMask):
            bits = {declared: "A bit"}


def test_bit_names_may_use_any_case():
    """Names are case-sensitive and may be lower or mixed case."""

    class Mixed(BitMask):
        bits = {"low": "Lower case", "Mixed": "Mixed case", "B" * 68: "Longest allowed"}

    assert Mixed.bit("Mixed") == 1, "A mixed-case name was not accepted"
    with pytest.raises(BitMaskError, match="Unrecognized"):
        Mixed.flagged(0, flag="LOW")


@pytest.mark.parametrize(
    "name", ["flagged", "shape", "array", "any_of", "select", "keys"]
)
def test_bit_names_cannot_replace_bitmask_attributes(name):
    """A bit named like a BitMask attribute would replace it, so it is refused."""
    declared = name
    with pytest.raises(BitMaskCodingError, match="BitMask attribute"):

        class Shadowing(BitMask):
            bits = {declared: "A bit"}


def test_bit_names_cannot_replace_the_class_own_attributes():
    """A bit with the name of a method in the class body is refused."""
    with pytest.raises(BitMaskCodingError, match="class body"):

        class Shadowing(BitMask):
            bits = {"bad_pixels": "A bit"}

            def bad_pixels(self):
                return self.flagged()


def test_definition_cannot_be_changed_after_declaration():
    """
    bits, prefix and the bit attributes are fixed once the class exists.

    Changing them would bypass the checks made at declaration, and would
    reinterpret every mask built from the class.
    """
    with pytest.raises(TypeError):
        ExampleBitMask.bits["NEW"] = "A new bit"
    with pytest.raises(AttributeError, match="cannot be reassigned"):
        ExampleBitMask.bits = {}
    with pytest.raises(AttributeError, match="cannot be reassigned"):
        ExampleBitMask.prefix = "OTHER"
    with pytest.raises(AttributeError, match="cannot be reassigned"):
        ExampleBitMask.CR = 2
    with pytest.raises(AttributeError, match="cannot be deleted"):
        del ExampleBitMask.CR
    assert ExampleBitMask.CR == BitSelector(ExampleBitMask, "CR"), (
        "A refused assignment still changed the bit attribute"
    )


def test_inherited_bit_attributes_are_locked():
    """A subclass's inherited bits are locked as well as its own."""

    class Extended(ExampleBitMask):
        bits = {**ExampleBitMask.bits, "EXTRA": "A further bit"}

    with pytest.raises(AttributeError, match="cannot be reassigned"):
        Extended.CR = 2
    assert Extended.bit("EXTRA") == 4, "The extra bit was not added after the others"
    assert Extended.CR.bitmask is Extended, (
        "An inherited bit selected the parent's bits"
    )


def test_bits_a_subclass_does_not_declare_are_not_its_attributes():
    """A subclass that declares fewer bits does not have the others."""

    class Reduced(ExampleBitMask):
        bits = {"NODATA": "Pixel has no data"}

    with pytest.raises(AttributeError, match="no bit"):
        Reduced.CR


def test_bits_are_discoverable():
    """Each bit is a documented attribute, so dir() and help() show it."""
    assert "CR" in dir(ExampleBitMask), "A bit is missing from dir()"
    assert ExampleBitMask.__dict__["CR"].__doc__ == ExampleBitMask.bits["CR"], (
        "A bit attribute's docstring is not the bit's description"
    )


# ----------------------------------------------------------------------
# Integer types
# ----------------------------------------------------------------------
def test_minimum_dtype_is_unsigned_by_default():
    """Unsigned types are the default; signed ones are asked for."""
    assert ExampleBitMask.minimum_dtype() == np.uint8, (
        "A four-bit mask should use uint8"
    )
    assert ExampleBitMask.minimum_dtype(signed=True) == np.int8, (
        "A signed four-bit mask should use int8, which FITS can store"
    )


@pytest.mark.parametrize(
    ("nbits", "signed", "unsigned"),
    [
        (1, np.int8, np.uint8),
        (7, np.int8, np.uint8),
        (8, np.int16, np.uint8),
        (9, np.int16, np.uint16),
        (15, np.int16, np.uint16),
        (16, np.int32, np.uint16),
        (17, np.int32, np.uint32),
        (31, np.int32, np.uint32),
        (32, np.int64, np.uint32),
        (33, np.int64, np.uint64),
        (64, np.int64, np.uint64),
    ],
)
def test_minimum_dtype_at_each_boundary(nbits, signed, unsigned):
    """
    Each type is used up to the number of bits it holds, and no further.

    An unsigned type of n bits holds n bits.  A signed type keeps its sign
    bit free below 64 bits, so int8 holds 7, int16 15 and int32 31.
    """

    class Sized(BitMask):
        bits = {f"B{i}": f"Bit {i}" for i in range(nbits)}

    assert Sized.minimum_dtype(signed=True) == signed, (
        f"{nbits} signed bits should use {signed.__name__}"
    )
    assert Sized.minimum_dtype() == unsigned, (
        f"{nbits} unsigned bits should use {unsigned.__name__}"
    )


@pytest.mark.parametrize("signed", [False, True])
@pytest.mark.parametrize("nbits", range(1, 65))
def test_minimum_dtype_holds_every_bit(nbits, signed):
    """
    For any number of bits, the minimum type can hold the highest one.

    Using a bit that does not fit in the value's type raises, so setting the
    highest bit in an array of the minimum type checks that it is wide
    enough.
    """

    class Sized(BitMask):
        bits = {f"B{i}": f"Bit {i}" for i in range(nbits)}

    value = np.zeros(1, dtype=Sized.minimum_dtype(signed=signed))
    top = f"B{nbits - 1}"
    value = Sized.turn_on(value, top)
    assert Sized.flagged_bits(value[0]) == [top], (
        f"With {nbits} bits, the highest bit did not survive in {value.dtype}"
    )


@pytest.mark.parametrize("dtype", [np.int8, np.uint8, np.uint16, np.uint32, np.uint64])
def test_every_minimum_dtype_survives_a_fits_file(dtype, tmp_path):
    """FITS stores each type the masks use, int8 and the unsigned types included."""
    f = tmp_path / "mask.fits"
    values = np.array([0, 1, np.iinfo(dtype).max], dtype=dtype)
    fits.PrimaryHDU(data=values).writeto(f)
    with fits.open(f) as hdu:
        assert hdu[0].data.dtype == dtype, (
            f"{np.dtype(dtype)} did not read back as itself"
        )
        assert_array_equal(
            hdu[0].data,
            values,
            err_msg=f"{np.dtype(dtype)} values changed in a FITS file",
        )


# ----------------------------------------------------------------------
# Operations on raw values
# ----------------------------------------------------------------------
def test_turn_on_off_and_toggle():
    """Bits can be set, cleared and inverted, preserving the dtype."""
    value = np.zeros(4, dtype=np.int16)
    value = ExampleBitMask.turn_on(value, "CR")
    assert_array_equal(value, 2, err_msg="Setting bit 1 did not give a value of 2")
    assert value.dtype == np.int16, "Setting a bit changed the array dtype"

    value = ExampleBitMask.turn_on(value, ["NODATA", "LOWSNR"])
    assert_array_equal(
        value, 1 + 2 + 8, err_msg="Setting several bits at once gave the wrong value"
    )

    value = ExampleBitMask.turn_off(value, "CR")
    assert_array_equal(value, 1 + 8, err_msg="Clearing a bit gave the wrong value")

    value = ExampleBitMask.toggle(value, "CR")
    assert_array_equal(value, 1 + 2 + 8, err_msg="Toggling an unset bit did not set it")


def test_class_operations_do_not_change_their_input():
    """The class forms return new values and leave the input alone."""
    value = np.array([0, 1, 2], dtype=np.uint8)
    ExampleBitMask.turn_on(value, "LOWSNR")
    ExampleBitMask.consolidate(value, "NODATA", "LOWSNR")
    assert_array_equal(value, [0, 1, 2], err_msg="A class operation changed its input")


def test_operations_on_python_integers():
    """A single Python integer works and stays a Python integer."""
    assert ExampleBitMask.turn_on(0, "CR") == 2, "Setting a bit of an int failed"
    assert ExampleBitMask.flagged(2, flag="CR") is True, (
        "Testing an int did not give a bool"
    )
    assert ExampleBitMask.flagged(0) is False, (
        "An unflagged int was reported as flagged"
    )


def test_array_like_values_are_accepted():
    """Anything np.asarray turns into integers can be given as values."""
    assert_array_equal(
        ExampleBitMask.flagged([0, 2, 3], flag="CR"),
        [False, True, True],
        err_msg="A list of values was not accepted",
    )
    assert_array_equal(
        ExampleBitMask.turn_on((0, 1), "CR"),
        [2, 3],
        err_msg="A tuple of values was not accepted",
    )


@pytest.mark.parametrize(
    "values", [np.zeros(3, dtype=float), [0.5, 1.0], True, np.array([True])]
)
def test_non_integer_values_are_rejected(values):
    """Mask operations on floats or booleans are an error."""
    with pytest.raises(BitMaskError, match="integer"):
        ExampleBitMask.flagged(values, flag="CR")


def test_flagged_with_selectors():
    """flagged supports any-of, without, and none-of selections."""
    B = ExampleBitMask
    value = np.array([0, 1, 2, 3], dtype=np.int16)  # none, NODATA, CR, both
    assert_array_equal(
        B.flagged(value),
        [False, True, True, True],
        err_msg='Flagging with no bits named did not report "flagged at all"',
    )
    assert_array_equal(
        B.flagged(value, flag="CR"),
        [False, False, True, True],
        err_msg="Flagging a single bit gave the wrong result",
    )
    assert_array_equal(
        B.flagged(value, flag=B.any_of().without(B.NODATA)),
        [False, False, True, True],
        err_msg="without did not remove a bit from those tested",
    )
    assert_array_equal(
        B.flagged(value, flag=B.any_of(B.NODATA).none_of(B.CR)),
        [False, True, False, False],
        err_msg="none_of did not reject values carrying the bit",
    )


def test_one_pass_flagged_matches_every_selection():
    """
    The two-integer test matches the definition for every value and selection.

    Over all values of the seven-bit mask, and every pair of an any-of set and
    a none-of set drawn from a few bits, flagged agrees with testing each bit
    one at a time.
    """
    B = ImageBitMask
    values = np.arange(128, dtype=np.uint8)
    names = ["NODATA", "SATURATED", "COSMICRAY", "USER"]
    subsets = [
        list(c) for n in range(len(names) + 1) for c in itertools.combinations(names, n)
    ]
    for any_of, none_of in itertools.product(subsets, subsets):
        selector = BitSelector(B, any_of=any_of, none_of=none_of)
        expected = np.array(
            [
                any((v >> B.bit(a)) & 1 for a in any_of)
                and not any((v >> B.bit(n)) & 1 for n in none_of)
                for v in values
            ]
        )
        assert_array_equal(
            B.flagged(values, flag=selector),
            expected,
            err_msg=f"flagged disagreed with the definition for {selector!r}",
        )


def test_flagged_bits_and_unpack():
    """The set bits of a value can be named, and unpacked to boolean arrays."""
    assert ExampleBitMask.flagged_bits(np.int16(1 + 8)) == ["NODATA", "LOWSNR"], (
        "Set bits were not reported in bit order"
    )
    assert ExampleBitMask.flagged_bits(np.int16(0)) == [], (
        "An unflagged value should report no bits"
    )
    with pytest.raises(BitMaskError, match="single integer"):
        ExampleBitMask.flagged_bits(np.zeros(3, dtype=int))

    value = np.array([0, 1, 2], dtype=np.int16)
    unpacked = ExampleBitMask.unpack(value, flag=["NODATA", "CR"])
    assert len(unpacked) == 2, "unpack did not return one array per requested bit"
    assert_array_equal(
        unpacked[0], [False, True, False], err_msg="First unpacked bit is wrong"
    )


@pytest.mark.parametrize("signed", [False, True])
def test_bit_63_can_be_set_tested_and_cleared(signed):
    """
    Bit 63 works like any other bit, in a signed or an unsigned mask.

    As a Python int, bit 63 is 2**63, which does not fit in int64; it must be
    built in the mask's own type, where it is the sign bit.
    """
    dtype = Full64BitMask.minimum_dtype(signed=signed)
    assert dtype == (np.int64 if signed else np.uint64), (
        "A 64-bit mask should use a 64-bit integer type"
    )
    value = np.zeros(3, dtype=dtype)

    value = Full64BitMask.turn_on(value, ["B0", "B63"])
    assert value.dtype == dtype, "Setting bit 63 changed the array dtype"
    assert np.all(Full64BitMask.flagged(value, flag="B63")), (
        "Bit 63 did not read as set"
    )
    assert np.all(Full64BitMask.flagged(value, flag="B0")), (
        "Setting bit 63 disturbed the other bits"
    )
    assert Full64BitMask.flagged_bits(value[0]) == ["B0", "B63"], (
        "The set bits, including bit 63, were not all reported"
    )

    value = Full64BitMask.turn_off(value, "B63")
    assert not np.any(Full64BitMask.flagged(value, flag="B63")), (
        "Bit 63 was not cleared"
    )
    assert_array_equal(value, 1, err_msg="Clearing bit 63 disturbed the other bits")

    value = Full64BitMask.toggle(value, "B63")
    assert np.all(Full64BitMask.flagged(value, flag="B63")), (
        "Toggling an unset bit 63 did not set it"
    )


def test_flagged_bits_reports_a_negative_value():
    """
    A negative value has bits set; in a signed mask, the sign bit at least.

    Treating every value <= 0 as unflagged would hide the bits of any value
    with the sign bit set.
    """
    assert Full64BitMask.flagged_bits(np.int64(-1)) == Full64BitMask.keys(), (
        "A value with every bit set (-1 in int64) did not report every bit"
    )
    sign_only = np.iinfo(np.int64).min
    assert Full64BitMask.flagged_bits(np.int64(sign_only)) == ["B63"], (
        "A value with only the sign bit set did not report bit 63"
    )
    assert Full64BitMask.flagged_bits(-1) == Full64BitMask.keys(), (
        "A negative Python int did not report its bits"
    )


def test_type_too_narrow_for_a_bit_is_rejected():
    """
    A bit beyond the width of the value's type is an error, not a silent miss.

    Shifting past the width of a numpy integer gives zero without complaint,
    so the bit would read as never set and could never be set.
    """

    class TenBitMask(BitMask):
        bits = {f"B{i}": f"Bit {i}" for i in range(10)}

    value = np.zeros(3, dtype=np.uint8)
    with pytest.raises(BitMaskError, match="does not fit"):
        TenBitMask.turn_on(value, "B9")
    with pytest.raises(BitMaskError, match="does not fit"):
        TenBitMask.flagged(value, flag="B9")
    assert_array_equal(
        TenBitMask.turn_on(value, "B7"),
        128,
        err_msg="A bit that does fit in the type should still be usable",
    )


def test_consolidate():
    """Several bits can be collapsed into one."""
    value = np.array([0, 1, 2, 0], dtype=np.int16)
    value = ExampleBitMask.consolidate(value, ["NODATA", "CR"], "LOWSNR")
    assert_array_equal(
        ExampleBitMask.flagged(value, flag="LOWSNR"),
        [False, True, True, False],
        err_msg="Consolidation did not set the target bit exactly where a source bit "
        "was set",
    )


def test_writing_methods_refuse_a_none_of_part():
    """A none-of part says which elements to test, not which bits to change."""
    B = ExampleBitMask
    with pytest.raises(BitMaskError, match="none of"):
        B.turn_on(np.zeros(2, dtype=np.uint8), B.any_of(B.CR).none_of(B.NODATA))
    with pytest.raises(BitMaskError, match="Name the bits"):
        B.turn_on(np.zeros(2, dtype=np.uint8), None)


# ----------------------------------------------------------------------
# Selectors
# ----------------------------------------------------------------------
def test_bit_attribute_on_the_class_is_a_selector():
    """ImageBitMask.SATURATED is a selector for one bit, not an integer."""
    B = ImageBitMask
    assert isinstance(B.SATURATED, BitSelector), (
        "A class bit attribute is not a selector"
    )
    assert repr(B.SATURATED) == "<ImageBitMask.SATURATED: 0b1000>", (
        "A one-bit selector's repr does not show its name and bit"
    )
    assert int(B.SATURATED) == 8, "int() of a selector is not its bit's value"
    with pytest.raises(TypeError):
        bin(B.SATURATED)


def test_selector_repr():
    """The repr names the bits and shows their values, in bit order."""
    B = ImageBitMask
    assert (
        repr(B.COSMICRAY | B.SATURATED) == "<ImageBitMask.SATURATED|COSMICRAY: 0b11000>"
    ), "A joined selector's repr is not in bit order"
    assert repr(B.any_of(B.SATURATED).none_of(B.COSMICRAY)) == (
        "<ImageBitMask.SATURATED: 0b1000, none of COSMICRAY: 0b10000>"
    ), "A selector with a none-of part does not show both parts"
    assert repr(B.any_of(B.USER).without(B.USER)) == "<ImageBitMask.(no bits): 0b0>", (
        "An empty selector's repr is wrong"
    )


@pytest.mark.parametrize(
    "operation",
    [
        lambda raw, s: raw == s,
        lambda raw, s: raw != s,
        lambda raw, s: s == raw,
        lambda raw, s: raw & s,
        lambda raw, s: s & raw,
        lambda raw, s: raw | s,
        lambda raw, s: s | raw,
        lambda raw, s: raw ^ s,
        lambda raw, s: s == 8,
        lambda raw, s: 8 | s,
    ],
)
def test_selectors_are_not_compared_or_combined_with_values(operation):
    """
    Comparing or combining a selector with raw values raises.

    Testing a mask value for equality with a bit silently misses elements
    with other bits set, which is the mistake the selector exists to prevent.
    """
    raw = np.array([0, 8, 24], dtype=np.uint8)
    with pytest.raises(TypeError, match="BitSelector"):
        operation(raw, ImageBitMask.SATURATED)


def test_selector_equality_and_hashing():
    """Selectors are equal when class and both sets match, and are hashable."""
    B = ImageBitMask
    assert B.SATURATED | B.COSMICRAY == B.any_of(B.SATURATED, B.COSMICRAY), (
        "| and any_of gave different selectors"
    )
    assert B.any_of("SATURATED") != B.any_of("SATURATED").none_of("USER"), (
        "Selectors differing in their none-of part compared equal"
    )
    assert B.SATURATED != "SATURATED", "A selector compared equal to a string"
    assert ImageBitMask.NODATA != OtherBitMask.NODATA, (
        "Selectors of different classes compared equal"
    )
    assert len({B.SATURATED, B.any_of("SATURATED")}) == 1, (
        "Equal selectors did not hash equally"
    )


def test_selector_pickles():
    """A selector pickles by its class and names."""
    selector = ImageBitMask.any_of(ImageBitMask.SATURATED).none_of("USER")
    assert pickle.loads(pickle.dumps(selector)) == selector, (
        "A selector did not survive pickling"
    )


def test_selector_misuse_raises():
    """Combining across classes, or joining none-of parts, raises TypeError."""
    B = ImageBitMask
    with pytest.raises(TypeError, match="Cannot combine"):
        B.NODATA | OtherBitMask.NODATA
    with pytest.raises(TypeError, match="none of"):
        B.any_of(B.SATURATED).none_of(B.USER) | B.BPM
    with pytest.raises(TypeError, match="no single value"):
        int(B.any_of(B.SATURATED).none_of(B.USER))
    with pytest.raises(TypeError, match="not ImageBitMask"):
        B.flagged(np.zeros(2, dtype=np.uint8), flag=OtherBitMask.NODATA)
    with pytest.raises(BitMaskError, match="Unrecognized"):
        B.any_of("HOT")


def test_chaining_and_select_are_interchangeable():
    """A chain and the equivalent select() give equal selectors."""
    B = ImageBitMask
    chain = (
        B.any_of(B.SATURATED, B.BPM).without(B.BPM).none_of(B.COSMICRAY).none_of("USER")
    )
    from_dict = B.select(
        any_of=["SATURATED", "BPM"], without="BPM", none_of=["COSMICRAY", "USER"]
    )
    assert chain == from_dict, "A chain and select() with the same words differ"
    assert B.select(**chain.to_dict()) == chain, (
        "to_dict() did not rebuild the selector"
    )
    assert B.select(without="USER") == B.any_of().without(B.USER), (
        "select() without any_of did not start from every bit"
    )
    with pytest.raises(TypeError):
        B.select(exclude="USER")


def test_from_value():
    """A raw integer gives a selector for its bits, refusing undeclared ones."""
    B = ImageBitMask
    assert B.from_value(24) == B.SATURATED | B.COSMICRAY, (
        "from_value read the wrong bits"
    )
    assert B.from_value(0) == BitSelector(B), "from_value(0) is not an empty selector"
    with pytest.raises(BitMaskError, match="does not declare"):
        B.from_value(128)
    with pytest.raises(BitMaskError, match="negative"):
        B.from_value(-1)
    assert Full64BitMask.from_value(np.int64(-1)) == Full64BitMask.any_of(
        Full64BitMask.all_keys()
    ), "A negative int64 was not read as its bits"


# ----------------------------------------------------------------------
# Headers
# ----------------------------------------------------------------------
def test_header_round_trip():
    """Bit definitions are written to and read back from a header."""
    hdr = ExampleBitMask.to_header()
    assert hdr["EXBIT00"] == "NODATA", (
        "Bit name was not written under its numbered keyword"
    )
    assert hdr.comments["EXBIT00"] == "Pixel has no data", (
        "Bit description was not written as the keyword comment"
    )
    assert hdr["EXBITH"] == ExampleBitMask.fingerprint(), (
        "The fingerprint of the definitions was not written"
    )
    assert ExampleBitMask.parse_header(hdr) == {
        0: "NODATA",
        1: "CR",
        2: "OLDFLAG",
        3: "LOWSNR",
    }, "Parsing the header did not recover the full written bit layout"
    ExampleBitMask.validate_header(hdr)


def test_retiring_a_bit_does_not_invalidate_existing_files(recwarn):
    """
    A file written before a bit was retired still validates, without warning.

    Omitting retired bits from the header record would make every such file
    fail validation.  For the same reason, the retirement marker is left out
    of the fingerprint.
    """

    class BeforeRetirement(BitMask):
        prefix = "EXBIT"
        bits = {
            "NODATA": "Pixel has no data",
            "CR": "Pixel contaminated by a cosmic ray",
            "OLDFLAG": "Pixel was rejected by a since-removed test",
            "LOWSNR": "Pixel has low signal-to-noise",
        }

    hdr = BeforeRetirement.to_header()
    ExampleBitMask.validate_header(hdr)
    assert len(recwarn.list) == 0, (
        f"Retiring a bit made older files warn: {[str(w.message) for w in recwarn.list]}"
    )


def test_long_descriptions_do_not_warn(recwarn):
    """
    An over-long description is truncated deliberately, not by astropy.

    astropy truncates it anyway, but with a VerifyWarning on every write.
    """

    class Verbose(BitMask):
        prefix = "VRB"
        bits = {
            "AVERYLONGBITNAME": (
                "A description far longer than a FITS card can hold, which must therefore be "
                "truncated somewhere, and it may as well be here where it is intentional."
            ),
        }

    hdr = Verbose.to_header()
    assert len(recwarn.list) == 0, (
        f"Writing a long description warned: {[str(w.message) for w in recwarn.list]}"
    )
    assert hdr["VRB00"] == "AVERYLONGBITNAME", (
        "The bit name, which is what the mapping needs, must never be truncated"
    )
    assert hdr.comments["VRB00"].endswith("..."), (
        "An over-long description should be marked as truncated"
    )
    Verbose.validate_header(hdr)


@pytest.mark.parametrize(
    "namelen", [1, 4, 8, 12, 20, 30, 40, 50, 60, 64, 65, 66, 67, 68]
)
@pytest.mark.parametrize("desclen", [1, 20, 40, 47, 48, 60, 120, 400])
def test_cards_fit_for_any_name_and_description_length(namelen, desclen, recwarn):
    """
    No combination of bit name and description overruns a FITS card.

    The truncation point depends on the length of the bit name, since the
    value field pushes the comment to the right, so it is swept rather than
    checked at one size.
    """

    class Sweep(BitMask):
        prefix = "SW"
        bits = {"N" * namelen: "D" * desclen}

    card = str(Sweep.to_header().cards[0])
    assert len(recwarn.list) == 0, (
        f"name={namelen}, descr={desclen} warned: {[str(w.message) for w in recwarn.list]}"
    )
    assert len(card) <= 80, (
        f"name={namelen}, descr={desclen} produced an {len(card)}-char card"
    )


def test_validate_header_detects_renumbering():
    """A mask written under different definitions is rejected, not reinterpreted."""

    class Renumbered(BitMask):
        prefix = "EXBIT"
        bits = {
            "NODATA": "Pixel has no data",
            "LOWSNR": "Pixel has low signal-to-noise",  # was bit 3, now bit 1
        }

    hdr = ExampleBitMask.to_header()
    with pytest.raises(BitMaskError, match="do not match"):
        Renumbered.validate_header(hdr)


def test_keywords_do_not_change_as_bits_are_added():
    """A bit's keyword is the same whether the mask has 10 bits or 64."""

    class TenBits(BitMask):
        bits = {f"B{i}": f"Bit {i}" for i in range(10)}

    class ElevenBits(BitMask):
        bits = {f"B{i}": f"Bit {i}" for i in range(11)}

    ten, eleven = TenBits.to_dict(), ElevenBits.to_dict()
    assert all(eleven[keyword] == name for keyword, name in ten.items()), (
        "Adding a bit changed the keywords of the existing bits"
    )
    assert list(Full64BitMask.to_dict())[-1] == "F63", "Bit 63 should be keyed as F63"


def test_single_digit_keywords_still_validate():
    """A header written with unpadded bit numbers (EXBIT0) is still understood."""
    hdr = fits.Header()
    for i, name in enumerate(ExampleBitMask.all_keys()):
        hdr[f"EXBIT{i}"] = name
    ExampleBitMask.validate_header(hdr)


@pytest.mark.parametrize("prefix", ["TOOLONG", "pixbit", "PIX BT", ""])
def test_invalid_prefix_fails_when_the_class_is_declared(prefix):
    """A prefix that cannot form a valid FITS keyword is rejected at declaration."""
    declared = prefix
    with pytest.raises(BitMaskCodingError, match="prefix"):

        class Invalid(BitMask):
            prefix = declared
            bits = {"A": "a"}


def test_invalid_prefix_override_is_rejected():
    """A prefix passed to a header method is checked like a declared one."""
    with pytest.raises(BitMaskError, match="prefix"):
        ExampleBitMask.to_header(prefix="TOOLONG")
    with pytest.raises(BitMaskError, match="prefix"):
        ExampleBitMask.validate_header(fits.Header(), prefix="TOOLONG")


def test_header_keywords_never_need_hierarch(recwarn):
    """With a 6-character prefix and all 64 bits, every keyword is standard."""

    class Widest(BitMask):
        prefix = "ABCDEF"
        bits = {f"B{i}": f"Bit {i}" for i in range(64)}

    hdr = Widest.to_header()
    assert len(recwarn.list) == 0, (
        f"Writing the header warned: {[str(w.message) for w in recwarn.list][:3]}"
    )
    assert all(len(keyword) <= 8 for keyword in hdr.keys()), (
        "A keyword exceeded the standard 8 characters"
    )


def test_fingerprint_ignores_retirement_but_not_rewording():
    """The fingerprint changes when a description does, but not on retirement."""

    class Reworded(BitMask):
        prefix = "EXBIT"
        bits = {**ExampleBitMask.bits, "CR": "Pixel hit by a particle"}

    class Unretired(BitMask):
        prefix = "EXBIT"
        bits = {
            **ExampleBitMask.bits,
            "OLDFLAG": ExampleBitMask.bits["OLDFLAG"][
                len(RETIRED_BIT_PREFIX) :
            ].lstrip(),
        }

    assert Reworded.fingerprint() != ExampleBitMask.fingerprint(), (
        "Changing a description did not change the fingerprint"
    )
    assert Unretired.fingerprint() == ExampleBitMask.fingerprint(), (
        "Retiring a bit changed the fingerprint"
    )


def test_changed_description_warns():
    """Matching names with a different fingerprint is a warning, not an error."""

    class Reworded(BitMask):
        prefix = "EXBIT"
        bits = {**ExampleBitMask.bits, "CR": "Pixel hit by a particle"}

    hdr = ExampleBitMask.to_header()
    with pytest.warns(BitMaskWarning, match="fingerprint"):
        Reworded.validate_header(hdr)


def test_header_without_fingerprint_validates_quietly(recwarn):
    """A header written without a fingerprint is checked by name alone."""
    hdr = ExampleBitMask.to_header()
    del hdr["EXBITH"]
    ExampleBitMask.validate_header(hdr)
    assert len(recwarn.list) == 0, (
        f"A header without a fingerprint warned: {[str(w.message) for w in recwarn.list]}"
    )


def test_validate_header_detects_missing_definitions():
    """A header with no bit definitions cannot be interpreted at all."""
    with pytest.raises(BitMaskError, match="records no bit definitions"):
        ExampleBitMask.validate_header(fits.Header())


def test_header_survives_a_file(tmp_path):
    """The definitions survive an actual FITS write and read."""
    f = tmp_path / "mask.fits"
    mask = ExampleBitMask(shape=(4,))
    mask.turn_on("CR", select=np.array([True, False, True, False]))
    fits.PrimaryHDU(data=mask.array, header=mask.to_header()).writeto(f)
    with fits.open(f) as hdu:
        ExampleBitMask.validate_header(hdu[0].header)
        restored = ExampleBitMask(hdu[0].data)
        assert restored.identical(mask), (
            "Mask values did not survive a round trip through a FITS file"
        )


# ----------------------------------------------------------------------
# Mask instances
# ----------------------------------------------------------------------
def test_constructor_forms():
    """A mask wraps an array, makes a zeroed one, or starts with none."""
    values = np.array([0, 2, 3], dtype=np.int16)
    wrapped = ExampleBitMask(values)
    assert wrapped.array is values, "A wrapped array was copied"
    zeroed = ExampleBitMask(shape=(2, 3))
    assert zeroed.array.dtype == np.uint8, "A new array is not unsigned by default"
    assert_array_equal(zeroed.array, 0, err_msg="A new array is not zeroed")
    assert ExampleBitMask(shape=2, signed=True).array.dtype == np.int8, (
        "signed=True did not make a signed array"
    )
    assert ExampleBitMask().array is None, "A mask made with no arguments has an array"
    assert_array_equal(
        ExampleBitMask([0, 2]).CR, [False, True], err_msg="A list was not accepted"
    )


@pytest.mark.parametrize(
    ("args", "kwargs", "match"),
    [
        ((np.zeros(2, dtype=np.uint8),), {"shape": 2}, "not both"),
        ((np.zeros(2, dtype=np.uint8),), {"signed": True}, "signed"),
        ((np.zeros(2),), {}, "integer type"),
        ((OtherBitMask(shape=2),), {}, "OtherBitMask"),
    ],
)
def test_constructor_errors(args, kwargs, match):
    """Ambiguous or non-integer arguments are refused."""
    with pytest.raises(BitMaskError, match=match):
        ExampleBitMask(*args, **kwargs)


def test_a_mask_with_no_array_refuses_data_operations():
    """Every operation on the data names the ways to give the mask an array."""
    mask = ExampleBitMask()
    for operation in [
        mask.flagged,
        lambda: mask.CR[0],
        lambda: mask.shape,
        lambda: np.asarray(mask),
        lambda: mask[0],
        lambda: mask.turn_on("CR"),
    ]:
        with pytest.raises(BitMaskError, match="no array yet"):
            operation()
    mask.array = np.zeros(2, dtype=np.uint8)
    assert mask.shape == (2,), "Setting the array did not give the mask one"
    with pytest.raises(BitMaskError, match="integer type"):
        mask.array = np.zeros(2)


def test_shared_methods_on_the_class_and_an_instance():
    """
    Each shared method works on raw values from the class and on the array
    from an instance; the instance forms change it in place and return None.
    """
    mask = ExampleBitMask(np.array([0, 1, 2], dtype=np.uint8))
    assert mask.turn_on("LOWSNR", select=[0, 2]) is None, (
        "turn_on on an instance returned"
    )
    assert_array_equal(
        mask.array, [8, 1, 10], err_msg="turn_on did not change the array"
    )
    mask.turn_off("LOWSNR", select=0)
    mask.toggle("CR")
    assert_array_equal(mask.array, [2, 3, 8], err_msg="turn_off or toggle went wrong")
    mask.consolidate("NODATA", "LOWSNR")
    assert_array_equal(mask.array, [2, 11, 8], err_msg="consolidate went wrong")
    assert_array_equal(
        mask.flagged(flag="NODATA"),
        ExampleBitMask.flagged(mask.array, flag="NODATA"),
        err_msg="flagged on an instance differs from the class form",
    )
    assert mask.flagged_bits(1) == ["NODATA", "CR", "LOWSNR"], (
        "flagged_bits on an instance did not report the element"
    )
    assert len(mask.unpack()) == 3, (
        "unpack on an instance did not give one array per bit"
    )


def test_custom_methods_go_in_the_definition():
    """A method declared with the bits works on an instance."""

    class Photometry(BitMask):
        bits = {"NODATA": "No data", "SATURATED": "Saturated", "GHOST": "Ghost image"}

        def bad_for_photometry(self):
            return self.flagged(flag=["NODATA", "SATURATED"])

    mask = Photometry(np.array([0, 2, 4], dtype=np.uint8))
    assert_array_equal(
        mask.bad_for_photometry(),
        [False, True, False],
        err_msg="A custom method failed",
    )


def test_bit_plane_is_lazy_and_indexable():
    """A bit attribute on an instance is a plane that tests only what is indexed."""
    mask = ExampleBitMask(np.array([[0, 2], [2, 3]], dtype=np.uint8))
    plane = mask.CR
    assert isinstance(plane, BitPlane), "An instance bit attribute is not a BitPlane"
    assert plane[0, 1] is np.True_, "Indexing one element did not give a numpy bool"
    assert_array_equal(
        plane[1], [True, True], err_msg="Indexing a row did not give a boolean array"
    )
    assert plane.shape == (2, 2), "A plane does not have the mask's shape"
    assert plane.dtype == bool, "A plane's dtype is not bool"
    assert plane.sum() == 3, "A plane's sum is not the count of set elements"
    assert plane.any(), "A plane with set elements reported none"
    assert len(plane) == 2, "A plane's length is not the mask's"
    assert "CR" in repr(plane), "A plane's repr does not name its bit"


def test_bit_plane_is_a_live_view():
    """A plane reads the mask each time; copy() is a snapshot."""
    mask = ExampleBitMask(shape=(3,))
    plane = mask.CR
    snapshot = plane.copy()
    mask.turn_on("CR", select=1)
    assert_array_equal(
        plane, [False, True, False], err_msg="A plane did not see a change"
    )
    assert_array_equal(snapshot, False, err_msg="A snapshot changed with the mask")


def test_bit_plane_assignment():
    """Assigning to a plane's index sets or clears the bit there only."""
    mask = ExampleBitMask(np.array([1, 1, 3, 3], dtype=np.uint8))
    mask.CR[1:3] = True
    assert_array_equal(mask.array, [1, 3, 3, 3], err_msg="Setting a region went wrong")
    mask.CR[2:] = False
    assert_array_equal(mask.array, [1, 3, 1, 1], err_msg="Clearing a region went wrong")
    mask.CR[[0, 3]] = np.array([True, False])
    assert_array_equal(
        mask.array, [3, 3, 1, 1], err_msg="Assigning an array went wrong"
    )
    with pytest.raises(BitMaskError, match="boolean"):
        mask.CR[0] = 1


def test_bit_attribute_assignment():
    """Assigning to the attribute sets where True and clears elsewhere."""
    mask = ExampleBitMask(np.array([2, 2, 0], dtype=np.uint8))
    mask.CR = np.array([True, False, True])
    assert_array_equal(
        mask.array, [2, 0, 2], err_msg="Assigning a selection went wrong"
    )
    mask.CR = False
    assert_array_equal(
        mask.array, 0, err_msg="Assigning False did not clear everywhere"
    )
    mask.NODATA = mask.CR
    assert_array_equal(mask.array, 0, err_msg="Assigning another plane went wrong")
    with pytest.raises(AttributeError, match="cannot be deleted"):
        del mask.CR


def test_retired_bit_planes():
    """A retired bit's plane reads and clears, but refuses to set it."""
    mask = ExampleBitMask(np.array([4, 0], dtype=np.uint8))
    assert_array_equal(
        mask.OLDFLAG, [True, False], err_msg="A retired bit could not be read"
    )
    with pytest.raises(BitMaskError, match="retired"):
        mask.OLDFLAG[1] = True
    mask.OLDFLAG = False
    assert_array_equal(mask.array, 0, err_msg="A retired bit could not be cleared")


def test_bit_planes_work_as_boolean_arrays():
    """Operators, ufuncs and indexing use the computed plane."""
    mask = ExampleBitMask(np.array([0, 1, 2, 3], dtype=np.uint8))
    data = np.arange(4.0)
    assert_array_equal(data[mask.CR], [2.0, 3.0], err_msg="A plane did not index data")
    both = mask.CR & mask.NODATA
    assert isinstance(both, np.ndarray), "An operator on planes did not give an array"
    assert_array_equal(
        both, [False, False, False, True], err_msg="& on planes is wrong"
    )
    assert_array_equal(
        ~mask.CR, [True, True, False, False], err_msg="~ on a plane is wrong"
    )


def test_mask_gives_its_bits_for_an_integer_type():
    """An integer dtype gives the bit values; casts that lose bits raise."""
    mask = ExampleBitMask(np.array([0, 1, 4, 8], dtype=np.uint8))
    assert_array_equal(
        np.asarray(mask, dtype=np.uint16),
        [0, 1, 4, 8],
        err_msg="Bit values were not given",
    )
    with pytest.raises(BitMaskError, match="could lose bits"):
        np.asarray(ExampleBitMask(np.zeros(2, dtype=np.uint16)), dtype=np.uint8)
    with pytest.raises(BitMaskError, match="booleans or to an integer"):
        np.asarray(mask, dtype=float)
    assert not hasattr(mask, "astype"), "A mask has an ambiguous astype"


def test_mask_has_no_default_array():
    """A mask converts only to a named type; dtype=bool means any bit set."""
    mask = ExampleBitMask(np.array([0, 1, 4, 8], dtype=np.uint8))
    with pytest.raises(BitMaskError, match="without a type"):
        np.asarray(mask)
    data = np.arange(4.0)
    with pytest.raises(BitMaskError, match=r"mask\.flagged\(\)"):
        data[mask]
    expected = [False, True, True, True]
    assert_array_equal(
        np.asarray(mask, dtype=bool),
        expected,
        err_msg="dtype=bool is not True wherever a bit is set",
    )
    assert_array_equal(
        np.ma.array(data, mask=mask).mask,
        expected,
        err_msg="np.ma did not mask wherever a bit is set",
    )
    with pytest.raises(ValueError, match="without a copy"):
        np.asarray(mask, dtype=bool, copy=False)
    assert_array_equal(
        data[mask.flagged()], [1.0, 3.0], err_msg="flagged() did not index"
    )


def test_numpy_treats_a_mask_as_its_integers():
    """Every ufunc and function but the bit operators sees the integer array."""
    mask = ExampleBitMask(np.array([0, 1, 4, 8], dtype=np.uint8))
    assert_array_equal(
        np.logical_or(mask, [True, False, False, False]),
        [True, True, True, True],
        err_msg="logical_or did not treat the mask as integers",
    )
    added = mask + 1
    assert type(added) is np.ndarray, "Arithmetic on a mask did not give an array"
    assert_array_equal(added, [1, 2, 5, 9], err_msg="mask + 1 is not on the integers")
    assert_array_equal(
        mask < 4, [True, True, False, False], err_msg="< is not on the integers"
    )
    assert np.count_nonzero(mask) == 3, "count_nonzero did not see the integers"
    assert_array_equal(
        np.concatenate([mask, mask]),
        [0, 1, 4, 8, 0, 1, 4, 8],
        err_msg="concatenate did not see the integers",
    )
    assert np.sum(mask) == 13, "np.sum did not add the integers"
    assert mask.dtype == np.uint8, "A mask's dtype is not its array's"
    assert mask.any(), "any() did not test the integers"
    assert not mask.all(), "all() did not test the integers"
    assert mask.sum() == 13, "sum() did not add the integers"
    assert bool(ExampleBitMask(np.array([4], dtype=np.uint8))), (
        "bool() did not test the integer, retired bit included"
    )
    with pytest.raises(BitMaskError, match="Only the bit operators"):
        mask += 1
    assert_array_equal(mask.array, [0, 1, 4, 8], err_msg="A refused += changed it")


def test_mask_bit_operators():
    """|, &, ^ and ~ work on the bits and return a mask of the same class."""
    a = ExampleBitMask(np.array([1, 2, 0, 4], dtype=np.uint8))
    b = ExampleBitMask(np.array([2, 2, 8, 0], dtype=np.uint8))
    for result, expected, name in [
        (a | b, [3, 2, 8, 4], "|"),
        (a & b, [0, 2, 0, 0], "&"),
        (a ^ b, [3, 0, 8, 4], "^"),
        (np.bitwise_and(a, b), [0, 2, 0, 0], "np.bitwise_and"),
    ]:
        assert type(result) is ExampleBitMask, f"{name} did not give a mask"
        assert_array_equal(
            result.array, expected, err_msg=f"{name} did not work on the bits"
        )
    # NODATA, CR and LOWSNR are 1, 2 and 8.  OLDFLAG (4) is retired and 16 is
    # undeclared, so ~ leaves both as they are.
    inverted = ~ExampleBitMask(np.array([1, 2, 0, 4, 16], dtype=np.uint8))
    assert type(inverted) is ExampleBitMask, "~ did not give a mask"
    assert_array_equal(
        inverted.array,
        [10, 9, 11, 15, 27],
        err_msg="~ did not toggle only the declared, active bits",
    )
    wide = ExampleBitMask(np.array([0, 0, 0, 0], dtype=np.uint16))
    assert (a | wide).array.dtype == np.uint16, "| did not give the wider type"
    with pytest.raises(BitMaskError, match="no common integer type"):
        ExampleBitMask(np.zeros(1, dtype=np.uint64)) | ExampleBitMask(
            np.zeros(1, dtype=np.int64)
        )


@pytest.mark.parametrize(
    "combine",
    [
        lambda x, y: x | y,
        lambda x, y: x & y,
        lambda x, y: x ^ y,
        lambda x, y: y | x,
        lambda x, y: x == y,
        lambda x, y: x != y,
    ],
    ids=["or", "and", "xor", "reflected-or", "eq", "ne"],
)
@pytest.mark.parametrize(
    ("other", "match"),
    [
        (OtherBitMask(np.array([1, 0, 0], dtype=np.uint8)), "different definitions"),
        (np.array([True, False, True]), "not an array of bool"),
        (np.array([1, 0, 2], dtype=np.uint8), "not an array of uint8"),
        (24, "not the raw value 24"),
    ],
    ids=["other-class", "boolean", "integers", "python-int"],
)
def test_mask_operators_refuse_other_operands(combine, other, match):
    """Bit operators and == take only masks of the same class."""
    mask = ExampleBitMask(np.array([1, 2, 0], dtype=np.uint8))
    with pytest.raises(BitMaskError, match=match):
        combine(mask, other)


def test_mask_operators_refuse_planes_and_selectors():
    """A bit plane is boolean and a selector is not data, so both are refused."""
    mask = ExampleBitMask(np.array([1, 2, 0], dtype=np.uint8))
    with pytest.raises(BitMaskError, match="BitPlane"):
        mask | mask.CR
    with pytest.raises(BitMaskError, match="BitPlane"):
        mask.CR | mask
    with pytest.raises(TypeError, match="BitSelector"):
        _ = mask == ExampleBitMask.CR
    with pytest.raises(TypeError, match="BitSelector"):
        mask | ExampleBitMask.CR


def test_mask_equality():
    """== and != compare values element by element; identical() whole masks."""
    a = ExampleBitMask(np.array([1, 2, 0], dtype=np.uint8))
    b = ExampleBitMask(np.array([1, 3, 0], dtype=np.uint8))
    assert_array_equal(
        a == b, [True, False, True], err_msg="== did not compare the values"
    )
    assert_array_equal(
        a != b, [False, True, False], err_msg="!= did not compare the values"
    )
    assert not a.identical(b), "identical() did not compare whole masks"


def test_mask_in_place_operators():
    """|=, &=, ^= and np.invert(out=) write into the same array."""
    a = ExampleBitMask(np.array([1, 2, 0], dtype=np.uint8))
    array = a.array
    same = a
    same |= ExampleBitMask(np.array([2, 4, 0], dtype=np.uint8))
    assert same is a, "|= did not keep the same mask"
    assert same.array is array, "|= did not work in the same array"
    assert_array_equal(array, [3, 6, 0], err_msg="|= did not combine the bits")
    a &= ExampleBitMask(np.array([1, 6, 0], dtype=np.uint8))
    assert_array_equal(array, [1, 6, 0], err_msg="&= did not work on the bits")
    a ^= ExampleBitMask(np.array([1, 2, 0], dtype=np.uint8))
    assert_array_equal(array, [0, 4, 0], err_msg="^= did not work on the bits")
    np.invert(a, out=a)
    assert_array_equal(array, [11, 15, 11], err_msg="invert(out=) went wrong")
    assert a.array is array, "The in-place operators replaced the array"
    with pytest.raises(BitMaskError, match="lose bits"):
        a |= ExampleBitMask(np.array([1, 0, 0], dtype=np.uint16))
    with pytest.raises(BitMaskError, match="different definitions"):
        a &= OtherBitMask(np.array([1, 0, 0], dtype=np.uint8))
    with pytest.raises(BitMaskError, match="not an array of bool"):
        a ^= np.array([True, False, False])
    with pytest.raises(BitMaskError, match="written into a ExampleBitMask"):
        np.bitwise_or(a, a, out=np.zeros(3, dtype=np.uint8))
    assert_array_equal(array, [11, 15, 11], err_msg="A refused operator changed it")


def test_mask_reduce_accumulate_and_outer():
    """
    reduce, accumulate and outer work on the bits; arrays come back as masks.

    A reduction to a single value gives a plain integer, as indexing one
    element does.
    """
    cube = ExampleBitMask(np.array([[1, 0, 2], [8, 0, 2]], dtype=np.uint8))
    combined = np.bitwise_or.reduce(cube, axis=0)
    assert type(combined) is ExampleBitMask, "reduce did not give a mask"
    assert_array_equal(combined.array, [9, 0, 2], err_msg="or.reduce is wrong")
    assert_array_equal(
        np.bitwise_and.reduce(cube, axis=0).array,
        [0, 0, 2],
        err_msg="and.reduce is wrong",
    )
    total = np.bitwise_or.reduce(cube, axis=None)
    assert isinstance(total, np.uint8), "A full reduction is not a numpy integer"
    assert total == 11, "A full reduction did not combine every bit"
    assert_array_equal(
        np.bitwise_xor.accumulate(cube, axis=0).array,
        [[1, 0, 2], [9, 0, 0]],
        err_msg="xor.accumulate is wrong",
    )
    row = ExampleBitMask(np.array([1, 2], dtype=np.uint8))
    outer = np.bitwise_or.outer(row, row)
    assert type(outer) is ExampleBitMask, "outer did not give a mask"
    assert_array_equal(outer.array, [[1, 3], [3, 2]], err_msg="or.outer is wrong")
    target = ExampleBitMask(np.zeros(3, dtype=np.uint8))
    assert np.bitwise_or.reduce(cube, axis=0, out=target) is target, (
        "reduce with out= did not return the target"
    )
    assert_array_equal(target.array, [9, 0, 2], err_msg="reduce did not fill out=")
    wide = np.bitwise_or.reduce(cube, axis=0, dtype=np.uint16)
    assert wide.array.dtype == np.uint16, "reduce did not use a wider dtype"


def test_mask_ufunc_methods_refused():
    """at, initial=, a narrowing dtype and other operands are refused."""
    mask = ExampleBitMask(np.array([1, 2, 0], dtype=np.uint8))
    with pytest.raises(BitMaskError, match="raw integers"):
        np.bitwise_or.at(mask, [0], 2)
    with pytest.raises(BitMaskError, match="initial= is a raw value"):
        np.bitwise_or.reduce(mask, initial=0)
    with pytest.raises(BitMaskError, match="without losing bits"):
        np.bitwise_or.reduce(
            ExampleBitMask(np.array([1], dtype=np.uint16)), dtype=np.uint8
        )
    with pytest.raises(BitMaskError, match="different definitions"):
        np.bitwise_or.outer(mask, OtherBitMask(np.array([1], dtype=np.uint8)))
    with pytest.raises(BitMaskError, match="not an array of uint8"):
        np.bitwise_or.outer(mask, np.array([1], dtype=np.uint8))
    assert_array_equal(mask.array, [1, 2, 0], err_msg="A refused method changed it")


def test_mask_indexing():
    """Slices give a mask holding a view; one element gives its integer."""
    mask = ExampleBitMask(np.array([[0, 2], [1, 0]], dtype=np.uint8))
    row = mask[0]
    assert isinstance(row, ExampleBitMask), "A slice is not a mask"
    assert np.shares_memory(row.array, mask.array), "A slice copied its values"
    element = mask[0, 1]
    assert isinstance(element, np.uint8), "One element is not a numpy integer"
    assert element == 2, "One element did not give its value"
    assert [int(x) for x in mask[1]] == [1, 0], "Iterating a mask went wrong"


def test_mask_assignment():
    """Integers and same-class masks are copied in; booleans are refused."""
    mask = ExampleBitMask(np.zeros(3, dtype=np.uint8))
    mask[0] = 2
    mask[1:] = ExampleBitMask(np.array([1, 8], dtype=np.uint8))
    assert_array_equal(
        mask.array, [2, 1, 8], err_msg="Assignment did not copy the values"
    )
    with pytest.raises(BitMaskError, match="which bit"):
        mask[0] = True
    with pytest.raises(BitMaskError, match="OtherBitMask"):
        mask[0:1] = OtherBitMask(np.array([1], dtype=np.uint8))
    with pytest.raises(BitMaskError, match="integer type"):
        mask[0] = 1.5


def test_mask_copy_identical_and_pickle():
    """copy() is independent, identical() compares masks, and masks pickle."""
    mask = ExampleBitMask(np.array([0, 2], dtype=np.uint8))
    copied = mask.copy()
    assert copied.identical(mask), "A copy is not identical to its original"
    copied.turn_on("NODATA")
    assert not copied.identical(mask), "Changing a copy changed the original"
    assert not mask.identical(OtherBitMask(mask.array)), (
        "Masks of different classes were identical"
    )
    assert ExampleBitMask().identical(ExampleBitMask()), (
        "Two empty masks were not identical"
    )
    assert pickle.loads(pickle.dumps(mask)).identical(mask), "A mask did not pickle"


def test_mask_repr():
    """The repr names the class and summarizes the bits set."""
    mask = ExampleBitMask(np.array([0, 2, 3], dtype=np.uint8))
    assert repr(mask) == (
        "ExampleBitMask(shape=(3,), dtype=uint8; 2 of 3 flagged; NODATA: 1, CR: 2)"
    ), "The repr does not summarize the mask"
    assert repr(ExampleBitMask()) == "ExampleBitMask(no array)", (
        "An empty mask's repr is wrong"
    )


def test_bit_63_through_a_mask():
    """A mask can set and read bit 63 by name."""
    mask = Full64BitMask(shape=(3,))
    mask.turn_on("B63", select=np.array([True, False, True]))
    assert_array_equal(
        mask.B63,
        [True, False, True],
        err_msg="Bit 63 was not set exactly where selected",
    )
    assert mask.flagged_bits(0) == ["B63"], (
        "Bit 63 was not reported at a selected element"
    )
