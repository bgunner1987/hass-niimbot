"""Diagnostics hold what helps with a problem and nothing that identifies."""

import json

from bleak.exc import BleakError
from homeassistant.core import HomeAssistant

from custom_components.niimbot.diagnostics import async_get_config_entry_diagnostics
from custom_components.niimbot.niimprint.printer import InfoEnum

from .conftest import ADDRESS, setup_entry
from .simulated_printer import MODEL_B1, SimulatedPrinter, rfid_payload


async def test_diagnostics_are_redacted(
    hass: HomeAssistant, simulated_printer: SimulatedPrinter
) -> None:
    simulated_printer.info[InfoEnum.DEVICETYPE] = MODEL_B1.to_bytes(2, "big")
    simulated_printer.rfid = rfid_payload("11" * 8, "6972842748577", 200, 10)
    entry = await setup_entry(hass, data={"address": ADDRESS, "keep_connection": False})
    device = entry.runtime_data.device
    device.reports.record(
        {
            "operation": "print",
            "success": False,
            "error": f"cannot connect to {ADDRESS}",
            "failed_stage": "connect",
            "likely_cause": "The signal is weak (-95 dBm via hallway-proxy)",
            "via": "hallway-proxy",
            "advertised_via": "kitchen-proxy",
            "rssi": -95,
        }
    )
    device.cloud_lookup_state = {"status": "found", "label_name": "Private"}

    result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["entry"]["data"] == {
        "address": "**REDACTED**",
        "keep_connection": False,
    }
    assert result["poll"] == {"last_update_success": True, "interval_s": 600.0}
    printer = result["printer"]
    assert printer["model"] == "B1"
    assert printer["sw_version"] == "1.1"
    assert printer["heartbeat_variant"] == "advanced1"
    assert printer["sensors"]["labels_remaining"] == 190
    assert printer["sensors"]["battery"] == 50
    failure = result["sessions"]["last_failure"]
    assert failure["failed_stage"] == "connect"
    assert failure["rssi"] == -95
    assert failure["likely_cause"] == "The signal is weak (-95 dBm via **REDACTED**)"
    assert result["sessions"]["failures"] == 1
    assert result["cloud_lookup"] == {"enabled": False, "status": "found"}

    text = json.dumps(result)
    for private in (
        ADDRESS,
        "DDEE01",
        "54303030",
        "11" * 8,
        "6972842748577",
        "hallway-proxy",
        "kitchen-proxy",
        "Private",
    ):
        assert private not in text


async def test_diagnostics_before_the_printer_was_seen(
    hass: HomeAssistant, simulated_printer: SimulatedPrinter
) -> None:
    simulated_printer.fail_connect = BleakError("asleep")
    entry = await setup_entry(hass)
    result = await async_get_config_entry_diagnostics(hass, entry)
    assert result["poll"]["last_update_success"] is False
    assert result["printer"]["model"] == ""
    assert result["sessions"] == {
        "failures": 0,
        "last": None,
        "last_print": None,
        "last_failure": None,
    }
    assert result["cloud_lookup"] == {"enabled": False, "status": None}
