"""cocotb tests for rms_engine — docs/ip/rms_engine/spec.md §8 (V1–V8).

Golden model: psp_models.rms (written from spec §6 / microarch, not from RTL).
"""
import math
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, ReadOnly, RisingEdge

from common.fields import FieldDriver, FieldMonitor, wait_items
from common.runner import run_ip, skip_if_stub
from common.stream import reset
from psp_models.rms import Rms, isqrt24, rms_sliding_float

IP = "rms_engine"
pytestmark = skip_if_stub(IP)


async def setup(dut, idle=0.0, stall=0.0, seed=0):
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())
    drv = FieldDriver(dut, "s", ["data", "ch"], idle_prob=idle, seed=seed)
    mon = FieldMonitor(dut, "m", ["data", "ch"], stall_prob=stall, seed=seed + 1)
    await reset(dut)
    mon.start()
    return drv, mon


async def run_and_check(dut, drv, mon, items):
    await drv.send(items)
    await wait_items(mon, len(items), dut.clk, 40 * len(items) + 100)
    model = Rms()
    for i, (it, got) in enumerate(zip(items, mon.items)):
        exp = model.step(it["ch"], it["data"])
        assert got == {"data": exp, "ch": it["ch"]}, f"#{i} {it}: got {got}, expected {exp}"


@cocotb.test()
async def v1_reset_state(dut):
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())
    dut.s_valid.value = 0
    dut.m_ready.value = 1
    dut.rst.value = 1
    for _ in range(3):
        await RisingEdge(dut.clk)
        await ReadOnly()
        assert int(dut.s_ready.value) == 0 and int(dut.m_valid.value) == 0
    await RisingEdge(dut.clk)
    dut.rst.value = 0
    await RisingEdge(dut.clk)
    await ReadOnly()
    assert int(dut.s_ready.value) == 1
    await ClockCycles(dut.clk, 50)
    assert int(dut.m_valid.value) == 0


@cocotb.test()
async def v2_random_golden_and_float(dut):
    drv, mon = await setup(dut)
    rng = random.Random(2)
    items = [{"ch": rng.randrange(3), "data": rng.randrange(4096)} for _ in range(1500)]
    await run_and_check(dut, drv, mon, items)
    for ch in range(3):          # R4: 0 <= float - hw < 1 (exact window math, floor twice)
        xs = [it["data"] for it in items if it["ch"] == ch]
        hw = [g["data"] for it, g in zip(items, mon.items) if it["ch"] == ch]
        for f, h in zip(rms_sliding_float(xs, 32), hw):
            assert 0 <= f - h < 1, (f, h)


@cocotb.test()
async def v3_v4_dc_exact_and_fullscale(dut):
    drv, mon = await setup(dut)
    items = []
    for a in (0, 1, 2047, 4095):
        items += [{"ch": 0, "data": a}] * 40
    await run_and_check(dut, drv, mon, items)
    for k, a in enumerate((0, 1, 2047, 4095)):
        assert mon.items[40 * k + 39]["data"] == a, f"DC {a} not exact after the window filled"


@cocotb.test()
async def v5_sine(dut):
    drv, mon = await setup(dut)
    xs = [round(2048 + 1500 * math.sin(2 * math.pi * 10 * n / 1000)) for n in range(300)]
    await run_and_check(dut, drv, mon, [{"ch": 1, "data": x} for x in xs])
    for f, g in zip(rms_sliding_float(xs, 32), mon.items):
        assert 0 <= f - g["data"] < 1


@cocotb.test()
async def v6_step_warmup(dut):
    drv, mon = await setup(dut)
    await run_and_check(dut, drv, mon, [{"ch": 2, "data": 3000}] * 40)
    outs = [g["data"] for g in mon.items]
    assert outs == sorted(outs) and outs[31] == 3000 and outs[0] == isqrt24(3000 * 3000 >> 5)


@cocotb.test()
async def v7_backpressure_bubbles(dut):
    drv, mon = await setup(dut, idle=0.4, stall=0.5, seed=7)
    rng = random.Random(7)
    await run_and_check(dut, drv, mon, [{"ch": rng.randrange(3), "data": rng.randrange(4096)} for _ in range(400)])


@cocotb.test()
async def v8_channel_isolation(dut):
    drv, mon = await setup(dut)
    items = []
    for n in range(120):
        items += [{"ch": 0, "data": 1234},
                  {"ch": 1, "data": round(2048 + 1000 * math.sin(n / 5))},
                  {"ch": 2, "data": 0 if n < 60 else 4000}]
    await run_and_check(dut, drv, mon, items)


@cocotb.test()
async def latency_is_15(dut):
    """spec §5-9 / microarch: accept → m_valid = 15 cycles."""
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())
    dut.s_valid.value = 0
    dut.m_ready.value = 1
    await reset(dut)
    dut.s_valid.value, dut.s_data.value, dut.s_ch.value = 1, 100, 0
    await RisingEdge(dut.clk)          # accepted here
    dut.s_valid.value = 0
    n = 0
    while True:
        await RisingEdge(dut.clk)
        n += 1
        if int(dut.m_valid.value):
            break
    assert n == 15, n


def test_rms_engine_sim():
    run_ip(IP, test_module="test_rms_engine")
