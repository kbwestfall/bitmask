"""
Bit masks, and arrays of them.

:class:`BitMask` handles the bit definitions and the operations on raw integer
values; :class:`BitMaskArray` pairs a mask array with its definition so that
flags can be read and set by name.

.. note::

    Adapted from ``dc3/core/bitmask.py`` and ``dc3/pkg/exceptions.py`` in
    ``dc3``, themselves adapted from ``pypeit/core/bitmask.py``,
    ``pypeit/images/bitmaskarray.py`` and ``pypeit/pkg/exceptions.py`` in
    `PypeIt <https://github.com/pypeit/PypeIt>`__ (BSD 3-Clause); see
    ``licenses/README.md``.

    Two things differ from PypeIt.  **Bits are declared as a class-level
    mapping** of name to description, rather than passed to the constructor as
    parallel lists of keys and descriptions that must be kept in register.
    And :class:`BitMaskArray` is a **plain array wrapper** rather than a
    ``DataContainer``, so it carries no file-format machinery; serializing it
    is the job of whatever datamodel uses it.

Declaring a mask
----------------

.. code-block:: python

    class PixelBitMask(BitMask):
        prefix = 'PIXBIT'
        bits = {
            'NODATA': 'Pixel has no data',
            'SATURATED': 'Pixel is saturated',
        }

The bit *value* is the position in the mapping, so **order is the datamodel**:
inserting a bit anywhere but the end renumbers every bit after it, and
silently reinterprets every mask already written to a file.

Retiring a bit
--------------

A bit that is no longer set must still keep its position, or every later bit
changes value.  Retire one by prefixing its description with
:data:`RETIRED_BIT_PREFIX`:

.. code-block:: python

    bits = {
        'NODATA': 'Pixel has no data',
        'SATURATED': '[RETIRED] Pixel is saturated',
        'LOWSNR': 'Pixel has low signal-to-noise',
    }

The description is kept deliberately: a mask written before the bit was
retired still has it set, and reading that file means knowing what the bit
*meant*.  A retired bit is excluded from :func:`BitMask.keys` and cannot be
passed to any operation, but it still occupies its position and is still
recorded in a header, so files written under the older definition continue to
validate.

FITS headers
------------

The header methods (:func:`BitMask.to_header`, :func:`BitMask.parse_header`,
:func:`BitMask.validate_header`) work with an
:class:`astropy.io.fits.Header`.

:func:`BitMask.to_header` writes one card per bit, plus a fingerprint:

.. code-block:: text

    PIXBIT00= 'NODATA  '           / Pixel has no data
    PIXBIT01= 'SATURATED'          / Pixel is saturated
    PIXBITH = 'c82f0b2f7589c237'   / Fingerprint of the bit definitions

The bit number is always two digits, so a keyword never changes as bits are
added, and the ``prefix`` is at most 6 characters, so that every keyword fits
the standard 8.  The fingerprint is a hash of the bit names and descriptions
(see :func:`BitMask.fingerprint`), which lets :func:`BitMask.validate_header`
notice a description that changed while its name stayed the same.
"""

import hashlib
import json
import re
import textwrap
import warnings
from typing import ClassVar

import numpy as np

from astropy.io import fits

__all__ = [
    "RETIRED_BIT_PREFIX",
    "BitMask",
    "BitMaskArray",
    "BitMaskCodingError",
    "BitMaskError",
    "BitMaskWarning",
]


RETIRED_BIT_PREFIX = "[RETIRED]"
"""
Prefix marking a retired bit in its description.

A retired bit keeps its position and its description, so that masks written
before it was retired remain interpretable; see the module documentation.
"""


class BitMaskError(Exception):
    """
    Raised for invalid bitmask definitions or flag operations.

    This is also the base class of every exception the package raises.
    """


class BitMaskCodingError(BitMaskError):
    """
    Raised for a fault in how a mask class is written, not in how it is used.

    This marks a condition that no input value can produce, such as a
    :class:`~bitmask.BitMask` that declares too many bits or a
    :class:`~bitmask.BitMaskArray` that declares no bitmask.  A user seeing it
    has found a definition to fix, not a call to correct.
    """


