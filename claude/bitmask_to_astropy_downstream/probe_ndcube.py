"""
Run ``ndcube`` operations on an :class:`ndcube.NDCube` whose mask is a
:class:`bitmask.BitMask`.

``NDCube`` stores any mask unchanged, so no private attribute is needed.  Each
row of the printed Markdown table says what became of the mask, or what was
raised and where.

``ndcube`` is not a dependency of ``bitmask`` (``specutils`` installs it), so
run this in an environment that has both (see
``bitmask_to_astropy_downstream.md``), with
``python claude/bitmask_to_astropy_downstream/probe_ndcube.py``.
"""

import traceback
import warnings

import numpy as np
from ndcube import NDCube

from astropy.wcs import WCS
from bitmask import BitDef, BitMask


class PixelMask(BitMask):
    """A small mask for a cube."""

    bits = [BitDef("BAD", 0, "Bad pixel"), BitDef("SKY", 1, "Sky line residual")]


RAW = np.zeros((4, 5), dtype=np.uint8)
RAW[1, 2] = 1
RAW[3, 0] = 2


def make():
    """
    Return a 4x5 cube with a :class:`PixelMask` mask.

    Returns
    -------
    :class:`ndcube.NDCube`
        The cube.
    """
    return NDCube(np.ones((4, 5)), wcs=WCS(naxis=2), mask=PixelMask(RAW.copy()))


def outcome(operation):
    """
    Run an operation and describe what became of the mask.

    Parameters
    ----------
    operation : callable
        The operation, taking no arguments.

    Returns
    -------
    str
        The description, or the error raised and the line that raised it.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            mask = operation().mask
        except Exception as error:
            frames = traceback.extract_tb(error.__traceback__)
            known = [frame for frame in frames if "ndcube" in frame.filename]
            frame = frames[-1] if len(known) == 0 else known[-1]
            where = f"{frame.filename.split('site-packages/')[-1]}:{frame.lineno}"
            return f"{type(error).__name__} at {where}: {str(error)[:70]}"
    if isinstance(mask, BitMask):
        return f"Kept as {type(mask).__name__}"
    return "No mask" if mask is None else f"{np.asarray(mask).dtype} mask"


def main():
    """
    Print the outcome of each operation as a Markdown table.
    """
    operations = [
        ("NDCube(..., mask=BitMask)", make),
        ("cube[1:3]", lambda: make()[1:3]),
        ("cube * 2", lambda: make() * 2),
        ("cube + cube", lambda: make() + make()),
        ("cube.rebin((2, 1))", lambda: make().rebin((2, 1))),
        ("cube.squeeze()", lambda: make().squeeze()),
        ("cube.to_nddata()", lambda: make().to_nddata()),
    ]
    print("| Operation | Outcome |")
    print("|---|---|")
    for name, operation in operations:
        print(f"| {name} | {outcome(operation)} |")


if __name__ == "__main__":
    main()
