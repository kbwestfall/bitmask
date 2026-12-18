"""
Run ``specutils`` operations on a :class:`specutils.Spectrum` whose mask is a
:class:`bitmask.BitMask`, a boolean array or an integer array.

The ``BitMask`` is tried twice: given to the constructor, which runs
``Spectrum``'s own mask setter, and put into the private ``_mask`` attribute,
as if that setter kept it.  Each row of the printed Markdown table says what
became of the mask (or the result), or what was raised and where.

``specutils`` is not a dependency of ``bitmask``, so run this in an
environment that has both (see ``bitmask_to_astropy_downstream.md``), with
``python claude/bitmask_to_astropy_downstream/probe_specutils.py``.
"""

import tempfile
import traceback
import warnings
from pathlib import Path

import numpy as np
from specutils import SpectralRegion, Spectrum, SpectrumCollection
from specutils.analysis import (
    centroid,
    equivalent_width,
    fwhm,
    gaussian_sigma_width,
    line_flux,
    snr,
)
from specutils.fitting import fit_lines
from specutils.manipulation import (
    FluxConservingResampler,
    box_smooth,
    excise_regions,
    extract_region,
    noise_region_uncertainty,
    snr_threshold,
)

from astropy import units as u
from astropy.modeling import models
from astropy.nddata import StdDevUncertainty
from bitmask import BitDef, BitMask


class PixelMask(BitMask):
    """A small mask for a spectrum."""

    bits = [BitDef("BAD", 0, "Bad pixel"), BitDef("SKY", 1, "Sky line residual")]


SIZE = 50
RAW = np.zeros(SIZE, dtype=np.uint8)
RAW[[3, 4]] = 1
RAW[40] = 2
AXIS = np.linspace(6000, 6100, SIZE) * u.AA
# A Gaussian emission line on a flat continuum.
FLUX = (1 + 5 * np.exp(-0.5 * ((AXIS.value - 6050) / 3) ** 2)) * u.Jy
KINDS = ("BitMask, via the setter", "BitMask, if kept", "Boolean", "Integer")


def make(kind):
    """
    Return the spectrum with the mask asked for.

    Parameters
    ----------
    kind : str
        One of ``KINDS``.

    Returns
    -------
    :class:`specutils.Spectrum`
        The spectrum.
    """
    masks = {
        "BitMask, via the setter": PixelMask(RAW.copy()),
        "BitMask, if kept": None,
        "Boolean": RAW != 0,
        "Integer": RAW.copy(),
    }
    spectrum = Spectrum(
        flux=FLUX.copy(),
        spectral_axis=AXIS,
        mask=masks[kind],
        uncertainty=StdDevUncertainty(np.full(SIZE, 0.1)),
    )
    if kind == "BitMask, if kept":
        spectrum._mask = PixelMask(RAW.copy())
    return spectrum


def describe(result):
    """
    Describe a result: its mask, or the value computed.

    Parameters
    ----------
    result : object
        What the operation returned.

    Returns
    -------
    str
        The description.
    """
    if hasattr(result, "mask"):
        mask = result.mask
        if mask is None:
            return "No mask"
        if isinstance(mask, BitMask):
            return f"Kept as {type(mask).__name__}"
        return f"{np.asarray(mask).dtype} mask"
    if isinstance(result, u.Quantity) and result.isscalar:
        return f"{result.value:.4g} {result.unit}"
    if isinstance(result, models.Gaussian1D):
        return f"Fit mean {result.mean.value:.2f}"
    return "Works" if result is None else type(result).__name__


def outcome(operation, kind):
    """
    Run an operation on one kind of mask and describe the result.

    Parameters
    ----------
    operation : callable
        The operation, taking the spectrum.
    kind : str
        One of ``KINDS``.

    Returns
    -------
    str
        The description, or the error raised and the line that raised it.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return describe(operation(make(kind)))
        except Exception as error:
            frames = traceback.extract_tb(error.__traceback__)
            known = [
                frame
                for frame in frames
                if any(name in frame.filename for name in ("specutils", "astropy"))
            ]
            frame = frames[-1] if len(known) == 0 else known[-1]
            where = f"{frame.filename.split('site-packages/')[-1]}:{frame.lineno}"
            return f"{type(error).__name__} at {where}: {str(error)[:60]}"


def operations():
    """
    Return the operations to run.

    Returns
    -------
    list
        One tuple per operation: its name, and a callable taking the spectrum.
    """
    line = SpectralRegion(6040 * u.AA, 6060 * u.AA)
    continuum = SpectralRegion(6000 * u.AA, 6030 * u.AA)
    excised = [SpectralRegion(6010 * u.AA, 6020 * u.AA)]
    gaussian = models.Gaussian1D(5, 6050 * u.AA, 3 * u.AA)
    new_axis = np.linspace(6010, 6090, 20) * u.AA
    return [
        ("spec[10:20]", lambda s: s[10:20]),
        ("spec + spec", lambda s: s + s),
        ("spec * 2", lambda s: s * 2),
        ("collapse('mean')", lambda s: s.collapse("mean", axis=None)),
        ("line_flux", line_flux),
        ("equivalent_width", equivalent_width),
        ("centroid", centroid),
        ("fwhm", fwhm),
        ("gaussian_sigma_width", gaussian_sigma_width),
        ("snr", snr),
        ("fit_lines", lambda s: fit_lines(s, gaussian)),
        ("extract_region", lambda s: extract_region(s, line)),
        ("excise_regions", lambda s: excise_regions(s, excised)),
        ("noise_region_uncertainty", lambda s: noise_region_uncertainty(s, continuum)),
        ("snr_threshold", lambda s: snr_threshold(s, 3)),
        ("box_smooth", lambda s: box_smooth(s, 3)),
        ("FluxConservingResampler", lambda s: FluxConservingResampler()(s, new_axis)),
        (
            "SpectrumCollection.from_spectra",
            lambda s: SpectrumCollection.from_spectra([s, s]),
        ),
        (
            "write tabular-fits",
            lambda s: s.write(
                Path(tempfile.mkdtemp()) / "s.fits", format="tabular-fits"
            ),
        ),
    ]


def main():
    """
    Print the outcome of each operation on each kind of mask, as a Markdown
    table.
    """
    print("| Operation | " + " | ".join(KINDS) + " |")
    print("|---" * (len(KINDS) + 1) + "|")
    for name, operation in operations():
        cells = [outcome(operation, kind) for kind in KINDS]
        print(f"| {name} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()
