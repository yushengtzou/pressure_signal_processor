"""cocotb tests for dsp_sequencer — docs/ip/dsp_sequencer/spec.md §7 (V1–V5).

The wrapper seq_tb.sv contains the real biquad_iir, fir_filter, rms_engine, derivative and
contact_detector, so this is the DSP-chain integration test. Golden: psp_models.pipeline.
"""
import random
from collections import defaultdict
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge

from common.fields import FieldDriver, FieldMonitor, wait_items
from common.runner import run_ip, skip_if_stub
from common.stream import reset
from psp_models.contact import Cfg
from psp_models.pipeline import Pattern, expected_records

IP = "dsp_sequencer"
pytestmark = skip_if_stub(IP)
HERE = Path(__file__).resolve().parent
RTL = HERE.parents[2] / "rtl"
REC = ["ch", "seq", "raw", "iir", "fir", "rms", "dpdt", "flags"]


async def setup(dut, cfg=Cfg(), src=0, idle=0.0, stall=0.0, seed=0):
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())
    dut.cfg_src.value = src
    dut.st_overrun.value = 0
    dut.st_chid_err.value = 0
    dut.cfg_on_th.value, dut.cfg_off_th.value = cfg.on_th, cfg.off_th
    dut.cfg_rise_th.value, dut.cfg_debounce.value = cfg.rise_th, cfg.debounce
    drv = FieldDriver(dut, "s", ["ch", "data"], idle_prob=idle, seed=seed)
    mon = FieldMonitor(dut, "r", REC, signed={"dpdt"}, stall_prob=stall, seed=seed + 1)
    await reset(dut)
    mon.start()
    return drv, mon


def check(records, cfg=Cfg(), src=0):
    per = defaultdict(list)
    for r in records:
        per[r["ch"]].append(r)
    exp = expected_records({c: [r["raw"] for r in rs] for c, rs in per.items()}, cfg)
    for c, rs in per.items():
        for k, (r, e) in enumerate(zip(rs, exp[c])):
            want = {"iir": e.iir, "fir": e.fir, "rms": e.rms, "dpdt": e.dpdt,
                    "flags": e.contact | e.event << 1 | src << 4, "seq": k & 0xFF}
            got = {key: r[key] for key in want}
            assert got == want, f"ch{c} #{k} raw={r['raw']}: got {got}, want {want}"


@cocotb.test()
async def v1_random_raw_vs_golden(dut):
    drv, mon = await setup(dut)
    rng = random.Random(1)
    items = []
    for n in range(400):                                 # steps + noise, so contact events occur
        for c in range(3):
            base = 3500 if (n // 60 + c) % 2 else 400
            items.append({"ch": c, "data": max(0, min(4095, base + rng.randrange(-200, 200)))})
    await drv.send(items)
    await wait_items(mon, len(items), dut.clk, 300 * len(items))
    assert [r["raw"] for r in mon.items] == [i["data"] for i in items]
    check(mon.items)
    assert any(r["flags"] & 2 for r in mon.items) and any(r["flags"] & 4 for r in mon.items)
    assert int(dut.err_ch.value) == 0


@cocotb.test()
async def v2_test_pattern(dut):
    drv, mon = await setup(dut, src=1)
    items = [{"ch": c, "data": 7} for _ in range(600) for c in range(3)]
    await drv.send(items)
    await wait_items(mon, len(items), dut.clk, 300 * len(items))
    pat = Pattern()
    assert [r["raw"] for r in mon.items] == [pat.next(i["ch"]) for i in items]
    check(mon.items, src=1)


@cocotb.test()
async def v3_backpressure(dut):
    drv, mon = await setup(dut, idle=0.5, stall=0.7, seed=3)
    rng = random.Random(3)
    items = [{"ch": rng.randrange(3), "data": rng.randrange(4096)} for _ in range(600)]
    await drv.send(items)
    await wait_items(mon, len(items), dut.clk, 600 * len(items))
    assert [(r["ch"], r["raw"]) for r in mon.items] == [(i["ch"], i["data"]) for i in items]
    check(mon.items)


@cocotb.test()
async def v4_cycles_per_sample(dut):
    drv, mon = await setup(dut)
    await drv.send([{"ch": 0, "data": 100}])
    t0 = 0
    while not int(dut.r_valid.value):
        await RisingEdge(dut.clk)
        t0 += 1
    dut._log.info(f"accept → record valid: {t0} cycles")
    assert t0 <= 200, t0


@cocotb.test()
async def v5_reset_midway(dut):
    drv, mon = await setup(dut, src=1)
    await drv.send([{"ch": c, "data": 0} for _ in range(50) for c in range(3)])
    await ClockCycles(dut.clk, 500)
    dut.rst.value = 1
    await RisingEdge(dut.clk)
    dut.rst.value = 0
    await RisingEdge(dut.clk)
    start = len(mon.items)
    items = [{"ch": c, "data": 0} for _ in range(100) for c in range(3)]
    await drv.send(items)
    await wait_items(mon, start + len(items), dut.clk, 300 * len(items))
    after = mon.items[start:]
    pat = Pattern()
    assert [r["raw"] for r in after] == [pat.next(i["ch"]) for i in items]
    check(after, src=1)


def test_dsp_sequencer_sim():
    run_ip(IP, test_module="test_dsp_sequencer", toplevel="seq_tb",
           parameters={"FIR_COEF": f'"{RTL / "dsp" / "fir_coef.hex"}"'},
           extra_sources=[HERE / "seq_tb.sv", RTL / "dsp/biquad_iir.sv", RTL / "dsp/fir_filter.sv",
                          RTL / "dsp/rms_engine.sv", RTL / "dsp/derivative.sv",
                          RTL / "processing/contact_detector.sv"])
