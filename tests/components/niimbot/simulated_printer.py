"""A Niimbot printer that answers on the wire, for tests through the real link code.

Only bleak's client is replaced (blesession's ``FakeClient``): connecting,
subscribing, framing, polling and printing all run as they do on a real printer.
"""

from collections.abc import Callable

from blesession.testing import FakeClient

from custom_components.niimbot.niimprint.packet import NiimbotPacket
from custom_components.niimbot.niimprint.printer import (
    CHARACTERISTIC_UUID,
    SERVICE_UUID,
    InfoEnum,
    RequestCodeEnum,
)

# A B3: continuous paper and calibration, so it has every button.
MODEL_B3 = 52993
MODEL_B1 = 4096

NOT_SUPPORTED = NiimbotPacket(0, b"\x01")


def rfid_payload(uuid: str, barcode: str, total: int, used: int) -> bytes:
    """The answer to GET_RFID for a tagged roll."""
    code = barcode.encode()
    return (
        bytes.fromhex(uuid)
        + bytes((len(code),))
        + code
        + b"\x03SN1"
        + total.to_bytes(2, "big")
        + used.to_bytes(2, "big")
        + b"\x01"
    )


class SimulatedPrinter:
    """The state of the printer and its answer to each request."""

    def __init__(self, device_type: int = MODEL_B3) -> None:
        """Start as an idle printer with half a battery."""
        self.info: dict[int, bytes] = {
            InfoEnum.DEVICESERIAL: b"T000",
            InfoEnum.SOFTVERSION: b"\x01\x0a",
            InfoEnum.HARDVERSION: b"\x02\x00",
            InfoEnum.DEVICETYPE: device_type.to_bytes(2, "big"),
            InfoEnum.DENSITY: b"\x03",
            InfoEnum.PRINTSPEED: b"\x02",
            InfoEnum.LABELTYPE: b"\x01",
            InfoEnum.AUTOSHUTDOWNTIME: b"\x02",
            InfoEnum.BATTERY: b"\x02",
            InfoEnum.AREA: b"\x01\x80\x00\xf0",
        }
        self.sound = 1
        # 13-byte Advanced1 heartbeat: lid, battery, paper, tag.
        self.heartbeat = bytes(9) + b"\x01\x02\x01\x01"
        self.rfid: bytes = b"\x00"
        # Answer of a request instead of the usual one, by request code.
        self.answers: dict[int, NiimbotPacket] = {}
        self.requests: list[NiimbotPacket] = []
        self.rows = 0
        self.connects = 0
        self.fail_connect: BaseException | None = None
        self.client: FakeClient | None = None
        self._copies = 1

    async def establish_connection(
        self, _cls, _device, _name: str, **kwargs
    ) -> FakeClient:
        """Replace bleak_retry_connector.establish_connection."""
        if self.fail_connect is not None:
            raise self.fail_connect
        self.connects += 1
        client = FakeClient()
        char = client.add_characteristic(SERVICE_UUID, CHARACTERISTIC_UUID)
        char.service_uuid = SERVICE_UUID
        client.services.get_characteristic = lambda _uuid: char
        client.on_write = self._on_write
        client.disconnected_callback = kwargs.get("disconnected_callback")
        self.client = client
        return client

    def requested(self, code: RequestCodeEnum) -> list[bytes]:
        """The data of every request with this code so far."""
        return [packet.data for packet in self.requests if packet.type == code]

    def _on_write(self, _characteristic, data: bytes) -> None:
        # Commands arrive one per write; image rows are coalesced.
        if data[:2] != b"\x55\x55" or data[3] + 7 != len(data):
            self.rows += 1
            return
        packet = NiimbotPacket.from_bytes(data)
        if packet.type in (
            RequestCodeEnum.PRINT_BITMAP_ROW,
            RequestCodeEnum.PRINT_BITMAP_ROW_INDEXED,
            RequestCodeEnum.PRINT_EMPTY_ROW,
        ):
            self.rows += 1
            return
        self.requests.append(packet)
        for answer in self._answer(packet):
            self.client.reply(answer.to_bytes())

    def _answer(self, packet: NiimbotPacket) -> list[NiimbotPacket]:
        code = packet.type
        if code in self.answers:
            return [self.answers[code]]
        handlers: dict[int, Callable[[bytes], list[NiimbotPacket]]] = {
            RequestCodeEnum.GET_INFO: self._get_info,
            RequestCodeEnum.HEARTBEAT: lambda _: [NiimbotPacket(0xDD, self.heartbeat)],
            RequestCodeEnum.GET_RFID: lambda _: [NiimbotPacket(27, self.rfid)],
            RequestCodeEnum.GET_PRINTER_STATUS_DATA: lambda _: [
                NiimbotPacket(0xB5, bytes(10) + b"\x01\x03\x02")
            ],
            RequestCodeEnum.SET_SOUND: self._set_sound,
            RequestCodeEnum.SET_DIMENSION: self._set_dimension,
            RequestCodeEnum.END_PAGE_PRINT: lambda _: [
                NiimbotPacket(228, b"\x01"),
                NiimbotPacket(0xE0, self._copies.to_bytes(2, "big")),
            ],
            RequestCodeEnum.CANCEL_PRINT: lambda _: [NiimbotPacket(208, b"\x01")],
        }
        if code in handlers:
            return handlers[code](packet.data)
        offset = (
            16
            if code
            in (
                RequestCodeEnum.SET_LABEL_TYPE,
                RequestCodeEnum.SET_LABEL_DENSITY,
                RequestCodeEnum.ALLOW_PRINT_CLEAR,
                RequestCodeEnum.SET_AUTO_SHUTDOWN_TIME,
                RequestCodeEnum.CALIBRATE_HEIGHT,
                RequestCodeEnum.PRINTER_RESET,
                RequestCodeEnum.PRINT_TEST_PAGE,
            )
            else 1
        )
        return [NiimbotPacket(code + offset, b"\x01")]

    def _get_info(self, data: bytes) -> list[NiimbotPacket]:
        key = data[0]
        if key not in self.info:
            return [NOT_SUPPORTED]
        return [NiimbotPacket(RequestCodeEnum.GET_INFO + key, self.info[key])]

    def _set_sound(self, data: bytes) -> list[NiimbotPacket]:
        if data[0] == 1:
            self.sound = data[2]
            return [NiimbotPacket(104, b"\x01")]
        return [NiimbotPacket(104, bytes((1, 1, self.sound)))]

    def _set_dimension(self, data: bytes) -> list[NiimbotPacket]:
        if len(data) >= 6:
            self._copies = int.from_bytes(data[4:6], "big")
        return [NiimbotPacket(20, b"\x01")]
