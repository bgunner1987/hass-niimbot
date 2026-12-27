"""Resolve the printer Home Assistant can see right now.

The lookup is `blesession`'s, so a printer no radio can see fails the same
way it does in the other integrations: `Unreachable`, with a stage and a
sentence, instead of a message worded only here.
"""

from bleak.backends.device import BLEDevice
from blesession import Unreachable
from blesession.hass import ble_device_or_raise

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN


def require_ble_device(hass: HomeAssistant, address: str) -> BLEDevice:
    """Return the handle to connect with; HomeAssistantError when none is visible."""
    try:
        return ble_device_or_raise(hass, address)
    except Unreachable as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="printer_not_visible",
            translation_placeholders={"error": str(err)},
        ) from err
