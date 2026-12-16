"""
Write the example mask to FITS in four ways, read each file back, and report
what survives.

The four ways:
1. ``bitmask`` alone: the mask in an image extension whose header holds
   :func:`bitmask.BitMask.to_header`.
2. :class:`astropy.nddata.CCDData` with the integer mask as ``mask``.
3. :class:`astropy.nddata.CCDData` with a boolean ``mask``, the integer mask as
   ``flags``, and the bit definitions in ``meta``.
4. :class:`astropy.nddata.CCDData` with one boolean array per bit in a
   :class:`astropy.nddata.FlagCollection`.

Prints the ``bitmask`` header cards, then a Markdown table.  Run with
``uv run python claude/bitmask_vs_nddata/fits_roundtrip.py``.
"""

import tempfile
from pathlib import Path

import numpy as np
from masks import ImageBitMask, example_mask

from astropy.io import fits
from astropy.nddata import CCDData, FlagCollection


def _hdu_summary(path):
    """
    Describe the HDUs in a FITS file.

    Parameters
    ----------
    path : :class:`pathlib.Path`
        The file.

    Returns
    -------
    str
        The extension name and data type of each HDU after the primary.
    """
    with fits.open(path) as hdus:
        return ", ".join(f"{hdu.name} ({hdu.data.dtype})" for hdu in hdus[1:])


def _definition_cards(path):
    """
    Count the header cards recording :class:`ImageBitMask` definitions.

    Parameters
    ----------
    path : :class:`pathlib.Path`
        The file.

    Returns
    -------
    int
        The number of cards, in any HDU, whose keyword starts with the
        :class:`ImageBitMask` prefix.
    """
    with fits.open(path) as hdus:
        return sum(
            keyword.startswith(ImageBitMask.prefix)
            for hdu in hdus
            for keyword in hdu.header.keys()
        )


def _validates(hdr):
    """
    Check a header against :class:`ImageBitMask`.

    Parameters
    ----------
    hdr : :class:`astropy.io.fits.Header`
        The header holding the bit definitions, if any.

    Returns
    -------
    str
        ``'yes'`` if :func:`bitmask.BitMask.validate_header` passes, otherwise
        ``'no'`` and the reason.
    """
    try:
        ImageBitMask.validate_header(hdr)
    except Exception as e:
        return f"no ({type(e).__name__})"
    return "yes"


def write_bitmask_only(path, data, m):
    """
    Write the mask with ``bitmask`` alone and read it back.

    Parameters
    ----------
    path : :class:`pathlib.Path`
        The file to write.
    data : :class:`numpy.ndarray`
        The image.
    m : :class:`numpy.ndarray`
        The integer mask.

    Returns
    -------
    tuple
        The integer mask read back and the header holding the definitions.
    """
    fits.HDUList(
        [
            fits.PrimaryHDU(data),
            fits.ImageHDU(m, header=ImageBitMask.to_header(), name="MASK"),
        ]
    ).writeto(path)
    with fits.open(path) as hdus:
        return np.array(hdus["MASK"].data), hdus["MASK"].header.copy()


def write_ccd_mask(path, data, m):
    """
    Write the integer mask as :attr:`astropy.nddata.CCDData.mask`.

    Parameters
    ----------
    path : :class:`pathlib.Path`
        The file to write.
    data : :class:`numpy.ndarray`
        The image.
    m : :class:`numpy.ndarray`
        The integer mask.

    Returns
    -------
    tuple
        The mask read back and the primary header.
    """
    CCDData(data, unit="adu", mask=m).write(path)
    ccd = CCDData.read(path)
    return ccd.mask, ccd.header


def write_ccd_flags(path, data, m):
    """
    Write a boolean mask, the integer mask as flags, and the definitions.

    Parameters
    ----------
    path : :class:`pathlib.Path`
        The file to write.
    data : :class:`numpy.ndarray`
        The image.
    m : :class:`numpy.ndarray`
        The integer mask.

    Returns
    -------
    tuple
        The flags read back and the primary header.
    """
    CCDData(
        data,
        unit="adu",
        mask=ImageBitMask.flagged(m),
        flags=m,
        meta=ImageBitMask.to_header(),
    ).write(path, hdu_flags="FLAGS")
    ccd = CCDData.read(path, hdu_flags="FLAGS")
    return ccd.flags, ccd.header


def write_ccd_collection(path, data, m):
    """
    Write one boolean array per bit, as an
    :class:`astropy.nddata.FlagCollection`.

    Parameters
    ----------
    path : :class:`pathlib.Path`
        The file to write.
    data : :class:`numpy.ndarray`
        The image.
    m : :class:`numpy.ndarray`
        The integer mask.

    Returns
    -------
    tuple
        The integer mask rebuilt from the arrays read back, and the primary
        header.
    """
    flags = FlagCollection(shape=m.shape)
    for key, plane in zip(ImageBitMask.keys(), ImageBitMask.unpack(m)):
        flags[key] = plane
    CCDData(data, unit="adu", flags=flags).write(path, hdu_flags="FLAGS")
    ccd = CCDData.read(path, hdu_flags="FLAGS")
    rebuilt = np.zeros_like(m)
    for key, plane in ccd.flags.items():
        rebuilt[plane.astype(bool)] = ImageBitMask.turn_on(
            rebuilt[plane.astype(bool)], key
        )
    return rebuilt, ccd.header


def main():
    """
    Write and read the example mask in each of the four ways and print what
    survives.
    """
    m = example_mask()
    data = np.arange(m.size, dtype=float).reshape(m.shape)
    approaches = [
        ("1. `bitmask` header on a mask HDU", write_bitmask_only),
        ("2. `CCDData(mask=m)`", write_ccd_mask),
        ("3. `CCDData(mask=..., flags=m, meta=to_header())`", write_ccd_flags),
        ("4. `CCDData(flags=FlagCollection)`", write_ccd_collection),
    ]
    print("Cards written by ImageBitMask.to_header():")
    print(repr(ImageBitMask.to_header()))
    print()
    print(
        "| Approach | HDUs after the primary | Definition cards | Integer mask recovered "
        "| `validate_header` |"
    )
    print("|---|---|---|---|---|")
    with tempfile.TemporaryDirectory() as tmp:
        for i, (label, writer) in enumerate(approaches):
            path = Path(tmp) / f"approach{i + 1}.fits"
            recovered, hdr = writer(path, data, m)
            same = recovered.dtype == m.dtype and np.array_equal(recovered, m)
            print(
                f"| {label} | {_hdu_summary(path)} | {_definition_cards(path)} "
                f"| {'yes' if same else f'no ({recovered.dtype})'} | {_validates(hdr)} |"
            )


if __name__ == "__main__":
    main()
