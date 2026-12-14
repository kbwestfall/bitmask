"""
Named bit flags for integer masks.
"""

from .version import version
from .bitmask import RETIRED_BIT_PREFIX, BitMask, BitMaskArray
from .exceptions import BitMaskError, BitMaskCodingError, BitMaskWarning

__version__ = version

__all__ = [
    'BitMask', 'BitMaskArray', 'RETIRED_BIT_PREFIX', 'BitMaskError', 'BitMaskCodingError',
    'BitMaskWarning'
]
