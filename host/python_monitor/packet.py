"""Packet decoder — must mirror rtl/interface/packet_formatter.sv and docs/protocol.md.

TODO(engineer): define the wire format in docs/protocol.md first (Tier 2 design task),
then implement `PacketDecoder.feed()` as a byte-wise state machine (same shape as the RTL!).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator


@dataclass(frozen=True)
class Sample:
    channel: int
    value: int


@dataclass(frozen=True)
class Event:
    channel: int
    code: int


class PacketDecoder:
    def __init__(self) -> None:
        self.errors = 0  # checksum / framing errors — report these in the dashboard

    def feed(self, data: bytes) -> Iterator[Sample | Event]:
        raise NotImplementedError("define docs/protocol.md first")
