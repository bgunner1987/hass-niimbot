"""The integration against a printer that answers on the wire."""

from datetime import timedelta

import pytest
from bleak.exc import BleakError
from homeassistant.components.button import DOMAIN as BUTTON, SERVICE_PRESS
from homeassistant.components.select import DOMAIN as SELECT, SERVICE_SELECT_OPTION
from homeassistant.components.switch import DOMAIN as SWITCH
from homeassistant.const import (
    ATTR_ENTITY_ID,
    CONF_SCAN_INTERVAL,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_UNAVAILABLE,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_fire_time_changed, async_capture_events

from custom_components.niimbot.const import DOMAIN
from custom_components.niimbot.niimprint.packet import NiimbotPacket
from custom_components.niimbot.niimprint.printer import InfoEnum, RequestCodeEnum

from .conftest import ADDRESS, device_of, setup_entry, state_of
from .simulated_printer import MODEL_B1, SimulatedPrinter, rfid_payload


@pytest.fixture
def entity_registry_enabled_by_default():
    """Load the entities that are disabled by default too."""
    from unittest.mock import PropertyMock, patch

    with patch(
        "homeassistant.helpers.entity.Entity.entity_registry_enabled_default",
        PropertyMock(return_value=True),
    ):
        yield


async def poll(hass: HomeAssistant, entry) -> None:
    await entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()


async def test_first_poll_fills_entities_and_device(
    hass: HomeAssistant,
    simulated_printer: SimulatedPrinter,
    entity_registry_enabled_by_default,
) -> None:
    entry = await setup_entry(hass)

    assert state_of(hass, entry, "sensor", "battery").state == "50"
    assert state_of(hass, entry, "sensor", "density").state == "3"
    assert state_of(hass, entry, "sensor", "print_area").state == "384x240"
    assert state_of(hass, entry, "sensor", "protocol_version").state == "5"
    assert state_of(hass, entry, "select", "auto_shutdown").state == "30_min"
    assert state_of(hass, entry, "switch", "connection_sound").state == "on"
    # Not kept connected: the link is released after the poll.
    assert state_of(hass, entry, "binary_sensor", "connection").state == "off"
    assert simulated_printer.client.disconnects == 1

    device = device_of(hass, entry_id=entry.entry_id)
    assert device.model == "B3"
    assert device.serial_number == "54303030"
    assert device.sw_version == "1.1"
    assert device.hw_version == "2.0"


async def test_an_unanswered_identity_is_left_empty_and_asked_once(
    hass: HomeAssistant, simulated_printer: SimulatedPrinter
) -> None:
    """It used to be stored as the text "None" in the device registry."""
    for key in (InfoEnum.DEVICESERIAL, InfoEnum.SOFTVERSION, InfoEnum.HARDVERSION):
        del simulated_printer.info[key]
    entry = await setup_entry(hass)
    device = device_of(hass, entry_id=entry.entry_id)
    assert (device.serial_number, device.sw_version, device.hw_version) == (None,) * 3

    await poll(hass, entry)
    asked = [data[0] for data in simulated_printer.requested(RequestCodeEnum.GET_INFO)]
    assert asked.count(InfoEnum.DEVICESERIAL) == 1
    assert asked.count(InfoEnum.SOFTVERSION) == 1
    assert asked.count(InfoEnum.HARDVERSION) == 1


async def test_a_printer_that_wakes_up_later_gets_all_its_entities(
    hass: HomeAssistant,
    simulated_printer: SimulatedPrinter,
    entity_registry_enabled_by_default,
) -> None:
    """The buttons of a model used to appear only after a reload."""
    simulated_printer.fail_connect = BleakError("asleep")
    entry = await setup_entry(hass)
    registry = er.async_get(hass)

    def buttons() -> set[str]:
        return {
            entity.unique_id.partition("_")[2]
            for entity in er.async_entries_for_config_entry(registry, entry.entry_id)
            if entity.domain == BUTTON
        }

    assert buttons() == {"reset_printer_settings"}
    assert (
        state_of(hass, entry, BUTTON, "reset_printer_settings").state
        == STATE_UNAVAILABLE
    )

    simulated_printer.fail_connect = None
    await poll(hass, entry)
    assert buttons() == {
        "reset_printer_settings",
        "print_test_page",
        "calibrate_label_position",
        "calibrate_roll_feed",
    }
    await poll(hass, entry)
    assert len(buttons()) == 4


async def test_unload_removes_the_late_entity_listeners(
    hass: HomeAssistant, simulated_printer: SimulatedPrinter
) -> None:
    entry = await setup_entry(hass)
    coordinator = entry.runtime_data.coordinator
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert not coordinator._listeners


async def test_stored_scan_interval_is_still_used(
    hass: HomeAssistant, simulated_printer: SimulatedPrinter
) -> None:
    """No longer offered in the forms, but an existing entry keeps its interval."""
    entry = await setup_entry(
        hass, data={CONF_SCAN_INTERVAL: 900}, options={CONF_SCAN_INTERVAL: 120}
    )
    assert entry.runtime_data.coordinator.update_interval == timedelta(seconds=120)
    connects = simulated_printer.connects
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=125))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert simulated_printer.connects == connects + 1

    flow = await hass.config_entries.options.async_init(entry.entry_id)
    assert CONF_SCAN_INTERVAL not in {str(key) for key in flow["data_schema"].schema}
    await hass.config_entries.options.async_configure(
        flow["flow_id"],
        {
            "keep_connection": False,
            "use_cloud_label_info": False,
            "allow_ai_printing": False,
        },
    )
    await hass.async_block_till_done()
    assert entry.options[CONF_SCAN_INTERVAL] == 120
    assert entry.runtime_data.coordinator.update_interval == timedelta(seconds=120)


