"""
Named bit flags for integer masks.
"""

from .bitmask import (
    RETIRED_BIT_PREFIX,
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
    "RETIRED_BIT_PREFIX",
    "BitMask",
    "BitMaskCodingError",
    "BitMaskError",
    "BitMaskMeta",
    "BitMaskWarning",
    "BitPlane",
    "BitSelector",
]
