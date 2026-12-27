"""What the actions answer when a call cannot be carried out."""

from typing import Any
from unittest.mock import patch

import pytest
from bleak.exc import BleakError
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant.common import MockConfigEntry

from custom_components.niimbot.const import DOMAIN
from custom_components.niimbot.niimprint import NiimbotDevice

from .conftest import ADDRESS, ADDRESS_2, device_of, setup_entry
from .simulated_printer import SimulatedPrinter

LABEL = {"payload": [], "width": 64, "height": 16}


async def act(hass: HomeAssistant, action: str, data: dict[str, Any], **kwargs) -> Any:
    return await hass.services.async_call(DOMAIN, action, data, blocking=True, **kwargs)


async def test_no_printer_loaded(
    hass: HomeAssistant, simulated_printer: SimulatedPrinter
) -> None:
    entry = await setup_entry(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    with pytest.raises(ServiceValidationError, match="No Niimbot printer is set up"):
        await act(hass, "print", LABEL)


async def test_target_without_a_printer(
    hass: HomeAssistant, simulated_printer: SimulatedPrinter
) -> None:
    await setup_entry(hass)
    other = MockConfigEntry(domain="other")
    other.add_to_hass(hass)
    lamp = dr.async_get(hass).async_get_or_create(
        config_entry_id=other.entry_id, identifiers={("other", "lamp")}
    )
    with pytest.raises(ServiceValidationError, match="No loaded Niimbot printer"):
        await act(hass, "print", LABEL | {"device_id": lamp.id})
    assert simulated_printer.connects == 1


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"copies": "two"}, "copies must be a whole number, got two"),
        ({"density": "dark"}, "density must be a whole number, got dark"),
        ({"label_type": None}, None),
        ({"label_type": "gap"}, "label_type must be a whole number, got gap"),
        ({"label_type": 99}, "Label type 99 is not supported"),
        ({"density": 20}, "The density is not supported"),
        (
            {"payload": [{"type": "rectangle", "x_start": "a"}]},
            "Failed to create image",
        ),
        ({"width": "wide"}, "Failed to create image"),
    ],
)
async def test_invalid_values_are_refused_before_connecting(
    hass: HomeAssistant,
    simulated_printer: SimulatedPrinter,
    data: dict[str, Any],
    message: str | None,
) -> None:
    await setup_entry(hass)
    if message is None:  # an empty optional field is the same as leaving it out
        await act(hass, "print", LABEL | data)
        assert simulated_printer.connects == 2
        return
    with pytest.raises(ServiceValidationError, match=message):
        await act(hass, "print", LABEL | data)
    assert simulated_printer.connects == 1


@pytest.mark.parametrize("error", [BleakError("gone"), TimeoutError(), ValueError("x")])
async def test_one_printer_failing_does_not_stop_the_others(
    hass: HomeAssistant, simulated_printer: SimulatedPrinter, error: Exception
) -> None:
    """A Bluetooth error used to escape and leave the remaining printers unprinted."""
    first = await setup_entry(hass)
    second = await setup_entry(hass, address=ADDRESS_2)
    targets = {
        "device_id": [
            device_of(hass, ADDRESS, entry_id=first.entry_id).id,
            device_of(hass, ADDRESS_2, entry_id=second.entry_id).id,
        ]
    }
    printed: list[str] = []

    async def print_image(self, ble_device, image, **kwargs):
        if self.address == ADDRESS:
            raise error
        printed.append(self.address)
        return {"status": "ok"}

    with patch.object(NiimbotDevice, "print_image", print_image):
        response = await act(hass, "print", LABEL | targets, return_response=True)
        reason = str(error) or type(error).__name__
        assert response[ADDRESS] == {"error": f"Failed to print: {reason}"}
        assert response[ADDRESS_2]["status"] == "ok"
        with pytest.raises(HomeAssistantError, match=f"{ADDRESS}: Failed to print"):
            await act(hass, "print", LABEL | targets)
    assert printed == [ADDRESS_2, ADDRESS_2]


async def test_refresh_info(
    hass: HomeAssistant, simulated_printer: SimulatedPrinter
) -> None:
    await setup_entry(hass)
    response = await act(hass, "refresh_info", {}, return_response=True)
    assert response == {
        "density": 3,
        "printspeed": 2,
        "labeltype": 1,
        "autoshutdowntime": 2,
        "battery_bucket": 2,
    }
    simulated_printer.fail_connect = BleakError("no slot")
    with pytest.raises(HomeAssistantError, match="Failed to refresh printer info"):
        await act(hass, "refresh_info", {})
