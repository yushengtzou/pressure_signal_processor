"""Behavioral model of the on-board MAX11125 12-bit SPI ADC, for cocotb.

Used by tb/interface/spi_master and tb/processing/sensor_acquisition. It plays the ADC side of
the bus: watches csn/sclk/mosi, decodes the 16-bit command, and shifts a result frame out on miso.

TODO(engineer) — fill in from the MAX11125 datasheet (this is part of learning the interface):
  - SPI mode: on which sclk edge does the ADC sample DIN and update DOUT?
  - Command register decode: ADC Mode Control (scan mode, channel select), ADC Config, Unipolar/Bipolar
  - Output frame: 4-bit CHAN_ID + 12-bit result? Which frame does the result appear in
    (the same one as the command, or the next one)?
  - Max sclk frequency and csn setup/hold timing — assert on violations.
"""
from __future__ import annotations

from typing import Callable

import cocotb
from cocotb.triggers import FallingEdge, RisingEdge


class Max11125Model:
    def __init__(self, csn, sclk, mosi, miso, analog: Callable[[int, float], int]):
        """`analog(channel, sim_time_ns) -> 12-bit code` supplies the input waveform per channel."""
        self.csn, self.sclk, self.mosi, self.miso = csn, sclk, mosi, miso
        self.analog = analog
        self.commands: list[int] = []   # every 16-bit word received, for assertions
        self.miso.value = 0

    def start(self) -> None:
        cocotb.start_soon(self._run())

    async def _run(self) -> None:
        while True:
            await FallingEdge(self.csn)
            # TODO(engineer): shift in 16 bits on the correct sclk edge, drive miso on the other,
            #                 decode the command, update internal state, append to self.commands.
            await RisingEdge(self.csn)
