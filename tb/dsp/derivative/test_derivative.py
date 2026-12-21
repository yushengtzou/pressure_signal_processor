"""cocotb tests for derivative — docs/ip/derivative/spec.md §8 (V1–V7)."""
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ReadOnly, RisingEdge

from common.fields import FieldDriver, FieldMonitor, wait_items
from common.runner import run_ip, skip_if_stub
from common.stream import reset
from psp_models.derivative import Derivative

IP = "derivative"
pytestmark = skip_if_stub(IP)


async def setup(dut, idle=0.0, stall=0.0, seed=0):
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())
    drv = FieldDriver(dut, "s", ["data", "ch"], idle_prob=idle, seed=seed)
    mon = FieldMonitor(dut, "m", ["data", "ch"], signed={"data"}, stall_prob=stall, seed=seed + 1)
    await reset(dut)
    mon.start()
    return drv, mon


async def check(dut, drv, mon, items, model=None):
    model = model or Derivative()
    start = len(mon.items)
    await drv.send(items)
    await wait_items(mon, start + len(items), dut.clk, 10 * len(items) + 50)
    for i, (it, got) in enumerate(zip(items, mon.items[start:])):
        exp = model.step(it["ch"], it["data"])
        assert got == {"data": exp, "ch": it["ch"]}, f"#{i} {it}: {got} != {exp}"
    return model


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


@cocotb.test()
async def v2_random(dut):
    drv, mon = await setup(dut)
    rng = random.Random(3)
    await check(dut, drv, mon, [{"ch": rng.randrange(3), "data": rng.randrange(4096)} for _ in range(3000)])


@cocotb.test()
async def v3_v4_fullscale_and_first_sample(dut):
    drv, mon = await setup(dut)
    items = [{"ch": c, "data": 2000} for c in range(3)]
    items += [{"ch": 0, "data": v} for v in (0, 4095, 0, 4095)]
    await check(dut, drv, mon, items)
    assert [g["data"] for g in mon.items[:3]] == [0, 0, 0]
    assert [g["data"] for g in mon.items[3:]] == [-2000, 4095, -4095, 4095]


@cocotb.test()
async def v5_backpressure(dut):
    drv, mon = await setup(dut, idle=0.5, stall=0.5, seed=5)
    rng = random.Random(5)
    await check(dut, drv, mon, [{"ch": rng.randrange(3), "data": rng.randrange(4096)} for _ in range(800)])


@cocotb.test()
async def v6_reset_midway(dut):
    drv, mon = await setup(dut)
    await check(dut, drv, mon, [{"ch": c, "data": 100 * c + 5} for c in range(3)] * 3)
    dut.rst.value = 1
    await RisingEdge(dut.clk)
    dut.rst.value = 0
    await RisingEdge(dut.clk)
    await check(dut, drv, mon, [{"ch": c, "data": 3000} for c in range(3)])   # fresh model
    assert all(g["data"] == 0 for g in mon.items[-3:])


@cocotb.test()
async def v7_channel_isolation(dut):
    drv, mon = await setup(dut)
    items = []
    for n in range(100):
        items += [{"ch": c, "data": (n * (c + 1) * 13) % 4096} for c in range(3)]
    await check(dut, drv, mon, items)


def test_derivative_sim():
    run_ip(IP, test_module="test_derivative")