class BitMaskWarning(UserWarning):
    """
    Issued when stored bit definitions may not mean what the class says.

    For example, :func:`~bitmask.BitMask.validate_header` issues it when a
    header's bit names and positions match the class but its fingerprint does
    not, which means a description changed while its name stayed the same.
    Turn it into an error with :func:`warnings.simplefilter` if that should
    never pass.
    """


def _prefix_problem(prefix):
    """
    Describe what, if anything, makes a header keyword prefix invalid.

    A FITS keyword is at most 8 characters, drawn from upper-case letters,
    digits, hyphen and underscore.  The bit keywords append a two-digit bit
    number to the prefix, and the fingerprint keyword appends ``H``, so the
    prefix is limited to 6 characters.  ``astropy`` upper-cases keywords as it
    writes them, so a lower-case prefix would write keywords that the prefix
    then fails to match on reading.

    Parameters
    ----------
    prefix : str
        The keyword prefix.

    Returns
    -------
    str, None
        None if the prefix is valid, otherwise a description of the problem.
    """
    if not isinstance(prefix, str) or re.fullmatch(r"[A-Z0-9_-]{1,6}", prefix) is None:
        return (
            f"The header keyword prefix {prefix!r} is invalid: it must be 1 to 6 characters, "
            "each an upper-case letter, digit, hyphen or underscore, so that the prefix plus "
            "a two-digit bit number is a valid 8-character FITS keyword."
        )
    return None


def _fits_comment(keyword, value, comment):
    """
    Truncate a comment so that it fits on a single FITS card.

    A FITS card is 80 characters, and :mod:`astropy.io.fits` truncates an
    over-long comment with a warning rather than wrapping it.  Truncating here
    instead makes the loss explicit and keeps the warning out of ordinary
    output.

    The comment is a convenience: the authoritative description of a bit is
    the class declaration, and what a file actually *needs* in order to
    interpret a mask is the name-to-value mapping, which is the card's value
    rather than its comment.

    Parameters
    ----------
    keyword : str
        The header keyword.
    value : str
        The string value of the card.
    comment : str
        The desired comment.

    Returns
    -------
    str
        The comment, truncated with an ellipsis if it would not fit.
    """
    # Fixed-format card layout: the keyword occupies columns 1-8, '= '
    # columns 9-10, and the value field is padded out to column 30 before
    # ' / ' and the comment.  A string value is itself padded to 8 characters
    # inside quotes.  The card is 80 characters in all.
    quoted = max(len(value), 8) + 2
    overhead = 8 + len("= ") + max(20, quoted) + len(" / ")
    available = 80 - overhead
    if len(comment) <= available:
        return comment
    return comment[: max(available - 3, 0)] + "..."


