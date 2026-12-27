"""Shared device binding for Niimbot entities."""

from typing import Any, override

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import NiimbotCoordinator
from .niimprint import BLEData

_DEVICE_FIELDS = ("model", "hw_version", "sw_version", "serial_number")


def device_info(ble_data: BLEData) -> DeviceInfo:
    """Device registry info shared by every platform."""
    info = DeviceInfo(
        connections={(CONNECTION_BLUETOOTH, ble_data.address)},
        name=f"{ble_data.name} {ble_data.identifier}",
        manufacturer="Niimbot",
    )
    # Unknown values are left out so a printer that is off at (re)load never
    # blanks what the registry already learned from an earlier connection.
    for field in _DEVICE_FIELDS:
        if value := getattr(ble_data, field):
            setattr(info, field, value)
    return info


@callback
def async_sync_device_registry(
    hass: HomeAssistant, ble_data: BLEData, config_entry_id: str
) -> None:
    """Push newly learned model/firmware/serial into the device registry.

    The values only exist after the first successful connection, which may be
    long after the entities (and their DeviceInfo) were created. Empty values
    never overwrite known ones, and the registry is only touched on change.
    """
    registry = dr.async_get(hass)
    device = registry.async_get_device_by_connection(
        (CONNECTION_BLUETOOTH, ble_data.address), config_entry_id
    )
    if device is None:
        return
    changes = {
        field: value
        for field in _DEVICE_FIELDS
        if (value := getattr(ble_data, field)) and value != getattr(device, field)
    }
    if changes:
        registry.async_update_device(device.id, **changes)


class NiimbotBleEntity(CoordinatorEntity[NiimbotCoordinator]):
    """An entity of the printer, with its unique id and device info.

    Unique ids stay ``{name} {identifier}_{key}``, which existing entities
    already use.
    """

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: NiimbotCoordinator, ble_data: BLEData, key: str
    ) -> None:
        """Set unique id and device info. ``key`` is the unique-id suffix."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{ble_data.name} {ble_data.identifier}_{key}"
        self._attr_device_info = device_info(ble_data)


class NiimbotKeepLastKnown(NiimbotBleEntity):
    """Stay available on the last known value while the printer is unreachable.

    A battery printer is off most of the day, so a failed poll would otherwise
    make every entity unavailable although the value has not changed. Entities
    whose state can change while the printer is off (lid, paper, progress) must
    not use it.

    Entities that also inherit ``RestoreEntity`` (via ``RestoreSensor`` or
    directly) keep the value stored before a Home Assistant restart in
    ``_restored_value``. It is only a display fallback used while the live
    data has no value; it is never written to the device or ``ble_data``.
    """

    _restored_value: Any = None

    def _accept_restored(self, value: Any) -> bool:
        """Return True when a stored value may be shown until the printer is reached."""
        if value is None or value in (STATE_UNAVAILABLE, STATE_UNKNOWN, ""):
            return False
        return not self.coordinator.last_update_success

    @callback
    @override
    def _handle_coordinator_update(self) -> None:
        """Drop the restored value once the printer has been reached."""
        if self.coordinator.last_update_success:
            self._restored_value = None
        super()._handle_coordinator_update()

    def _has_known_value(self) -> bool:
        """Return True when the entity has a value to show."""
        raise NotImplementedError

    @property
    @override
    def available(self) -> bool:
        """Available with a known value, otherwise follow the coordinator."""
        return self._has_known_value() or super().available
