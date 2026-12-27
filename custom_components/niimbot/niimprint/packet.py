"""The frame every Niimbot request and response travels in."""

from typing import Self, override


class NiimbotPacket:
    """One frame: 55 55, type, length, data, XOR checksum, aa aa."""

    def __init__(self, type_: int, data: bytes) -> None:
        """Hold the command and its data."""
        self.type = type_
        self.data = data

    @classmethod
    def from_bytes(cls, pkt: bytes | bytearray) -> Self:
        """Parse one complete frame; ValueError when it is damaged."""
        if pkt[:2] != b"\x55\x55" or pkt[-2:] != b"\xaa\xaa":
            raise ValueError("Damaged packet: bad start or end")
        type_ = pkt[2]
        len_ = pkt[3]
        data = bytes(pkt[4 : 4 + len_])

        checksum = type_ ^ len_
        for i in data:
            checksum ^= i
        if checksum != pkt[-3]:
            raise ValueError("Damaged packet: bad checksum")

        return cls(type_, data)

    def to_bytes(self) -> bytes:
        """Return the frame as it is sent."""
        checksum = self.type ^ len(self.data)
        for i in self.data:
            checksum ^= i
        return bytes(
            (0x55, 0x55, self.type, len(self.data), *self.data, checksum, 0xAA, 0xAA)
        )

    @override
    def __repr__(self) -> str:
        """Return the type and data for debugging."""
        return f"<NiimbotPacket type={self.type} data={self.data!r}>"
