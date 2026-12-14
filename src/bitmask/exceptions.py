"""
Exceptions raised by ``bitmask``.

.. note::

    Adapted from ``dc3/pkg/exceptions.py`` in ``dc3``, itself adapted from
    ``pypeit/pkg/exceptions.py`` in `PypeIt <https://github.com/pypeit/PypeIt>`__
    (BSD 3-Clause); see ``licenses/README.md``.
"""

__all__ = ['BitMaskError', 'BitMaskCodingError', 'BitMaskWarning']


class BitMaskError(Exception):
    """
    Raised for invalid bitmask definitions or flag operations.

    This is also the base class of every exception the package raises.
    """
    pass


class BitMaskCodingError(BitMaskError):
    """
    Raised for a fault in how a mask class is written, not in how it is used.

    This marks a condition that no input value can produce, such as a
    :class:`~bitmask.BitMask` that declares too many bits or a
    :class:`~bitmask.BitMaskArray` that declares no bitmask.  A user seeing it
    has found a definition to fix, not a call to correct.
    """
    pass


class BitMaskWarning(UserWarning):
    """
    Issued when stored bit definitions may not mean what the class says.

    For example, :func:`~bitmask.BitMask.validate_header` issues it when a
    header's bit names and positions match the class but its fingerprint does
    not, which means a description changed while its name stayed the same.
    Turn it into an error with :func:`warnings.simplefilter` if that should
    never pass.
    """
    pass
