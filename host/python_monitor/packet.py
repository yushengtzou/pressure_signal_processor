"""FPGA ↔ PC packet codec — mirrors docs/protocol.md (and rtl/interface/packet_formatter.sv).

Sample packet, 15 bytes:
  0 0xA5 | 1 type<<4 | ch | 2 seq | 3-12 raw iir fir rms dpdt (u16/i16 LE) | 13 flags | 14 CRC-8
Config command, 5 bytes: 0x5A | addr | lo | hi | 0x5A^addr^lo^hi
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Iterator

SYNC = 0xA5
CMD_SYNC = 0x5A
PKT_LEN = 15
TYPE_SAMPLE = 0x1

# FLAGS bits
F_CONTACT, F_EV_ON, F_EV_OFF, F_EV_RISE, F_SRC_PAT, F_OVERRUN, F_CHID_ERR = (1 << i for i in range(7))

# config registers
REG_CTRL, REG_ON_TH, REG_OFF_TH, REG_RISE_TH, REG_DEBOUNCE = range(5)
CTRL_SRC_PATTERN, CTRL_PIPE_RST = 1, 2


def crc8(data: bytes, crc: int = 0) -> int:
    """CRC-8, poly 0x07, init 0, no reflection, no final XOR (CRC-8/SMBUS)."""
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


@dataclass(frozen=True)
class Sample:
    channel: int
    seq: int
    raw: int
    iir: int
    fir: int
    rms: int
    dpdt: int
    flags: int

    @property
    def value(self) -> int:          # what the live plot shows
        return self.iir

    @property
    def event(self) -> int:          # contact_detector bitmask {RISE, OFF, ON}
        return self.flags >> 1 & 7


@dataclass(frozen=True)
class Event:
    channel: int
    code: int


def encode_sample(s: Sample) -> bytes:
    body = bytes([TYPE_SAMPLE << 4 | s.channel, s.seq & 0xFF]) + struct.pack(
        "<HHHHhB", s.raw, s.iir, s.fir, s.rms, s.dpdt, s.flags)
    return bytes([SYNC]) + body + bytes([crc8(body)])


def encode_cmd(addr: int, value: int) -> bytes:
    lo, hi = value & 0xFF, value >> 8 & 0xFF
    return bytes([CMD_SYNC, addr, lo, hi, CMD_SYNC ^ addr ^ lo ^ hi])


class PacketDecoder:
    """Byte-wise resynchronising decoder. Yields Sample, plus Event for every event bit set."""

    def __init__(self) -> None:
        self.buf = bytearray()
        self.errors = 0          # CRC failures / bad type
        self.packets = 0

    def feed(self, data: bytes) -> Iterator[Sample | Event]:
        self.buf += data
        while True:
            i = self.buf.find(SYNC)
            if i < 0:
                self.buf.clear()
                return
            del self.buf[:i]
            if len(self.buf) < PKT_LEN:
                return
            pkt = bytes(self.buf[:PKT_LEN])
            if crc8(pkt[1:14]) != pkt[14] or pkt[1] >> 4 != TYPE_SAMPLE or pkt[1] & 0x0C:
                self.errors += 1
                del self.buf[:1]         # false sync: search again from the next byte
                continue
            del self.buf[:PKT_LEN]
            raw, iir, fir, rms, dpdt, flags = struct.unpack("<HHHHhB", pkt[3:14])
            s = Sample(pkt[1] & 3, pkt[2], raw, iir, fir, rms, dpdt, flags)
            self.packets += 1
            yield s
            for bit in range(3):
                if s.event >> bit & 1:
                    yield Event(s.channel, 1 << bit)
