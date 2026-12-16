"""
Tests for :class:`~bitmask.BitMask` and :class:`~bitmask.BitMaskArray`.
"""

import sys

import numpy as np
import pytest

from astropy.io import fits
from bitmask import (
    RETIRED_BIT_PREFIX,
    BitMask,
    BitMaskArray,
    BitMaskCodingError,
    BitMaskError,
    BitMaskWarning,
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


class ExampleMaskArray(BitMaskArray):
    """A mask array using the example definition."""

    bitmask = ExampleBitMask


class Full64BitMask(BitMask):
    """A mask using all 64 bits, so that bit 63 is the sign bit of int64."""

    prefix = "F"
    bits = {f"B{i}": f"Bit {i}" for i in range(64)}


class Full64MaskArray(BitMaskArray):
    """A mask array using all 64 bits."""

    bitmask = Full64BitMask


# ----------------------------------------------------------------------
# Declaration
# ----------------------------------------------------------------------
def test_bit_values_follow_declaration_order():
    """The bit value is the position in the declaration."""
    assert ExampleBitMask.bit("NODATA") == 0, "First declared bit is not bit 0"
    assert ExampleBitMask.bit("CR") == 1, "Second declared bit is not bit 1"
    assert ExampleBitMask.bit("LOWSNR") == 3, (
        "A retired bit did not hold its position; the bits after it shifted"
    )


def test_retired_bits_are_excluded_but_hold_their_place():
    """
    A retired bit keeps its value so that stored masks stay interpretable.

    Removing it outright would renumber every later bit and silently
    reinterpret every mask already written to a file.
    """
    assert ExampleBitMask.keys() == ["NODATA", "CR", "LOWSNR"], (
        "Retired bit was not excluded from the usable keys"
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
    with pytest.raises(BitMaskError, match="Retired"):
        ExampleBitMask.flagged(np.zeros(3, dtype=int), flag="OLDFLAG")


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


def test_bit_reports_the_position_of_a_retired_bit():
    """
    The position of a retired bit is still a fact about the layout.

    Whether a bit may be *used* is enforced where it is used, not here, so that
    the header machinery can record the full layout.
    """
    assert ExampleBitMask.bit("OLDFLAG") == 2, (
        "A retired bit did not report its position, which the header record needs"
    )


def test_unknown_bit_is_rejected():
    """An undeclared bit name is an error, not a silently ignored no-op."""
    with pytest.raises(BitMaskError, match="not a bit of"):
        ExampleBitMask.bit("NO_SUCH_BIT")
    with pytest.raises(BitMaskError, match="Unrecognized"):
        ExampleBitMask.flagged(np.zeros(3, dtype=int), flag="NO_SUCH_BIT")


def test_too_many_bits_fails_when_the_class_is_declared():
    """
    More than 64 bits cannot fit in the mask value.

    A BitMask is never instantiated, so the check must run when the class is
    declared; a check in ``__init__`` would never run in practice.
    """
    with pytest.raises(BitMaskCodingError, match="at most 64"):

        class TooMany(BitMask):
            bits = {f"B{i}": f"Bit {i}" for i in range(65)}


def test_sixty_four_bits_are_allowed():
    """Exactly 64 bits fill a 64-bit integer and are accepted."""
    assert Full64BitMask.nbits == 64, "A 64-bit declaration did not count 64 bits"
    assert Full64BitMask.keys()[-1] == "B63", "The last of 64 bits is not bit 63"


def test_minimum_dtype():
    """The smallest usable integer type is chosen, avoiding int8."""
    assert ExampleBitMask.minimum_dtype() == np.int16, (
        "A four-bit mask should use int16, since astropy cannot write int8"
    )
    assert ExampleBitMask.minimum_dtype(asuint=True) == np.uint8, (
        "An unsigned four-bit mask should use uint8"
    )


@pytest.mark.parametrize(
    "nbits, signed, unsigned",
    [
        (1, np.int16, np.uint8),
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
    Each type is used up to the number of flags it holds, and no further.

    An unsigned type of n bits holds n flags.  A signed type keeps its sign
    bit free below 64 bits, so int16 holds 15 flags and int32 holds 31.
    """

    class Sized(BitMask):
        bits = {f"B{i}": f"Bit {i}" for i in range(nbits)}

    assert Sized.minimum_dtype() == signed, (
        f"{nbits} signed flags should use {signed.__name__}"
    )
    assert Sized.minimum_dtype(asuint=True) == unsigned, (
        f"{nbits} unsigned flags should use {unsigned.__name__}"
    )


@pytest.mark.parametrize("asuint", [False, True])
def test_minimum_dtype_holds_every_bit(asuint):
    """
    For any number of bits, the minimum type can hold the highest one.

    Using a bit that does not fit in the value's type raises, so setting the
    highest bit in an array of the minimum type checks that it is wide
    enough.
    """
    for nbits in range(1, 65):

        class Sized(BitMask):
            bits = {f"B{i}": f"Bit {i}" for i in range(nbits)}

        value = np.zeros(1, dtype=Sized.minimum_dtype(asuint=asuint))
        top = f"B{nbits - 1}"
        value = Sized.turn_on(value, top)
        assert Sized.flagged_bits(value[0]) == [top], (
            f"With {nbits} bits, the highest bit did not survive in {value.dtype}"
        )


# ----------------------------------------------------------------------
# Operations on raw values
# ----------------------------------------------------------------------
def test_turn_on_off_and_toggle():
    """Bits can be set, cleared and inverted, preserving the dtype."""
    value = np.zeros(4, dtype=np.int16)
    value = ExampleBitMask.turn_on(value, "CR")
    assert np.all(value == 2), "Setting bit 1 did not give a value of 2"
    assert value.dtype == np.int16, "Setting a bit changed the array dtype"

    value = ExampleBitMask.turn_on(value, ["NODATA", "LOWSNR"])
    assert np.all(value == 1 + 2 + 8), (
        "Setting several bits at once gave the wrong value"
    )

    value = ExampleBitMask.turn_off(value, "CR")
    assert np.all(value == 1 + 8), "Clearing a bit gave the wrong value"

    value = ExampleBitMask.toggle(value, "CR")
    assert np.all(value == 1 + 2 + 8), "Toggling an unset bit did not set it"


def test_flagged_variants():
    """flagged supports any-of, all-but, and and-not selections."""
    value = np.array([0, 1, 2, 3], dtype=np.int16)  # none, NODATA, CR, both
    assert np.array_equal(ExampleBitMask.flagged(value), [False, True, True, True]), (
        'Flagging with no bits named did not report "flagged at all"'
    )
    assert np.array_equal(
        ExampleBitMask.flagged(value, flag="CR"), [False, False, True, True]
    ), "Flagging a single bit gave the wrong result"
    assert np.array_equal(
        ExampleBitMask.flagged(value, exclude="NODATA"), [False, False, True, True]
    ), "Excluding a bit did not remove it from those tested"
    assert np.array_equal(
        ExampleBitMask.flagged(value, and_not="CR"), [False, True, False, False]
    ), "and_not did not suppress values carrying the excluded bit"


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
    assert np.array_equal(unpacked[0], [False, True, False]), (
        "First unpacked bit is wrong"
    )


@pytest.mark.parametrize("asuint", [False, True])
def test_bit_63_can_be_set_tested_and_cleared(asuint):
    """
    Bit 63 works like any other bit, in a signed or an unsigned mask.

    As a Python int, bit 63 is 2**63, which does not fit in int64; it must be
    built in the mask's own type, where it is the sign bit.
    """
    dtype = Full64BitMask.minimum_dtype(asuint=asuint)
    assert dtype == (np.uint64 if asuint else np.int64), (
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
    assert np.all(value == 1), "Clearing bit 63 disturbed the other bits"

    value = Full64BitMask.toggle(value, "B63")
    assert np.all(Full64BitMask.flagged(value, flag="B63")), (
        "Toggling an unset bit 63 did not set it"
    )


def test_bit_63_through_a_mask_array():
    """The array wrapper can set and read bit 63 by name."""
    mask = Full64MaskArray((3,))
    mask.turn_on("B63", select=np.array([True, False, True]))
    assert np.array_equal(mask.B63, [True, False, True]), (
        "Bit 63 was not set exactly where selected"
    )
    assert mask.flagged_bits(0) == ["B63"], (
        "Bit 63 was not reported at a selected element"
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
    assert np.all(TenBitMask.turn_on(value, "B7") == 128), (
        "A bit that does fit in the type should still be usable"
    )


def test_non_integer_values_are_rejected():
    """Mask operations on a float array are an error."""
    with pytest.raises(BitMaskError, match="integer type"):
        ExampleBitMask.flagged(np.zeros(3, dtype=float), flag="CR")


def test_consolidate():
    """Several bits can be collapsed into one."""
    value = np.array([0, 1, 2, 0], dtype=np.int16)
    value = ExampleBitMask.consolidate(value, ["NODATA", "CR"], "LOWSNR")
    assert np.array_equal(
        ExampleBitMask.flagged(value, flag="LOWSNR"), [False, True, True, False]
    ), "Consolidation did not set the target bit exactly where a source bit was set"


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

    This is the whole point of retiring rather than deleting: the older mask
    has that bit set, and must remain readable.  Omitting retired bits from the
    header record would make every such file fail validation -- turning the
    mechanism that preserves old files into one that rejects them.  For the
    same reason, the retirement marker is left out of the fingerprint.
    """

    class BeforeRetirement(BitMask):
        prefix = "EXBIT"
        bits = {
            "NODATA": "Pixel has no data",
            "CR": "Pixel contaminated by a cosmic ray",
            "OLDFLAG": "Pixel was rejected by a since-removed test",
            "LOWSNR": "Pixel has low signal-to-noise",
        }

    # A header written while OLDFLAG was still live
    hdr = BeforeRetirement.to_header()
    # ... is still valid against the class that has since retired it
    ExampleBitMask.validate_header(hdr)
    assert len(recwarn.list) == 0, (
        f"Retiring a bit made older files warn: {[str(w.message) for w in recwarn.list]}"
    )


def test_long_descriptions_do_not_warn(recwarn):
    """
    An over-long description is truncated deliberately, not by astropy.

    astropy truncates it anyway, but with a VerifyWarning on every write.  The
    comment is a convenience; what the file needs to interpret a mask is the
    name-to-value mapping, which is the card's value and is never truncated.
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


@pytest.mark.parametrize("namelen", [1, 4, 8, 12, 20, 30, 40])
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
    """
    A mask written under different definitions is rejected, not reinterpreted.

    This is the failure that motivates writing the definitions alongside the
    data: the integers are still perfectly readable, they just mean something
    else.
    """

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
    """
    A bit's keyword is the same whether the mask has 10 bits or 64.

    With the bit number padded only to the width of the largest one, adding
    an eleventh bit would rename every keyword (BIT9 to BIT09).
    """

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
    """
    A header written with unpadded bit numbers (EXBIT0) is still understood.

    The bit number is parsed as an integer, so files written before the
    keywords were padded to two digits remain readable.
    """
    hdr = fits.Header()
    for i, name in enumerate(ExampleBitMask.all_keys()):
        hdr[f"EXBIT{i}"] = name
    ExampleBitMask.validate_header(hdr)


@pytest.mark.parametrize("prefix", ["TOOLONG", "pixbit", "PIX BT", ""])
def test_invalid_prefix_fails_when_the_class_is_declared(prefix):
    """
    A prefix that cannot form a valid FITS keyword is rejected at declaration.

    At most 6 characters leave room for the two-digit bit number within the
    8-character keyword limit.  Lower case is rejected because astropy
    upper-cases keywords as it writes them, so the prefix would no longer
    match them on reading.
    """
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
    """
    With a 6-character prefix and all 64 bits, every keyword is standard.

    Longer keywords make astropy write HIERARCH cards, with a warning for
    each.
    """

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
    """
    The fingerprint changes when a description does, but not on retirement.
    """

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
    """
    Matching names with a different fingerprint is a warning, not an error.

    The names and positions say the layout is the same, so the values can be
    read; but a description changed, so a bit may no longer mean what it did.
    """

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


def test_to_header_without_astropy_says_how_to_install_it(monkeypatch):
    """
    Without astropy, creating a header names the extra that provides it.

    astropy is optional, so a user without it should be told how to get it
    rather than shown a bare ModuleNotFoundError.
    """
    # A None entry in sys.modules makes the import fail as if the package were
    # absent.
    monkeypatch.setitem(sys.modules, "astropy.io", None)
    with pytest.raises(ImportError, match=r"bitmask\[fits\]"):
        ExampleBitMask.to_header()


def test_header_survives_a_file(tmp_path):
    """The definitions survive an actual FITS write and read."""
    f = tmp_path / "mask.fits"
    mask = ExampleMaskArray((4,))
    mask.turn_on("CR", select=np.array([True, False, True, False]))
    fits.PrimaryHDU(data=mask.mask, header=mask.to_header()).writeto(f)
    with fits.open(f) as hdu:
        ExampleBitMask.validate_header(hdu[0].header)
        restored = ExampleMaskArray(hdu[0].data)
        assert np.array_equal(restored.CR, mask.CR), (
            "Mask values did not survive a round trip through a FITS file"
        )


# ----------------------------------------------------------------------
# BitMaskArray
# ----------------------------------------------------------------------
def test_array_attribute_access():
    """A bit is readable by name as a boolean array."""
    mask = ExampleMaskArray((5,))
    mask.turn_on("CR", select=np.array([True, False, True, False, False]))
    assert np.array_equal(mask.CR, [True, False, True, False, False]), (
        "Attribute access did not return the boolean array for the named bit"
    )
    assert not np.any(mask.NODATA), "An unset bit reported as set"


def test_array_attribute_access_rejects_unknown_names():
    """An unknown attribute is an AttributeError, not a silent empty result."""
    mask = ExampleMaskArray((5,))
    with pytest.raises(AttributeError):
        mask.NO_SUCH_BIT


def test_array_turn_on_everywhere():
    """
    Omitting the selection sets the bit everywhere.

    The selection defaults to Ellipsis rather than None, because numpy reads
    None as a new axis and would reshape the array instead of selecting it all.
    """
    mask = ExampleMaskArray((3,))
    mask.turn_on("CR")
    assert np.all(mask.CR), "Omitting the selection did not set the bit everywhere"
    assert mask.shape == (3,), "Setting a bit everywhere changed the array shape"

    mask.turn_off("CR")
    assert not np.any(mask.CR), (
        "Omitting the selection did not clear the bit everywhere"
    )
    assert mask.shape == (3,), "Clearing a bit everywhere changed the array shape"


def test_array_adopts_an_existing_array():
    """An existing integer array can be adopted, and must be integer."""
    values = np.array([0, 2, 3], dtype=np.int16)
    mask = ExampleMaskArray(values)
    assert np.array_equal(mask.CR, [False, True, True]), (
        "An adopted array was not interpreted with the declared bits"
    )
    with pytest.raises(BitMaskError, match="integer type"):
        ExampleMaskArray(np.zeros(3, dtype=float))


def test_array_requires_a_bitmask():
    """An array class that declares no bitmask has meaningless values."""

    class Undeclared(BitMaskArray):
        pass

    with pytest.raises(BitMaskCodingError, match="does not declare a bitmask"):
        Undeclared((3,))


def test_array_flagged_bits():
    """The bits set at one element can be named."""
    mask = ExampleMaskArray((3,))
    mask.turn_on(["NODATA", "LOWSNR"], select=1)
    assert mask.flagged_bits(1) == ["NODATA", "LOWSNR"], (
        "The bits set at the selected element were not reported"
    )
    assert mask.flagged_bits(0) == [], "An unflagged element reported bits"
