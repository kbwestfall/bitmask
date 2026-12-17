"""
Select flags from the example mask with :func:`bitmask.BitMask.flagged` and
with :func:`astropy.nddata.bitmask.bitfield_to_boolean_mask`, and check that
each pair of expressions gives the same boolean array.

Prints a Markdown table of the tasks, the expression used on each side, and
whether the results agree.  Run with
``uv run python claude/bitmask_vs_nddata/selection.py``.
"""

import numpy as np
from masks import ImageBitMask, ImageDQ, example_mask

from astropy.nddata.bitmask import bitfield_to_boolean_mask


def selection_tasks():
    """
    Return the selection tasks compared in ``bitmask_vs_nddata.md``.

    Returns
    -------
    list
        One tuple per task: a description, the ``bitmask`` expression, and the
        ``astropy`` expression.  Each expression is evaluated with ``m`` bound
        to the example mask, so the code shown is exactly the code that runs.
    """
    return [
        ("Any flag set", "ImageBitMask.flagged(m)", "bitfield_to_boolean_mask(m)"),
        (
            "Only `SATURATED` or `COSMICRAY`",
            "ImageBitMask.flagged(m, flag=['SATURATED', 'COSMICRAY'])",
            (
                "bitfield_to_boolean_mask(m, ignore_flags='~(SATURATED,COSMICRAY)', "
                "flag_name_map=ImageDQ)"
            ),
        ),
        (
            "Same, names in a list",
            "ImageBitMask.flagged(m, flag=['SATURATED', 'COSMICRAY'])",
            (
                "bitfield_to_boolean_mask(m, ignore_flags=['SATURATED', 'COSMICRAY'], "
                "flip_bits=True, flag_name_map=ImageDQ)"
            ),
        ),
        (
            "Same, from a configuration string",
            "ImageBitMask.flagged(m, flag=ImageBitMask.parse('SATURATED | COSMICRAY'))",
            (
                "bitfield_to_boolean_mask(m, ignore_flags='~(SATURATED,COSMICRAY)', "
                "flag_name_map=ImageDQ)"
            ),
        ),
        (
            "Same, by DQ value (8 + 16 = 24)",
            "ImageBitMask.flagged(m, flag=ImageBitMask.from_value(24))",
            "bitfield_to_boolean_mask(m, ignore_flags='~24')",
        ),
        (
            "Any flag except `USER`",
            "ImageBitMask.flagged(m, flag=ImageBitMask.any_of().without('USER'))",
            "bitfield_to_boolean_mask(m, ignore_flags='USER', flag_name_map=ImageDQ)",
        ),
        (
            "`SATURATED` but not `COSMICRAY`",
            (
                "ImageBitMask.flagged(m, flag=ImageBitMask.any_of('SATURATED')"
                ".none_of('COSMICRAY'))"
            ),
            (
                "bitfield_to_boolean_mask(m, ignore_flags='~SATURATED', flag_name_map=ImageDQ) "
                "& ~bitfield_to_boolean_mask(m, ignore_flags='~COSMICRAY', flag_name_map=ImageDQ)"
            ),
        ),
        (
            "Same, from a configuration string",
            "ImageBitMask.flagged(m, flag=ImageBitMask.parse('SATURATED &! COSMICRAY'))",
            (
                "bitfield_to_boolean_mask(m, ignore_flags='~SATURATED', flag_name_map=ImageDQ) "
                "& ~bitfield_to_boolean_mask(m, ignore_flags='~COSMICRAY', flag_name_map=ImageDQ)"
            ),
        ),
        (
            "Both `SATURATED` and `COSMICRAY`",
            "ImageBitMask.flagged(m, flag=ImageBitMask.all_of('SATURATED', 'COSMICRAY'))",
            (
                "bitfield_to_boolean_mask(m, ignore_flags='~SATURATED', flag_name_map=ImageDQ) "
                "& bitfield_to_boolean_mask(m, ignore_flags='~COSMICRAY', flag_name_map=ImageDQ)"
            ),
        ),
        (
            "Any flag except `USER`, from a configuration string",
            "ImageBitMask.flagged(m, flag=ImageBitMask.parse('* - USER'))",
            "bitfield_to_boolean_mask(m, ignore_flags='USER', flag_name_map=ImageDQ)",
        ),
        (
            "Good pixels (inverted)",
            "ImageBitMask.flagged(m, invert=True)",
            "bitfield_to_boolean_mask(m, good_mask_value=True)",
        ),
        (
            "Integer 0/1 output",
            "ImageBitMask.flagged(m).astype(np.uint8)",
            "bitfield_to_boolean_mask(m, dtype=np.uint8)",
        ),
    ]


def main():
    """
    Evaluate every task both ways and print the comparison table.

    Raises
    ------
    AssertionError
        Raised if the two expressions for any task disagree.
    """
    m = example_mask()
    namespace = {
        "np": np,
        "m": m,
        "ImageBitMask": ImageBitMask,
        "ImageDQ": ImageDQ,
        "bitfield_to_boolean_mask": bitfield_to_boolean_mask,
    }
    print("| Task | `bitmask` | `astropy.nddata.bitmask` | Same result |")
    print("|---|---|---|---|")
    for task, ours, theirs in selection_tasks():
        # NOTE: eval of the fixed strings above keeps the code printed in the
        # table identical to the code that produced the result.
        ours_result = eval(ours, namespace)
        theirs_result = eval(theirs, namespace)
        same = ours_result.dtype == theirs_result.dtype and np.array_equal(
            ours_result, theirs_result
        )
        assert same, f"{task}: the two expressions should select the same pixels"
        # A '|' inside a table cell must be escaped in Markdown.
        cells = [text.replace("|", "\\|") for text in (ours, theirs)]
        print(f"| {task} | `{cells[0]}` | `{cells[1]}` | {'yes' if same else 'NO'} |")


if __name__ == "__main__":
    main()