async def test_default_scan_interval(
    hass: HomeAssistant, simulated_printer: SimulatedPrinter
) -> None:
    entry = await setup_entry(hass)
    assert entry.runtime_data.coordinator.update_interval == timedelta(seconds=600)


@pytest.mark.parametrize(
    ("key", "request_code"),
    [
        ("reset_printer_settings", RequestCodeEnum.PRINTER_RESET),
        ("print_test_page", RequestCodeEnum.PRINT_TEST_PAGE),
        (
            "calibrate_label_position",
            RequestCodeEnum.LABEL_POSITIONING_CALIBRATION,
        ),
        ("calibrate_roll_feed", RequestCodeEnum.CALIBRATE_HEIGHT),
    ],
)
async def test_buttons(
    hass: HomeAssistant,
    simulated_printer: SimulatedPrinter,
    entity_registry_enabled_by_default,
    key: str,
    request_code: RequestCodeEnum,
) -> None:
    entry = await setup_entry(hass)
    entity_id = state_of(hass, entry, BUTTON, key).entity_id

    async def press() -> None:
        await hass.services.async_call(
            BUTTON, SERVICE_PRESS, {ATTR_ENTITY_ID: entity_id}, blocking=True
        )

    await press()
    assert simulated_printer.requested(request_code) == [b"\x01"]

    offset = 1 if request_code == 142 else 16
    simulated_printer.answers[request_code] = NiimbotPacket(
        request_code + offset, b"\x00"
    )
    with pytest.raises(HomeAssistantError, match="The printer rejected the action"):
        await press()

    simulated_printer.answers[request_code] = NiimbotPacket(0, b"\x01")
    with pytest.raises(HomeAssistantError, match="does not support the action"):
        await press()

    simulated_printer.fail_connect = BleakError("no slot")
    with pytest.raises(HomeAssistantError, match="did not carry out.*no slot"):
        await press()


async def test_label_calibration_stops_when_the_label_type_is_rejected(
    hass: HomeAssistant,
    simulated_printer: SimulatedPrinter,
    entity_registry_enabled_by_default,
) -> None:
    del simulated_printer.info[InfoEnum.LABELTYPE]  # the model's default is used
    entry = await setup_entry(hass)
    simulated_printer.answers[RequestCodeEnum.SET_LABEL_TYPE] = NiimbotPacket(
        51, b"\x00"
    )
    with pytest.raises(HomeAssistantError, match="rejected"):
        await hass.services.async_call(
            BUTTON,
            SERVICE_PRESS,
            {
                ATTR_ENTITY_ID: state_of(
                    hass, entry, BUTTON, "calibrate_label_position"
                ).entity_id
            },
            blocking=True,
        )
    assert simulated_printer.requested(RequestCodeEnum.SET_LABEL_TYPE) == [b"\x01"]
    assert not simulated_printer.requested(
        RequestCodeEnum.LABEL_POSITIONING_CALIBRATION
    )


