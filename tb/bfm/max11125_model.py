"""Behavioral model of the on-board MAX11125 12-bit SPI ADC, for cocotb.

Written from the MAX11120–MAX11128 datasheet (not from the RTL):
  - SPI: SCLK idles high (CPOL = CPHA = 1). DIN is latched on the SCLK rising edge,
    DOUT is updated on the SCLK falling edge. A frame runs from CS falling edge to CS falling edge,
    at least 16 SCLK.
  - ADC Mode Control register (bit 15 = 0): SCAN[14:11], CHSEL[10:7], RESET[6:5], PM[4:3],
    CHAN_ID[2]. SCAN = 0000 keeps the previous mode. RESET = 10 resets every register to default.
    Defaults: SCAN = 0001 (manual), CHAN_ID = 0.
  - External clock / manual mode: the inputs are sampled at the CS falling edge; the channel to
    convert is the one selected in the previous frame; "the conversion results are sent out in
    the next frame".
  - DOUT: CHAN_ID = 1 → 4-bit channel address, then the 12-bit result MSB first.
          CHAN_ID = 0 → a leading zero, the 12-bit result, 3 trailing zeros.
  - fSCLK 0.16–16 MHz; tCSS (CS fall → SCLK fall) ≥ 4 ns.
Timing violations are collected in `self.violations`, frames in `self.frames`.
"""
from __future__ import annotations

from typing import Callable

import cocotb
from cocotb.triggers import Edge, FallingEdge, First, RisingEdge
from cocotb.utils import get_sim_time


class Max11125Model:
    def __init__(self, csn, sclk, mosi, miso, analog: Callable[[int, float], int]):
        """`analog(channel, sim_time_ns) -> 12-bit code` supplies the input waveform per channel."""
        self.csn, self.sclk, self.mosi, self.miso = csn, sclk, mosi, miso
        self.analog = analog
        self.commands: list[int] = []     # every 16-bit word received
        self.frames: list[dict] = []      # per frame: cmd, dout, sampled channel/code
        self.violations: list[str] = []
        self.override_chan_id: int | None = None   # test hook: force a wrong CHAN_ID
        self._reset_regs()
        self.miso.value = 0

    def _reset_regs(self) -> None:
        self.scan = 0b0001
        self.chan_id = 0
        self.next_ch: int | None = None   # channel selected in the previous frame

    def start(self) -> None:
        cocotb.start_soon(self._run())

    async def _run(self) -> None:
        last_cs_rise = None
        while True:
            await FallingEdge(self.csn)
            t_fall = get_sim_time("ns")
            if int(self.sclk.value) != 1:
                self.violations.append(f"{t_fall}: SCLK not high at CS falling edge")
            if last_cs_rise is not None and t_fall - last_cs_rise < 5:
                self.violations.append(f"{t_fall}: CS high pulse {t_fall - last_cs_rise} ns < 5 ns")

            # sample at the CS falling edge the channel chosen in the previous frame
            ch = self.next_ch if self.next_ch is not None else 0
            code = self.analog(ch, t_fall) & 0xFFF
            cid = ch if self.override_chan_id is None else self.override_chan_id
            dout = ((cid & 0xF) << 12 | code) if self.chan_id else (code << 3)

            din = 0
            rises = 0
            last_edge_t = None
            first_fall = None
            periods = []
            while True:
                trig = await _first(self.sclk, self.csn)
                now = get_sim_time("ns")
                if trig == "cs":
                    break
                if int(self.sclk.value) == 0:                       # falling edge: next DOUT bit
                    if first_fall is None:
                        first_fall = now
                    if rises == 0 and now - t_fall < 4:
                        self.violations.append(f"{now}: tCSS {now - t_fall} ns < 4 ns")
                    bit = 15 - rises
                    self.miso.value = (dout >> bit) & 1 if bit >= 0 else 0
                else:                                                # rising edge: latch DIN
                    din = (din << 1) | (int(self.mosi.value) & 1)
                    if last_edge_t is not None:
                        periods.append(now - last_edge_t)
                    last_edge_t = now
                    rises += 1
            last_cs_rise = get_sim_time("ns")
            self.miso.value = 0
            if rises != 16:
                self.violations.append(f"{last_cs_rise}: {rises} SCLK cycles in frame (expected 16)")
            for p in periods:
                if p < 1000 / 16:
                    self.violations.append(f"{last_cs_rise}: SCLK period {p} ns > 16 MHz")
            self.commands.append(din & 0xFFFF)
            self.frames.append(dict(cmd=din & 0xFFFF, dout=dout, ch=ch, code=code, t=t_fall, t_rise=last_cs_rise, periods=periods, lead=first_fall - t_fall if first_fall else None))
            self._decode(din & 0xFFFF)

    def _decode(self, w: int) -> None:
        if w >> 15:
            return                          # other registers: accepted, not modelled
        scan, chsel, reset = w >> 11 & 0xF, w >> 7 & 0xF, w >> 5 & 3
        if reset == 0b10:
            self._reset_regs()
            return
        if scan == 0:
            return                          # keep the previous mode; bits [10:0] ignored
        self.scan = scan
        self.chan_id = w >> 2 & 1
        if scan == 0b0001:
            self.next_ch = chsel


async def _first(sclk, csn) -> str:
    """Wait for the next SCLK edge or the CS rising edge; return which one happened."""
    t_s, t_c = Edge(sclk), RisingEdge(csn)
    got = await First(t_s, t_c)
    return "cs" if got is t_c else "sclk"
