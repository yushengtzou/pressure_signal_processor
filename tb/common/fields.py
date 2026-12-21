"""Multi-field valid/ready helpers for cocotb (infrastructure only, no IP logic).

  drv = FieldDriver(dut, "s", ["data", "ch"], idle_prob=0.3)
  await drv.send([{"data": 5, "ch": 1}, ...])
  mon = FieldMonitor(dut, "m", ["data", "ch"], signed={"data"}, stall_prob=0.3); mon.start()
  mon.items -> list of dicts, one per m_valid && m_ready
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

import cocotb
from cocotb.triggers import RisingEdge

REPO_ROOT = Path(__file__).resolve().parents[2]
for p in (REPO_ROOT / "models", REPO_ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


def _sig(dut, prefix, name):
    return getattr(dut, f"{prefix}_{name}")


class FieldDriver:
    def __init__(self, dut, prefix, fields, idle_prob=0.0, seed=0, valid="valid", ready="ready"):
        self.clk = dut.clk
        self.valid = _sig(dut, prefix, valid)
        self.ready = _sig(dut, prefix, ready)
        self.sigs = {f: _sig(dut, prefix, f) for f in fields}
        self.idle_prob = idle_prob
        self.rng = random.Random(seed)
        self.valid.value = 0

    async def send(self, items):
        for it in items:
            while self.rng.random() < self.idle_prob:
                self.valid.value = 0
                await RisingEdge(self.clk)
            self.valid.value = 1
            for k, v in it.items():
                self.sigs[k].value = v
            while True:
                await RisingEdge(self.clk)
                if int(self.ready.value):
                    break
        self.valid.value = 0


class FieldMonitor:
    def __init__(self, dut, prefix, fields, signed=(), stall_prob=0.0, seed=1,
                 valid="valid", ready="ready"):
        self.clk = dut.clk
        self.valid = _sig(dut, prefix, valid)
        self.ready = _sig(dut, prefix, ready)
        self.sigs = {f: _sig(dut, prefix, f) for f in fields}
        self.signed = set(signed)
        self.stall_prob = stall_prob
        self.rng = random.Random(seed)
        self.items: list[dict] = []
        self.ready.value = 1

    def start(self):
        cocotb.start_soon(self._run())
        return self

    async def _run(self):
        while True:
            self.ready.value = 0 if self.rng.random() < self.stall_prob else 1
            await RisingEdge(self.clk)
            if int(self.valid.value) and int(self.ready.value):
                self.items.append({k: _val(s, k in self.signed) for k, s in self.sigs.items()})


async def wait_items(mon, n, clk, timeout):
    for _ in range(timeout):
        if len(mon.items) >= n:
            return
        await RisingEdge(clk)
    raise AssertionError(f"timeout: got {len(mon.items)} of {n} outputs")


def _val(sig, signed):
    v = sig.value
    if len(sig) == 1:
        return int(v)
    return v.to_signed() if signed else v.to_unsigned()
