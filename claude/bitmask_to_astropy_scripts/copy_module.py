"""
Copy ``src/bitmask/bitmask.py`` into ``astropy/nddata/bitmask.py`` in the
astropy branch, with the adjustments listed in
``bitmask_to_astropy_implementation.md`` (Phase 5, step 1).

Run it with ``python claude/bitmask_to_astropy_scripts/copy_module.py``; it
finds the repository from its own location, and the astropy checkout at
``~/Work/packages/astropy/astropy``.  Each edit must match exactly once, so a
change to the source that breaks one stops the copy before anything is written.
With ``--check``, nothing is written; the script reports whether the astropy
file already matches the result.
"""

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src/bitmask/bitmask.py"
DST = Path.home() / "Work/packages/astropy/astropy/astropy/nddata/bitmask.py"
LICENSE_LINE = "# Licensed under a 3-clause BSD style license - see LICENSE.rst\n"

EDITS = [
    # The license files are .rst in astropy.
    (
        "    ``licenses/MANGADAP_LICENSE.md``), the original implementation of\n",
        "    ``licenses/MANGADAP_LICENSE.rst``), the original implementation of\n",
    ),
    (
        "    PypeIt (BSD 3-Clause; see ``licenses/PYPEIT_LICENSE.md``), by way of\n",
        "    PypeIt (BSD 3-Clause; see ``licenses/PYPEIT_LICENSE.rst``), by way of\n",
    ),
    # In astropy, the deprecated interface is this module's own earlier content.
    (
        """\
    The deprecated functions and classes of :mod:`astropy.nddata.bitmask`
    (:func:`bitfield_to_boolean_mask`, :func:`interpret_bit_flags`,
    :class:`BitFlagNameMap`, :func:`extend_bit_flag_map` and
    :class:`InvalidBitFlag`) are copied from ``astropy/nddata/bitmask.py`` in
    `astropy <https://github.com/astropy/astropy>`__ (BSD 3-Clause); see
    ``licenses/README.md``.
""",
        """\
    The earlier functions and classes of this module
    (:func:`bitfield_to_boolean_mask`, :func:`interpret_bit_flags`,
    :class:`BitFlagNameMap`, :func:`extend_bit_flag_map` and
    :class:`InvalidBitFlag`) are deprecated, and kept at the end of it.
""",
    ),
    (
        """\
deprecated functions of :mod:`astropy.nddata.bitmask` are at the end of this
module; ``README.md`` pairs each with its replacement.
""",
        """\
deprecated functions of :mod:`astropy.nddata.bitmask` are at the end of this
module; each one's deprecation message names its replacement.
""",
    ),
    # The deprecated docstrings' examples warn, which astropy's doctests treat as
    # errors (D58).
    (
        """\
    "interpret_bit_flags",
    "mask_or",
]


class BitMaskError(Exception):
""",
        """\
    "interpret_bit_flags",
    "mask_or",
]

# The examples of the deprecated interface issue deprecation warnings; its
# tests are at the end of tests/test_bitmask.py.
__doctest_skip__ = [
    "BitFlagNameMap",
    "bitfield_to_boolean_mask",
    "extend_bit_flag_map",
    "interpret_bit_flags",
]


class BitMaskError(Exception):
""",
    ),
    # Cross-references name the astropy package.
    (":class:`~bitmask.BitMask` that", ":class:`~astropy.nddata.BitMask` that"),
    (
        ":func:`~bitmask.BitMask.validate_header`",
        ":func:`~astropy.nddata.BitMask.validate_header`",
    ),
    (":class:`~bitmask.BitMaskWarning`", ":class:`~astropy.nddata.BitMaskWarning`"),
    # The note on the deprecated section, and its change markers.
    (
        """\
# Everything below is copied from astropy/nddata/bitmask.py in astropy
# (BSD 3-Clause; see licenses/ASTROPY_LICENSE.md), so that code written for
# it keeps working, unchanged, while it is deprecated; astropy's own tests of
# it run as tests/test_astropy_bitmask.py.  It is kept as astropy wrote it,
# and is exempt from the conventions in AGENTS.md.  The changes, each marked
""",
        """\
# Everything below is the earlier content of this module, kept so that code
# written for it keeps working, unchanged, while it is deprecated; its tests
# are the last block of tests/test_bitmask.py.  The changes, each marked
""",
    ),
    (
        "# Added in bitmask: the astropy version that deprecates this interface.\n",
        """\
# Added for the deprecation: the astropy version that deprecates this
# interface.
""",
    ),
    (
        """\
        # Added in bitmask: defining a map is deprecated.  The base class has
        # no bases, and extend_bit_flag_map, which warns itself, passes
        # _locked=False.
""",
        """\
        # Added for the deprecation: defining a map is deprecated.  The base
        # class has no bases, and extend_bit_flag_map, which warns itself,
        # passes _locked=False.
""",
    ),
    (
        """\
        # Changed in bitmask: the warning points at the caller, and the
        # undecorated function does not warn again.
""",
        """\
        # Changed for the deprecation: the warning points at the caller, and
        # the undecorated function does not warn again.
""",
    ),
    (
        "    # Changed in bitmask: the undecorated function, so one call warns once.\n",
        """\
    # Changed for the deprecation: the undecorated function, so one call
    # warns once.
""",
    ),
]


def adapted(text):
    """
    Return the source module adapted for astropy.

    Parameters
    ----------
    text : str
        The text of ``src/bitmask/bitmask.py``.

    Returns
    -------
    str
        The text of ``astropy/nddata/bitmask.py``.
    """
    for old, new in EDITS:
        count = text.count(old)
        if count != 1:
            sys.exit(f"Expected one match, found {count}, for:\n{old}")
        text = text.replace(old, new)
    return LICENSE_LINE + text


def main():
    """
    Write the adapted module, or with ``--check`` compare it with the astropy file.
    """
    result = adapted(SRC.read_text())
    if "--check" in sys.argv[1:]:
        if DST.read_text() == result:
            print(f"{DST} matches.")
        else:
            sys.exit(f"{DST} differs from the adapted source.")
        return
    DST.write_text(result)
    print(f"Wrote {DST}.")


if __name__ == "__main__":
    main()
