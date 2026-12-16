"""
Named bit flags for integer masks.
"""

from .bitmask import (
    Bit,
    BitMask,
    BitMaskCodingError,
    BitMaskError,
    BitMaskMeta,
    BitMaskWarning,
    BitPlane,
    BitSelector,
)
from .version import version

__version__ = version

__all__ = [
    "Bit",
    "BitMask",
    "BitMaskCodingError",
    "BitMaskError",
    "BitMaskMeta",
    "BitMaskWarning",
    "BitPlane",
    "BitSelector",
]
