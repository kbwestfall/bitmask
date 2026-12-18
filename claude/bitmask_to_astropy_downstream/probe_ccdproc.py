"""
Run ``ccdproc``'s public functions on a :class:`astropy.nddata.CCDData` whose
mask is a :class:`bitmask.BitMask`, as the Phase 5 setter of ``NDDataArray``
would keep it.

astropy 8 converts any mask to booleans when it is set, so the mask is put
into the private ``_mask`` attribute instead.  Each row of the printed
Markdown table says what became of the mask, or what was raised and where.

``ccdproc`` is not a dependency of ``bitmask``, so run this in an environment
that has ``bitmask``, ``ccdproc``, ``reproject`` and ``astroscrappy`` (see
``bitmask_to_astropy_downstream.md``), with
``python claude/bitmask_to_astropy_downstream/probe_ccdproc.py``.
"""

import tempfile
import traceback
import warnings
from pathlib import Path

import ccdproc
import numpy as np

from astropy import units as u
from astropy.nddata import CCDData, StdDevUncertainty
from astropy.wcs import WCS
from bitmask import BitDef, BitMask, BitMaskWarning


class PixelMask(BitMask):
    """A small mask with a retired bit."""

    bits = [
        BitDef("BAD", 0, "Bad pixel"),
        BitDef("OLD", 1, "Retired test", retired=True),
        BitDef("SAT", 2, "Saturated"),
    ]


# 0 is clean, 1 BAD, 2 OLD (retired), 4 SAT, 5 BAD and SAT, and 8 the
# undeclared bit 3, which flagged() leaves out and a boolean conversion counts.
RAW = np.array([[0, 1, 2, 4], [8, 0, 0, 0], [0, 0, 0, 0], [0, 0, 5, 0]], dtype=np.uint8)


def make(value=100.0, mask="bitmask"):
    """
    Return a 4x4 image with an uncertainty and the mask asked for.

    Parameters
    ----------
    value : float, optional
        The value of every pixel.
    mask : {"bitmask", "bool", "none"}, optional
        A :class:`PixelMask` of ``RAW``, put in ``_mask`` as Phase 5 would
        keep it; the boolean ``RAW != 0``; or no mask.

    Returns
    -------
    :class:`astropy.nddata.CCDData`
        The image.
    """
    ccd = CCDData(
        np.full((4, 4), value),
        unit=u.adu,
        uncertainty=StdDevUncertainty(np.ones((4, 4))),
    )
    if mask == "bitmask":
        ccd._mask = PixelMask(RAW.copy())
    elif mask == "bool":
        ccd._mask = RAW != 0
    return ccd


def make_with_wcs():
    """
    Return the image of :func:`make`, with a celestial WCS.

    Returns
    -------
    :class:`astropy.nddata.CCDData`
        The image.
    """
    ccd = make()
    wcs = WCS(naxis=2)
    wcs.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    wcs.wcs.crpix = [2, 2]
    wcs.wcs.cdelt = [-0.001, 0.001]
    wcs.wcs.crval = [10, 10]
    ccd.wcs = wcs
    return ccd


def describe(result, layout):
    """
    Describe the mask of a result.

    Parameters
    ----------
    result : object
        What the operation returned; for a tuple, its first item.
    layout : callable
        What the operation does to the pixels' positions, applied to ``RAW``
        to give the values the mask is compared with.

    Returns
    -------
    str
        What the mask became.
    """
    ccd = result[0] if isinstance(result, tuple) else result
    mask = getattr(ccd, "mask", None)
    if isinstance(mask, BitMask):
        return f"Kept as {type(mask).__name__}"
    if mask is None:
        return "No mask"
    mask = np.asarray(mask)
    raw = layout(RAW)
    if mask.shape != raw.shape:
        return f"{mask.dtype}, shape {mask.shape}"
    if mask.dtype == bool and np.array_equal(mask, PixelMask.flagged(raw)):
        return "Boolean, flagged()"
    if mask.dtype == bool and np.array_equal(mask, raw != 0):
        return "Boolean, any bit set"
    return f"{mask.dtype}: {mask.astype(int).tolist()}"


