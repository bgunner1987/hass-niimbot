"""Parser for Niimbot BLE advertisements."""

from .parser import EVENT_ROLL_CHANGED, BLEData, NiimbotDevice
from .printer import PrinterCommandUnsupported, PrinterError, PrinterTimeout

__version__ = "1.0.0"

__all__ = [
    "EVENT_ROLL_CHANGED",
    "BLEData",
    "NiimbotDevice",
    "PrinterCommandUnsupported",
    "PrinterError",
    "PrinterTimeout",
]