async def test_auto_shutdown_select(
    hass: HomeAssistant, simulated_printer: SimulatedPrinter
) -> None:
    entry = await setup_entry(hass)
    entity_id = state_of(hass, entry, SELECT, "auto_shutdown").entity_id

    async def select(option: str) -> None:
        await hass.services.async_call(
            SELECT,
            SERVICE_SELECT_OPTION,
            {ATTR_ENTITY_ID: entity_id, "option": option},
            blocking=True,
        )

    await select("15_min")
    assert simulated_printer.requested(RequestCodeEnum.SET_AUTO_SHUTDOWN_TIME) == [
        b"\x01"
    ]
    assert hass.states.get(entity_id).state == "15_min"

    simulated_printer.answers[RequestCodeEnum.SET_AUTO_SHUTDOWN_TIME] = NiimbotPacket(
        0, b"\x01"
    )
    with pytest.raises(HomeAssistantError, match="Could not set auto shutdown"):
        await select("30_min")
    assert hass.states.get(entity_id).state == "15_min"


async def test_connection_sound_switch(
    hass: HomeAssistant, simulated_printer: SimulatedPrinter
) -> None:
    entry = await setup_entry(hass)
    entity_id = state_of(hass, entry, SWITCH, "connection_sound").entity_id

    for service, sound, state in (
        (SERVICE_TURN_OFF, 0, "off"),
        (SERVICE_TURN_ON, 1, "on"),
    ):
        await hass.services.async_call(
            SWITCH, service, {ATTR_ENTITY_ID: entity_id}, blocking=True
        )
        assert simulated_printer.sound == sound
        assert hass.states.get(entity_id).state == state

    simulated_printer.answers[RequestCodeEnum.SET_SOUND] = NiimbotPacket(104, b"\x00")
    with pytest.raises(HomeAssistantError, match="Could not set the connection sound"):
        await hass.services.async_call(
            SWITCH, SERVICE_TURN_OFF, {ATTR_ENTITY_ID: entity_id}, blocking=True
        )
    assert hass.states.get(entity_id).state == "on"


async def test_print_and_roll_change(
    hass: HomeAssistant, simulated_printer: SimulatedPrinter
) -> None:
    """A print through the action reads the tag again; a new roll fires the event."""
    simulated_printer.info[InfoEnum.DEVICETYPE] = MODEL_B1.to_bytes(2, "big")
    simulated_printer.rfid = rfid_payload("00" * 7 + "01", "8800", 200, 10)
    events = async_capture_events(hass, "niimbot_roll_changed")
    entry = await setup_entry(hass)
    assert state_of(hass, entry, "sensor", "labels_remaining").state == "190"
    assert state_of(hass, entry, "sensor", "consumable_usage").state == "5.0"

    simulated_printer.rfid = rfid_payload("00" * 7 + "01", "8800", 200, 12)
    response = await hass.services.async_call(
        DOMAIN,
        "print",
        {
            "payload": [
                {
                    "type": "rectangle",
                    "x_start": 0,
                    "y_start": 0,
                    "x_end": 30,
                    "y_end": 5,
                    "fill": "black",
                }
            ],
            "width": 64,
            "height": 16,
            "copies": 2,
        },
        blocking=True,
        return_response=True,
    )
    await hass.async_block_till_done()
    assert response["status"] == "ok"
    assert response["copies"] == 2
    assert simulated_printer.rows > 0
    assert simulated_printer.requested(RequestCodeEnum.END_PRINT) == [b"\x01"]
    assert state_of(hass, entry, "sensor", "labels_remaining").state == "188"
    assert state_of(hass, entry, "sensor", "print_progress").state == "100.0"
    duration = state_of(hass, entry, "sensor", "print_duration")
    assert duration.attributes["success"] is True
    assert not events

    simulated_printer.rfid = rfid_payload("00" * 7 + "02", "8801", 100, 0)
    await poll(hass, entry)
    assert [event.data for event in events] == [
        {
            "address": ADDRESS,
            "old_uuid": "00" * 7 + "01",
            "new_uuid": "00" * 7 + "02",
            "barcode": "8801",
            "total_len": 100,
        }
    ]