def outcome(operation, layout):
    """
    Run an operation and describe what became of the mask.

    Parameters
    ----------
    operation : callable
        The operation, taking no arguments.
    layout : callable
        As for :func:`describe`.

    Returns
    -------
    str
        The description, or the error raised and the line that raised it.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return describe(operation(), layout)
        except Exception as error:
            # The deepest line of ccdproc or astropy, or else of any installed
            # package (bitmask itself, for an error it raises directly).
            frames = [
                frame
                for frame in traceback.extract_tb(error.__traceback__)
                if "site-packages" in frame.filename
            ]
            known = [
                frame
                for frame in frames
                if any(name in frame.filename for name in ("ccdproc/", "astropy/"))
            ]
            frame = frames[-1] if len(known) == 0 else known[-1]
            where = f"{frame.filename.split('site-packages/')[-1]}:{frame.lineno}"
            return f"{type(error).__name__} at {where}: {str(error)[:100]}"


def operations():
    """
    Return the operations to run.

    Returns
    -------
    list
        One tuple per operation: its name, a callable taking no arguments,
        and, where the operation moves pixels, what it does to their
        positions (see :func:`describe`).
    """
    output = Path(tempfile.mkdtemp())
    master, bool_master, plain = make(10.0), make(10.0, "bool"), make(10.0, "none")
    gain = 2 * u.electron / u.adu
    return [
        ("ccd.copy()", lambda: make().copy()),
        ("ccd[0:3, 0:3]", lambda: make()[0:3, 0:3], lambda raw: raw[0:3, 0:3]),
        ("ccd.add(ccd)", lambda: make().add(make())),
        ("ccd_process(ccd)", lambda: ccdproc.ccd_process(make())),
        ("ccd_process(ccd, gain=...)", lambda: ccdproc.ccd_process(make(), gain=gain)),
        (
            "ccd_process(ccd, bad_pixel_mask=BitMask)",
            lambda: ccdproc.ccd_process(
                make(mask="none"), bad_pixel_mask=PixelMask(RAW.copy())
            ),
        ),
        (
            "trim_image",
            lambda: ccdproc.trim_image(make(), fits_section="[1:2, 1:2]"),
            lambda raw: raw[0:2, 0:2],
        ),
        (
            "subtract_overscan",
            lambda: ccdproc.subtract_overscan(
                make(), overscan=make()[:, 0:1], overscan_axis=1
            ),
        ),
        (
            "subtract_bias, master BitMask",
            lambda: ccdproc.subtract_bias(make(), master),
        ),
        (
            "subtract_bias, master boolean",
            lambda: ccdproc.subtract_bias(make(), bool_master),
        ),
        (
            "subtract_bias, master unmasked",
            lambda: ccdproc.subtract_bias(make(), plain),
        ),
        (
            "subtract_dark",
            lambda: ccdproc.subtract_dark(
                make(), master, data_exposure=1 * u.s, dark_exposure=1 * u.s
            ),
        ),
        ("flat_correct", lambda: ccdproc.flat_correct(make(), make(2.0))),
        ("gain_correct", lambda: ccdproc.gain_correct(make(), gain)),
        (
            "transform_image",
            lambda: ccdproc.transform_image(make(), np.fliplr),
            np.fliplr,
        ),
        ("block_reduce", lambda: ccdproc.block_reduce(make(), 2)),
        ("block_average", lambda: ccdproc.block_average(make(), 2)),
        ("block_replicate", lambda: ccdproc.block_replicate(make(), 2)),
        ("rebin (deprecated)", lambda: ccdproc.rebin(make(), (8, 8))),
        (
            "cosmicray_median",
            lambda: ccdproc.cosmicray_median(
                make(), thresh=5, mbox=3, error_image=np.ones((4, 4))
            ),
        ),
        ("cosmicray_lacosmic", lambda: ccdproc.cosmicray_lacosmic(make(), sigclip=5)),
        (
            "wcs_project",
            lambda: ccdproc.wcs_project(make_with_wcs(), make_with_wcs().wcs),
        ),
        (
            "Combiner(...).average_combine()",
            lambda: ccdproc.Combiner([make(), make()]).average_combine(),
        ),
        (
            "combine(..., method='median')",
            lambda: ccdproc.combine([make(), make()], method="median"),
        ),
        (
            "combine(..., output_file=...)",
            lambda: ccdproc.combine([make(), make()], output_file=output / "c.fits"),
        ),
        ("ccd.write(...)", lambda: make().write(output / "a.fits")),
        ("ccd.data[ccd.mask]", lambda: make().data[make().mask]),
    ]


def main():
    """
    Print the outcome of each operation as a Markdown table.
    """
    # The undeclared bit in RAW is deliberate.
    warnings.simplefilter("ignore", category=BitMaskWarning)
    print("| Operation | Outcome with a `BitMask` mask |")
    print("|---|---|")
    for name, operation, *layout in operations():
        layout = np.asarray if len(layout) == 0 else layout[0]
        print(f"| {name} | {outcome(operation, layout)} |")


if __name__ == "__main__":
    main()
