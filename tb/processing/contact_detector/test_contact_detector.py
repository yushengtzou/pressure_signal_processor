"""cocotb tests for contact_detector — docs/ip/contact_detector/spec.md §8 (V1–V8)."""
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge

from common.fields import FieldDriver, FieldMonitor, wait_items
from common.runner import run_ip, skip_if_stub
from common.stream import reset
from psp_models.contact import EV_OFF, EV_ON, EV_RISE, Cfg, Contact

IP = "contact_detector"
pytestmark = skip_if_stub(IP)


def apply_cfg(dut, cfg):
    dut.cfg_on_th.value = cfg.on_th
    dut.cfg_off_th.value = cfg.off_th
    dut.cfg_rise_th.value = cfg.rise_th
    dut.cfg_debounce.value = cfg.debounce


async def setup(dut, cfg=Cfg(), idle=0.0, stall=0.0, seed=0):
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())
    apply_cfg(dut, cfg)
    drv = FieldDriver(dut, "s", ["ch", "pressure", "dpdt"], idle_prob=idle, seed=seed)
    mon = FieldMonitor(dut, "m", ["ch", "event", "contact"], stall_prob=stall, seed=seed + 1)
    await reset(dut)
    mon.start()
    return drv, mon


async def check(dut, drv, mon, items, cfg, model):
    start = len(mon.items)
    await drv.send(items)
    await wait_items(mon, start + len(items), dut.clk, 10 * len(items) + 50)
    for i, (it, got) in enumerate(zip(items, mon.items[start:])):
        ev, c = model.step(it["ch"], it["pressure"], it["dpdt"], cfg)
        assert got == {"ch": it["ch"], "event": ev, "contact": c}, f"#{i} {it}: {got} != {(ev, c)}"


def trace(kind, n, rng):
    """Synthetic pressure traces with matching first differences."""
    p = []
    for k in range(n):
        if kind == "square":
            v = 3500 if (k // 50) % 2 else 500
        elif kind == "ramp":
            v = (k * 37) % 4096
        else:   # noisy square that dithers around the thresholds
            v = (2400 if (k // 40) % 2 else 1600) + rng.randrange(-6, 7)
        p.append(max(0, min(4095, v)))
    d = [0] + [b - a for a, b in zip(p, p[1:])]
    return p, d


@cocotb.test()
async def v1_reset_state(dut):
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())
    apply_cfg(dut, Cfg())
    dut.s_valid.value = 0
    dut.m_ready.value = 1
    dut.rst.value = 1
    await RisingEdge(dut.clk)
    await RisingEdge(dut.clk)
    assert int(dut.s_ready.value) == 0 and int(dut.m_valid.value) == 0
    dut.rst.value = 0
    await RisingEdge(dut.clk)
    await RisingEdge(dut.clk)
    assert int(dut.s_ready.value) == 1 and int(dut.contact_state.value) == 0


@cocotb.test()
async def v2_synthetic_traces(dut):
    cfg = Cfg()
    drv, mon = await setup(dut, cfg)
    rng = random.Random(4)
    tr = [trace(k, 600, rng) for k in ("square", "ramp", "noisy")]
    items = [{"ch": c, "pressure": tr[c][0][k], "dpdt": tr[c][1][k]} for k in range(600) for c in range(3)]
    await check(dut, drv, mon, items, cfg, Contact())
    evs = [g["event"] for g in mon.items]
    assert any(e & EV_ON for e in evs) and any(e & EV_OFF for e in evs) and any(e & EV_RISE for e in evs)


@cocotb.test()
async def v3_hysteresis_no_events(dut):
    cfg = Cfg()
    drv, mon = await setup(dut, cfg)
    items = [{"ch": 0, "pressure": 1601 + (k * 97) % 798, "dpdt": 0} for k in range(200)]
    await check(dut, drv, mon, items, cfg, Contact())
    assert all(g["event"] == 0 for g in mon.items)


@cocotb.test()
async def v4_debounce_and_v8_zero(dut):
    for deb in (0, 1, 3, 15):
        cfg = Cfg(debounce=deb)
        apply_cfg(dut, cfg) if deb else None
        if deb == 0:
            drv, mon = await setup(dut, cfg)
        model = Contact()
        dut.rst.value = 1
        await RisingEdge(dut.clk)
        dut.rst.value = 0
        await RisingEdge(dut.clk)
        items = []
        need = max(deb, 1)
        for length in range(1, need + 2):           # spikes of length 1 .. deb+1
            items += [{"ch": 1, "pressure": 3000, "dpdt": 0}] * length
            items += [{"ch": 1, "pressure": 1000, "dpdt": 0}] * (need + 1)
        await check(dut, drv, mon, items, cfg, model)


@cocotb.test()
async def v5_rise_rearm(dut):
    cfg = Cfg(rise_th=100)
    drv, mon = await setup(dut, cfg)
    ds = [120, 120, 80, 60, 49, 120, 0, 200]       # rise, held, between, rearm(<50), rise ...
    items = [{"ch": 2, "pressure": 0, "dpdt": d} for d in ds]
    await check(dut, drv, mon, items, cfg, Contact())
    assert [g["event"] for g in mon.items] == [EV_RISE, 0, 0, 0, 0, EV_RISE, 0, EV_RISE]


@cocotb.test()
async def v6_runtime_cfg_change(dut):
    cfg = Cfg()
    drv, mon = await setup(dut, cfg)
    model = Contact()
    rng = random.Random(6)
    p, d = trace("noisy", 300, rng)
    items = [{"ch": 0, "pressure": p[k], "dpdt": d[k]} for k in range(300)]
    await check(dut, drv, mon, items[:150], cfg, model)
    cfg2 = Cfg(on_th=2000, off_th=1900, rise_th=3, debounce=1)
    apply_cfg(dut, cfg2)
    await check(dut, drv, mon, items[150:], cfg2, model)


@cocotb.test()
async def v7_backpressure(dut):
    cfg = Cfg(debounce=2)
    drv, mon = await setup(dut, cfg, idle=0.5, stall=0.5, seed=8)
    rng = random.Random(8)
    tr = [trace(k, 300, rng) for k in ("square", "ramp", "noisy")]
    items = [{"ch": c, "pressure": tr[c][0][k], "dpdt": tr[c][1][k]} for k in range(300) for c in range(3)]
    await check(dut, drv, mon, items, cfg, Contact())


def test_contact_detector_sim():
    run_ip(IP, test_module="test_contact_detector")
