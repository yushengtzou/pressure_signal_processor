"""Reusable valid/ready stream drivers & monitors for cocotb testbenches.

Signal naming follows docs/conventions.md: s_valid/s_ready/s_data (into DUT),
m_valid/m_ready/m_data (out of DUT). Infrastructure only — no IP-specific logic here.
"""

from __future__ import annotations

import random
from typing import Iterable

from cocotb.handle import SimHandleBase
from cocotb.triggers import RisingEdge


async def reset(dut: SimHandleBase, cycles: int = 4) -> None:
    """Synchronous active-high reset on dut.rst."""
    dut.rst.value = 1
    for _ in range(cycles):
        await RisingEdge(dut.clk)
    dut.rst.value = 0
    await RisingEdge(dut.clk)


class StreamDriver:
    """Drives s_valid/s_data, honours s_ready. `idle_prob` inserts random bubbles."""

    def __init__(self, dut, prefix: str = "s", idle_prob: float = 0.0, seed: int = 0):
        self.clk = dut.clk
        self.valid = getattr(dut, f"{prefix}_valid")
        self.data = getattr(dut, f"{prefix}_data")
        self.ready = getattr(dut, f"{prefix}_ready", None)  # optional: no backpressure
        self.idle_prob = idle_prob
        self.rng = random.Random(seed)
        self.valid.value = 0

    async def send(self, values: Iterable[int]) -> None:
        for v in values:
            while self.rng.random() < self.idle_prob:
                self.valid.value = 0
                await RisingEdge(self.clk)
            self.valid.value = 1
            self.data.value = v
            while True:
                await RisingEdge(self.clk)
                if self.ready is None or int(self.ready.value) == 1:
                    break
        self.valid.value = 0


class StreamMonitor:
    """Collects m_data on every m_valid && m_ready. Drives m_ready with optional backpressure."""

    def __init__(self, dut, prefix: str = "m", stall_prob: float = 0.0, seed: int = 1,
                 signed: bool = False):
        self.clk = dut.clk
        self.valid = getattr(dut, f"{prefix}_valid")
        self.data = getattr(dut, f"{prefix}_data")
        self.ready = getattr(dut, f"{prefix}_ready", None)
        self.stall_prob = stall_prob
        self.rng = random.Random(seed)
        self.signed = signed
        self.samples: list[int] = []
        if self.ready is not None:
            self.ready.value = 1

    async def run(self) -> None:
        # Right after RisingEdge, cocotb reads the values that were present *at* the edge,
        # i.e. exactly what a register in the DUT would have sampled.
        while True:
            if self.ready is not None:
                self.ready.value = 0 if self.rng.random() < self.stall_prob else 1
            await RisingEdge(self.clk)
            rdy = self.ready is None or int(self.ready.value) == 1
            if int(self.valid.value) == 1 and rdy:
                val = self.data.value
                self.samples.append(val.to_signed() if self.signed else val.to_unsigned())
