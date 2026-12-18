"""
Build ``astropy/nddata/tests/test_bitmask.py`` in the astropy branch from this
repository's ``tests/test_bitmask.py`` and ``tests/test_astropy_bitmask.py``
(D55; ``bitmask_to_astropy_implementation.md``, Phase 5, step 1).

The result is this repository's tests, importing from ``astropy.nddata``,
followed by astropy's original tests of the deprecated interface, each marked to
ignore the deprecation warnings.

Run it with ``python claude/bitmask_to_astropy_scripts/combine_tests.py``; it
finds the repository from its own location, and the astropy checkout at
``~/Work/packages/astropy/astropy``.  Each edit must match exactly once, so a
change to the tests that breaks one stops the script before anything is written.
With ``--check``, nothing is written; the script reports whether the astropy
file already matches the result.
"""

import re
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parents[2] / "tests"
DST = Path.home() / "Work/packages/astropy/astropy/astropy/nddata/tests/test_bitmask.py"

# Replaces everything in tests/test_bitmask.py before its first mask class.
HEADER = '''# Licensed under a 3-clause BSD style license - see LICENSE.rst
"""
Tests for :class:`~astropy.nddata.BitMask`, :class:`~astropy.nddata.BitSelector`
and :class:`~astropy.nddata.BitPlane`.

The last block tests the deprecated interface of this module
(:func:`~astropy.nddata.bitfield_to_boolean_mask`,
:func:`~astropy.nddata.interpret_bit_flags`,
:class:`~astropy.nddata.BitFlagNameMap` and
:func:`~astropy.nddata.extend_bit_flag_map`), and goes when it does.
"""

import inspect
import itertools
import pickle
import re
import warnings

import numpy as np
import pytest
from numpy.testing import assert_array_equal

from astropy.io import fits
from astropy.nddata import (
    BitDef,
    BitFlagNameMap,
    BitMask,
    BitMaskCodingError,
    BitMaskError,
    BitMaskWarning,
    BitPlane,
    BitSelector,
    bitfield_to_boolean_mask,
    bitmask,
    extend_bit_flag_map,
    interpret_bit_flags,
    mask_or,
)
from astropy.utils.exceptions import AstropyDeprecationWarning


'''

# Edits to the body of tests/test_bitmask.py.
EDITS = [
    (
        'assert converted.__module__ == "bitmask.bitmask"',
        'assert converted.__module__ == "astropy.nddata.bitmask"',
    ),
]

# Begins the block of astropy's original tests, replacing their module-level
# pytestmark with a mark on each test.
ASTROPY_INTRODUCTION = (
    "\n\n# The original tests of this module, as astropy wrote them.\n"
    "# Every test below issues the deprecation warnings, which the tests above\n"
    "# check, so each ignores them.\n"
    "ignore_deprecation = pytest.mark.filterwarnings(\n"
    '    "ignore::astropy.utils.exceptions.AstropyDeprecationWarning"\n'
    ")\n\n"
)


def _replace_once(text, old, new):
    """
    Replace the one occurrence of a string, or stop the script.

    Parameters
    ----------
    text : str
        The text to change.
    old, new : str
        The string to replace, which must occur exactly once, and its
        replacement.

    Returns
    -------
    str
        The changed text.
    """
    count = text.count(old)
    if count != 1:
        sys.exit(f"Expected one match, found {count}, for:\n{old}")
    return text.replace(old, new)


def combined(ours, theirs):
    """
    Return the combined test file.

    Parameters
    ----------
    ours : str
        The text of ``tests/test_bitmask.py``.
    theirs : str
        The text of ``tests/test_astropy_bitmask.py``, astropy's tests of the
        deprecated interface.

    Returns
    -------
    str
        The text of ``astropy/nddata/tests/test_bitmask.py``.
    """
    first_class = ours.find("\nclass ExampleBitMask(")
    if first_class < 0:
        sys.exit("The first mask class of tests/test_bitmask.py was not found.")
    body = ours[first_class + 1 :]
    for old, new in EDITS:
        body = _replace_once(body, old, new)
    # astropy's tests without their docstring, the copy note, the imports and the
    # pytestmark, all of which come before the first constant.
    start = theirs.find("MAX_INT_TYPE = np.int64")
    if start < 0:
        sys.exit("The first constant of astropy's tests was not found.")
    block = re.sub(r"(?m)^def test_", "@ignore_deprecation\ndef test_", theirs[start:])
    return HEADER + body.rstrip("\n") + "\n" + ASTROPY_INTRODUCTION + block


def main():
    """
    Write the combined tests, or with ``--check`` compare them with the astropy
    file.
    """
    result = combined(
        (TESTS / "test_bitmask.py").read_text(),
        (TESTS / "test_astropy_bitmask.py").read_text(),
    )
    if "--check" in sys.argv[1:]:
        if DST.read_text() == result:
            print(f"{DST} matches.")
        else:
            sys.exit(f"{DST} differs from the combined tests.")
        return
    DST.write_text(result)
    print(f"Wrote {DST}.")


if __name__ == "__main__":
    main()
