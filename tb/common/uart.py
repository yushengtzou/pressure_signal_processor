"""Bit-level UART driver/receiver for cocotb (8N1). Infrastructure only."""
from __future__ import annotations

from cocotb.triggers import FallingEdge, Timer


async def uart_send(sig, data: bytes, bit_ns: float, stop_bits: float = 1.0, bad_stop: bool = False,
                    gap_ns: float = 0.0):
    for b in data:
        bits = [0] + [(b >> i) & 1 for i in range(8)]
        for v in bits:
            sig.value = v
            await Timer(bit_ns, unit="ns")
        sig.value = 0 if bad_stop else 1
        await Timer(bit_ns * stop_bits, unit="ns")
        sig.value = 1
        if gap_ns:
            await Timer(gap_ns, unit="ns")


async def uart_recv(sig, n: int, bit_ns: float) -> bytes:
    """Receive n bytes from a TX line (samples at mid-bit)."""
    out = bytearray()
    for _ in range(n):
        await FallingEdge(sig)
        await Timer(bit_ns * 1.5, unit="ns")
        v = 0
        for i in range(8):
            v |= int(sig.value) << i
            await Timer(bit_ns, unit="ns")
        out.append(v)
    return bytes(out)
