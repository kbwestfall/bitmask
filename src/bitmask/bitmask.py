"""
Named bit flags for integer masks.

A subclass of :class:`BitMask` declares what each bit of an integer mask
means.  The class interprets raw integer arrays, and an instance holds one:

.. code-block:: python

    class ImageBitMask(BitMask):
        prefix = "MASK"
        bits = {
            "NODATA": "Pixel has no data",
            "SATURATED": "Pixel is saturated",
            "COSMICRAY": "Pixel is affected by a cosmic ray",
        }

    ImageBitMask.flagged(raw, flag="SATURATED")  # the class, on a raw array
    ImageBitMask.SATURATED  # a BitSelector for one bit

    mask = ImageBitMask(raw)  # an instance wraps an integer array
    mask.SATURATED[3, 1]  # a BitPlane: tests one pixel
    mask.SATURATED[region] = True  # sets the bit in a region

.. note::

    Adapted from ``dc3/core/bitmask.py`` and ``dc3/pkg/exceptions.py`` in
    ``dc3``, themselves adapted from ``pypeit/core/bitmask.py``,
    ``pypeit/images/bitmaskarray.py`` and ``pypeit/pkg/exceptions.py`` in
    `PypeIt <https://github.com/pypeit/PypeIt>`__ (BSD 3-Clause); see
    ``licenses/README.md``.

    Two things differ from PypeIt.  **Bits are declared as a class-level
    mapping** of name to description, rather than passed to the constructor as
    parallel lists of keys and descriptions that must be kept in register.
    And one class both interprets raw arrays and, as an instance, holds one,
    with no file-format machinery; serializing it is the job of whatever
    datamodel uses it.

Declaring a mask
----------------

The bit *position* is the position in the ``bits`` mapping, so **order is the
datamodel**: inserting a bit anywhere but the end renumbers every bit after
it, and silently reinterprets every mask already written to a file.

A bit name must be a Python identifier of at most 68 characters, and must not
be the name of a public attribute of :class:`BitMask`, since each bit becomes
an attribute of the class.  The definition is fixed when the class is
declared: ``bits``, ``prefix`` and the bit attributes cannot be reassigned
afterward (see :class:`BitMaskMeta`).

Selecting bits
--------------

Bits are always referred to by name, never by value.  A method's ``flag``
argument takes a name, a list of names, or a :class:`BitSelector`, built from
the bit attributes or from a dictionary:

.. code-block:: python

    B = ImageBitMask
    B.SATURATED | B.COSMICRAY  # either bit
    B.any_of().without(B.NODATA)  # any bit except NODATA
    B.any_of(B.SATURATED).none_of(B.COSMICRAY)  # SATURATED, but no cosmic ray
    B.select(any_of=["SATURATED"], none_of="COSMICRAY")  # the same

Masks as data
-------------

An instance holds an integer array, ``mask.array``.  The bit operators work on
its bits: ``a | b``, ``a & b``, ``a ^ b`` and ``~a`` give a mask of the same
class, and refuse a mask of another class, a boolean array or raw integers.
Every other :mod:`numpy` function treats a mask as its integer array.  A mask
has no default conversion to an array, so ``data[mask]`` raises: say which
array is meant, ``mask.array`` or ``mask.flagged()``.

Retiring a bit
--------------

A bit that is no longer set must still keep its position, or every later bit
changes value.  Retire one by prefixing its description with
:data:`RETIRED_BIT_PREFIX`:

.. code-block:: python

    bits = {
        "NODATA": "Pixel has no data",
        "SATURATED": "[RETIRED] Pixel is saturated",
        "LOWSNR": "Pixel has low signal-to-noise",
    }

The description is kept deliberately: a mask written before the bit was
retired still has it set, and reading that file means knowing what the bit
*meant*.  A retired bit is excluded from :func:`BitMask.keys` and can no
longer be set, but it can still be named to test or clear it.  It still
occupies its position and is still recorded in a header, so files written
under the older definition continue to validate.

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
import types
import warnings
from collections.abc import Mapping
from keyword import iskeyword
from typing import ClassVar

import numpy as np
from numpy.lib.mixins import NDArrayOperatorsMixin

from astropy.io import fits
from astropy.utils.decorators import sharedmethod

__all__ = [
    "RETIRED_BIT_PREFIX",
    "BitMask",
    "BitMaskCodingError",
    "BitMaskError",
    "BitMaskMeta",
    "BitMaskWarning",
    "BitPlane",
    "BitSelector",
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
    :class:`~bitmask.BitMask` that declares too many bits or an invalid bit
    name.  A user seeing it has found a definition to fix, not a call to
    correct.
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


def _name_problem(name, reserved):
    """
    Describe what, if anything, makes a bit name invalid.

    Each bit becomes an attribute of its class, so a name must be a Python
    identifier that is not a keyword, and must not be the name of a public
    attribute of :class:`BitMask`, which the bit would otherwise replace.  It
    is limited to 68 characters, the longest string value that fits on a
    single FITS card, where :func:`BitMask.to_header` records it.

    Parameters
    ----------
    name : object
        The declared bit name.
    reserved : set
        Names a bit cannot take.

    Returns
    -------
    str, None
        None if the name is valid, otherwise a description of the problem.
    """
    if not isinstance(name, str) or not name.isidentifier() or iskeyword(name):
        return f"the bit name {name!r} is not a Python identifier"
    if len(name) > 68:
        return f"the bit name {name!r} is {len(name)} characters long; at most 68 are allowed"
    if name in reserved:
        return (
            f"the bit name {name!r} is the name of a BitMask attribute, which the bit would "
            "replace"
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
        The comment, truncated with an ellipsis if it would not fit, or empty
        if a long value leaves no room for even an ellipsis.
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
    if available <= len("..."):
        return ""
    return comment[: available - 3] + "..."


def _selector_operand_error(operation):
    """
    Return the error raised when a selector is used as an integer.

    Parameters
    ----------
    operation : str
        The operation attempted, for the message.

    Returns
    -------
    TypeError
        The error to raise.
    """
    return TypeError(
        f"A BitSelector cannot be used in {operation} with mask values, since comparing or "
        "combining raw values with bits by value is error-prone.  Test the values with "
        "flagged(values, flag=selector), or use int(selector) if the combined value is really "
        "needed."
    )


class BitSelector:
    """
    A selection of bits of one :class:`BitMask` class.

    A selector says which bits a method tests or sets.  It holds two sets of
    bit names: an "any of" set, at least one of which must be set, and a
    "none of" set, none of which may be set.  Selectors are not built
    directly, but from a mask class:

    .. code-block:: python

        B = ImageBitMask
        B.SATURATED  # one bit
        B.SATURATED | B.COSMICRAY  # either bit
        B.any_of()  # any declared bit
        B.any_of().without(B.USER)  # any declared bit except USER
        B.any_of(B.SATURATED, B.BPM).none_of(B.COSMICRAY)  # ... but no cosmic ray
        B.select(any_of=["SATURATED", "BPM"], none_of="COSMICRAY")  # the same
        B.from_value(24)  # the bits of a raw value

    A selector is deliberately not an integer: comparing or combining it with
    raw mask values (``raw == B.SATURATED``, ``raw & B.SATURATED``) raises
    :class:`TypeError`, since testing a value for equality is a common
    mistake.  ``int(selector)`` gives the combined value of its bits, for
    interfacing with other code.

    Two selectors are equal when they belong to the same class and hold the
    same sets.  A selector is hashable, and pickles by its class and the bit
    names.

    Parameters
    ----------
    bitmask : type
        The :class:`BitMask` subclass whose bits are selected.
    any_of : str, :class:`BitSelector`, iterable, optional
        The bits of which at least one must be set: a name, a selector without
        a "none of" part, or an iterable of either.
    none_of : str, :class:`BitSelector`, iterable, optional
        The bits that must not be set, in the same forms.

    Raises
    ------
    BitMaskError
        Raised if a name is not a bit of ``bitmask``.
    TypeError
        Raised if ``bitmask`` is not a :class:`BitMask` subclass, or a
        selector of another class is given.
    """

    __slots__ = ("_any_of", "_bitmask", "_none_of")

    # numpy defers every operation with a selector to the selector's own
    # operators, which raise, rather than treating it as an object scalar.
    __array_ufunc__ = None

    def __init__(self, bitmask, any_of=(), none_of=()):
        if not isinstance(bitmask, type) or not issubclass(bitmask, BitMask):
            raise TypeError(f"Expected a BitMask subclass, got {bitmask!r}.")
        self._bitmask = bitmask
        self._any_of = frozenset(bitmask._names(any_of))
        self._none_of = frozenset(bitmask._names(none_of))

    @property
    def bitmask(self):
        """
        The :class:`BitMask` subclass whose bits are selected.
        """
        return self._bitmask

    def _ordered(self, names):
        """
        Return bit names in bit order.

        Parameters
        ----------
        names : iterable
            Bit names of this selector's class.

        Returns
        -------
        list
            The names, sorted by bit position.
        """
        return sorted(names, key=self._bitmask.bit)

    def without(self, *bits):
        """
        Return a selector that no longer tests the given bits.

        An element with one of these bits set can still be selected for
        another bit.  To reject elements that have a bit set, use
        :func:`none_of`.

        Parameters
        ----------
        *bits : str, :class:`BitSelector`, iterable
            The bits to remove: names, selectors without a "none of" part, or
            iterables of either.

        Returns
        -------
        :class:`BitSelector`
            The new selector.
        """
        removed = set(self._bitmask._names(bits))
        return BitSelector(
            self._bitmask, any_of=self._any_of - removed, none_of=self._none_of
        )

    def none_of(self, *bits):
        """
        Return a selector that rejects elements with any of the given bits set.

        An element with one of these bits set is never selected, whatever
        other bits it has.

        Parameters
        ----------
        *bits : str, :class:`BitSelector`, iterable
            The bits that must not be set: names, selectors without a "none
            of" part, or iterables of either.

        Returns
        -------
        :class:`BitSelector`
            The new selector.
        """
        added = set(self._bitmask._names(bits))
        return BitSelector(
            self._bitmask, any_of=self._any_of, none_of=self._none_of | added
        )

    def to_dict(self):
        """
        Return the dictionary that rebuilds this selector.

        ``bitmask.select(**selector.to_dict())`` returns a selector equal to
        this one, so a selection can be written to a configuration file.

        Returns
        -------
        dict
            ``any_of``, the list of bits tested, and ``none_of``, the list of
            bits that must not be set, if there are any.  Both are in bit
            order.
        """
        out = {"any_of": self._ordered(self._any_of)}
        if len(self._none_of) > 0:
            out["none_of"] = self._ordered(self._none_of)
        return out

    def _value(self, names):
        """
        Return the combined value of some bits as a Python ``int``.

        Parameters
        ----------
        names : iterable
            Bit names.

        Returns
        -------
        int
            The value with exactly those bits set.
        """
        value = 0
        for name in names:
            value |= 1 << self._bitmask.bit(name)
        return value

    def __int__(self):
        if len(self._none_of) > 0:
            raise TypeError(
                f"{self!r} has a 'none of' part, so it has no single value.  Use to_dict() "
                "for its parts."
            )
        return self._value(self._any_of)

    def __or__(self, other):
        if not isinstance(other, BitSelector):
            raise _selector_operand_error("'|'")
        if other._bitmask is not self._bitmask:
            raise TypeError(
                f"Cannot combine bits of {self._bitmask.__name__} and "
                f"{other._bitmask.__name__}."
            )
        if len(self._none_of) > 0 or len(other._none_of) > 0:
            raise TypeError(
                "Selectors with a 'none of' part cannot be joined with '|': the result could "
                "not be held as one set of bits to test and one set to reject."
            )
        return BitSelector(self._bitmask, any_of=self._any_of | other._any_of)

    def __ror__(self, other):
        raise _selector_operand_error("'|'")

    def __and__(self, other):
        raise _selector_operand_error("'&'")

    __rand__ = __and__

    def __xor__(self, other):
        raise _selector_operand_error("'^'")

    __rxor__ = __xor__

    def __eq__(self, other):
        if isinstance(other, BitSelector):
            return (
                other._bitmask is self._bitmask
                and other._any_of == self._any_of
                and other._none_of == self._none_of
            )
        if isinstance(other, (int, np.integer, np.ndarray, BitMask, BitPlane)):
            raise _selector_operand_error("a comparison")
        return False

    def __ne__(self, other):
        return not self == other

    def __hash__(self):
        return hash((self._bitmask, self._any_of, self._none_of))

    def __reduce__(self):
        return (
            BitSelector,
            (
                self._bitmask,
                tuple(self._ordered(self._any_of)),
                tuple(self._ordered(self._none_of)),
            ),
        )

    def __repr__(self):
        any_of = self._ordered(self._any_of)
        names = "(no bits)" if len(any_of) == 0 else "|".join(any_of)
        out = f"<{self._bitmask.__name__}.{names}: {bin(self._value(any_of))}"
        if len(self._none_of) > 0:
            none_of = self._ordered(self._none_of)
            out += f", none of {'|'.join(none_of)}: {bin(self._value(none_of))}"
        return out + ">"


class BitPlane(NDArrayOperatorsMixin):
    """
    One bit of a mask instance, as a lazy boolean array.

    Reading a bit attribute of a mask instance, such as ``mask.SATURATED``,
    returns a plane without computing anything.  It computes only when used:

    - indexed, it tests only the elements selected: ``mask.SATURATED[3, 1]``
      returns a :class:`numpy.bool`, and ``mask.SATURATED[region]`` a boolean
      array;
    - as an array (``np.asarray(plane)``, a ufunc, an operator, ``data[plane]``,
      :func:`any`, :func:`sum`), it computes the whole plane once;
    - assigned to with an index, it sets or clears the bit at that index only:
      ``mask.SATURATED[region] = True``.

    A plane is a **live view**, not a snapshot: it reads the mask's values
    each time it is used, so a change made to the mask after the plane was
    taken is seen.  For a snapshot, use :func:`copy` or ``np.asarray(plane)``.

    Parameters
    ----------
    owner : :class:`BitMask`
        The mask instance.
    name : str
        The name of the bit.
    """

    __slots__ = ("_name", "_owner")

    def __init__(self, owner, name):
        self._owner = owner
        self._name = name

    @property
    def name(self):
        """
        The name of the bit.
        """
        return self._name

    def _array(self):
        """
        Return the owner's integer array, which must exist.

        Returns
        -------
        :class:`numpy.ndarray`
            The owner's values.
        """
        return self._owner._require_array()

    def __getitem__(self, item):
        values = self._array()[item]
        return (values & type(self._owner)._bit_value(self._name, values)) != 0

    def __setitem__(self, item, value):
        self._owner._set_bit(self._name, item, value)

    def __array__(self, dtype=None, copy=None):
        if copy is False:
            raise ValueError(
                "A bit plane is computed, so it cannot be returned without a copy."
            )
        plane = type(self._owner).flagged(self._array(), flag=self._name)
        return plane if dtype is None else plane.astype(dtype)

    def __array_ufunc__(self, ufunc, method, *inputs, **kwargs):
        out = kwargs.get("out", ())
        if any(isinstance(x, BitMask) for x in (*inputs, *out)):
            # A mask decides what may be combined with it.
            return NotImplemented
        if any(isinstance(x, BitPlane) for x in out):
            raise BitMaskError(
                f"A bit plane is computed, so it cannot hold the result of "
                f"{ufunc.__name__}.  Assign to mask.BIT[...] instead."
            )
        return getattr(ufunc, method)(*_plain_operands(inputs), **kwargs)

    @property
    def shape(self):
        """
        The shape of the mask.
        """
        return self._array().shape

    @property
    def ndim(self):
        """
        The number of dimensions of the mask.
        """
        return self._array().ndim

    @property
    def size(self):
        """
        The number of elements of the mask.
        """
        return self._array().size

    @property
    def dtype(self):
        """
        The type of the plane's elements, always :class:`bool`.
        """
        return np.dtype(bool)

    def __len__(self):
        return len(self._array())

    def __iter__(self):
        return iter(np.asarray(self))

    def __bool__(self):
        return bool(np.asarray(self))

    def any(self, *args, **kwargs):
        """
        Test whether the bit is set anywhere; see :meth:`numpy.ndarray.any`.
        """
        return np.asarray(self).any(*args, **kwargs)

    def all(self, *args, **kwargs):
        """
        Test whether the bit is set everywhere; see :meth:`numpy.ndarray.all`.
        """
        return np.asarray(self).all(*args, **kwargs)

    def sum(self, *args, **kwargs):
        """
        Count the elements with the bit set; see :meth:`numpy.ndarray.sum`.
        """
        return np.asarray(self).sum(*args, **kwargs)

    def nonzero(self):
        """
        Return the indices where the bit is set; see
        :meth:`numpy.ndarray.nonzero`.
        """
        return np.asarray(self).nonzero()

    def copy(self):
        """
        Return the plane computed now, as a boolean :class:`numpy.ndarray`.
        """
        return np.asarray(self)

    def __repr__(self):
        return (
            f"BitPlane({type(self._owner).__name__}.{self._name}, {np.asarray(self)!r})"
        )


class _BitAttribute:
    """
    The class attribute generated for each declared bit.

    Read on the class, it returns a :class:`BitSelector` for the bit.  Read on
    an instance, it returns a :class:`BitPlane`.  Assigned on an instance, it
    sets the bit where the value is True and clears it elsewhere.

    Parameters
    ----------
    name : str
        The name of the bit.
    description : str
        The description of the bit, which becomes the attribute's docstring.
    """

    def __init__(self, name, description):
        self.name = name
        self.__doc__ = description

    def __get__(self, instance, owner=None):
        _owner = type(instance) if owner is None else owner
        # A subclass may declare its own bits; a bit it inherited the
        # attribute of but did not declare is not one of its bits.
        if self.name not in _owner.bits:
            raise AttributeError(f"{_owner.__name__} has no bit {self.name!r}.")
        if instance is None:
            return BitSelector(_owner, any_of=self.name)
        return BitPlane(instance, self.name)

    def __set__(self, instance, value):
        instance._set_bit(self.name, Ellipsis, value)

    def __delete__(self, instance):
        raise AttributeError(f"The bit {self.name!r} cannot be deleted.")


def _is_bit_attribute(cls, name):
    """
    Determine whether a name is a bit attribute of a class or its bases.

    Parameters
    ----------
    cls : type
        The class.
    name : str
        The attribute name.

    Returns
    -------
    bool
        True if the attribute found for ``name`` is a bit attribute.
    """
    for base in cls.__mro__:
        if name in base.__dict__:
            return isinstance(base.__dict__[name], _BitAttribute)
    return False


def _plain_operands(obj):
    """
    Replace masks and bit planes with plain arrays, for :mod:`numpy`.

    A mask becomes its integer array and a bit plane its boolean array.
    Lists, tuples and dictionaries are searched, so that functions taking a
    sequence of arrays, such as :func:`numpy.concatenate`, see them too.

    Parameters
    ----------
    obj : object
        An operand, or a list, tuple or dictionary of operands.

    Returns
    -------
    object
        ``obj``, with every mask and bit plane replaced.
    """
    if isinstance(obj, BitMask):
        return obj._require_array()
    if isinstance(obj, BitPlane):
        return np.asarray(obj)
    if isinstance(obj, (list, tuple)):
        return type(obj)(_plain_operands(x) for x in obj)
    if isinstance(obj, dict):
        return {key: _plain_operands(value) for key, value in obj.items()}
    return obj


def _describe_operand(obj):
    """
    Describe an operand for an error message.

    Parameters
    ----------
    obj : object
        The operand.

    Returns
    -------
    str
        A short description, such as ``"an array of bool"``.
    """
    if isinstance(obj, BitPlane):
        return "a BitPlane, which is boolean"
    if isinstance(obj, np.ndarray):
        return f"an array of {obj.dtype}"
    if isinstance(obj, (int, np.integer)) and not isinstance(obj, bool):
        return f"the raw value {int(obj)}"
    return f"an object of type {type(obj).__name__}"


def _mask_operands(ufunc, inputs):
    """
    Check that the operands of a ufunc are masks of one class.

    Parameters
    ----------
    ufunc : :class:`numpy.ufunc`
        The ufunc, named in the error messages.
    inputs : tuple
        Its operands.

    Returns
    -------
    tuple
        The operands, all instances of the same :class:`BitMask` subclass.

    Raises
    ------
    BitMaskError
        Raised if an operand is not a mask, or the masks are of different
        classes.
    """
    cls = next(type(x) for x in inputs if isinstance(x, BitMask))
    for x in inputs:
        if not isinstance(x, BitMask):
            raise BitMaskError(
                f"{ufunc.__name__} with a {cls.__name__} takes only {cls.__name__} masks, "
                f"not {_describe_operand(x)}.  Use mask.flagged() for the flagged elements "
                f"as booleans, or wrap integer values as {cls.__name__}(values)."
            )
        if type(x) is not cls:
            raise BitMaskError(
                f"Cannot combine {cls.__name__} and {type(x).__name__}, which are "
                "different definitions."
            )
    return inputs


def _bit_operation(ufunc, method, inputs, kwargs):
    """
    Apply a bit operator (``|``, ``&``, ``^`` or ``~``) to masks.

    The operands must be masks of one class, and the result is a mask of that
    class, of their common integer type.  ``~`` toggles the declared bits that
    are not retired, and leaves undeclared and retired bits as they are.

    Besides a plain call, the binary operators support ``reduce``,
    ``accumulate`` and ``outer``: for example,
    ``np.bitwise_or.reduce(mask, axis=0)`` combines the bits along an axis.
    A result that is an array is a mask; a reduction to a single value is a
    plain integer, as indexing one element is.  ``at`` is refused, since its
    values are raw integers, and so is ``initial=``, which is a raw value.

    Parameters
    ----------
    ufunc : :class:`numpy.ufunc`
        :data:`numpy.bitwise_or`, :data:`numpy.bitwise_and`,
        :data:`numpy.bitwise_xor` or :data:`numpy.invert`.
    method : str
        The ufunc method: ``"__call__"``, ``"reduce"``, ``"accumulate"`` or
        ``"outer"``.
    inputs : tuple
        The operands.
    kwargs : dict
        The ufunc's keyword arguments.  ``out`` may name one mask of the same
        class, which receives the result.  ``dtype``, if given, must hold
        every bit of the operands.

    Returns
    -------
    BitMask, :class:`numpy.integer`
        The result, or the ``out`` mask if one was given.

    Raises
    ------
    BitMaskError
        Raised if an operand or ``out`` is not a mask of the same class, the
        operands have no common integer type, ``dtype`` or ``out`` cannot
        hold the result, or the method is ``at`` or given ``initial``.
    """
    if method == "at":
        raise BitMaskError(
            f"{ufunc.__name__}.at is not defined for a mask, since its values are raw "
            "integers.  Use mask.turn_on(flag, select=...) and the other writing "
            "methods, or operate on mask.array."
        )
    masks = _mask_operands(ufunc, inputs)
    cls = type(masks[0])
    if "initial" in kwargs:
        raise BitMaskError(
            f"initial= is a raw value, so {ufunc.__name__}.{method} on a mask does not "
            "take it."
        )
    arrays = [mask._require_array() for mask in masks]
    result_type = np.result_type(*arrays)
    if result_type.kind not in "iu":
        raise BitMaskError(
            "The arrays of these masks have no common integer type: "
            f"{', '.join(str(a.dtype) for a in arrays)}."
        )
    if kwargs.get("dtype") is not None:
        dtype = np.dtype(kwargs["dtype"])
        if dtype.kind not in "iu" or not np.can_cast(
            result_type, dtype, casting="safe"
        ):
            raise BitMaskError(
                f"A {cls.__name__} of {result_type} cannot be combined as {dtype} "
                "without losing bits."
            )
        result_type = dtype
    if ufunc is np.invert and method == "__call__":
        operation = np.bitwise_xor
        operands = (arrays[0], cls._combined_value(cls.keys(), arrays[0]))
    else:
        # np.invert has no other methods; numpy raises for them itself.
        operation = getattr(ufunc, method)
        operands = arrays
    kwargs = dict(kwargs)
    out = kwargs.pop("out", ())
    if len(out) == 0:
        result = operation(*operands, **kwargs)
        return cls(result) if isinstance(result, np.ndarray) else result
    if len(out) != 1 or type(out[0]) is not cls:
        raise BitMaskError(
            f"The result of {ufunc.__name__} on {cls.__name__} masks can only be written "
            f"into a {cls.__name__}."
        )
    target = out[0]._require_array()
    if not np.can_cast(result_type, target.dtype, casting="safe"):
        raise BitMaskError(
            f"Writing {result_type} bits into a {target.dtype} mask could lose bits."
        )
    operation(*operands, out=target, **kwargs)
    return out[0]


class BitMaskMeta(type):
    """
    The metaclass of :class:`BitMask`.

    It does two things:

    - **It fixes the definition.**  After a class is created, its ``bits``,
      its ``prefix`` and its bit attributes (``ImageBitMask.SATURATED``),
      including those inherited, cannot be reassigned or deleted, since that
      would bypass the checks made when the class was declared.  Declare a
      new subclass instead.
    - **It holds the class forms of the shared methods.**  ``flagged``,
      ``flagged_bits``, ``turn_on``, ``turn_off``, ``toggle``, ``consolidate``
      and ``unpack`` are each an :class:`astropy.utils.decorators.sharedmethod`
      of :class:`BitMask`.  Called on the class, they operate on a raw array
      given as the first argument, and are the methods defined here; called
      on an instance, they operate on its array, and are defined by
      :class:`BitMask`.

    A mask class that needs another metaclass as well has to use one derived
    from both.
    """

    def __setattr__(cls, name, value):
        if name in ("bits", "prefix") or _is_bit_attribute(cls, name):
            raise AttributeError(
                f"{cls.__name__}.{name} cannot be reassigned: a bit definition is fixed when "
                "its class is declared.  Declare a new subclass instead."
            )
        super().__setattr__(name, value)

    def __delattr__(cls, name):
        if name in ("bits", "prefix") or _is_bit_attribute(cls, name):
            raise AttributeError(
                f"{cls.__name__}.{name} cannot be deleted: a bit definition is fixed when its "
                "class is declared."
            )
        super().__delattr__(name)

    def flagged(cls, array, flag=None):
        """
        Determine where any of the selected bits is set, in raw values.

        This is the class form; on an instance, ``mask.flagged(flag=...)``
        tests the instance's array.

        Parameters
        ----------
        array : int, array-like
            The mask value or values to test.  Anything :func:`numpy.asarray`
            turns into an integer array is accepted.
        flag : str, list, :class:`BitSelector`, optional
            The bits to test: a name, a list of names or selectors, or a
            selector, which may also give bits that must not be set.  If None,
            every bit except the retired ones is tested, so the result reports
            whether a value is flagged at all.

        Returns
        -------
        bool, :class:`numpy.ndarray`
            True where any of the selected bits is set (and, for a selector
            with a "none of" part, none of those bits is).

        Raises
        ------
        BitMaskError
            Raised if a name is not a bit of this class, or the values are not
            integers, or a selected bit does not fit in their type.
        """
        values = cls._values(array)
        selector = cls._selector(flag)
        if len(selector._any_of) == 0:
            return (
                np.zeros(np.shape(values), dtype=bool) if np.ndim(values) > 0 else False
            )
        any_of = cls._combined_value(selector._any_of, values)
        none_of = cls._combined_value(selector._none_of, values)
        if not isinstance(values, np.ndarray):
            out = (values & any_of) != 0
            return (
                out if len(selector._none_of) == 0 else out & ((values & none_of) == 0)
            )
        # NOTE: Writing the bitwise AND straight into a boolean array casts
        # each result to True where it is non-zero, in one pass with no
        # integer temporary.  This is numpy-specific (out= and casting=), and
        # is what astropy's bitfield_to_boolean_mask does.
        out = np.empty(values.shape, dtype=bool)
        np.bitwise_and(values, any_of, out=out, casting="unsafe")
        if len(selector._none_of) > 0:
            rejected = np.empty(values.shape, dtype=bool)
            np.bitwise_and(values, none_of, out=rejected, casting="unsafe")
            out &= ~rejected
        return out

    def flagged_bits(cls, value):
        """
        Return the names of the bits set in a single mask value.

        This is the class form; on an instance, ``mask.flagged_bits(index)``
        reports one element of the instance's array.

        Parameters
        ----------
        value : int
            A single mask value.

        Returns
        -------
        list
            The names of the bits that are set, in bit order, excluding any
            retired ones.

        Raises
        ------
        BitMaskError
            Raised if the value is not a single integer, or if a declared bit
            does not fit in its type.
        """
        if isinstance(value, (bool, np.bool_)) or not isinstance(
            value, (int, np.integer)
        ):
            raise BitMaskError(
                f"Expected a single integer, got {type(value).__name__}."
            )
        # NOTE: Only zero has no bits set.  A negative value is not empty: in a
        # signed mask, it is one with the sign bit set.
        if value == 0:
            return []
        return [key for key in cls.keys() if (value & cls._bit_value(key, value)) != 0]

    def turn_on(cls, array, flag):
        """
        Set bits in raw values.

        This is the class form; on an instance, ``mask.turn_on(flag,
        select=...)`` changes the instance's array in place.

        Parameters
        ----------
        array : int, array-like
            The mask value or values.  They are not changed.
        flag : str, list, :class:`BitSelector`
            The bits to set.  A selector may not have a "none of" part, and a
            retired bit cannot be set.

        Returns
        -------
        int, :class:`numpy.ndarray`
            The new values, with the input type preserved.

        Raises
        ------
        BitMaskError
            Raised if a bit is not a bit of this class, or is retired, or does
            not fit in the values' type, or the values are not integers.
        """
        values = cls._values(array)
        selector = cls._writable_selector(flag, allow_retired=False)
        return values | cls._combined_value(selector._any_of, values)

    def turn_off(cls, array, flag):
        """
        Clear bits in raw values.

        This is the class form; on an instance, ``mask.turn_off(flag,
        select=...)`` changes the instance's array in place.

        Parameters
        ----------
        array : int, array-like
            The mask value or values.  They are not changed.
        flag : str, list, :class:`BitSelector`
            The bits to clear.  A selector may not have a "none of" part.
            Retired bits can be cleared.

        Returns
        -------
        int, :class:`numpy.ndarray`
            The new values, with the input type preserved.

        Raises
        ------
        BitMaskError
            Raised if a bit is not a bit of this class or does not fit in the
            values' type, or the values are not integers.
        """
        values = cls._values(array)
        selector = cls._writable_selector(flag, allow_retired=True)
        return values & ~cls._combined_value(selector._any_of, values)

    def toggle(cls, array, flag):
        """
        Invert bits in raw values.

        This is the class form; on an instance, ``mask.toggle(flag,
        select=...)`` changes the instance's array in place.

        Parameters
        ----------
        array : int, array-like
            The mask value or values.  They are not changed.
        flag : str, list, :class:`BitSelector`
            The bits to invert.  A selector may not have a "none of" part,
            and a retired bit cannot be toggled, since that could set it.

        Returns
        -------
        int, :class:`numpy.ndarray`
            The new values, with the input type preserved.

        Raises
        ------
        BitMaskError
            Raised if a bit is not a bit of this class, or is retired, or does
            not fit in the values' type, or the values are not integers.
        """
        values = cls._values(array)
        selector = cls._writable_selector(flag, allow_retired=False)
        return values ^ cls._combined_value(selector._any_of, values)

    def consolidate(cls, array, flag, consolidated_flag):
        """
        Set one bit wherever any of the selected bits is set, in raw values.

        This is the class form; on an instance, ``mask.consolidate(flag,
        consolidated_flag, select=...)`` changes the instance's array in
        place.

        Parameters
        ----------
        array : int, array-like
            The mask value or values.  They are not changed.
        flag : str, list, :class:`BitSelector`
            The bits to look for, as for :func:`flagged`.
        consolidated_flag : str, list, :class:`BitSelector`
            The bit to set where any of them is found, as for
            :func:`turn_on`.

        Returns
        -------
        int, :class:`numpy.ndarray`
            The new values, with the input type preserved.

        Raises
        ------
        BitMaskError
            Raised as by :func:`flagged` and :func:`turn_on`.
        """
        values = cls._values(array)
        where = cls.flagged(values, flag=flag)
        turned_on = cls.turn_on(values, consolidated_flag)
        if isinstance(values, np.ndarray):
            return np.where(where, turned_on, values)
        return turned_on if where else values

    def unpack(cls, array, flag=None):
        """
        Return one boolean array per bit, from raw values.

        This is the class form; on an instance, ``mask.unpack(flag=...)``
        unpacks the instance's array.

        Parameters
        ----------
        array : int, array-like
            The mask value or values.
        flag : str, list, :class:`BitSelector`, optional
            The bits to unpack.  A selector may not have a "none of" part.
            If None, every bit except the retired ones is unpacked.

        Returns
        -------
        tuple
            One boolean array per bit, in the order given (bit order for a
            selector or None).

        Raises
        ------
        BitMaskError
            Raised as by :func:`flagged`.
        """
        values = cls._values(array)
        if flag is None:
            names = cls.keys()
        elif isinstance(flag, BitSelector):
            names = list(
                cls._writable_selector(flag, allow_retired=True).to_dict()["any_of"]
            )
        else:
            names = cls._names(flag)
        return tuple(cls.flagged(values, flag=name) for name in names)


class BitMask(NDArrayOperatorsMixin, metaclass=BitMaskMeta):
    """
    Named bit flags for an integer mask.

    A subclass declares the meaning of each bit (see the module
    documentation).  The class then interprets raw integer arrays, and an
    instance holds one integer array, as its interpreter's data.

    Parameters
    ----------
    array : array-like, optional
        The integer values, which are wrapped, not copied.  Anything
        :func:`numpy.asarray` turns into an integer array is accepted, and so
        is an instance of the same class, whose array is shared.
    shape : int, tuple, optional
        The shape of a new, zeroed array of :func:`minimum_dtype`.  Not with
        ``array``.
    signed : bool, optional
        With ``shape``, make the array of a signed type.  Unsigned by
        default.

    Raises
    ------
    BitMaskError
        Raised if ``array`` is not integers, or ``array`` is given with
        ``shape`` or ``signed``.

    Notes
    -----
    With neither ``array`` nor ``shape``, the instance has no array yet:
    ``mask.array`` is None, and every operation on the data raises
    :class:`BitMaskError` until one is given, by setting ``mask.array``.

    How an instance behaves as data:

    - The bit operators ``|``, ``&``, ``^`` and ``~`` (and
      :data:`numpy.bitwise_or`, :data:`numpy.bitwise_and`,
      :data:`numpy.bitwise_xor` and :data:`numpy.invert`) return an instance
      of the same class, of the operands' common integer type.  ``~`` toggles
      only the declared bits that are not retired.  The in-place forms write
      into the existing array, and refuse an operand of a wider type.
      ``reduce``, ``accumulate`` and ``outer`` work too, so that
      ``np.bitwise_or.reduce(mask, axis=0)`` combines bits along an axis;
      ``at`` is refused, since its values are raw integers.
    - ``==`` and ``!=`` compare the values element by element and return a
      boolean array; :func:`identical` compares whole masks.
    - The operators and ``==`` refuse an instance of another class, a
      boolean array and raw integers, with :class:`BitMaskError`.  Use
      ``mask.flagged()`` for booleans, or wrap integers as ``Cls(values)``.
    - Every other :mod:`numpy` function or ufunc treats an instance as its
      integer array, and returns plain arrays.
    - There is no conversion without a type, so ``np.asarray(mask)`` and
      ``data[mask]`` raise :class:`BitMaskError`.  With ``dtype=bool``, as
      :func:`numpy.ma.array` asks, the result is True wherever any bit is set;
      with an integer type, the values, refusing a cast that could lose bits.
    - Indexing with a slice or an index array returns an instance wrapping
      the selected values, and indexing a single element returns its integer
      value.  ``dtype``, ``any()``, ``all()``, ``sum()``, :func:`bool` and
      iteration also follow the integer array.
    - There is no ``astype``, since it would be ambiguous: use
      ``mask.flagged().astype(...)`` or ``mask.array.astype(...)``.
    """

    prefix: ClassVar[str] = "BIT"
    """
    Prefix used for the FITS header keywords recording the bit definitions.

    At most 6 characters, each an upper-case letter, digit, hyphen or
    underscore.  Bit ``n`` is recorded as ``{prefix}{n:02d}`` and the
    fingerprint as ``{prefix}H``.
    """

    bits: ClassVar[Mapping] = types.MappingProxyType({})
    """
    Mapping of bit name to description, in bit order.

    The bit position is the position in this mapping.  A description beginning
    with :data:`RETIRED_BIT_PREFIX` marks a retired bit, which keeps both its
    position and its meaning but can no longer be set.  The mapping is
    read-only once the class is declared.
    """

    nbits: ClassVar[int] = 0
    """
    Number of declared bits, including any retired ones.
    """

    max_value: ClassVar[int] = 0
    """
    The value with every declared bit set.
    """

    def __init_subclass__(cls, **kwargs):
        """
        Check a subclass's bit declaration and generate its bit attributes.

        Checking when the class is defined means an invalid declaration fails
        at import, before any mask is built from it.

        Raises
        ------
        BitMaskCodingError
            Raised if the subclass declares more than 64 bits, an invalid bit
            name or description, or an invalid header keyword ``prefix``.
        """
        super().__init_subclass__(**kwargs)
        if not isinstance(cls.bits, Mapping):
            raise BitMaskCodingError(
                f"{cls.__name__}.bits must be a mapping of bit name to description."
            )
        if len(cls.bits) > 64:
            raise BitMaskCodingError(
                f"{cls.__name__} declares {len(cls.bits)} bits; at most 64 are allowed, since "
                "the mask must fit in a 64-bit integer."
            )
        problem = _prefix_problem(cls.prefix)
        if problem is not None:
            raise BitMaskCodingError(f"{cls.__name__}: {problem}")

        reserved = {name for name in dir(BitMask) if not name.startswith("_")}
        for name, description in cls.bits.items():
            problem = _name_problem(name, reserved)
            if problem is None and name in cls.__dict__:
                problem = f"the bit name {name!r} is also defined in the class body"
            if problem is not None:
                raise BitMaskCodingError(f"{cls.__name__}: {problem}.")
            if not isinstance(description, str):
                raise BitMaskCodingError(
                    f"{cls.__name__}: the description of {name!r} must be a string."
                )

        # The definition is locked by the metaclass, so it is set here
        # through type itself.
        type.__setattr__(cls, "bits", types.MappingProxyType(dict(cls.bits)))
        for name, description in cls.bits.items():
            type.__setattr__(cls, name, _BitAttribute(name, description))
        cls.nbits = len(cls.bits)
        cls.max_value = (1 << cls.nbits) - 1

    def __init__(self, array=None, *, shape=None, signed=None):
        if array is not None and shape is not None:
            raise BitMaskError("Give either array or shape, not both.")
        if array is not None and signed is not None:
            raise BitMaskError(
                "signed applies only to a new array made with shape; an array keeps its type."
            )
        self._array = None
        if array is not None:
            self.array = array
        elif shape is not None:
            _signed = False if signed is None else signed
            self._array = np.zeros(
                shape, dtype=type(self).minimum_dtype(signed=_signed)
            )

    # ------------------------------------------------------------------
    # The definition
    # ------------------------------------------------------------------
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
        Return the position of a named bit.

        This reports the position of *any* declared bit, retired or not, since
        the position is a fact about the layout.  Whether a bit may be *set*
        is checked where it is set; see :func:`keys`.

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
        Return the list of bit names that can be set, in bit order.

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
    def minimum_dtype(cls, signed=False):
        """
        Return the smallest integer type that can hold every declared bit.

        Parameters
        ----------
        signed : bool, optional
            Return a signed type.  Unsigned types are returned by default.

        Returns
        -------
        type
            The :mod:`numpy` integer type.

        Notes
        -----
        An unsigned type of ``n`` bits holds ``n`` bits, so 8 fit in
        ``uint8``.  A signed type keeps its sign bit free, except at 64 bits
        where there is no wider type, so ``int8`` holds up to 7 bits, ``int16``
        up to 15 and ``int32`` up to 31.  With 32 to 64 bits it is ``int64``,
        and bit 63, if declared, is the sign bit.

        :mod:`astropy.io.fits` writes and reads every one of these types.  The
        unsigned types wider than 8 bits are stored using the FITS ``BZERO``
        convention, which astropy reads back unchanged by default, but which
        a reader that ignores the convention sees as floating-point values.
        """
        candidates = (
            (np.int8, np.int16, np.int32, np.int64)
            if signed
            else (np.uint8, np.uint16, np.uint32, np.uint64)
        )
        for dtype in candidates:
            capacity = np.iinfo(dtype).bits - (1 if signed else 0)
            if cls.nbits <= capacity:
                return dtype
        return candidates[-1]

    # ------------------------------------------------------------------
    # Selections
    # ------------------------------------------------------------------
    @classmethod
    def any_of(cls, *bits):
        """
        Return a selector testing whether any of the given bits is set.

        Parameters
        ----------
        *bits : str, :class:`BitSelector`, iterable
            The bits: names, selectors without a "none of" part, or iterables
            of either.  With none, every bit except the retired ones, as
            :func:`flagged` tests with no ``flag``.

        Returns
        -------
        :class:`BitSelector`
            The selector, which :func:`BitSelector.without` and
            :func:`BitSelector.none_of` refine.
        """
        return BitSelector(cls, any_of=cls.keys() if len(bits) == 0 else bits)

    @classmethod
    def select(cls, *, any_of=None, without=None, none_of=None):
        """
        Return a selector built from keywords, as from a configuration file.

        ``select(any_of=X, without=Y, none_of=Z)`` gives the same selector as
        ``any_of(X).without(Y).none_of(Z)``, and
        ``select(**selector.to_dict())`` rebuilds a selector.

        Parameters
        ----------
        any_of : str, :class:`BitSelector`, list, optional
            The bits tested, of which at least one must be set.  If None,
            every bit except the retired ones.
        without : str, :class:`BitSelector`, list, optional
            Bits removed from those tested.
        none_of : str, :class:`BitSelector`, list, optional
            Bits that must not be set.

        Returns
        -------
        :class:`BitSelector`
            The selector.

        Raises
        ------
        BitMaskError
            Raised if a name is not a bit of this class.
        TypeError
            Raised for an unknown keyword.
        """
        selector = cls.any_of() if any_of is None else BitSelector(cls, any_of=any_of)
        if without is not None:
            selector = selector.without(without)
        if none_of is not None:
            selector = selector.none_of(none_of)
        return selector

    @classmethod
    def from_value(cls, value):
        """
        Return a selector for the bits set in a raw integer value.

        This is the one way in for a selection given as an integer, such as
        one stored by older code.

        Parameters
        ----------
        value : int
            The value.  A negative value of a signed :mod:`numpy` integer type
            is read as its bits, so the sign bit is bit 63 of an ``int64``.

        Returns
        -------
        :class:`BitSelector`
            A selector testing whether any of those bits is set.

        Raises
        ------
        BitMaskError
            Raised if ``value`` is not an integer, is a negative Python
            ``int``, or has bits set that this class does not declare.
        """
        if isinstance(value, (bool, np.bool_)) or not isinstance(
            value, (int, np.integer)
        ):
            raise BitMaskError(
                f"Expected a single integer, got {type(value).__name__}."
            )
        _value = int(value)
        if _value < 0 and isinstance(value, np.signedinteger):
            _value += 1 << np.iinfo(value.dtype).bits
        if _value < 0:
            raise BitMaskError(f"{value} is negative, so it is not a set of bits.")
        undeclared = [
            n for n in range(_value.bit_length()) if n >= cls.nbits and _value >> n & 1
        ]
        if len(undeclared) > 0:
            raise BitMaskError(
                f"{value} has bits set that {cls.__name__} does not declare: {undeclared}."
            )
        return BitSelector(
            cls, any_of=[key for key in cls.all_keys() if _value >> cls.bit(key) & 1]
        )

    @classmethod
    def _names(cls, bits):
        """
        Normalize bits given as names, selectors or iterables to a name list.

        Parameters
        ----------
        bits : str, :class:`BitSelector`, iterable
            Bit names, selectors without a "none of" part, or iterables of
            either.

        Returns
        -------
        list
            The bit names, in the order given, each once.

        Raises
        ------
        BitMaskError
            Raised if a name is not a bit of this class, or a selector has a
            "none of" part.
        TypeError
            Raised if a selector belongs to another class.
        """
        names = []
        pending = [bits]
        while len(pending) > 0:
            item = pending.pop(0)
            if isinstance(item, str):
                names.append(item)
            elif isinstance(item, BitSelector):
                if item._bitmask is not cls:
                    raise TypeError(
                        f"{item!r} selects bits of {item._bitmask.__name__}, not "
                        f"{cls.__name__}."
                    )
                if len(item._none_of) > 0:
                    raise BitMaskError(
                        f"{item!r} has a 'none of' part, so it cannot be used as a list of "
                        "bits."
                    )
                names.extend(item._ordered(item._any_of))
            else:
                pending[0:0] = list(item)
        unrecognized = [name for name in names if name not in cls.bits]
        if len(unrecognized) > 0:
            raise BitMaskError(
                f"Unrecognized bits for {cls.__name__}: {unrecognized}.  "
                f"Valid bits are: {cls.keys()}."
            )
        return list(dict.fromkeys(names))

    @classmethod
    def _selector(cls, flag):
        """
        Normalize a ``flag`` argument to a selector of this class.

        Parameters
        ----------
        flag : str, list, :class:`BitSelector`, None
            The bits.  If None, every bit except the retired ones.

        Returns
        -------
        :class:`BitSelector`
            The selector.
        """
        if flag is None:
            return cls.any_of()
        if isinstance(flag, BitSelector):
            if flag._bitmask is not cls:
                raise TypeError(
                    f"{flag!r} selects bits of {flag._bitmask.__name__}, not {cls.__name__}."
                )
            return flag
        return BitSelector(cls, any_of=flag)

    @classmethod
    def _writable_selector(cls, flag, allow_retired):
        """
        Normalize a ``flag`` argument naming bits to set, clear or invert.

        Parameters
        ----------
        flag : str, list, :class:`BitSelector`
            The bits.
        allow_retired : bool
            Whether retired bits may be named, which is so only for clearing.

        Returns
        -------
        :class:`BitSelector`
            The selector, which has no "none of" part.

        Raises
        ------
        BitMaskError
            Raised if ``flag`` is None, has a "none of" part, or names a
            retired bit that is not allowed.
        """
        if flag is None:
            raise BitMaskError("Name the bits to change.")
        selector = cls._selector(flag)
        if len(selector._none_of) > 0:
            raise BitMaskError(
                f"{selector!r} has a 'none of' part, which says which elements to test, not "
                "which bits to change."
            )
        if not allow_retired:
            retired = [
                name
                for name in selector._ordered(selector._any_of)
                if cls.is_retired(name)
            ]
            if len(retired) > 0:
                raise BitMaskError(
                    f"Retired bits of {cls.__name__} cannot be set: {retired}.  They are kept "
                    "only so that the remaining bits do not change position, and so that "
                    "masks written before they were retired can still be read."
                )
        return selector

    # ------------------------------------------------------------------
    # Values
    # ------------------------------------------------------------------
    @classmethod
    def _values(cls, array):
        """
        Normalize raw mask values given to a class method.

        Parameters
        ----------
        array : int, array-like, :class:`BitMask`
            The values.  An instance of this class gives its array.

        Returns
        -------
        int, :class:`numpy.integer`, :class:`numpy.ndarray`
            A Python or :mod:`numpy` integer, or an integer array.

        Raises
        ------
        BitMaskError
            Raised if the values are not integers, or are an instance of
            another class.
        """
        if isinstance(array, (bool, np.bool_)):
            raise BitMaskError("Mask values must be integers, not booleans.")
        if isinstance(array, (int, np.integer)):
            return array
        if isinstance(array, BitMask):
            if type(array) is not cls:
                raise BitMaskError(
                    f"A {type(array).__name__} mask cannot be interpreted by {cls.__name__}."
                )
            return array._require_array()
        values = array if isinstance(array, np.ndarray) else np.asarray(array)
        if values.dtype.kind not in "iu":
            raise BitMaskError(
                f"Mask values must have an integer type, not {values.dtype}."
            )
        return values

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
        if value.dtype.kind not in "iu":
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
    def _combined_value(cls, names, value):
        """
        Return the integer with the named bits set, typed to match a value.

        Parameters
        ----------
        names : iterable
            Bit names.
        value : int, :class:`numpy.integer`, :class:`numpy.ndarray`
            The value the bits will be combined with.

        Returns
        -------
        int, :class:`numpy.integer`
            The combined bits, typed as by :func:`_bit_value`.
        """
        out = value.dtype.type(0) if isinstance(value, (np.ndarray, np.integer)) else 0
        for name in names:
            out = out | cls._bit_value(name, value)
        return out

    # ------------------------------------------------------------------
    # The shared methods: these are the instance forms.  The class forms,
    # which take raw values, are defined by BitMaskMeta.
    # ------------------------------------------------------------------
    @sharedmethod
    def flagged(self, flag=None):
        """
        Determine where any of the selected bits is set.

        Called on an instance, as here, it tests the instance's array.  Called
        on the class, ``ImageBitMask.flagged(array, flag=None)`` tests the raw
        values given first; see :func:`BitMaskMeta.flagged`.

        Parameters
        ----------
        flag : str, list, :class:`BitSelector`, optional
            The bits to test: a name, a list of names or selectors, or a
            selector, which may also give bits that must not be set.  If None,
            every bit except the retired ones is tested.

        Returns
        -------
        :class:`numpy.ndarray`, :class:`numpy.bool`
            True where any of the selected bits is set.

        Raises
        ------
        BitMaskError
            Raised if the instance has no array, or as for the class form.
        """
        return type(self).flagged(self._require_array(), flag=flag)

    @sharedmethod
    def flagged_bits(self, index):
        """
        Return the names of the bits set at one element.

        Called on an instance, as here, it reports one element of the
        instance's array.  Called on the class,
        ``ImageBitMask.flagged_bits(value)`` reports a single raw value; see
        :func:`BitMaskMeta.flagged_bits`.

        Parameters
        ----------
        index : int, tuple
            Index of the element to report.

        Returns
        -------
        list
            The names of the bits that are set there, in bit order.
        """
        return type(self).flagged_bits(self._require_array()[index])

    def _change(self, method, select, *args):
        """
        Apply a class method that changes values, in place.

        Parameters
        ----------
        method : str
            The name of the class method.
        select : array-like, int, tuple, slice, None
            Where to apply it; None means everywhere.
        *args
            The method's arguments after the values.
        """
        array = self._require_array()
        # NOTE: None cannot be passed through as the index: numpy reads it as
        # np.newaxis and would add an axis rather than select everything.
        _select = Ellipsis if select is None else select
        array[_select] = getattr(type(self), method)(array[_select], *args)

    @sharedmethod
    def turn_on(self, flag, select=None):
        """
        Set bits, in place.

        Called on an instance, as here, it changes the instance's array and
        returns None.  Called on the class, ``ImageBitMask.turn_on(array,
        flag)`` returns new raw values; see :func:`BitMaskMeta.turn_on`.
        ``mask.SATURATED[select] = True`` is a shorter way to set one bit.

        Parameters
        ----------
        flag : str, list, :class:`BitSelector`
            The bits to set.  A selector may not have a "none of" part, and a
            retired bit cannot be set.
        select : array-like, int, tuple, slice, optional
            A boolean array or an index selecting where to set them.  If None,
            everywhere.
        """
        self._change("turn_on", select, flag)

    @sharedmethod
    def turn_off(self, flag, select=None):
        """
        Clear bits, in place.

        Called on an instance, as here, it changes the instance's array and
        returns None.  Called on the class, ``ImageBitMask.turn_off(array,
        flag)`` returns new raw values; see :func:`BitMaskMeta.turn_off`.

        Parameters
        ----------
        flag : str, list, :class:`BitSelector`
            The bits to clear.  A selector may not have a "none of" part.
            Retired bits can be cleared.
        select : array-like, int, tuple, slice, optional
            A boolean array or an index selecting where to clear them.  If
            None, everywhere.
        """
        self._change("turn_off", select, flag)

    @sharedmethod
    def toggle(self, flag, select=None):
        """
        Invert bits, in place.

        Called on an instance, as here, it changes the instance's array and
        returns None.  Called on the class, ``ImageBitMask.toggle(array,
        flag)`` returns new raw values; see :func:`BitMaskMeta.toggle`.

        Parameters
        ----------
        flag : str, list, :class:`BitSelector`
            The bits to invert.  A selector may not have a "none of" part,
            and a retired bit cannot be toggled.
        select : array-like, int, tuple, slice, optional
            A boolean array or an index selecting where to invert them.  If
            None, everywhere.
        """
        self._change("toggle", select, flag)

    @sharedmethod
    def consolidate(self, flag, consolidated_flag, select=None):
        """
        Set one bit wherever any of the selected bits is set, in place.

        Called on an instance, as here, it changes the instance's array and
        returns None.  Called on the class, ``ImageBitMask.consolidate(array,
        flag, consolidated_flag)`` returns new raw values; see
        :func:`BitMaskMeta.consolidate`.

        Parameters
        ----------
        flag : str, list, :class:`BitSelector`
            The bits to look for.
        consolidated_flag : str, list, :class:`BitSelector`
            The bit to set where any of them is found.
        select : array-like, int, tuple, slice, optional
            A boolean array or an index limiting where to look.  If None,
            everywhere.
        """
        self._change("consolidate", select, flag, consolidated_flag)

    @sharedmethod
    def unpack(self, flag=None):
        """
        Return one boolean array per bit.

        Called on an instance, as here, it unpacks the instance's array.
        Called on the class, ``ImageBitMask.unpack(array, flag=None)`` unpacks
        raw values; see :func:`BitMaskMeta.unpack`.

        Parameters
        ----------
        flag : str, list, :class:`BitSelector`, optional
            The bits to unpack.  If None, every bit except the retired ones.

        Returns
        -------
        tuple
            One boolean array per bit.
        """
        return type(self).unpack(self._require_array(), flag=flag)

    # ------------------------------------------------------------------
    # The instance's data
    # ------------------------------------------------------------------
    @property
    def array(self):
        """
        The integer values, or None if the instance has none yet.

        Setting it replaces the values, with the same checks as the
        constructor.  Values written into the array directly
        (``mask.array[...] = ...``) are not checked.
        """
        return self._array

    @array.setter
    def array(self, value):
        if value is None:
            self._array = None
            return
        if isinstance(value, BitMask):
            if type(value) is not type(self):
                raise BitMaskError(
                    f"A {type(value).__name__} mask cannot be the array of a "
                    f"{type(self).__name__}."
                )
            self._array = value._require_array()
            return
        values = value if isinstance(value, np.ndarray) else np.asarray(value)
        if values.dtype.kind not in "iu":
            raise BitMaskError(
                f"A mask array must have an integer type, not {values.dtype}."
            )
        self._array = values

    def _require_array(self):
        """
        Return the instance's array, which must exist.

        Returns
        -------
        :class:`numpy.ndarray`
            The values.

        Raises
        ------
        BitMaskError
            Raised if the instance has no array.
        """
        if self._array is None:
            raise BitMaskError(
                f"This {type(self).__name__} has no array yet.  Give one to the constructor, "
                f"{type(self).__name__}(array) or {type(self).__name__}(shape=...), or set "
                "mask.array."
            )
        return self._array

    def _set_bit(self, name, item, value):
        """
        Set one bit where a boolean value is True, and clear it elsewhere.

        Parameters
        ----------
        name : str
            The bit name.
        item : index
            Where to apply the value.
        value : bool, array-like
            True to set the bit and False to clear it, as a scalar or an array
            that broadcasts to ``mask.array[item]``.

        Raises
        ------
        BitMaskError
            Raised if the value is not boolean, or would set a retired bit.
        """
        array = self._require_array()
        flags = np.asarray(value)
        if flags.dtype != bool:
            raise BitMaskError(
                f"Assign True, False or a boolean array to a bit, not values of type "
                f"{flags.dtype}."
            )
        if type(self).is_retired(name) and flags.any():
            raise BitMaskError(f"{name} is retired, so it can be cleared but not set.")
        region = array[item]
        bit = type(self)._bit_value(name, array)
        array[item] = np.where(flags, region | bit, region & ~bit)

    @property
    def shape(self):
        """
        The shape of the array.
        """
        return self._require_array().shape

    @property
    def ndim(self):
        """
        The number of dimensions of the array.
        """
        return self._require_array().ndim

    @property
    def size(self):
        """
        The number of elements of the array.
        """
        return self._require_array().size

    @property
    def dtype(self):
        """
        The integer type of the array.
        """
        return self._require_array().dtype

    def __len__(self):
        return len(self._require_array())

    def __iter__(self):
        return (self[i] for i in range(len(self)))

    def __bool__(self):
        return bool(self._require_array())

    def __array__(self, dtype=None, copy=None):
        array = self._require_array()
        name = type(self).__name__
        if dtype is None:
            raise BitMaskError(
                f"This {name} has no conversion to an array without a type.  Use mask.array "
                "for the integer values, or mask.flagged() for the flagged elements as "
                "booleans."
            )
        _dtype = np.dtype(dtype)
        if _dtype == np.dtype(bool):
            if copy is False:
                raise ValueError(
                    "The booleans of a mask are computed, so they cannot be returned "
                    "without a copy."
                )
            return array != 0
        if _dtype.kind not in "iu":
            raise BitMaskError(
                f"A mask converts to booleans or to an integer type, not to {_dtype}."
            )
        if not np.can_cast(array.dtype, _dtype, casting="safe"):
            raise BitMaskError(
                f"Converting a {array.dtype} mask to {_dtype} could lose bits.  Use "
                "mask.array.astype() to convert it anyway."
            )
        return array.astype(_dtype, copy=copy is True)

    def __array_ufunc__(self, ufunc, method, *inputs, **kwargs):
        out = kwargs.get("out", ())
        if ufunc in (np.bitwise_or, np.bitwise_and, np.bitwise_xor, np.invert):
            return _bit_operation(ufunc, method, inputs, kwargs)
        if ufunc in (np.equal, np.not_equal):
            masks = _mask_operands(ufunc, inputs)
            if any(isinstance(x, (BitMask, BitPlane)) for x in out):
                raise BitMaskError(
                    f"The result of {ufunc.__name__} is boolean, which a mask cannot hold."
                )
            return getattr(ufunc, method)(
                *(mask._require_array() for mask in masks), **kwargs
            )
        if any(isinstance(x, (BitMask, BitPlane)) for x in out):
            raise BitMaskError(
                f"Only the bit operators (|, &, ^, ~) write into a mask, not "
                f"{ufunc.__name__}.  Operate on mask.array to change the values directly."
            )
        return getattr(ufunc, method)(*_plain_operands(inputs), **kwargs)

    def __array_function__(self, func, types, args, kwargs):
        return func(*_plain_operands(args), **_plain_operands(kwargs))

    def __getitem__(self, item):
        values = self._require_array()[item]
        if isinstance(values, np.ndarray):
            return type(self)(values)
        return values

    def __setitem__(self, item, value):
        array = self._require_array()
        if isinstance(value, BitMask):
            if type(value) is not type(self):
                raise BitMaskError(
                    f"A {type(value).__name__} mask cannot be assigned into a "
                    f"{type(self).__name__}."
                )
            array[item] = value._require_array()
            return
        values = np.asarray(value)
        if values.dtype == bool:
            raise BitMaskError(
                "A boolean value does not say which bit to set.  Set a bit by name, for "
                "example mask.SATURATED[region] = True."
            )
        if values.dtype.kind not in "iu":
            raise BitMaskError(
                f"Mask values must have an integer type, not {values.dtype}."
            )
        array[item] = values

    def any(self, *args, **kwargs):
        """
        Test whether any value is non-zero, as :meth:`numpy.ndarray.any` does
        for ``mask.array``.  ``mask.flagged().any()`` tests only the declared
        bits.
        """
        return self._require_array().any(*args, **kwargs)

    def all(self, *args, **kwargs):
        """
        Test whether every value is non-zero, as :meth:`numpy.ndarray.all`
        does for ``mask.array``.  ``mask.flagged().all()`` tests only the
        declared bits.
        """
        return self._require_array().all(*args, **kwargs)

    def sum(self, *args, **kwargs):
        """
        Sum the integer values, as :meth:`numpy.ndarray.sum` does for
        ``mask.array``.  ``mask.flagged().sum()`` counts the flagged elements.
        """
        return self._require_array().sum(*args, **kwargs)

    def copy(self):
        """
        Return an instance of the same class with a copy of the array.
        """
        return type(self)(None if self._array is None else self._array.copy())

    def identical(self, other):
        """
        Determine whether another mask has the same class and values.

        Unlike ``==``, which compares the values element by element, this
        compares whole masks and returns a single answer.

        Parameters
        ----------
        other : object
            The object to compare.

        Returns
        -------
        bool
            True if ``other`` is an instance of the same class with equal
            values, or both have no array.
        """
        if type(other) is not type(self):
            return False
        if self._array is None or other._array is None:
            return self._array is None and other._array is None
        return bool(np.array_equal(self._array, other._array))

    def __repr__(self):
        name = type(self).__name__
        if self._array is None:
            return f"{name}(no array)"
        counts = [
            f"{key}: {np.count_nonzero(plane)}"
            for key, plane in zip(
                self.all_keys(), type(self).unpack(self._array, flag=self.all_keys())
            )
            if np.any(plane)
        ]
        summary = "none" if len(counts) == 0 else ", ".join(counts)
        return (
            f"{name}(shape={self._array.shape}, dtype={self._array.dtype}; "
            f"{np.count_nonzero(self.flagged())} of {self._array.size} flagged; {summary})"
        )

    # ------------------------------------------------------------------
    # Output
    # ------------------------------------------------------------------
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
            Mapping of bit position to bit name, as recorded in the header.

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
