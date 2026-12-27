"""The optional online label lookup, from the poll to the sensor."""

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant

from custom_components.niimbot.cloud import LabelInfo
from custom_components.niimbot.const import CONF_USE_CLOUD_LABEL_INFO
from custom_components.niimbot.niimprint.printer import InfoEnum, RequestCodeEnum

from .conftest import setup_entry, state_of
from .simulated_printer import MODEL_B1, SimulatedPrinter, rfid_payload

INFO = LabelInfo(
    label_name="White 50x30",
    label_width_mm=50,
    label_height_mm=30,
    print_width_px=64,
    print_height_px=32,
    paper_type=1,
    preview_url=None,
)


@pytest.fixture
def tagged_roll(simulated_printer: SimulatedPrinter) -> SimulatedPrinter:
    simulated_printer.info[InfoEnum.DEVICETYPE] = MODEL_B1.to_bytes(2, "big")
    simulated_printer.rfid = rfid_payload("11" * 8, "8800", 200, 10)
    return simulated_printer


async def _setup(hass: HomeAssistant, fetch):
    with patch("custom_components.niimbot.cloud.LabelCloudLookup._fetch", fetch):
        entry = await setup_entry(hass, options={CONF_USE_CLOUD_LABEL_INFO: True})
        await hass.async_block_till_done(wait_background_tasks=True)
    return entry


async def test_a_found_label_is_shown_and_sizes_the_next_print(
    hass: HomeAssistant, tagged_roll: SimulatedPrinter
) -> None:
    fetch = AsyncMock(return_value=(INFO, True))
    entry = await _setup(hass, fetch)
    fetch.assert_awaited_once_with("8800")
    state = state_of(hass, entry, "sensor", "cloud_label_info")
    assert state.state == "White 50x30"
    assert state.attributes["source"] == "network"
    assert state.attributes["label_width_mm"] == 50
    assert "preview_url" not in state.attributes

    await entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done(wait_background_tasks=True)
    fetch.assert_awaited_once()

    await hass.services.async_call("niimbot", "print", {"payload": []}, blocking=True)
    size = tagged_roll.requested(RequestCodeEnum.SET_DIMENSION)[0]
    assert int.from_bytes(size[:2], "big") == 32
    assert int.from_bytes(size[2:4], "big") == 64


async def test_an_unknown_label(
    hass: HomeAssistant, tagged_roll: SimulatedPrinter
) -> None:
    entry = await _setup(hass, AsyncMock(return_value=(None, True)))
    assert state_of(hass, entry, "sensor", "cloud_label_info").state == "not_found"
    assert entry.runtime_data.device.cloud_label_attrs == {}


@pytest.mark.parametrize(
    "fetch",
    [
        AsyncMock(return_value=(None, False)),
        AsyncMock(side_effect=RuntimeError("bug")),
    ],
)
async def test_a_failed_lookup_is_retried_at_the_next_poll(
    hass: HomeAssistant, tagged_roll: SimulatedPrinter, fetch: AsyncMock
) -> None:
    entry = await _setup(hass, fetch)
    assert state_of(hass, entry, "sensor", "cloud_label_info").state == "error"
    assert entry.runtime_data.coordinator.last_update_success

    with patch(
        "custom_components.niimbot.cloud.LabelCloudLookup._fetch",
        AsyncMock(return_value=(INFO, True)),
    ):
        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done(wait_background_tasks=True)
    assert state_of(hass, entry, "sensor", "cloud_label_info").state == "White 50x30"


async def test_no_lookup_without_the_option(
    hass: HomeAssistant, tagged_roll: SimulatedPrinter
) -> None:
    with patch("custom_components.niimbot.cloud.async_get_clientsession") as session:
        entry = await setup_entry(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
    session.assert_not_called()
    assert entry.runtime_data.cloud_lookup is None
