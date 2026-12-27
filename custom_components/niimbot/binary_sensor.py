"""Support for niimbot ble binary sensors."""

import dataclasses
from typing import override

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import NiimbotCoordinator
from .entity import NiimbotBleEntity
from .niimprint import BLEData, NiimbotDevice
from .types import NiimbotConfigEntry

# The coordinator does the updates.
PARALLEL_UPDATES = 0


@dataclasses.dataclass(frozen=True, kw_only=True)
class NiimbotBinarySensorEntityDescription(BinarySensorEntityDescription):
    """Binary sensor description with inversion flag."""

    inverted: bool = False


BINARY_SENSORS: list[NiimbotBinarySensorEntityDescription] = [
    NiimbotBinarySensorEntityDescription(
        key="closingstate",
        translation_key="cover",
        entity_category=EntityCategory.DIAGNOSTIC,
        # closingstate != 0 means open (label cover). Custom name — not a door.
    ),
    NiimbotBinarySensorEntityDescription(
        key="paperstate",
        translation_key="paper",
        entity_category=EntityCategory.DIAGNOSTIC,
        # Protocol (Advanced1/2): paperstate == 0 means inserted. Confirmed on B1
        # with stock loaded reporting Off when not inverted.
        inverted=True,
    ),
    NiimbotBinarySensorEntityDescription(
        key="rfidreadstate",
        translation_key="rfid",
        entity_category=EntityCategory.DIAGNOSTIC,
        # rfidreadstate != 0 means readable
    ),
    NiimbotBinarySensorEntityDescription(
        key="ribbonstate",
        translation_key="ribbon_paper",
        entity_category=EntityCategory.DIAGNOSTIC,
        # Protocol: ribbonstate == 0 means inserted
        inverted=True,
    ),
    NiimbotBinarySensorEntityDescription(
        key="ribbon_rfidreadstate",
        translation_key="ribbon_rfid",
        entity_category=EntityCategory.DIAGNOSTIC,
        # ribbon_rfidreadstate != 0 means readable
    ),
]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NiimbotConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Niimbot BLE binary sensors."""
    coordinator = entry.runtime_data.coordinator
    device = entry.runtime_data.device
    created_keys: set[str] = set()

    @callback
    def _add_reported_sensors() -> None:
        """Add the states this printer reports; some only show up while connected."""
        new = [
            description
            for description in BINARY_SENSORS
            if description.key not in created_keys
            and description.key in coordinator.data.sensors
        ]
        if new:
            created_keys.update(description.key for description in new)
            async_add_entities(
                NiimbotStateBinarySensor(coordinator, coordinator.data, description)
                for description in new
            )

    async_add_entities(
        [NiimbotConnectionBinarySensor(coordinator, coordinator.data, device)]
    )
    _add_reported_sensors()
    entry.async_on_unload(coordinator.async_add_listener(_add_reported_sensors))


class NiimbotStateBinarySensor(NiimbotBleEntity, BinarySensorEntity):
    """Binary sensor for printer state values (lid, paper, RFID)."""

    entity_description: NiimbotBinarySensorEntityDescription

    def __init__(
        self,
        coordinator: NiimbotCoordinator,
        ble_data: BLEData,
        description: NiimbotBinarySensorEntityDescription,
    ) -> None:
        """Bind the sensor to one state of the printer."""
        super().__init__(coordinator, ble_data, description.key)
        self.entity_description = description

    @property
    @override
    def is_on(self) -> bool | None:
        """Return the state the printer reported last."""
        value = self.coordinator.data.sensors.get(self.entity_description.key)
        if value is None:
            return None
        return (value != 0) is not self.entity_description.inverted


class NiimbotConnectionBinarySensor(NiimbotBleEntity, BinarySensorEntity):
    """Niimbot BLE connection binary sensor."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_translation_key = "connection"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: NiimbotCoordinator,
        ble_data: BLEData,
        device: NiimbotDevice,
    ) -> None:
        """Bind the sensor to the printer's Bluetooth connection."""
        super().__init__(coordinator, ble_data, "connection")
        self._device = device

    @override
    async def async_added_to_hass(self) -> None:
        """Register callback when entity is added."""
        await super().async_added_to_hass()
        self._device.callback_connection = self.async_write_ha_state

    @override
    async def async_will_remove_from_hass(self) -> None:
        """Unregister callback when entity is removed."""
        await super().async_will_remove_from_hass()
        self._device.callback_connection = None

    @property
    @override
    def available(self) -> bool:
        """Always available: ``off`` is the signal that the printer is offline."""
        return True

    @property
    @override
    def is_on(self) -> bool:
        """Return true if the device is connected."""
        return self._device.is_connected
