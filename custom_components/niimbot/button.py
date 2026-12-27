"""Button entities for Niimbot printer actions."""

from typing import override

from bleak.backends.device import BLEDevice

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .ble import require_ble_device
from .const import DOMAIN
from .coordinator import NiimbotCoordinator
from .entity import NiimbotBleEntity
from .niimprint import BLEData, NiimbotDevice, PrinterCommandUnsupported
from .types import NiimbotConfigEntry

# One Bluetooth connection per printer: one action at a time.
PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NiimbotConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Niimbot button entities."""
    coordinator = entry.runtime_data.coordinator
    device = entry.runtime_data.device
    created: set[type[NiimbotBaseButton]] = set()

    @callback
    def _add_supported_buttons() -> None:
        """Add the buttons of this model, which is known after the first connection."""
        supported: dict[type[NiimbotBaseButton], bool] = {
            NiimbotPrinterResetButton: True,
            NiimbotPrintTestPageButton: device.supports_print_test_page(),
            # B1-class ACKs 0x8E but feeds ~15 cm; hide there. Other models:
            # paper calibration.
            NiimbotCalibrateLabelPositionButton: (
                device.supports_label_position_calibration()
            ),
            # 0x59 is separate from vendor isSupportCalibration; B1 NAKs it
            # despite the flag.
            NiimbotCalibrateHeightButton: device.supports_height_calibration(),
        }
        new = [cls for cls, is_supported in supported.items() if is_supported]
        if missing := [cls for cls in new if cls not in created]:
            created.update(missing)
            async_add_entities(
                cls(coordinator, coordinator.data, device) for cls in missing
            )

    _add_supported_buttons()
    entry.async_on_unload(coordinator.async_add_listener(_add_supported_buttons))


class NiimbotBaseButton(NiimbotBleEntity, ButtonEntity):
    """Base class for Niimbot button entities."""

    _key: str

    def __init__(
        self,
        coordinator: NiimbotCoordinator,
        ble_data: BLEData,
        device: NiimbotDevice,
    ) -> None:
        """Bind the button to its printer."""
        super().__init__(coordinator, ble_data, self._key)
        self._device = device
        self._attr_translation_key = self._key

    async def _async_run(self, ble_device: BLEDevice) -> bool:
        """Run the action on the printer; False when the printer rejects it."""
        raise NotImplementedError

    @override
    async def async_press(self) -> None:
        """Connect to the printer and run the action."""
        ble_device = require_ble_device(self.hass, self._device.address)
        try:
            accepted = await self._async_run(ble_device)
        except PrinterCommandUnsupported as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="action_not_supported"
            ) from err
        except Exception as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="action_failed",
                translation_placeholders={"error": str(err) or type(err).__name__},
            ) from err
        if not accepted:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="action_rejected"
            )


class NiimbotCalibrateLabelPositionButton(NiimbotBaseButton):
    """Button to run paper/gap sensor calibration (may feed several labels)."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False
    _key = "calibrate_label_position"

    @override
    async def _async_run(self, ble_device: BLEDevice) -> bool:
        return await self._device.calibrate_label_position(ble_device)


class NiimbotCalibrateHeightButton(NiimbotBaseButton):
    """Button to calibrate roll feed height."""

    _key = "calibrate_roll_feed"

    @override
    async def _async_run(self, ble_device: BLEDevice) -> bool:
        return await self._device.calibrate_height(ble_device)


class NiimbotPrinterResetButton(NiimbotBaseButton):
    """Button to reset printer settings."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = False
    _key = "reset_printer_settings"

    @override
    async def _async_run(self, ble_device: BLEDevice) -> bool:
        return await self._device.printer_reset(ble_device)


class NiimbotPrintTestPageButton(NiimbotBaseButton):
    """Button to print a test page."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False
    _key = "print_test_page"

    @override
    async def _async_run(self, ble_device: BLEDevice) -> bool:
        return await self._device.print_test_page(ble_device)
