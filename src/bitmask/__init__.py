"""
Named bit flags for integer masks.
"""

from .bitmask import (
    BitDef,
    BitMask,
    BitMaskCodingError,
    BitMaskError,
    BitMaskMeta,
    BitMaskWarning,
    BitPlane,
    BitSelector,
    mask_or,
)
from .version import version

__version__ = version

__all__ = [
    "BitDef",
    "BitMask",
    "BitMaskCodingError",
    "BitMaskError",
    "BitMaskMeta",
    "BitMaskWarning",
    "BitPlane",
    "BitSelector",
    "mask_or",
]
