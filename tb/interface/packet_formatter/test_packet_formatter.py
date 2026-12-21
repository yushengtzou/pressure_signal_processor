"""cocotb tests for packet_formatter — docs/ip/packet_formatter/spec.md §8 (V1–V5).

Decoding uses host/python_monitor/packet.py (the PC-side decoder), so a pass also checks the host.
"""
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ReadOnly, RisingEdge

from common.fields import FieldDriver, FieldMonitor, wait_items
from common.runner import run_ip, skip_if_stub
from common.stream import reset
from host.python_monitor.packet import PacketDecoder, Sample, crc8, encode_sample

IP = "packet_formatter"
pytestmark = skip_if_stub(IP)
FIELDS = ["ch", "seq", "raw", "iir", "fir", "rms", "dpdt", "flags"]


async def setup(dut, idle=0.0, stall=0.0, seed=0):
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())
    drv = FieldDriver(dut, "s", FIELDS, idle_prob=idle, seed=seed)
    mon = FieldMonitor(dut, "m", ["data"], stall_prob=stall, seed=seed + 1)
    await reset(dut)
    mon.start()
    return drv, mon


def rand_rec(rng):
    return {"ch": rng.randrange(3), "seq": rng.randrange(256), "raw": rng.randrange(4096),
            "iir": rng.randrange(4096), "fir": rng.randrange(4096), "rms": rng.randrange(4096),
            "dpdt": rng.randrange(-4096, 4096), "flags": rng.randrange(128)}


async def check(dut, drv, mon, recs):
    await drv.send(recs)
    await wait_items(mon, 15 * len(recs), dut.clk, 60 * len(recs) + 100)
    stream = bytes(m["data"] for m in mon.items)
    exp = b"".join(encode_sample(Sample(r["ch"], r["seq"], r["raw"], r["iir"], r["fir"], r["rms"],
                                        r["dpdt"], r["flags"])) for r in recs)
    assert stream == exp
    dec = PacketDecoder()
    got = [s for s in dec.feed(stream) if isinstance(s, Sample)]
    assert dec.errors == 0 and len(got) == len(recs)
    for s, r in zip(got, recs):
        assert (s.channel, s.seq, s.raw, s.iir, s.fir, s.rms, s.dpdt, s.flags) == tuple(r[k] for k in FIELDS)


@cocotb.test()
async def v1_reset(dut):
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())
    dut.s_valid.value = 0
    dut.m_ready.value = 1
    dut.rst.value = 1
    await RisingEdge(dut.clk)
    await RisingEdge(dut.clk)
    await ReadOnly()
    assert int(dut.s_ready.value) == 0 and int(dut.m_valid.value) == 0


@cocotb.test()
async def v2_random_records(dut):
    drv, mon = await setup(dut)
    rng = random.Random(1)
    await check(dut, drv, mon, [rand_rec(rng) for _ in range(500)])


@cocotb.test()
async def v3_crc_check_value(dut):
    assert crc8(b"123456789") == 0xF4


@cocotb.test()
async def v4_backpressure(dut):
    drv, mon = await setup(dut, idle=0.3, stall=0.6, seed=4)
    rng = random.Random(4)
    await check(dut, drv, mon, [rand_rec(rng) for _ in range(200)])


@cocotb.test()
async def v5_extremes(dut):
    drv, mon = await setup(dut)
    recs = [{"ch": c, "seq": s, "raw": v, "iir": v, "fir": v, "rms": v, "dpdt": d, "flags": f}
            for c, s, v, d, f in [(0, 0, 0, -4096, 0), (2, 255, 4095, 4095, 127), (1, 0xA5, 0xA5, 0xA5, 0x25)]]
    await check(dut, drv, mon, recs)


def test_packet_formatter_sim():
    run_ip(IP, test_module="test_packet_formatter")