async def test_a_printer_error_during_a_print(
    hass: HomeAssistant, simulated_printer: SimulatedPrinter
) -> None:
    entry = await setup_entry(hass)
    simulated_printer.answers[RequestCodeEnum.START_PRINT] = NiimbotPacket(219, b"\x01")
    with pytest.raises(HomeAssistantError, match="Failed to print.*CoverOpen"):
        await hass.services.async_call(
            DOMAIN,
            "print",
            {"payload": [], "width": 64, "height": 16},
            blocking=True,
        )
    last_error = state_of(hass, entry, "sensor", "last_error")
    assert last_error.state == "CoverOpen"
    assert "cover is open" in last_error.attributes["likely_cause"]
    assert state_of(hass, entry, "sensor", "error_count").state == "1"
    assert "timestamp" in last_error.attributes


async def test_kept_connection_recovers_from_a_damaged_packet(
    hass: HomeAssistant, simulated_printer: SimulatedPrinter
) -> None:
    """The damaged bytes stayed in the buffer and failed every later poll."""
    entry = await setup_entry(hass, options={"keep_connection": True})
    assert state_of(hass, entry, "binary_sensor", "connection").state == "on"
    damaged = bytearray(NiimbotPacket(0xDD, bytes(13)).to_bytes())
    damaged[-3] ^= 0xFF
    simulated_printer.client.reply(bytes(damaged))

    simulated_printer.heartbeat = bytes(9) + b"\x01\x04\x01\x01"
    await poll(hass, entry)
    assert entry.runtime_data.coordinator.last_update_success
    assert state_of(hass, entry, "sensor", "battery").state == "100"
    assert simulated_printer.connects == 1


async def test_a_link_that_drops_between_polls_is_opened_again(
    hass: HomeAssistant, simulated_printer: SimulatedPrinter
) -> None:
    entry = await setup_entry(hass, options={"keep_connection": True})
    simulated_printer.client.drop()
    await poll(hass, entry)
    assert simulated_printer.connects == 2
    assert entry.runtime_data.coordinator.last_update_success


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (NiimbotPacket(219, b"\x03"), "reported an error: LowBattery"),
        (NiimbotPacket(0xDD, bytes(13)), None),
    ],
)
async def test_poll_answered_with_an_error(
    hass: HomeAssistant,
    simulated_printer: SimulatedPrinter,
    caplog: pytest.LogCaptureFixture,
    answer: NiimbotPacket,
    message: str | None,
) -> None:
    entry = await setup_entry(hass)
    simulated_printer.answers[RequestCodeEnum.HEARTBEAT] = answer
    await poll(hass, entry)
    coordinator = entry.runtime_data.coordinator
    assert coordinator.last_update_success is (message is None)
    if message:
        assert message in str(coordinator.last_exception)


async def test_an_unreadable_answer_fails_the_poll_only(
    hass: HomeAssistant, simulated_printer: SimulatedPrinter
) -> None:
    entry = await setup_entry(hass)
    entry.runtime_data.device._info_loaded = False
    simulated_printer.info[InfoEnum.DEVICETYPE] = b"\x00"
    entry.runtime_data.device.ble_data.devicetype = ""
    simulated_printer.answers[RequestCodeEnum.HEARTBEAT] = NiimbotPacket(
        0xD9, b"\x00\x00\x02"
    )
    await poll(hass, entry)
    assert entry.runtime_data.coordinator.last_update_success
    # Battery comes from the cached PrinterInfo key when the heartbeat has none.
    assert state_of(hass, entry, "sensor", "battery").state == "50"

    simulated_printer.answers[RequestCodeEnum.SET_SOUND] = NiimbotPacket(104, b"")
    simulated_printer.answers[RequestCodeEnum.GET_PRINTER_STATUS_DATA] = NiimbotPacket(
        0xB5, b"\x01"
    )
    simulated_printer.info[InfoEnum.SOFTVERSION] = b""
    entry.runtime_data.device._identity_loaded = False
    await poll(hass, entry)
    coordinator = entry.runtime_data.coordinator
    assert not coordinator.last_update_success
    assert "Unexpected answer from the printer (IndexError)" in str(
        coordinator.last_exception
    )