class BitMask:
    """
    Base class for handling and manipulating bit masks.

    Subclasses declare their bits as a class-level mapping; see the module
    documentation.  Instances carry no state beyond the declaration, so the
    operations are all class methods and an instance is never required.

    Attributes
    ----------
    nbits : int
        Number of declared bits, including any retired ones.
    max_value : int
        The largest valid mask value given the number of bits.
    """

    prefix: ClassVar[str] = "BIT"
    """
    Prefix used for the FITS header keywords recording the bit definitions.

    At most 6 characters, each an upper-case letter, digit, hyphen or
    underscore.  Bit ``n`` is recorded as ``{prefix}{n:02d}`` and the
    fingerprint as ``{prefix}H``.
    """

    bits: ClassVar[dict] = {}
    """
    Mapping of bit name to description, in bit order.

    The bit value is the position in this mapping.  A description beginning
    with :data:`RETIRED_BIT_PREFIX` marks a retired bit, which keeps both its
    position and its meaning but can no longer be used.
    """

    nbits: ClassVar[int] = 0
    max_value: ClassVar[int] = 0

    def __init_subclass__(cls, **kwargs):
        """
        Check a subclass's bit declaration when the class is defined.

        Every operation is a class method and a :class:`BitMask` is never
        instantiated, so a check in ``__init__`` would never run.  Checking
        here means an invalid declaration fails at import, before any mask is
        built from it.

        Raises
        ------
        BitMaskCodingError
            Raised if the subclass declares more than 64 bits, or an invalid
            header keyword ``prefix``.
        """
        super().__init_subclass__(**kwargs)
        if len(cls.bits) > 64:
            raise BitMaskCodingError(
                f"{cls.__name__} declares {len(cls.bits)} bits; at most 64 are allowed, since "
                "the mask must fit in a 64-bit integer."
            )
        problem = _prefix_problem(cls.prefix)
        if problem is not None:
            raise BitMaskCodingError(f"{cls.__name__}: {problem}")
        cls.nbits = len(cls.bits)
        cls.max_value = (1 << cls.nbits) - 1

    @classmethod
    def is_retired(cls, flag):
        """
        Determine whether a declared bit has been retired.

        Parameters
        ----------
        flag : str
            The bit name.

        Returns
        -------
        bool
            True if the bit's description marks it as retired.

        Raises
        ------
        BitMaskError
            Raised if the flag is not declared.
        """
        if flag not in cls.bits:
            raise BitMaskError(
                f"{flag} is not a bit of {cls.__name__}.  Valid bits are: {cls.keys()}."
            )
        return cls.bits[flag].startswith(RETIRED_BIT_PREFIX)

    @classmethod
    def bit(cls, flag):
        """
        Return the bit value of a named flag.

        This reports the position of *any* declared bit, retired or not, since
        the position is a fact about the layout.  Whether a bit may be *used*
        is checked where it is used; see :func:`keys`.

        Parameters
        ----------
        flag : str
            The bit name.

        Returns
        -------
        int
            The bit position.

        Raises
        ------
        BitMaskError
            Raised if the flag is not declared.
        """
        if flag not in cls.bits:
            raise BitMaskError(
                f"{flag} is not a bit of {cls.__name__}.  Valid bits are: {cls.keys()}."
            )
        return list(cls.bits.keys()).index(flag)

    @classmethod
    def keys(cls):
        """
        Return the list of usable bit names, in bit order.

        Returns
        -------
        list
            Bit names, excluding any that have been retired.  Use
            :func:`all_keys` for the full layout, including retired bits.
        """
        return [key for key in cls.bits if not cls.is_retired(key)]

    @classmethod
    def all_keys(cls):
        """
        Return every declared bit name, in bit order, including retired ones.

        This is the layout that gets recorded in a file, so that a mask
        written before a bit was retired can still be interpreted.

        Returns
        -------
        list
            Every declared bit name.
        """
        return list(cls.bits.keys())

    @classmethod
    def _prep_flags(cls, flag):
        """
        Normalize a flag argument to a list of valid bit names.

        Parameters
        ----------
        flag : str, list, None
            One or more bit names.  If None, all usable bits are returned.

        Returns
        -------
        list
            The bit names.

        Raises
        ------
        BitMaskError
            Raised if any name is not a usable bit.
        """
        if flag is None:
            return cls.keys()
        _flag = [flag] if isinstance(flag, str) else list(flag)
        unrecognized = [f for f in _flag if f not in cls.bits]
        if len(unrecognized) > 0:
            raise BitMaskError(
                f"Unrecognized bits for {cls.__name__}: {unrecognized}.  "
                f"Valid bits are: {cls.keys()}."
            )
        retired = [f for f in _flag if cls.is_retired(f)]
        if len(retired) > 0:
            raise BitMaskError(
                f"Retired bits of {cls.__name__} cannot be used: {retired}.  They are kept only "
                "so that the remaining bits do not change value, and so that masks written "
                "before they were retired can still be read."
            )
        return _flag

    @classmethod
    def _bit_value(cls, flag, value):
        """
        Return the integer with only a named bit set, typed to match a value.

        For a :mod:`numpy` value, the bit is built in the value's own integer
        type.  Built as a Python ``int`` instead, bit 63 is ``2**63``, which
        does not fit in ``int64``, so combining it with an ``int64`` array
        raises an ``OverflowError``.  Built in ``int64``, it is the sign bit,
        and the bitwise operations work on it like any other bit.

        Parameters
        ----------
        flag : str
            The bit name.
        value : int, :class:`numpy.integer`, :class:`numpy.ndarray`
            The value the bit will be combined with.

        Returns
        -------
        int, :class:`numpy.integer`
            The bit, as a Python ``int`` if ``value`` is one and otherwise as
            a scalar of ``value``'s dtype.

        Raises
        ------
        BitMaskError
            Raised if ``value`` is a :mod:`numpy` value of a non-integer type,
            or of an integer type too narrow to hold the bit.
        """
        position = cls.bit(flag)
        if not isinstance(value, (np.ndarray, np.integer)):
            # A Python int has unlimited precision, so the shift cannot
            # overflow.
            return 1 << position
        if not np.issubdtype(value.dtype, np.integer):
            raise BitMaskError(
                f"Mask values must have an integer type, not {value.dtype}."
            )
        # The shift itself does not check: past the width of the type it
        # silently gives zero, which would make the bit read as never set.
        if position >= np.iinfo(value.dtype).bits:
            raise BitMaskError(
                f"{flag} is bit {position} of {cls.__name__}, which does not fit in a value of "
                f"type {value.dtype}.  Use {cls.__name__}.minimum_dtype() or wider."
            )
        return value.dtype.type(1) << value.dtype.type(position)

    @classmethod
    def minimum_dtype(cls, asuint=False):  # noqa: PLR0911
        """
        Return the smallest integer type that can hold every declared bit.

        Parameters
        ----------
        asuint : bool, optional
            Return an unsigned type.  Signed types are returned by default.

        Returns
        -------
        type
            The :mod:`numpy` dtype.

        Notes
        -----
        An unsigned type of ``n`` bits holds ``n`` flags, so 8 flags fit in
        ``uint8``.

        A signed type keeps its sign bit free, except at 64 bits where there
        is no wider type, so ``int16`` holds up to 15 flags and ``int32`` up to
        31.  With 32 to 64 flags it is ``int64``, and bit 63, if declared, is
        the sign bit.  A signed type of at least 16 bits is used even when 8
        would do, because :mod:`astropy.io.fits` cannot write ``int8``.
        """
        nbits = len(cls.bits)
        if asuint:
            if nbits <= 8:
                return np.uint8
            if nbits <= 16:
                return np.uint16
            if nbits <= 32:
                return np.uint32
            return np.uint64
        if nbits < 16:
            return np.int16
        if nbits < 32:
            return np.int32
        return np.int64

    @classmethod
    def flagged(cls, value, flag=None, exclude=None, and_not=None):
        """
        Determine whether any of the given bits is set.

        Parameters
        ----------
        value : int, :class:`numpy.ndarray`
            The mask value or values to test.
        flag : str, list, optional
            The bits to test.  If None, every usable bit is tested, i.e. the
            result reports whether the value is flagged at all.
        exclude : str, list, optional
            Bits to remove from those tested.  Useful for "anything but
            these".
        and_not : str, list, optional
            Bits that must *not* be set.  This supersedes ``flag``: a value
            with one of these bits set returns False even if it also has a bit
            named in ``flag``.

        Returns
        -------
        bool, :class:`numpy.ndarray`
            True where any of the selected bits is set.

        Raises
        ------
        BitMaskError
            Raised if a bit is not usable, or does not fit in the integer
            type of ``value``.
        """
        _flag = cls._prep_flags(flag)
        if exclude is not None:
            _exclude = cls._prep_flags(exclude)
            _flag = [f for f in _flag if f not in _exclude]
        if len(_flag) == 0:
            return np.zeros_like(value, dtype=bool)

        out = (value & cls._bit_value(_flag[0], value)) != 0
        for f in _flag[1:]:
            out = out | ((value & cls._bit_value(f, value)) != 0)

        if and_not is None:
            return out
        return out & np.logical_not(cls.flagged(value, flag=and_not))

    @classmethod
    def flagged_bits(cls, value):
        """
        Return the names of the bits set in a single mask value.

        Parameters
        ----------
        value : int
            A single mask value.

        Returns
        -------
        list
            The names of the bits that are set, in bit order.

        Raises
        ------
        BitMaskError
            Raised if the value is not a single integer, or if a declared bit
            does not fit in its type.
        """
        if not np.issubdtype(type(value), np.integer):
            raise BitMaskError(
                f"Expected a single integer, got {type(value).__name__}."
            )
        # NOTE: Only zero has no bits set.  A negative value is not empty: in a
        # signed mask, it is one with the sign bit set.
        if value == 0:
            return []
        return [key for key in cls.keys() if (value & cls._bit_value(key, value)) != 0]

    @classmethod
    def turn_on(cls, value, flag):
        """
        Set one or more bits.

        Parameters
        ----------
        value : int, :class:`numpy.ndarray`
            The mask value or values to modify.
        flag : str, list
            The bits to set.

        Returns
        -------
        int, :class:`numpy.ndarray`
            The modified value, with the input dtype preserved.

        Raises
        ------
        BitMaskError
            Raised if a bit is not usable, or does not fit in the integer
            type of ``value``.
        """
        out = value
        for f in cls._prep_flags(flag):
            out = out | cls._bit_value(f, value)
        return out.astype(value.dtype) if isinstance(value, np.ndarray) else out

    @classmethod
    def turn_off(cls, value, flag):
        """
        Clear one or more bits.

        Parameters
        ----------
        value : int, :class:`numpy.ndarray`
            The mask value or values to modify.
        flag : str, list
            The bits to clear.

        Returns
        -------
        int, :class:`numpy.ndarray`
            The modified value, with the input dtype preserved.

        Raises
        ------
        BitMaskError
            Raised if a bit is not usable, or does not fit in the integer
            type of ``value``.
        """
        out = value
        for f in cls._prep_flags(flag):
            out = out & ~cls._bit_value(f, value)
        return out.astype(value.dtype) if isinstance(value, np.ndarray) else out

    @classmethod
    def toggle(cls, value, flag):
        """
        Invert one or more bits.

        Parameters
        ----------
        value : int, :class:`numpy.ndarray`
            The mask value or values to modify.
        flag : str, list
            The bits to toggle.

        Returns
        -------
        int, :class:`numpy.ndarray`
            The modified value, with the input dtype preserved.

        Raises
        ------
        BitMaskError
            Raised if a bit is not usable, or does not fit in the integer
            type of ``value``.
        """
        out = value
        for f in cls._prep_flags(flag):
            out = out ^ cls._bit_value(f, value)
        return out.astype(value.dtype) if isinstance(value, np.ndarray) else out

    @classmethod
    def consolidate(cls, value, flag_set, consolidated_flag):
        """
        Set one bit wherever any of a set of bits is set.

        Parameters
        ----------
        value : :class:`numpy.ndarray`
            The mask values to modify.
        flag_set : str, list
            The bits to look for.
        consolidated_flag : str
            The bit to set where any of ``flag_set`` is found.

        Returns
        -------
        :class:`numpy.ndarray`
            The modified values.
        """
        indx = cls.flagged(value, flag=flag_set)
        value[indx] = cls.turn_on(value[indx], consolidated_flag)
        return value

    @classmethod
    def unpack(cls, value, flag=None):
        """
        Return one boolean array per bit.

        Parameters
        ----------
        value : :class:`numpy.ndarray`
            The mask values to unpack.
        flag : str, list, optional
            The bits to unpack.  If None, every usable bit is unpacked.

        Returns
        -------
        tuple
            One boolean array per requested bit, in the requested order.
        """
        return tuple(cls.flagged(value, flag=f) for f in cls._prep_flags(flag))

    @classmethod
    def info(cls):
        """
        Print the declared bits and their descriptions.

        Retired bits are shown, since their descriptions are what make an
        older mask interpretable; the retirement is evident from the
        description.
        """
        for key in cls.all_keys():
            print(f"         Bit: {key} = {cls.bit(key)}")
            print(textwrap.fill(f" Description: {cls.bits[key]}", width=78))
            print(" ")

    @classmethod
    def _resolve_prefix(cls, prefix):
        """
        Return the header keyword prefix to use, checking an override.

        Parameters
        ----------
        prefix : str, None
            A prefix overriding :attr:`prefix`, or None to use the class's own.

        Returns
        -------
        str
            The prefix.

        Raises
        ------
        BitMaskError
            Raised if the override is not a valid prefix.
        """
        if prefix is None:
            return cls.prefix
        problem = _prefix_problem(prefix)
        if problem is not None:
            raise BitMaskError(problem)
        return prefix

    @classmethod
    def fingerprint(cls):
        """
        Return a short hash of the bit names and descriptions, in bit order.

        :func:`validate_header` compares names and positions, which catches a
        bit inserted, removed or renamed.  It cannot catch a bit whose meaning
        changed while its name stayed the same; comparing this fingerprint
        can.

        Retiring a bit does not change the fingerprint: the
        :data:`RETIRED_BIT_PREFIX` is ignored, since retirement is exactly the
        change that files written beforehand must survive.

        Returns
        -------
        str
            The first 16 hexadecimal digits of the SHA-256 hash of the
            definitions.
        """
        definitions = []
        for key in cls.all_keys():
            descr = cls.bits[key]
            if descr.startswith(RETIRED_BIT_PREFIX):
                descr = descr[len(RETIRED_BIT_PREFIX) :].lstrip()
            definitions.append([key, descr])
        encoded = json.dumps(definitions, ensure_ascii=False).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()[:16]

    @classmethod
    def to_dict(cls, prefix=None):
        """
        Return the bit definitions as a dictionary keyed for a FITS header.

        Bit ``n`` is keyed as ``{prefix}{n:02d}``.  The number is always two
        digits, whatever the number of bits, so that a bit's keyword never
        changes as bits are added.

        Parameters
        ----------
        prefix : str, optional
            Keyword prefix, overriding :attr:`prefix`.

        Returns
        -------
        dict
            Mapping of header keyword to bit name.

        Raises
        ------
        BitMaskError
            Raised if ``prefix`` is given and is not a valid prefix.

        Notes
        -----
        Retired bits are included.  What is recorded is the bit *layout*, and
        a mask written before a bit was retired still has that bit set;
        omitting it would make every such file fail :func:`validate_header`.
        """
        _prefix = cls._resolve_prefix(prefix)
        return {f"{_prefix}{cls.bit(key):02d}": key for key in cls.all_keys()}

    @classmethod
    def to_header(cls, hdr=None, prefix=None):
        """
        Record the bit definitions in a FITS header.

        Writing the definitions alongside the mask is what makes a stored mask
        interpretable later, and is what :func:`validate_header` checks
        against.  One card is written per bit (see :func:`to_dict`), plus
        ``{prefix}H`` holding the :func:`fingerprint`.

        Parameters
        ----------
        hdr : :class:`astropy.io.fits.Header`, optional
            Header to modify in place.  If None, a new header is created.
        prefix : str, optional
            Keyword prefix, overriding :attr:`prefix`.

        Returns
        -------
        :class:`astropy.io.fits.Header`
            The header including the bit definitions.

        Raises
        ------
        BitMaskError
            Raised if ``prefix`` is given and is not a valid prefix.
        """
        _prefix = cls._resolve_prefix(prefix)
        _hdr = fits.Header() if hdr is None else hdr
        for keyword, key in cls.to_dict(prefix=_prefix).items():
            _hdr[keyword] = (key, _fits_comment(keyword, key, cls.bits[key]))
        _hdr[f"{_prefix}H"] = (cls.fingerprint(), "Fingerprint of the bit definitions")
        return _hdr

    @classmethod
    def parse_header(cls, hdr, prefix=None):
        """
        Read bit definitions from a FITS header.

        Any keyword made of the prefix and a bit number is read, so a file
        written with bit numbers of a different width (for example
        ``PIXBIT1`` rather than ``PIXBIT01``) is still understood.

        Parameters
        ----------
        hdr : :class:`astropy.io.fits.Header`
            The header to read.
        prefix : str, optional
            Keyword prefix, overriding :attr:`prefix`.

        Returns
        -------
        dict
            Mapping of bit value to bit name, as recorded in the header.

        Raises
        ------
        BitMaskError
            Raised if ``prefix`` is given and is not a valid prefix.
        """
        _prefix = cls._resolve_prefix(prefix)
        found = {}
        for keyword in hdr.keys():
            if not keyword.startswith(_prefix):
                continue
            suffix = keyword[len(_prefix) :]
            if not suffix.isdigit():
                continue
            found[int(suffix)] = hdr[keyword]
        return found

    @classmethod
    def validate_header(cls, hdr, prefix=None):
        """
        Check that a header's bit definitions match this class.

        A mask value only means anything with respect to the definitions in
        force when it was written.  If a bit has been inserted, removed or
        renamed since, every stored value is silently reinterpreted, so the
        mismatch is reported rather than tolerated.

        If the header also records a :func:`fingerprint` and it differs from
        this class's, a description changed while its name stayed the same.
        That is reported as a :class:`~bitmask.BitMaskWarning`, not an error,
        since a reworded description usually leaves the meaning unchanged.  A
        header without a fingerprint is checked by name only.

        Parameters
        ----------
        hdr : :class:`astropy.io.fits.Header`
            The header to check.
        prefix : str, optional
            Keyword prefix, overriding :attr:`prefix`.

        Raises
        ------
        BitMaskError
            Raised if ``prefix`` is given and is not a valid prefix, if the
            header records no bits for the prefix, or if it records bits that
            disagree with the class declaration.

        Warns
        -----
        BitMaskWarning
            Issued if the bit names match but the fingerprint does not.
        """
        _prefix = cls._resolve_prefix(prefix)
        found = cls.parse_header(hdr, prefix=_prefix)
        if len(found) == 0:
            raise BitMaskError(
                f"Header records no bit definitions with the prefix {_prefix}, so its mask "
                "values cannot be interpreted."
            )
        expected = {cls.bit(key): key for key in cls.all_keys()}
        if found != expected:
            differences = [
                f"bit {value}: file has {found.get(value, 'nothing')!r}, "
                f"{cls.__name__} has {expected.get(value, 'nothing')!r}"
                for value in sorted(set(found) | set(expected))
                if found.get(value) != expected.get(value)
            ]
            raise BitMaskError(
                f"Bit definitions in the file do not match {cls.__name__}: "
                + "; ".join(differences)
                + ".  Mask values written under different definitions mean different things."
            )
        keyword = f"{_prefix}H"
        if keyword in hdr and hdr[keyword] != cls.fingerprint():
            warnings.warn(
                f"The bit names in the file match {cls.__name__}, but its fingerprint "
                f"({keyword} = {hdr[keyword]!r}) does not match {cls.fingerprint()!r}: at least "
                "one bit description has changed since the file was written.  Check that "
                "each bit still means what it did.",
                BitMaskWarning,
                stacklevel=2,
            )


