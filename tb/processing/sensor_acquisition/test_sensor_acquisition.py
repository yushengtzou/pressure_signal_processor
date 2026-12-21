"""cocotb tests for sensor_acquisition — docs/ip/sensor_acquisition/spec.md §8 (V1–V5)."""
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge

from bfm.max11125_model import Max11125Model
from common.fields import FieldMonitor
from common.runner import run_ip, skip_if_stub
from common.stream import reset

IP = "sensor_acquisition"
pytestmark = skip_if_stub(IP)
HERE = Path(__file__).resolve().parent
RTL = HERE.parents[2] / "rtl"


def analog(ch, t_ns):
    """Distinct, time-varying waveform per channel: code depends on channel and sample time."""
    return (int(t_ns // 1000) * (ch + 3) + 1000 * ch) % 4096


async def setup(dut, stall=0.0):
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())
    dut.sample_tick.value = 0
    bfm = Max11125Model(dut.csn, dut.sclk, dut.mosi, dut.miso_pin, analog)
    bfm.start()
    mon = FieldMonitor(dut, "m", ["chan", "data"], stall_prob=stall, seed=3)
    await reset(dut)
    mon.start()
    return bfm, mon


async def ticks(dut, n, period=25000):
    for _ in range(n):
        await ClockCycles(dut.clk, period - 1)
        dut.sample_tick.value = 1
        await RisingEdge(dut.clk)
        dut.sample_tick.value = 0


def expected(bfm):
    """Every frame after the 3 init frames returns the channel sampled at its own CS fall."""
    return [{"chan": f["ch"], "data": f["code"]} for f in bfm.frames[3:]]


@cocotb.test()
async def v1_init_sequence(dut):
    bfm, mon = await setup(dut)
    await ClockCycles(dut.clk, 2000)
    assert bfm.commands == [0x0040, 0x0804, 0x0804], [hex(c) for c in bfm.commands]
    assert not mon.items and not bfm.violations


@cocotb.test()
async def v2_round_robin(dut):
    bfm, mon = await setup(dut)
    await ticks(dut, 10, period=3000)
    await ClockCycles(dut.clk, 3000)
    assert [m["chan"] for m in mon.items] == [0, 1, 2] * 10
    assert mon.items == expected(bfm)
    assert int(dut.overrun.value) == 0 and int(dut.chid_err.value) == 0 and not bfm.violations


@cocotb.test()
async def v3_backpressure(dut):
    bfm, mon = await setup(dut, stall=0.9)
    await ticks(dut, 10, period=6000)
    await ClockCycles(dut.clk, 6000)
    assert len(mon.items) == 30 and mon.items == expected(bfm)
    assert int(dut.overrun.value) == 0


@cocotb.test()
async def v4_overrun(dut):
    bfm, mon = await setup(dut)
    await ticks(dut, 2, period=3000)
    await ClockCycles(dut.clk, 100)
    dut.sample_tick.value = 1                    # tick while the round is in progress
    await RisingEdge(dut.clk)
    dut.sample_tick.value = 0
    await ClockCycles(dut.clk, 1000)
    await ticks(dut, 1, period=3000)
    await ClockCycles(dut.clk, 3000)
    assert int(dut.overrun.value) == 1
    assert len(mon.items) == 9 and mon.items == expected(bfm)


@cocotb.test()
async def v5_bad_chan_id(dut):
    bfm, mon = await setup(dut)
    await ticks(dut, 1, period=3000)
    await ClockCycles(dut.clk, 1000)
    bfm.override_chan_id = 5
    await ticks(dut, 1, period=3000)
    await ClockCycles(dut.clk, 1000)
    assert int(dut.chid_err.value) == 1
    assert len(mon.items) == 3                   # the round with CHAN_ID = 5 is dropped


def test_sensor_acquisition_sim():
    run_ip(IP, test_module="test_sensor_acquisition", toplevel="acq_tb",
           extra_sources=[HERE / "acq_tb.sv", RTL / "interface/spi_master.sv", RTL / "common/sync_2ff.sv"])
