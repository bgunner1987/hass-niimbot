"""Switch entities for Niimbot printer settings."""

from typing import Any, override

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_OFF, STATE_ON, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .ble import require_ble_device
from .const import DOMAIN
from .coordinator import NiimbotCoordinator
from .entity import NiimbotKeepLastKnown
from .niimprint import BLEData, NiimbotDevice
from .types import NiimbotConfigEntry

# One Bluetooth connection per printer: one action at a time.
PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NiimbotConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Niimbot switch entities."""
    coordinator = entry.runtime_data.coordinator
    device = entry.runtime_data.device
    async_add_entities(
        [NiimbotConnectionSoundSwitch(coordinator, coordinator.data, device)]
    )


class NiimbotConnectionSoundSwitch(NiimbotKeepLastKnown, SwitchEntity, RestoreEntity):
    """Switch for Bluetooth connection beep."""

    _attr_translation_key = "connection_sound"
    _attr_entity_category = EntityCategory.CONFIG
    _restored_value: bool | None

    def __init__(
        self,
        coordinator: NiimbotCoordinator,
        ble_data: BLEData,
        device: NiimbotDevice,
    ) -> None:
        """Bind the switch to its printer."""
        super().__init__(coordinator, ble_data, "connection_sound")
        self._device = device

    @override
    def _has_known_value(self) -> bool:
        return (
            self._restored_value is not None
            or self.coordinator.data.sensors.get("connection_sound") is not None
        )

    @override
    async def async_added_to_hass(self) -> None:
        """Load the last stored state for use until the printer reports one."""
        await super().async_added_to_hass()
        state = await self.async_get_last_state()
        value = state.state if state else None
        if value in (STATE_ON, STATE_OFF) and self._accept_restored(value):
            self._restored_value = value == STATE_ON

    @property
    @override
    def is_on(self) -> bool:
        """Return whether the printer beeps when a device connects."""
        # Until the printer reports it, the sensors hold only the configured
        # seed, so a restored value takes precedence over it.
        if self._restored_value is not None:
            return self._restored_value
        value = self.coordinator.data.sensors.get("connection_sound")
        if value is None:
            return bool(self._device.connection_sound)
        return bool(value)

    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the connection sound on."""
        await self._set_sound(True)

    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the connection sound off."""
        await self._set_sound(False)

    async def _set_sound(self, on: bool) -> None:
        ble_device = require_ble_device(self.hass, self._device.address)
        try:
            data = await self._device.set_connection_sound(ble_device, on)
        except Exception as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="set_connection_sound_failed",
                translation_placeholders={"error": str(err) or type(err).__name__},
            ) from err
        self.coordinator.async_set_updated_data(data)
