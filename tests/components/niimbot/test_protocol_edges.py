"""Answers of the printer that are damaged, short or unexpected."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from PIL import Image

from custom_components.niimbot.niimprint.model import (
    PrinterModel,
    auto_shutdown_index,
    auto_shutdown_label,
    auto_shutdown_option,
    consumable_type_name,
    material_name,
    get_printer_meta_by_id,
)
from custom_components.niimbot.niimprint.packet import NiimbotPacket
from custom_components.niimbot.niimprint.parser import NiimbotDevice
from custom_components.niimbot.niimprint.printer import (
    ConnectResult,
    InfoEnum,
    PrinterClient,
    PrinterCompletionTimeout,
    PrinterTimeout,
    RequestCodeEnum,
)

from .fake_transport import FakeTransport


class RawTransport(FakeTransport):
    """Returns raw bytes as they are."""

    def __init__(self, *chunks: bytes) -> None:
        super().__init__()
        self._responses.extend(chunks)


GOOD = NiimbotPacket(0xDD, bytes(9) + b"\x01\x04\x01\x01")


def damaged(packet: NiimbotPacket) -> bytes:
    raw = bytearray(packet.to_bytes())
    raw[-3] ^= 0xFF
    return bytes(raw)


@pytest.mark.parametrize(
    "raw",
    [
        damaged(GOOD),
        b"\x55\x56" + GOOD.to_bytes()[2:],
        GOOD.to_bytes()[:-1] + b"\x00",
    ],
)
def test_a_damaged_packet_is_refused(raw: bytes) -> None:
    with pytest.raises(ValueError, match="Damaged packet"):
        NiimbotPacket.from_bytes(raw)


def test_packet_repr() -> None:
    assert repr(NiimbotPacket(1, b"\x02")) == r"<NiimbotPacket type=1 data=b'\x02'>"


@pytest.mark.parametrize(
    "before",
    [
        damaged(GOOD),
        damaged(NiimbotPacket(0xE0, b"\x00\x01")) + damaged(GOOD),
        b"\x00\x01\x02",
        # The last byte of the garbage looks like the start of a header.
        b"\x00\x01\x55",
        # A damaged length byte that announces more bytes than will arrive.
        b"\x55\x55\xdd\xff" + GOOD.to_bytes()[4:],
        # The end of the packet before is missing.
        GOOD.to_bytes()[:-6],
    ],
)
async def test_the_packet_after_damaged_bytes_is_read(before: bytes) -> None:
    client = PrinterClient(transport=RawTransport(before + GOOD.to_bytes()))
    heartbeat = await client.heartbeat()
    assert heartbeat["powerlevel"] == 4
    assert client._packetbuf == b""


@pytest.mark.parametrize("size", [1, 2, 3, 5, 20])
async def test_a_packet_in_several_notifications(size: int) -> None:
    """Also when the garbage before it and its header are split between two."""
    raw = b"\x00\x01\x02\x03\x04" + GOOD.to_bytes()
    client = PrinterClient(
        transport=RawTransport(*(raw[i : i + size] for i in range(0, len(raw), size)))
    )
    packets = []
    while client._transport._responses:
        packets += await client._recv()
    assert [(packet.type, packet.data) for packet in packets] == [
        (GOOD.type, GOOD.data)
    ]
    assert client._packetbuf == b""


async def test_the_buffer_is_empty_after_a_damaged_answer() -> None:
    """One damaged answer costs one request, not the whole connection."""
    client = PrinterClient(transport=RawTransport(damaged(GOOD)))
    with pytest.raises(PrinterTimeout):
        await client._transceive(RequestCodeEnum.HEARTBEAT, b"\x01", resp_codes={0xDD})
    client._transport.queue(GOOD)
    assert (await client.heartbeat())["powerlevel"] == 4


@pytest.mark.parametrize(
    ("key", "data", "value"),
    [
        (InfoEnum.DEVICESERIAL, b"\x01", "-1"),
        (InfoEnum.DEVICESERIAL, b"\x01\x02\x03\x04", "01020304"),
        (InfoEnum.DEVICESERIAL, b"T0000001", "T0000001"),
        (InfoEnum.DEVICETYPE, b"\x10", 4096),
        (InfoEnum.DEVICETYPE, b"\x10\x00", 4096),
        (InfoEnum.AREA, b"", None),
        (InfoEnum.AREA, b"\x00\x00\x00\x01", "00000001"),
        (InfoEnum.AREA, b"\x01", "01"),
        (InfoEnum.DENSITY, b"\x03", 3),
    ],
)
async def test_get_info(key: InfoEnum, data: bytes, value: object) -> None:
    client = PrinterClient(transport=FakeTransport([NiimbotPacket(64 + key, data)]))
    assert await client.get_info(key) == value


@pytest.mark.parametrize(
    ("data", "result"),
    [(b"", None), (b"\x07", None), (b"\x02", ConnectResult.ConnectedNew)],
)
def test_connect_result(data: bytes, result: ConnectResult | None) -> None:
    assert PrinterClient._parse_connect_result(data) is result


@pytest.mark.parametrize(
    ("raw", "version"), [(203, 0), (204, 3), (300, 4), (301, 4), (302, 5)]
)
def test_protocol_version(raw: int, version: int) -> None:
    assert PrinterClient._parse_protocol_version(raw) == version


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (bytes(18) + b"\x01\x01", (None, None, 1, 1)),
        (bytes(15) + b"\x01\x02\x03\x04", (1, 2, 3, 4)),
        (bytes(8) + b"\x01\x02", (1, 2, None, None)),
        (bytes(8) + b"\x01", (1, None, None, None)),
        (b"\x00", (None, None, None, None)),
    ],
)
def test_heartbeat_lengths(data: bytes, expected: tuple[int | None, ...]) -> None:
    heartbeat = PrinterClient(transport=FakeTransport())._parse_heartbeat_advanced1(
        data
    )
    keys = ("closingstate", "powerlevel", "paperstate", "rfidreadstate")
    assert tuple(heartbeat[key] for key in keys) == expected


async def test_requests_check_their_range() -> None:
    client = PrinterClient(transport=FakeTransport())
    with pytest.raises(ValueError, match="Label type 12 out of range"):
        await client.set_label_type(12)
    with pytest.raises(ValueError, match="Label density 6 out of range"):
        await client.set_label_density(6)
    with pytest.raises(ValueError, match="index 5 out of range"):
        await client.set_auto_shutdown_time(5)
    assert client._transport.written == []


async def test_a_short_sound_answer_is_unknown() -> None:
    client = PrinterClient(transport=FakeTransport([NiimbotPacket(104, b"\x01")]))
    assert await client.get_sound(1) is None


def test_a_client_or_transport_is_required() -> None:
    with pytest.raises(ValueError, match="client or transport"):
        PrinterClient()


async def test_an_empty_ribbon_tag() -> None:
    client = PrinterClient(transport=FakeTransport([NiimbotPacket(29, b"\x00")]))
    assert await client.get_rfid2() is None


async def test_unanswered_status_poll_ends_in_a_completion_timeout() -> None:
    client = PrinterClient(transport=FakeTransport())
    with pytest.raises(PrinterCompletionTimeout, match="status poll unanswered"):
        await client.wait_print_complete(timeout=0, poll_interval=0)


def test_names_of_codes() -> None:
    assert consumable_type_name(None) is None
    assert consumable_type_name(99) == "Unknown(99)"
    assert material_name(None) is None
    assert material_name(9999) == "Unknown(9999)"
    assert auto_shutdown_option(None) is None
    assert auto_shutdown_index("never") is None
    assert auto_shutdown_index("15_min") == 1
    assert auto_shutdown_label(1) == "15_min"


# ── NiimbotDevice ────────────────────────────────────────────────────────


@pytest.fixture
def device() -> NiimbotDevice:
    """A device whose link is up; tests set its printer client."""
    device = NiimbotDevice("AA:BB:CC:DD:EE:01")
    device._release_printer = AsyncMock()
    return device


def test_capabilities_are_unknown_before_the_first_connection(
    device: NiimbotDevice,
) -> None:
    device.ble_data.devicetype = "not a number"
    assert device.get_model_meta() is None
    device.ble_data.devicetype = ""
    assert device.get_model_meta() is None
    assert not device.supports_calibration()
    assert not device.supports_label_rfid()
    assert not device.supports_ribbon_rfid()
    device.ble_data.devicetype = 52993
    assert device.supports_calibration()


async def test_ribbon_tag(device: NiimbotDevice) -> None:
    from custom_components.niimbot.niimprint.model import RfidClass, modelsLibrary

    ribbon_model = next(
        id_
        for meta in modelsLibrary
        for id_ in meta["id"]
        if (get_printer_meta_by_id(id_) or {}).get("rfid") is RfidClass.LABEL_RIBBON
        or (get_printer_meta_by_id(id_) or {}).get("rfid") is RfidClass.RIBBON
    )
    device.ble_data.devicetype = ribbon_model
    printer = AsyncMock()
    printer.get_rfid2.return_value = {
        "uuid": "aa",
        "barcode": "R1",
        "serial": "S1",
        "total_len": 300,
        "used_len": 30,
        "type": 1,
        "capacity": 300,
    }
    await device._maybe_read_ribbon_rfid(printer)
    sensors = device.ble_data.sensors
    assert sensors["ribbon_remaining"] == 270
    assert sensors["ribbon_usage"] == 10.0
    assert sensors["ribbon_sku"] == "R1"
    assert device.ribbon_rfid_attrs["serial"] == "S1"

    # No tag, or one that cannot be read: the last values stay.
    printer.get_rfid2.return_value = None
    await device._maybe_read_ribbon_rfid(printer)
    printer.get_rfid2.side_effect = PrinterTimeout("silent")
    await device._maybe_read_ribbon_rfid(printer)
    assert sensors["ribbon_remaining"] == 270


async def test_print_resolves_an_unknown_model(
    device: NiimbotDevice, caplog: pytest.LogCaptureFixture
) -> None:
    """A print before the first poll asks for the model itself."""
    printer = AsyncMock()
    printer.get_info.return_value = 4096
    printer.heartbeat_payload = None
    printer.link_facts = dict
    printer.heartbeat.side_effect = PrinterTimeout("asleep")
    device._ensure_printer = AsyncMock(return_value=printer)
    ble_device = object()
    with pytest.raises(ValueError, match="Label type 11 is not supported"):
        await device.print_image(ble_device, Image.new("1", (8, 8)), 3, label_type=11)

    # The label is printed even when the status read after it fails.
    result = await device.print_image(ble_device, Image.new("1", (8, 8)), 3)
    assert result["status"] == "ok"
    assert device.model == "B1"
    assert printer.print_image.await_args.args[0] is PrinterModel.B1
    assert device.last_print_trace.facts["refresh_error"] == "asleep"

    # An id nobody has listed yet.
    device.model = None
    printer.get_info.return_value = 1
    await device.print_image(ble_device, Image.new("1", (8, 8)), 3)
    assert printer.print_image.await_args.args[0] is PrinterModel.UNKNOWN
    assert "falling back to UNKNOWN" in caplog.text


async def test_a_cancelled_print_is_not_marked_done(device: NiimbotDevice) -> None:
    printer = AsyncMock()
    printer.link_facts = dict
    printer.heartbeat_payload = None
    printer.print_image.return_value = {"status": "cancelled"}
    device.model = "B1"
    device.ble_data.devicetype = 4096
    device._ensure_printer = AsyncMock(return_value=printer)
    result = await device.print_image(object(), Image.new("1", (8, 8)), 3)
    assert result["status"] == "cancelled"
    assert device.print_progress == 0
    printer.heartbeat.assert_not_awaited()


async def test_cancel_and_duration(device: NiimbotDevice) -> None:
    printer = AsyncMock()
    printer.link_facts = dict
    printer.cancel_print.return_value = True
    device._ensure_printer = AsyncMock(return_value=printer)
    assert await device.cancel_print(object()) is True
    printer.cancel_print.assert_awaited_once()

    device._print_start_time = 1.0
    assert device.print_duration == 0.0
    device._print_end_time = 3.5
    assert device.print_duration == 2.5
    device._is_printing = True
    assert device.print_duration > 1000


async def test_disconnect_never_raises(device: NiimbotDevice) -> None:
    changes = []
    device.callback_connection = lambda: changes.append(device.is_connected)
    device._printer = AsyncMock()
    device._printer.stop_notify.side_effect = OSError("gone")
    device.client = AsyncMock(is_connected=False)
    device.client.disconnect.side_effect = OSError("gone")
    await device.disconnect()
    device.client.disconnect.assert_awaited_once()
    assert device._printer is None
    assert changes == [False]


async def test_a_failed_subscribe_forgets_the_client(simulated_printer) -> None:
    from .conftest import make_ble_device

    device = NiimbotDevice("AA:BB:CC:DD:EE:01")
    simulated_printer.fail_connect = None
    establish = simulated_printer.establish_connection

    async def without_service(*args, **kwargs):
        client = await establish(*args, **kwargs)
        client.services.by_uuid.clear()
        return client

    simulated_printer.establish_connection = without_service
    from unittest.mock import patch

    with (
        patch("blesession.session.establish_connection", without_service),
        pytest.raises(Exception, match="printer"),
    ):
        await device.test_connection(make_ble_device())
    assert device._printer is None
    assert device.client is None
    assert simulated_printer.client.disconnects == 1


async def test_a_cancelled_session_is_not_a_failure(device: NiimbotDevice) -> None:
    printer = AsyncMock()
    printer.link_facts = dict
    printer.printer_reset.side_effect = asyncio.CancelledError
    device._ensure_printer = AsyncMock(return_value=printer)
    sessions = []
    device.callback_session = lambda *args: sessions.append(args)
    with pytest.raises(asyncio.CancelledError):
        await device.printer_reset(object())
    assert sessions == []


def test_progress_of_the_previous_job_is_ignored(device: NiimbotDevice) -> None:
    updates = []
    device.callback_progress = lambda: updates.append(device.print_progress)
    device._handle_print_progress({"progress": 100, "page": 0})
    assert updates == []
    device._handle_print_progress(
        {"progress": 40, "page": 0, "page_print_progress": 40}
    )
    device._handle_print_progress({"progress": 100, "page": 1})
    assert updates == [40.0, 100.0]
    assert device.print_page == 1