async def test_unreachable_printer_is_logged_once(
    hass: HomeAssistant,
    simulated_printer: SimulatedPrinter,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A printer that sleeps is normal: one info line, one when it is back."""
    entry = await setup_entry(hass)
    simulated_printer.fail_connect = BleakError("asleep")
    caplog.clear()
    for _ in range(3):
        await poll(hass, entry)
    unavailable = [
        record
        for record in caplog.records
        if record.name == "custom_components.niimbot.coordinator"
        and record.levelname != "DEBUG"
    ]
    assert [record.levelname for record in unavailable] == ["INFO"]
    # What was read last stays visible.
    assert state_of(hass, entry, "sensor", "battery").state == "50"
    # Not a failure: the printer is off.
    assert state_of(hass, entry, "sensor", "error_count").state == "0"

    caplog.clear()
    simulated_printer.fail_connect = None
    await poll(hass, entry)
    assert [
        record.levelname
        for record in caplog.records
        if record.name == "custom_components.niimbot.coordinator"
        and record.levelname != "DEBUG"
    ] == ["INFO"]


async def test_upgrade_replaces_none_identity(
    hass: HomeAssistant, simulated_printer: SimulatedPrinter
) -> None:
    """A serial number an older version stored as "None" is replaced when known."""
    simulated_printer.fail_connect = BleakError("asleep")
    entry = await setup_entry(hass)
    device = device_of(hass, entry_id=entry.entry_id)
    dr.async_get(hass).async_update_device(device.id, serial_number="None")
    simulated_printer.fail_connect = None
    await poll(hass, entry)
    assert device_of(hass, entry_id=entry.entry_id).serial_number == "54303030"


async def test_ribbon_and_advanced2_sensors_follow_the_model(
    hass: HomeAssistant, simulated_printer: SimulatedPrinter
) -> None:
    from custom_components.niimbot.niimprint.model import (
        RfidClass,
        get_printer_meta_by_id,
        modelsLibrary,
    )

    model = next(
        id_
        for meta in modelsLibrary
        for id_ in meta["id"]
        if get_printer_meta_by_id(id_)["rfid"] is RfidClass.LABEL_RIBBON
    )
    simulated_printer.info[InfoEnum.DEVICETYPE] = model.to_bytes(2, "big")
    simulated_printer.rfid = rfid_payload("11" * 8, "8800", 200, 10)
    simulated_printer.answers[RequestCodeEnum.GET_RFID2] = NiimbotPacket(
        29, rfid_payload("22" * 8, "9900", 300, 30)
    )
    simulated_printer.answers[RequestCodeEnum.HEARTBEAT] = NiimbotPacket(
        0xD9, bytes((0, 0, 4, 31, 0, 1, 1, 1, 0, 0xFF, 0xC4, 0, 0, 2))
    )
    entry = await setup_entry(hass)
    remaining = state_of(hass, entry, "sensor", "ribbon_remaining")
    assert remaining.state == "270"
    assert remaining.attributes["serial"] == "SN1"
    used = state_of(hass, entry, "sensor", "ribbon_used")
    assert used.state == "30"
    assert "serial" not in used.attributes
    assert state_of(hass, entry, "sensor", "battery").state == "100"
    assert state_of(hass, entry, "sensor", "printhead_temperature").state == "31"

    # The live temperature is unavailable while the printer is off, counters stay.
    simulated_printer.fail_connect = BleakError("asleep")
    await poll(hass, entry)
    assert (
        state_of(hass, entry, "sensor", "printhead_temperature").state
        == STATE_UNAVAILABLE
    )
    assert state_of(hass, entry, "sensor", "ribbon_remaining").state == "270"


async def test_an_entry_without_an_address_is_a_setup_error(
    hass: HomeAssistant, enable_bluetooth: None
) -> None:
    from homeassistant.config_entries import ConfigEntryState
    from pytest_homeassistant.common import MockConfigEntry

    entry = MockConfigEntry(domain=DOMAIN, unique_id=None)
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert entry.error_reason_translation_key == "missing_address"


async def test_a_poll_without_an_answer(
    hass: HomeAssistant, simulated_printer: SimulatedPrinter
) -> None:
    from unittest.mock import patch

    from custom_components.niimbot.niimprint.printer import (
        PrinterClient,
        PrinterTimeout,
    )

    entry = await setup_entry(hass)
    with patch.object(PrinterClient, "heartbeat", side_effect=PrinterTimeout("silent")):
        await poll(hass, entry)
    coordinator = entry.runtime_data.coordinator
    assert not coordinator.last_update_success
    assert "cannot be reached (PrinterTimeout)" in str(coordinator.last_exception)
    # Connected, but no answer: a real failure, unlike a printer that is off.
    assert state_of(hass, entry, "sensor", "error_count").state == "1"
