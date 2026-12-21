"""cocotb tests for spi_master — docs/ip/spi_master/spec.md §8 (V1–V7), against the MAX11125 BFM.

The testbench wrapper spi_tb.sv adds the same 2-FF MISO synchroniser that top_ulx3s uses.
"""
import random
from pathlib import Path

import cocotb
import pytest
from cocotb.clock import Clock
from cocotb.triggers import ReadOnly, RisingEdge

from bfm.max11125_model import Max11125Model
from common.runner import run_ip, skip_if_stub
from common.stream import reset

IP = "spi_master"
pytestmark = skip_if_stub(IP)
HERE = Path(__file__).resolve().parent
CLK_NS = 40


async def setup(dut, analog=None):
    cocotb.start_soon(Clock(dut.clk, CLK_NS, unit="ns").start())
    dut.start.value = 0
    dut.tx_data.value = 0
    rng = random.Random(11)
    bfm = Max11125Model(dut.csn, dut.sclk, dut.mosi, dut.miso_pin,
                        analog or (lambda ch, t: rng.randrange(4096)))
    bfm.start()
    await reset(dut)
    return bfm


async def xfer(dut, word):
    while int(dut.busy.value):
        await RisingEdge(dut.clk)
    dut.start.value = 1
    dut.tx_data.value = word
    await RisingEdge(dut.clk)
    dut.start.value = 0
    while True:
        await RisingEdge(dut.clk)
        if int(dut.done.value):
            return int(dut.rx_data.value)


def check_timing(dut, bfm):
    div = int(dut.CLK_DIV.value)
    h_ns = div // 2 * CLK_NS
    assert not bfm.violations, bfm.violations[:5]
    for i, f in enumerate(bfm.frames):
        assert all(abs(p - div * CLK_NS) < 1e-6 for p in f["periods"]), (i, sorted(set(f["periods"])), len(f["periods"]))
        assert f["lead"] >= h_ns, (i, f["lead"])
        if i:
            assert f["t"] - bfm.frames[i - 1]["t_rise"] >= 2 * h_ns, i


@cocotb.test()
async def v1_reset_idle(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_NS, unit="ns").start())
    dut.start.value = 0
    dut.miso_pin.value = 0
    await reset(dut)
    await ReadOnly()
    assert (int(dut.csn.value), int(dut.sclk.value), int(dut.busy.value), int(dut.done.value)) == (1, 1, 0, 0)


@cocotb.test()
async def v2_v5_random_frames(dut):
    bfm = await setup(dut)
    rng = random.Random(5)
    # first select manual mode with CHAN_ID so DOUT carries a channel address, then random words
    words = [0x0804 | (rng.randrange(3) << 7) for _ in range(50)] + [rng.randrange(1 << 16) for _ in range(150)]
    rx = [await xfer(dut, w) for w in words]
    assert bfm.commands == words
    assert rx == [f["dout"] for f in bfm.frames]
    check_timing(dut, bfm)


@cocotb.test()
async def v3_v4_back_to_back_and_timing(dut):
    bfm = await setup(dut)
    words = [0x0804, 0x0884, 0x0904] * 10
    rx = []
    for w in words:                     # start in the same cycle done is seen
        rx.append(await xfer(dut, w))
    assert bfm.commands == words
    assert [r >> 12 for r in rx[1:]] == [(w >> 7) & 3 for w in words[:-1]]   # manual mode: next frame
    check_timing(dut, bfm)


@cocotb.test()
async def v6_start_while_busy_ignored(dut):
    bfm = await setup(dut)
    dut.start.value = 1
    dut.tx_data.value = 0x0884
    await RisingEdge(dut.clk)
    dut.tx_data.value = 0xFFFF              # held start during busy must be ignored
    for _ in range(40):
        await RisingEdge(dut.clk)
    dut.start.value = 0
    while not int(dut.done.value):
        await RisingEdge(dut.clk)
    for _ in range(20):
        await RisingEdge(dut.clk)
    assert bfm.commands == [0x0884]


@pytest.mark.parametrize("div", [8, 6])
def test_spi_master_sim(div):
    run_ip(IP, test_module="test_spi_master", parameters={"CLK_DIV": div},
           extra_sources=[HERE / "spi_tb.sv", HERE.parents[2] / "rtl/common/sync_2ff.sv"], toplevel="spi_tb")
