"""Support for niimbot ble sensors."""

from datetime import datetime, timedelta
from typing import Any, override

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfTime,
)
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.typing import StateType

from .coordinator import NiimbotCoordinator
from .entity import NiimbotBleEntity, NiimbotKeepLastKnown
from .niimprint import BLEData, NiimbotDevice
from .types import NiimbotConfigEntry

# The coordinator does the updates.
PARALLEL_UPDATES = 0

SENSORS_MAPPING_TEMPLATE: dict[str, SensorEntityDescription] = {
    "battery": SensorEntityDescription(
        key="battery",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    "last_error": SensorEntityDescription(
        key="last_error",
        translation_key="last_error",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    "density": SensorEntityDescription(
        key="density",
        translation_key="density",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    "printspeed": SensorEntityDescription(
        key="printspeed",
        translation_key="printspeed",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    "labeltype": SensorEntityDescription(
        key="labeltype",
        translation_key="labeltype",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    "protocol_version": SensorEntityDescription(
        key="protocol_version",
        translation_key="protocol_version",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    "colour_support": SensorEntityDescription(
        key="colour_support",
        translation_key="colour_support",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    "print_area": SensorEntityDescription(
        key="print_area",
        translation_key="print_area",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
}

RFID_SENSOR_DESCRIPTIONS: dict[str, SensorEntityDescription] = {
    "labels_remaining": SensorEntityDescription(
        key="labels_remaining",
        translation_key="labels_remaining",
        state_class=SensorStateClass.MEASUREMENT,
    ),
    "labels_used": SensorEntityDescription(
        key="labels_used",
        translation_key="labels_used",
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    "labels_total": SensorEntityDescription(
        key="labels_total",
        translation_key="labels_total",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    "consumable_usage": SensorEntityDescription(
        key="consumable_usage",
        translation_key="consumable_usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    "label_sku": SensorEntityDescription(
        key="label_sku",
        translation_key="label_sku",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    "consumable_type": SensorEntityDescription(
        key="consumable_type",
        translation_key="consumable_type",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    "tag_uuid": SensorEntityDescription(
        key="tag_uuid",
        translation_key="tag_uuid",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
}

RIBBON_RFID_SENSOR_DESCRIPTIONS: dict[str, SensorEntityDescription] = {
    "ribbon_remaining": SensorEntityDescription(
        key="ribbon_remaining",
        translation_key="ribbon_remaining",
        state_class=SensorStateClass.MEASUREMENT,
    ),
    "ribbon_used": SensorEntityDescription(
        key="ribbon_used",
        translation_key="ribbon_used",
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    "ribbon_total": SensorEntityDescription(
        key="ribbon_total",
        translation_key="ribbon_total",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    "ribbon_usage": SensorEntityDescription(
        key="ribbon_usage",
        translation_key="ribbon_usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    "ribbon_sku": SensorEntityDescription(
        key="ribbon_sku",
        translation_key="ribbon_sku",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    "ribbon_type": SensorEntityDescription(
        key="ribbon_type",
        translation_key="ribbon_type",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    "ribbon_tag_uuid": SensorEntityDescription(
        key="ribbon_tag_uuid",
        translation_key="ribbon_tag_uuid",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
}

ADVANCED2_SENSOR_DESCRIPTIONS: dict[str, SensorEntityDescription] = {
    "printhead_temperature": SensorEntityDescription(
        key="printhead_temperature",
        translation_key="printhead_temperature",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    "wifi_rssi": SensorEntityDescription(
        key="wifi_rssi",
        translation_key="wifi_rssi",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    "voltage_state": SensorEntityDescription(
        key="voltage_state",
        translation_key="voltage_state",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    "lighting_error": SensorEntityDescription(
        key="lighting_error",
        translation_key="lighting_error",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
}

CLOUD_LABEL_INFO_DESCRIPTION = SensorEntityDescription(
    key="cloud_label_info",
    translation_key="cloud_label_info",
    icon="mdi:cloud-search-outline",
    entity_category=EntityCategory.DIAGNOSTIC,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NiimbotConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Niimbot BLE sensors."""
    coordinator = entry.runtime_data.coordinator
    device = entry.runtime_data.device
    data = coordinator.data

    # Core sensors from known keys (not only first-refresh data).
    entities: list[SensorEntity] = []
    for key, description in SENSORS_MAPPING_TEMPLATE.items():
        if key == "last_error":
            entities.append(
                NiimbotLastErrorSensor(coordinator, data, description, device)
            )
        elif key == "battery":
            entities.append(
                NiimbotBatterySensor(coordinator, data, description, device)
            )
        else:
            entities.append(NiimbotSensor(coordinator, data, description))
    entities.extend(
        (
            NiimbotPrintDurationSensor(coordinator, data, device),
            NiimbotPrintProgressSensor(coordinator, data, device),
            NiimbotLastFailureSensor(coordinator, data, device),
            NiimbotErrorCountSensor(coordinator, data, device),
        )
    )
    if entry.runtime_data.cloud_lookup is not None:
        entities.append(
            NiimbotCloudLabelInfoSensor(
                coordinator, data, CLOUD_LABEL_INFO_DESCRIPTION, device
            )
        )
    async_add_entities(entities)

    created_keys: set[str] = set()

    @callback
    def _add_model_sensors() -> None:
        """Add what this model reports, which is known after the first connection."""
        new: list[SensorEntity] = []
        if device.supports_label_rfid():
            new.extend(
                NiimbotRfidSensor(coordinator, coordinator.data, description, device)
                for key, description in RFID_SENSOR_DESCRIPTIONS.items()
                if key not in created_keys
            )
            created_keys.update(RFID_SENSOR_DESCRIPTIONS)
        if device.supports_ribbon_rfid():
            new.extend(
                NiimbotRibbonRfidSensor(
                    coordinator, coordinator.data, description, device
                )
                for key, description in RIBBON_RFID_SENSOR_DESCRIPTIONS.items()
                if key not in created_keys
            )
            created_keys.update(RIBBON_RFID_SENSOR_DESCRIPTIONS)
        for key, description in ADVANCED2_SENSOR_DESCRIPTIONS.items():
            if key not in created_keys and key in coordinator.data.sensors:
                new.append(
                    NiimbotLiveSensor(coordinator, coordinator.data, description)
                )
                created_keys.add(key)
        if new:
            async_add_entities(new)

    _add_model_sensors()
    entry.async_on_unload(coordinator.async_add_listener(_add_model_sensors))


class NiimbotSensor(NiimbotKeepLastKnown, RestoreSensor):
    """Niimbot BLE sensors for the device.

    Keeps its last known value (stays available) while the printer is
    unreachable. Subclasses with live state override ``_has_known_value``.
    """

    # Restore the value stored before a restart. Subclasses whose value is
    # tied to attributes that are not restored turn this off.
    _restore_value = True

    def __init__(
        self,
        coordinator: NiimbotCoordinator,
        ble_data: BLEData,
        entity_description: SensorEntityDescription,
    ) -> None:
        """Bind the sensor to one value of the printer."""
        super().__init__(coordinator, ble_data, entity_description.key)
        self.entity_description = entity_description

    @override
    def _has_known_value(self) -> bool:
        return self.native_value is not None

    @override
    async def async_added_to_hass(self) -> None:
        """Load the last stored value for use until the printer reports one."""
        await super().async_added_to_hass()
        if not self._restore_value:
            return
        if (data := await self.async_get_last_sensor_data()) is None:
            return
        if self._accept_restored(data.native_value):
            self._restored_value = data.native_value

    def _live_value(self) -> StateType:
        """Return the value reported by the printer, if any."""
        return self.coordinator.data.sensors.get(self.entity_description.key)

    @property
    @override
    def native_value(self) -> StateType:
        """Return the live value, else the one restored after a restart."""
        value = self._live_value()
        return self._restored_value if value is None else value


class NiimbotLiveSensor(NiimbotSensor):
    """Sensor for state that can change while the printer is off.

    Follows the coordinator: unavailable when the last poll failed. Never
    restored, an old value would be wrong.
    """

    _restore_value = False

    @override
    def _has_known_value(self) -> bool:
        return False


class NiimbotDeviceSensor(NiimbotSensor):
    """Sensor that also reads the device itself, for its attributes or its value."""

    def __init__(
        self,
        coordinator: NiimbotCoordinator,
        ble_data: BLEData,
        entity_description: SensorEntityDescription,
        device: NiimbotDevice,
    ) -> None:
        """Bind the sensor to one value of the printer."""
        super().__init__(coordinator, ble_data, entity_description)
        self._device = device


class NiimbotBatterySensor(NiimbotDeviceSensor):
    """Battery sensor with optional charge-bucket attribute."""

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the 0-4 charge level the percentage is derived from."""
        bucket = self.coordinator.data.sensors.get("battery_bucket")
        if bucket is None:
            bucket = self._device.info_battery_bucket
        return None if bucket is None else {"charge_bucket": bucket}


class NiimbotLastErrorSensor(NiimbotDeviceSensor):
    """Diagnostic sensor for the last printer error code."""

    @override
    async def async_added_to_hass(self) -> None:
        """Update as soon as an error is recorded."""
        await super().async_added_to_hass()
        self._device.callback_error = self.async_write_ha_state

    @override
    async def async_will_remove_from_hass(self) -> None:
        """Stop listening for errors."""
        await super().async_will_remove_from_hass()
        self._device.callback_error = None

    @override
    def _live_value(self) -> StateType:
        return self._device.last_error or super()._live_value()

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Printer error code plus the BLE session that produced it.

        The session breakdown (failed stage, radio, per-stage timings,
        likely_cause) is kept until the next print error, so a later status
        poll does not replace it.
        """
        attrs: dict[str, Any] = {}
        if self._device.last_error_time is not None:
            attrs["timestamp"] = self._device.last_error_time
        if self._device.last_error_report:
            attrs.update(self._device.last_error_report)
        return attrs or None


class NiimbotRfidSensor(NiimbotDeviceSensor):
    """RFID consumable sensor with optional attributes on remaining labels."""

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the tag details, or the catalogue entry on the SKU sensor."""
        attrs: dict[str, Any] = {}
        if self.entity_description.key == "labels_remaining":
            attrs = self._device.rfid_attrs
        elif self.entity_description.key == "label_sku":
            attrs = self._device.cloud_label_attrs
        return dict(attrs) or None


class NiimbotCloudLabelInfoSensor(NiimbotDeviceSensor):
    """Cloud catalogue lookup result (status + request time).

    Not restored: the value is meaningless without its attributes (status,
    request time) and it is only produced right after a label read.
    """

    _restore_value = False

    @property
    @override
    def native_value(self) -> StateType:
        """Return the label's name, else the status of the lookup."""
        state = self._device.cloud_lookup_state
        if not state:
            return None
        status: str | None = state.get("status")
        if status == "found":
            return state.get("label_name") or "found"
        return status

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return everything known about the lookup."""
        state = self._device.cloud_lookup_state
        if not state:
            return None
        return {key: value for key, value in state.items() if value is not None}


class NiimbotRibbonRfidSensor(NiimbotDeviceSensor):
    """Ribbon RFID sensor with optional attributes on remaining length."""

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the tag details on the remaining-length sensor."""
        if self.entity_description.key != "ribbon_remaining":
            return None
        return dict(self._device.ribbon_rfid_attrs) or None


class NiimbotPrintDurationSensor(NiimbotKeepLastKnown, SensorEntity):
    """Niimbot print duration sensor."""

    _attr_translation_key = "print_duration"
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: NiimbotCoordinator,
        ble_data: BLEData,
        device: NiimbotDevice,
    ) -> None:
        """Initialize the print duration sensor."""
        super().__init__(coordinator, ble_data, "print_duration")
        self._device = device
        self._unsub_timer: CALLBACK_TYPE | None = None

    @override
    async def async_added_to_hass(self) -> None:
        """Register callback when entity is added."""
        await super().async_added_to_hass()
        self._device.callback_printing = self._handle_printing_update

    @override
    async def async_will_remove_from_hass(self) -> None:
        """Unregister callback when entity is removed."""
        await super().async_will_remove_from_hass()
        self._device.callback_printing = None
        self._stop_timer()

    def _start_timer(self) -> None:
        """Start the timer for real-time updates."""
        if self._unsub_timer is None:
            self._unsub_timer = async_track_time_interval(
                self.hass,
                self._update_elapsed_time,
                timedelta(seconds=1),
            )

    def _stop_timer(self) -> None:
        """Stop the timer."""
        if self._unsub_timer is not None:
            self._unsub_timer()
            self._unsub_timer = None

    @callback
    def _update_elapsed_time(self, now: datetime) -> None:
        """Update elapsed time every second."""
        self.async_write_ha_state()

    @callback
    def _handle_printing_update(self) -> None:
        """Handle printing state update."""
        if self._device.is_printing:
            self._start_timer()
        else:
            self._stop_timer()
        self.async_write_ha_state()

    @override
    def _has_known_value(self) -> bool:
        # The last job's report lives in memory, not on the printer.
        return True

    @property
    @override
    def native_value(self) -> float:
        """Return the print duration in seconds."""
        return round(self._device.print_duration, 1)

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Elapsed time, plus the last print's BLE session breakdown.

        The breakdown (outcome, radio, per-stage timings such as connect_s /
        transfer_s / finish_s, and likely_cause on failure) is omitted while a
        job is running so the ticking state is not paired with the previous job.
        """
        duration = self._device.print_duration
        minutes = int(duration // 60)
        seconds = int(duration % 60)
        attrs: dict[str, Any] = {
            "formatted": f"{minutes:02d}:{seconds:01d}",
            "is_printing": self._device.is_printing,
        }
        report = self._device.reports.of("print")
        if not self._device.is_printing and report:
            attrs.update(report)
        return attrs


class NiimbotPrintProgressSensor(NiimbotBleEntity, SensorEntity):
    """Live print progress percentage from GET_PRINT_STATUS polls."""

    _attr_translation_key = "print_progress"
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: NiimbotCoordinator,
        ble_data: BLEData,
        device: NiimbotDevice,
    ) -> None:
        """Bind the sensor to the printer's current job."""
        super().__init__(coordinator, ble_data, "print_progress")
        self._device = device

    @override
    async def async_added_to_hass(self) -> None:
        """Update on every progress report of the printer."""
        await super().async_added_to_hass()
        self._device.callback_progress = self.async_write_ha_state

    @override
    async def async_will_remove_from_hass(self) -> None:
        """Stop listening for progress."""
        await super().async_will_remove_from_hass()
        self._device.callback_progress = None

    @property
    @override
    def native_value(self) -> float:
        """Return the progress of the current or last job."""
        return round(self._device.print_progress, 1)

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the page and its print and feed progress."""
        return {
            "page": self._device.print_page,
            "page_print_progress": self._device.print_page_print_progress,
            "page_feed_progress": self._device.print_page_feed_progress,
            "is_printing": self._device.is_printing,
        }


class NiimbotSessionSensor(NiimbotKeepLastKnown, SensorEntity):
    """Sensor that follows the reports of the Bluetooth sessions."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _key: str

    def __init__(
        self,
        coordinator: NiimbotCoordinator,
        ble_data: BLEData,
        device: NiimbotDevice,
    ) -> None:
        """Bind the sensor to the printer's session reports."""
        super().__init__(coordinator, ble_data, self._key)
        self._device = device
        self._attr_translation_key = self._key

    @override
    async def async_added_to_hass(self) -> None:
        """Update after every reported session."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self._device.reports.add_listener(self.async_write_ha_state)
        )

    @override
    def _has_known_value(self) -> bool:
        # Session reports live in memory, not on the printer.
        return True


class NiimbotLastFailureSensor(NiimbotSessionSensor):
    """When a BLE session last failed, with that session's breakdown.

    The attributes are the same keys as Print Duration's report, kept until
    the next failure so a later success does not erase them. A status poll
    that never connects is left out: the printer is often asleep, and counting
    it would replace the last real failure on every scan.
    """

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _key = "last_failure"

    @property
    @override
    def native_value(self) -> datetime | None:
        """Return the time of the last failed session."""
        return self._device.reports.last_failure_at

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """The breakdown of the session that failed at this time.

        ``reports.last_failure`` is kept until the next counted failure. A
        later successful print replaces ``reports.of("print")`` only.
        """
        return self._device.reports.last_failure


class NiimbotErrorCountSensor(NiimbotSessionSensor):
    """How many BLE sessions have failed since this entry was loaded.

    The count starts over on every reload, so it is not a long-term statistic.
    A status poll that fails before the link is up is not counted. A print
    failure, or a poll that connected and then failed, is.
    """

    _key = "error_count"

    @property
    @override
    def native_value(self) -> int:
        """Return the number of failed sessions."""
        return self._device.reports.failures
