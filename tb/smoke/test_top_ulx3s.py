"""Full-chip simulation of top_ulx3s (docs/architecture.md D7, done in simulation first).

MAX11125 BFM on the ADC pins, a UART receiver on ftdi_rxd, commands sent on ftdi_txd.
Every packet is decoded with host/python_monitor/packet.py and compared with
psp_models.pipeline — the same check scripts/hw_test.py performs on the real board.
"""
import math
from collections import defaultdict
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Timer

from bfm.max11125_model import Max11125Model
from common.fields import REPO_ROOT
from common.runner import run_ip
from common.uart import uart_recv, uart_send
from host.python_monitor.packet import (CTRL_PIPE_RST, CTRL_SRC_PATTERN, F_CHID_ERR, F_OVERRUN,
                                        F_SRC_PAT, REG_CTRL, PacketDecoder, Sample, encode_cmd)
from psp_models.pipeline import Pattern, expected_records

BIT_NS = 1000.0


def analog(ch, t_ns):
    """Slow sine per channel, different phase/offset: 1 kHz sampling sees a smooth signal."""
    return int(2048 + 1500 * math.sin(2 * math.pi * 7 * t_ns * 1e-9 + ch) + 100 * ch) % 4096


class UartSink:
    def __init__(self, sig):
        self.sig, self.bytes = sig, bytearray()

    async def run(self):
        while True:
            self.bytes += await uart_recv(self.sig, 1, BIT_NS)


def check_samples(samples, src):
    per = defaultdict(list)
    for s in samples:
        per[s.channel].append(s)
    assert set(per) == {0, 1, 2}
    exp = expected_records({c: [s.raw for s in ss] for c, ss in per.items()})
    for c, ss in per.items():
        assert [s.seq for s in ss] == [k & 0xFF for k in range(len(ss))], f"ch{c} SEQ gap"
        for k, (s, e) in enumerate(zip(ss, exp[c])):
            got = (s.iir, s.fir, s.rms, s.dpdt, s.flags)
            want = (e.iir, e.fir, e.rms, e.dpdt, e.contact | e.event << 1 | (F_SRC_PAT if src else 0))
            assert got == want, f"ch{c} #{k}: {got} != {want}"
        assert not any(s.flags & (F_OVERRUN | F_CHID_ERR) for s in ss)
    return per


@cocotb.test()
async def full_chip_adc_then_pattern(dut):
    cocotb.start_soon(Clock(dut.clk_25mhz, 40, unit="ns").start())
    dut.btn.value = 0
    dut.ftdi_txd.value = 1
    bfm = Max11125Model(dut.adc_csn, dut.adc_sclk, dut.adc_mosi, dut.adc_miso, analog)
    bfm.start()
    sink = UartSink(dut.ftdi_rxd)
    cocotb.start_soon(sink.run())
    await ClockCycles(dut.clk_25mhz, 300)
    assert int(dut.wifi_gpio0.value) == 1

    # --- phase 1: ADC source, from POR ---------------------------------------------
    await Timer(25, unit="ms")
    dec = PacketDecoder()
    samples = [s for s in dec.feed(bytes(sink.bytes)) if isinstance(s, Sample)]
    assert dec.errors == 0 and len(samples) >= 60, (dec.errors, len(samples))
    per = check_samples(samples, src=0)
    # RAW equals what the BFM converted (frames after the 3 init frames)
    adc = defaultdict(list)
    for f in bfm.frames[3:]:
        adc[f["ch"]].append(f["code"])
    for c, ss in per.items():
        assert [s.raw for s in ss] == adc[c][:len(ss)]
    assert not bfm.violations, bfm.violations[:3]

    # --- phase 2: switch to test pattern with a pipeline reset --------------------------
    await uart_send(dut.ftdi_txd, encode_cmd(REG_CTRL, CTRL_SRC_PATTERN | CTRL_PIPE_RST), BIT_NS)
    mark = len(sink.bytes)
    await Timer(25, unit="ms")
    dec2 = PacketDecoder()
    after = [s for s in dec2.feed(bytes(sink.bytes[mark:])) if isinstance(s, Sample)]
    after = after[next(i for i, s in enumerate(after) if s.flags & F_SRC_PAT):]
    pat = Pattern()
    assert [s.raw for s in after] == [pat.next(s.channel) for s in after]
    check_samples(after, src=1)
    assert int(dut.led.value) & 0b0010_0000, "LED5 (pattern source) should be on"


def test_top_ulx3s_smoke():
    run_ip("top_ulx3s", test_module="test_top_ulx3s",
           parameters={"FIR_COEF": f'"{REPO_ROOT / "rtl" / "dsp" / "fir_coef.hex"}"'})
