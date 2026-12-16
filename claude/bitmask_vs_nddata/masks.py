"""
The example CCD bad-pixel mask, declared both with :class:`bitmask.BitMask`
and with :class:`astropy.nddata.bitmask.BitFlagNameMap`.

The other scripts in this directory import from this module.  See
``bitmask_vs_nddata.md`` in the parent directory, ``claude/``.
"""

import numpy as np

from astropy.nddata.bitmask import BitFlagNameMap
from bitmask import BitMask, BitMaskArray


class ImageBitMask(BitMask):
    """
    Bad-pixel flags for a CCD image: the example mask of the comparison.
    """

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


class ImageMask(BitMaskArray):
    """
    An integer mask array whose bits are defined by :class:`ImageBitMask`.
    """

    bitmask = ImageBitMask


class ImageDQ(BitFlagNameMap):
    """
    The same flags as :class:`ImageBitMask`, as an ``astropy`` name map.

    Each flag is given by its value (a power of two), not its position, so
    ``NODATA = 1`` is bit 0 and ``USER = 64`` is bit 6.
    """

    NODATA = 1, "Pixel has no data"
    BPM = 2, "Pixel marked as bad by instrument team"
    MINCOUNTS = 4, "Pixel below instrument minimum value"
    SATURATED = 8, "Pixel is saturated"
    COSMICRAY = 16, "Pixel is affected by a cosmic ray"
    NOTFINITE = 32, "Pixel value is not finite"
    USER = 64, "Pixel masked by user"


def example_mask():
    """
    Build the fixed 4x4 example mask used throughout the comparison.

    Row 0 has no flags set.  Row 1 has a single flag in each of its first
    three pixels (``NODATA``, ``BPM``, ``MINCOUNTS``) and none in the last.
    Row 2 does the same for ``SATURATED``, ``COSMICRAY`` and ``NOTFINITE``.
    Row 3 holds ``USER`` alone and three combinations:
    ``SATURATED`` + ``COSMICRAY``, ``BPM`` + ``USER``, and every bit.

    Returns
    -------
    :class:`numpy.ndarray`
        A ``uint8`` array of shape (4, 4).
    """
    mask = ImageMask((4, 4), asuint=True)
    single = {
        (1, 0): "NODATA",
        (1, 1): "BPM",
        (1, 2): "MINCOUNTS",
        (2, 0): "SATURATED",
        (2, 1): "COSMICRAY",
        (2, 2): "NOTFINITE",
        (3, 0): "USER",
    }
    for index, flag in single.items():
        mask.mask[index] = ImageBitMask.turn_on(mask.mask[index], flag)
    mask.mask[3, 1] = ImageBitMask.turn_on(mask.mask[3, 1], ["SATURATED", "COSMICRAY"])
    mask.mask[3, 2] = ImageBitMask.turn_on(mask.mask[3, 2], ["BPM", "USER"])
    mask.mask[3, 3] = ImageBitMask.turn_on(mask.mask[3, 3], ImageBitMask.keys())
    return np.array(mask.mask)


def main():
    """
    Print the example mask and the bit table generated from the class.
    """
    print(example_mask())
    ImageBitMask.info()


if __name__ == "__main__":
    main()