class BitMaskArray:
    """
    An integer mask array paired with the :class:`BitMask` that defines it.

    Flags are read and set by name, which reads far better than repeated calls
    passing the flag as a string:

    .. code-block:: python

        mask.SATURATED                  # boolean array of saturated pixels
        mask.turn_on('SATURATED', sel)  # set the bit where sel is True

    Subclasses declare the bit definition they use:

    .. code-block:: python

        class PixelMask(BitMaskArray):
            bitmask = PixelBitMask

    This is deliberately a plain wrapper: it holds an array and knows what its
    bits mean, and nothing else.  Reading and writing it belongs to the
    datamodel.

    Parameters
    ----------
    shape : tuple, :class:`numpy.ndarray`
        The shape of a new, zeroed mask, or an existing integer array to
        adopt.
    asuint : bool, optional
        Use an unsigned integer type for a newly created array.

    Attributes
    ----------
    mask : :class:`numpy.ndarray`
        The raw integer mask values.
    """

    bitmask: ClassVar[type] = None
    """
    The :class:`BitMask` subclass defining the bits of this array.
    """

    def __init__(self, shape, asuint=False):
        if type(self).bitmask is None:
            raise BitMaskCodingError(
                f"{type(self).__name__} does not declare a bitmask, so its values have no "
                "meaning.  Set the bitmask class attribute to a BitMask subclass."
            )
        if isinstance(shape, np.ndarray):
            if not np.issubdtype(shape.dtype, np.integer):
                raise BitMaskError(
                    f"A mask array must have an integer type, not {shape.dtype}."
                )
            self.mask = shape
        else:
            self.mask = np.zeros(
                shape, dtype=type(self).bitmask.minimum_dtype(asuint=asuint)
            )

    def __getattr__(self, name):
        """
        Return the boolean array for a bit accessed by name.

        Only called when normal attribute lookup fails, so it never shadows a
        real attribute or method.
        """
        bitmask = type(self).bitmask
        if bitmask is not None and name in bitmask.bits:
            return bitmask.flagged(self.mask, flag=name)
        raise AttributeError(f"{type(self).__name__} has no attribute {name!r}.")

    def __getitem__(self, item):
        """
        Index the underlying mask array.
        """
        return self.mask[item]

    def __setitem__(self, item, value):
        """
        Assign into the underlying mask array.
        """
        self.mask[item] = value

    @property
    def shape(self):
        """
        The shape of the mask array.
        """
        return self.mask.shape

    @property
    def dtype(self):
        """
        The dtype of the mask array.
        """
        return self.mask.dtype

    def flagged(self, flag=None, exclude=None, and_not=None):
        """
        Determine where any of the given bits is set.

        Parameters
        ----------
        flag : str, list, optional
            The bits to test.  If None, every usable bit is tested.
        exclude : str, list, optional
            Bits to remove from those tested.
        and_not : str, list, optional
            Bits that must not be set.

        Returns
        -------
        :class:`numpy.ndarray`
            True where any of the selected bits is set.
        """
        return type(self).bitmask.flagged(
            self.mask, flag=flag, exclude=exclude, and_not=and_not
        )

    def turn_on(self, flag, select=None):
        """
        Set one or more bits, optionally only where selected.

        Parameters
        ----------
        flag : str, list
            The bits to set.
        select : :class:`numpy.ndarray`, optional
            Boolean array or index selecting where to set them.  If None, the
            bits are set everywhere.
        """
        # NOTE: None cannot be passed through as the index: numpy reads it as
        # np.newaxis and would add an axis rather than select everything.
        _select = Ellipsis if select is None else select
        self.mask[_select] = type(self).bitmask.turn_on(self.mask[_select], flag)

    def turn_off(self, flag, select=None):
        """
        Clear one or more bits, optionally only where selected.

        Parameters
        ----------
        flag : str, list
            The bits to clear.
        select : :class:`numpy.ndarray`, optional
            Boolean array or index selecting where to clear them.  If None,
            the bits are cleared everywhere.
        """
        # NOTE: see turn_on for why None is converted rather than passed
        # through.
        _select = Ellipsis if select is None else select
        self.mask[_select] = type(self).bitmask.turn_off(self.mask[_select], flag)

    def flagged_bits(self, index):
        """
        Return the names of the bits set at one element.

        Parameters
        ----------
        index : int, tuple
            Index of the element to report.

        Returns
        -------
        list
            The names of the bits that are set there.
        """
        return type(self).bitmask.flagged_bits(self.mask[index])

    def to_header(self, hdr=None, prefix=None):
        """
        Record the bit definitions in a FITS header.

        Parameters
        ----------
        hdr : :class:`astropy.io.fits.Header`, optional
            Header to modify in place.  If None, a new header is created.
        prefix : str, optional
            Keyword prefix, overriding the bitmask's own.

        Returns
        -------
        :class:`astropy.io.fits.Header`
            The header including the bit definitions.
        """
        return type(self).bitmask.to_header(hdr=hdr, prefix=prefix)
