"""Select entities for Niimbot printer settings."""

from typing import override

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .ble import require_ble_device
from .const import DOMAIN
from .coordinator import NiimbotCoordinator
from .entity import NiimbotKeepLastKnown
from .niimprint import BLEData, NiimbotDevice
from .niimprint.model import (
    AUTO_SHUTDOWN_OPTIONS,
    auto_shutdown_index,
    auto_shutdown_option,
)
from .types import NiimbotConfigEntry

# One Bluetooth connection per printer: one action at a time.
PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NiimbotConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Niimbot select entities."""
    coordinator = entry.runtime_data.coordinator
    device = entry.runtime_data.device
    async_add_entities(
        [NiimbotAutoShutdownSelect(coordinator, coordinator.data, device)]
    )


class NiimbotAutoShutdownSelect(NiimbotKeepLastKnown, SelectEntity, RestoreEntity):
    """Select for printer auto-shutdown time."""

    _attr_translation_key = "auto_shutdown"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = list(AUTO_SHUTDOWN_OPTIONS.values())
    _restored_value: str | None

    def __init__(
        self,
        coordinator: NiimbotCoordinator,
        ble_data: BLEData,
        device: NiimbotDevice,
    ) -> None:
        """Bind the select to its printer."""
        super().__init__(coordinator, ble_data, "auto_shutdown")
        self._device = device

    @override
    def _has_known_value(self) -> bool:
        return self.current_option is not None

    @override
    async def async_added_to_hass(self) -> None:
        """Load the last stored option for use until the printer reports one."""
        await super().async_added_to_hass()
        state = await self.async_get_last_state()
        option = state.state if state else None
        if option in self._attr_options and self._accept_restored(option):
            self._restored_value = option

    @property
    @override
    def current_option(self) -> str | None:
        """Return the option the printer reported, else the restored one."""
        live = auto_shutdown_option(self._device.ble_data.autoshutdowntime)
        return self._restored_value if live is None else live

    @override
    async def async_select_option(self, option: str) -> None:
        """Write the auto-shutdown time to the printer."""
        # Home Assistant only passes one of `options`.
        index = auto_shutdown_index(option)
        assert index is not None
        ble_device = require_ble_device(self.hass, self._device.address)
        try:
            data = await self._device.set_auto_shutdown(ble_device, index)
        except Exception as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="set_auto_shutdown_failed",
                translation_placeholders={"error": str(err) or type(err).__name__},
            ) from err
        self.coordinator.async_set_updated_data(data)
