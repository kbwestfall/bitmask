"""
Run edge cases through :class:`bitmask.BitMask` and through
:mod:`astropy.nddata.bitmask`, and report what each side does.

Prints a Markdown table with one row per case: the expression run on each
side, and its result or the exception it raised.  Run with
``uv run python claude/bitmask_vs_nddata/edge_cases.py``.
"""

import warnings

import numpy as np
from masks import ImageBitMask, ImageDQ

from astropy.nddata.bitmask import (
    BitFlagNameMap,
    bitfield_to_boolean_mask,
    extend_bit_flag_map,
    interpret_bit_flags,
)
from bitmask import BitDef, BitMask


class WideBitMask(BitMask):
    """
    A mask declaring all 64 bits, ``B00`` to ``B63``.
    """

    prefix = "WIDE"
    bits = [BitDef(f"B{i:02d}", i, f"Bit {i}") for i in range(64)]


WideDQ = extend_bit_flag_map("WideDQ", **{f"B{i:02d}": 1 << i for i in range(64)})
"""
The ``astropy`` name map with the same 64 flags as :class:`WideBitMask`.
"""


def edge_cases():
    """
    Return the edge cases compared in ``bitmask_vs_nddata.md``.

    Returns
    -------
    list
        One tuple per case: a description, the ``bitmask`` expression and the
        ``astropy`` expression.  Either expression may be None where the case
        does not apply to that side.
    """
    sign_bit = np.iinfo(np.int64).min
    return [
        (
            "Lower-case name",
            "ImageBitMask.flagged(24, flag='saturated')",
            "bitfield_to_boolean_mask(24, ignore_flags='~saturated', flag_name_map=ImageDQ)",
        ),
        (
            "Unknown name",
            "ImageBitMask.flagged(24, flag='HOT')",
            "bitfield_to_boolean_mask(24, ignore_flags='~HOT', flag_name_map=ImageDQ)",
        ),
        (
            "Names and numbers mixed",
            None,
            "bitfield_to_boolean_mask(24, ignore_flags='~(SATURATED,16)', flag_name_map=ImageDQ)",
        ),
        (
            "The same flag twice",
            "ImageBitMask.flagged(24, flag=['SATURATED', 'SATURATED'])",
            (
                "bitfield_to_boolean_mask(24, ignore_flags='~(SATURATED,SATURATED)', "
                "flag_name_map=ImageDQ)"
            ),
        ),
        (
            "Float values",
            "ImageBitMask.flagged(np.array([24.]))",
            "bitfield_to_boolean_mask(np.array([24.]))",
        ),
        (
            "A Python list of values",
            "ImageBitMask.flagged([0, 24])",
            "bitfield_to_boolean_mask([0, 24])",
        ),
        (
            "Negative value (int16 -1, every bit set)",
            "ImageBitMask.flagged_bits(np.int16(-1))",
            (
                "bitfield_to_boolean_mask(np.int16(-1), ignore_flags='~USER', "
                "flag_name_map=ImageDQ)"
            ),
        ),
        (
            "Bit 63 in int64",
            f"WideBitMask.flagged(np.array([{sign_bit}]), flag='B63')",
            (
                f"bitfield_to_boolean_mask(np.array([{sign_bit}]), ignore_flags='~B63', "
                "flag_name_map=WideDQ)"
            ),
        ),
        (
            "Bit 63 in uint64",
            f"WideBitMask.flagged(np.array([{1 << 63}], dtype=np.uint64), flag='B63')",
            (
                f"bitfield_to_boolean_mask(np.array([{1 << 63}], dtype=np.uint64), "
                "ignore_flags='~B63', flag_name_map=WideDQ)"
            ),
        ),
        (
            "Bit 8 tested in a uint8 array",
            "WideBitMask.flagged(np.array([255], dtype=np.uint8), flag='B08')",
            (
                "bitfield_to_boolean_mask(np.array([255], dtype=np.uint8), ignore_flags='~B08', "
                "flag_name_map=WideDQ)"
            ),
        ),
        (
            "A value with an undeclared bit (bit 7)",
            "ImageBitMask(np.array([128], dtype=np.uint8)).flagged()",
            "bitfield_to_boolean_mask(np.array([128], dtype=np.uint8))",
        ),
        (
            "Declaring a flag above bit 63",
            "type('X', (BitMask,), {'bits': [BitDef('B64', 64, '')]})",
            "type('X', (BitFlagNameMap,), {'B64': 1 << 64}).B64",
        ),
        (
            "Declaring a flag value that is not a power of two",
            None,
            "type('X', (BitFlagNameMap,), {'BOTH': 3})",
        ),
        (
            "Two names for one bit",
            "type('X', (BitMask,), {'bits': [BitDef('CR', 4, ''), BitDef('COSMICRAY', 4, '')]})",
            "type('X', (BitFlagNameMap,), {'CR': 16, 'COSMICRAY': 16}).CR",
        ),
        (
            "The same name twice in one declaration",
            "type('X', (BitMask,), {'bits': [BitDef('CR', 4, ''), BitDef('CR', 5, '')]})",
            "type('X', (BitFlagNameMap,), {'CR': 16, 'CR': 32}).CR",
        ),
        (
            "Redefining a flag",
            "setattr(ImageBitMask, 'USER', 'Changed')",
            "setattr(ImageDQ, 'USER', 64)",
        ),
    ]


def _outcome(expression, namespace):
    """
    Evaluate an expression and describe what happened.

    Parameters
    ----------
    expression : str, None
        The expression to evaluate.  None means the case does not apply.
    namespace : dict
        The globals to evaluate it with.

    Returns
    -------
    str
        The result's ``repr``, any warning, or the exception raised, formatted
        for a Markdown table cell.
    """
    if expression is None:
        return "not applicable"
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            # NOTE: eval of the fixed strings in edge_cases keeps the code in
            # the table identical to the code that produced the outcome.
            result = repr(eval(expression, namespace))
        except Exception as e:
            message = str(e)
            if len(message) > 70:
                message = message[:67] + "..."
            result = f"raises `{type(e).__name__}`: {message}"
    if len(caught) > 0:
        result += "; warns: " + "; ".join(str(w.message) for w in caught)
    return result.replace("|", "\\|").replace("\n", " ")


def main():
    """
    Run every edge case on both sides and print the comparison table.
    """
    namespace = {
        "np": np,
        "BitDef": BitDef,
        "BitMask": BitMask,
        "BitFlagNameMap": BitFlagNameMap,
        "ImageBitMask": ImageBitMask,
        "ImageDQ": ImageDQ,
        "WideBitMask": WideBitMask,
        "WideDQ": WideDQ,
        "bitfield_to_boolean_mask": bitfield_to_boolean_mask,
        "interpret_bit_flags": interpret_bit_flags,
    }
    print("| Case | `bitmask` | `astropy.nddata.bitmask` |")
    print("|---|---|---|")
    for case, ours, theirs in edge_cases():
        print(
            f"| {case} | {_outcome(ours, namespace)} | {_outcome(theirs, namespace)} |"
        )


if __name__ == "__main__":
    main()
