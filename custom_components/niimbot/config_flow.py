"""Config flow for Niimbot BLE integration."""

import dataclasses
import logging
from typing import Any, override

from bleak.exc import BleakError
import probatio

from homeassistant.components.bluetooth import (
    BluetoothServiceInfo,
    BluetoothServiceInfoBleak,
    async_ble_device_from_address,
    async_discovered_service_info,
)
from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_ADDRESS, CONF_SCAN_INTERVAL
from homeassistant.core import callback
from homeassistant.helpers.selector import BooleanSelector

from .const import (
    CONF_ALLOW_AI_PRINTING,
    CONF_KEEP_CONNECTION,
    CONF_USE_CLOUD_LABEL_INFO,
    DEFAULT_ALLOW_AI_PRINTING,
    DEFAULT_KEEP_CONNECTION,
    DEFAULT_USE_CLOUD_LABEL_INFO,
    DOMAIN,
    NIIMBOT_SERVICE_UUID,
)
from .niimprint import NiimbotDevice, PrinterTimeout
from .types import NiimbotConfigEntry

_LOGGER = logging.getLogger(__name__)


OPTIONS_SCHEMA = {
    probatio.Required(
        CONF_KEEP_CONNECTION, default=DEFAULT_KEEP_CONNECTION
    ): BooleanSelector(),
    probatio.Required(
        CONF_USE_CLOUD_LABEL_INFO, default=DEFAULT_USE_CLOUD_LABEL_INFO
    ): BooleanSelector(),
}


# Only in the options flow: a new printer never lets an AI agent print.
AI_OPTIONS_SCHEMA = {
    probatio.Required(
        CONF_ALLOW_AI_PRINTING, default=DEFAULT_ALLOW_AI_PRINTING
    ): BooleanSelector(),
}


@dataclasses.dataclass
class Discovery:
    """A discovered bluetooth device."""

    name: str
    discovery_info: BluetoothServiceInfo


NIIMBOT_NAME_PREFIXES = (
    "A63",
    "B1-",
    "B1_",
    "B1 Pro",
    "B18",
    "B2-",
    "B2_",
    "B2 Pro",
    "B21",
    "B3S",
    "D11",
    "M2_",
    "N1-",
    "T2S",
    "NIIMBOT",
)


def _name_looks_like_niimbot(name: str | None, address: str | None = None) -> bool:
    """Check if the device name begins with a known Niimbot model prefix."""
    if not name or (address and name == address):
        return False
    upper = name.upper()
    return any(upper.startswith(prefix.upper()) for prefix in NIIMBOT_NAME_PREFIXES)


def _discovery_display_name(discovery_info: BluetoothServiceInfo) -> str:
    """Return a user-friendly display name for a discovered Bluetooth device."""
    name = discovery_info.name
    if not name or name == discovery_info.address:
        return f"Niimbot ({discovery_info.address})"
    return name


class NiimbotConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Niimbot BLE."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._discovered_device: Discovery | None = None
        self._discovered_devices: dict[str, Discovery] = {}

    @override
    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Handle the bluetooth discovery step."""
        _LOGGER.debug("Discovered a Niimbot Bluetooth advertisement")
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()

        name = _discovery_display_name(discovery_info)
        self.context["title_placeholders"] = {"name": name}
        self._discovered_device = Discovery(name, discovery_info)

        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm discovery and configure options."""
        assert self._discovered_device is not None
        discovery = self._discovered_device
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await self._async_test_printer(discovery.discovery_info.address)
            if not errors:
                return self.async_create_entry(title=discovery.name, data=user_input)

        return self.async_show_form(
            step_id="bluetooth_confirm",
            description_placeholders={"name": discovery.name},
            data_schema=self.add_suggested_values_to_schema(
                probatio.Schema(OPTIONS_SCHEMA), user_input
            ),
            errors=errors,
        )

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the user step to pick discovered device."""
        errors: dict[str, str] = {}
        if user_input is not None:
            address = user_input[CONF_ADDRESS]
            await self.async_set_unique_id(address, raise_on_progress=False)
            self._abort_if_unique_id_configured()
            errors = await self._async_test_printer(address)
            if not errors:
                discovery = self._discovered_devices[address]
                return self.async_create_entry(title=discovery.name, data=user_input)

        current_addresses = self._async_current_ids(include_ignore=False)
        for discovery_info in async_discovered_service_info(self.hass):
            address = discovery_info.address
            if address in current_addresses or address in self._discovered_devices:
                continue

            matched = (
                NIIMBOT_SERVICE_UUID in discovery_info.service_uuids
                or _name_looks_like_niimbot(discovery_info.name, address)
            )
            if matched:
                name = _discovery_display_name(discovery_info)
                self._discovered_devices[address] = Discovery(name, discovery_info)

        if not self._discovered_devices:
            return self.async_abort(reason="no_devices_found")

        titles = {
            address: f"{discovery.name} ({address})"
            for address, discovery in self._discovered_devices.items()
        }
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                probatio.Schema(
                    {probatio.Required(CONF_ADDRESS): probatio.In(titles)}
                    | OPTIONS_SCHEMA
                ),
                user_input,
            ),
            errors=errors,
        )

    async def _async_test_printer(self, address: str) -> dict[str, str]:
        """Connect to the printer once; return the form errors."""
        ble_device = async_ble_device_from_address(self.hass, address)
        if ble_device is None:
            return {"base": "not_visible"}
        try:
            await NiimbotDevice(address).test_connection(ble_device)
        except (BleakError, OSError, PrinterTimeout) as err:
            _LOGGER.debug("The printer cannot be connected (%s)", type(err).__name__)
            return {"base": "cannot_connect"}
        except Exception:
            _LOGGER.exception("Unexpected error while connecting to the printer")
            return {"base": "unknown"}
        return {}

    @staticmethod
    @callback
    @override
    def async_get_options_flow(
        config_entry: NiimbotConfigEntry,
    ) -> OptionsFlowWithReload:
        """Return the options flow."""
        return OptionsFlowHandler()


class OptionsFlowHandler(OptionsFlowWithReload):
    """Change the options; the entry is reloaded when they changed."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            # The polling interval is no longer offered, but one that an older
            # version stored in the options must survive saving the form.
            kept = {
                key: value
                for key, value in self.config_entry.options.items()
                if key == CONF_SCAN_INTERVAL
            }
            return self.async_create_entry(data=kept | user_input)

        # options가 비어있으면 data에서 가져옴. The AI opt-in is read from the
        # options only: a stray key in entry.data must not pre-tick it.
        data = {
            key: value
            for key, value in self.config_entry.data.items()
            if key != CONF_ALLOW_AI_PRINTING
        }
        suggested_values = {**data, **self.config_entry.options}

        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                probatio.Schema(OPTIONS_SCHEMA | AI_OPTIONS_SCHEMA), suggested_values
            ),
        )
