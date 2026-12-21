"""cocotb tests for biquad_iir.

Requirements and test rows come from docs/ip/biquad_iir/spec.md §8 (v1.2).
Every accepted input is stepped through the golden model psp_models.biquad.Biquad
(written independently of this RTL). Each output handshake is compared bit-exactly on:
  m_ch, m_data, and the internal Y (y_q), N1 (n1_q) and N2 (t_q[36:0]) held during OUT.
Comparing Y/N1/N2 bit-exactly also proves the RTL narrowings (44 -> 37, 44 -> 21) lost
nothing, because the golden model keeps unbounded integers and range-checks each value.

Not run at full scale here (RTL simulation is ~10^4 samples/s); see the report for scope:
  V4 runs a subset of fixed codes (the model-level run covers all 4096), V5 runs 1,500
  samples per channel per seed instead of 100,000, V9 is not re-run exhaustively (the
  multiplier is not a separate unit); the Y split is exercised by every sample instead.
"""
import math
import random
import sys
from collections import deque

import cocotb
import numpy as np
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer
from cocotb.utils import get_sim_time

from common.runner import REPO_ROOT, run_ip, skip_if_stub

if str(REPO_ROOT / "models") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "models"))
from psp_models.biquad import A1, A2, B0, B1, B2, Biquad  # noqa: E402

IP = "biquad_iir"
pytestmark = skip_if_stub(IP)

CLK_NS = 40                    # 25 MHz
SAMPLE_CLKS = 25_000           # 1 kHz per channel
R3_LATENCY_MAX = 16            # spec R3
R3_INTERVAL_MAX = 18
R2B_MAX = 200_017              # spec R2b, clocks


def now() -> int:
    """Current clock-cycle index (rising edges at multiples of CLK_NS)."""
    return int(get_sim_time(unit="ns")) // CLK_NS


# -----------------------------------------------------------------------------
# Harness: driver + monitor + golden scoreboard
# -----------------------------------------------------------------------------
class Harness:
    def __init__(self, dut):
        self.dut = dut
        self.model = Biquad()
        self.expected = deque()      # (golden Trace, ch, input index, accept cycle)
        self.outputs = []            # dicts, one per output handshake
        self.accept_cycles = []
        self.mismatches = []
        self.n_in = 0
        self.stall = lambda: False   # m_ready policy: True = hold m_ready low this cycle
        self.y_cover = set()         # (Y < 0, Y & 255) seen: split-multiplier coverage

    async def start(self):
        dut = self.dut
        cocotb.start_soon(Clock(dut.clk, CLK_NS, unit="ns").start())
        dut.s_valid.value = 0
        dut.s_data.value = 0
        dut.s_ch.value = 0
        dut.m_ready.value = 1
        await self.reset()
        cocotb.start_soon(self._monitor())

    async def reset(self, cycles=4):
        self.dut.rst.value = 1
        for _ in range(cycles):
            await RisingEdge(self.dut.clk)
        self.dut.rst.value = 0
        self.model.reset()
        self.expected.clear()        # in-flight transaction is cancelled by reset (spec §5)
        await RisingEdge(self.dut.clk)

    async def send(self, items, idle=None):
        """items: iterable of (ch, code). idle(): number of idle cycles before each item."""
        dut = self.dut
        for ch, code in items:
            n_idle = idle() if idle else 0
            if n_idle:
                dut.s_valid.value = 0
                for _ in range(n_idle):
                    await RisingEdge(dut.clk)
            dut.s_valid.value = 1
            dut.s_ch.value = ch
            dut.s_data.value = code
            while True:
                await RisingEdge(dut.clk)          # values read here are the pre-edge ones
                if int(dut.s_ready.value) == 1 and int(dut.rst.value) == 0:
                    break
            t = now()
            self.accept_cycles.append(t)
            self.expected.append((self.model.step(ch, code), ch, self.n_in, t))
            self.n_in += 1
        dut.s_valid.value = 0

    async def _monitor(self):
        dut = self.dut
        first_valid = None
        while True:
            dut.m_ready.value = 0 if self.stall() else 1
            await RisingEdge(dut.clk)
            if int(dut.rst.value) == 1:
                first_valid = None
                continue
            if int(dut.m_valid.value) != 1:
                continue
            if first_valid is None:
                first_valid = now()
            if int(dut.m_ready.value) != 1:
                continue
            rec = dict(ch=int(dut.m_ch.value), out=int(dut.m_data.value),
                       y=dut.y_q.value.to_signed(), n1=dut.n1_q.value.to_signed(),
                       n2=dut.t_q.value.to_signed(), t_valid=first_valid, t_hs=now())
            first_valid = None
            self.y_cover.add((rec["y"] < 0, rec["y"] & 255))
            if not self.expected:
                self.mismatches.append(("unexpected output", rec))
                continue
            exp, ch, idx, t_acc = self.expected.popleft()
            rec.update(idx=idx, t_acc=t_acc, exp=exp)
            got = (rec["ch"], rec["out"], rec["y"], rec["n1"], rec["n2"])
            want = (ch, exp.out, exp.y, exp.d1, exp.d2)
            if got != want:
                self.mismatches.append((idx, got, want))
            self.outputs.append(rec)

    async def drain(self, timeout=20_000):
        for _ in range(timeout):
            if not self.expected:
                return
            await RisingEdge(self.dut.clk)
        raise AssertionError(f"{len(self.expected)} outputs never arrived")

    def check(self, what):
        log = self.dut._log
        log.info("%s: %d outputs, %d mismatches", what, len(self.outputs), len(self.mismatches))
        for m in self.mismatches[:5]:
            log.error("  mismatch (idx, (ch,out,Y,N1,N2) got, want): %s", m)
        assert not self.mismatches, f"{what}: {len(self.mismatches)} mismatches"


async def make(dut):
    h = Harness(dut)
    await h.start()
    return h


def outs(h, ch):
    return [r["out"] for r in h.outputs if r["ch"] == ch]


# -----------------------------------------------------------------------------
# V1: reset, reset mid-computation, reset while output stalled, illegal channel
# -----------------------------------------------------------------------------
@cocotb.test()
async def v1_reset_and_anchor(dut):
    h = await make(dut)
    assert int(dut.s_ready.value) == 1 and int(dut.m_valid.value) == 0
    # Hand-calculated anchor (spec §7): X = 1024 from reset -> Y = 2052 (Q13.8), out = 2056.
    await h.send([(0, 3072), (1, 2048), (2, 2048)])
    await h.drain()
    h.check("V1 anchor")
    assert [r["out"] for r in h.outputs] == [2056, 2048, 2048]
    assert h.outputs[0]["y"] == 2052                # integer Y code, i.e. 8.016 ADC LSB


@cocotb.test()
async def v1_reset_mid_computation(dut):
    h = await make(dut)
    await h.send([(1, 4095)] * 20)                  # make channel 1 state non-zero
    await h.drain()
    # Start a sample, assert reset 5 clocks after the handshake (inside RUN).
    await h.send([(1, 0)])
    for _ in range(5):
        await RisingEdge(dut.clk)
    n_before = len(h.outputs)
    await h.reset()
    for _ in range(30):
        await RisingEdge(dut.clk)
        assert int(dut.m_valid.value) == 0, "output after reset mid-computation"
    assert len(h.outputs) == n_before
    # State was cleared: channel 1 at 2048 must give 2048, like a fresh model.
    await h.send([(1, 2048), (1, 3072)])
    await h.drain()
    h.check("V1 reset mid computation")
    assert [r["out"] for r in h.outputs[n_before:]] == [2048, 2056]


@cocotb.test()
async def v1_reset_while_output_stalled(dut):
    h = await make(dut)
    h.stall = lambda: True                          # downstream never ready
    await h.send([(2, 4095)])
    for _ in range(40):
        await RisingEdge(dut.clk)
    assert int(dut.m_valid.value) == 1
    out_held, ch_held = int(dut.m_data.value), int(dut.m_ch.value)
    for _ in range(100):                            # output must hold under back-pressure
        await RisingEdge(dut.clk)
        assert int(dut.m_valid.value) == 1 and int(dut.s_ready.value) == 0
        assert (int(dut.m_data.value), int(dut.m_ch.value)) == (out_held, ch_held)
    await h.reset()
    assert int(dut.m_valid.value) == 0 and int(dut.s_ready.value) == 1
    h.stall = lambda: False
    await h.send([(2, 2048)])
    await h.drain()
    h.check("V1 reset while stalled")
    assert [r["out"] for r in h.outputs] == [2048]  # stalled output was dropped, state cleared


@cocotb.test()
async def v1_illegal_channel_assertion(dut):
    h = await make(dut)
    assert int(dut.sim_illegal_ch.value) == 0
    await h.send([(0, 2048), (1, 2048), (2, 2048)])
    await h.drain()
    assert int(dut.sim_illegal_ch.value) == 0, "assertion fired on legal channels"
    dut.s_valid.value = 1
    dut.s_ch.value = 3
    await RisingEdge(dut.clk)
    await RisingEdge(dut.clk)
    dut.s_valid.value = 0
    assert int(dut.sim_illegal_ch.value) == 1, "s_ch = 3 did not trip the simulation assertion"
    # Hardware behaviour for s_ch = 3 is undefined by spec; nothing else is checked.


# -----------------------------------------------------------------------------
# V2: R2 steps, single pulses, 0 <-> 4095 full-scale (saturation, no wrap)
# -----------------------------------------------------------------------------
def first_cross(seq, start, up):
    for n, v in enumerate(seq[start:]):
        if (v >= 2048) if up else (v <= 2048):
            return n
    return None


@cocotb.test()
async def v2_steps_pulses_fullscale(dut):
    h = await make(dut)
    up = [1024] * 512 + [3072] * 128               # ch0: R2 rising step
    down = [3072] * 512 + [1024] * 128             # ch1: R2 falling step
    full = ([0] * 512 + [4095] * 512) * 2          # ch2: 0 <-> 4095
    items = []
    for i in range(max(len(up), len(down), len(full))):
        for ch, s in ((0, up), (1, down), (2, full)):
            if i < len(s):
                items.append((ch, s[i]))
    await h.send(items)
    await h.drain()
    h.check("V2 steps / full scale")
    n_up = first_cross(outs(h, 0), 512, True)
    n_dn = first_cross(outs(h, 1), 512, False)
    dut._log.info("R2: rising step first out >= 2048 at n = %s, falling at n = %s (limit 8)", n_up, n_dn)
    assert n_up is not None and n_up <= 8
    assert n_dn is not None and n_dn <= 8
    o2 = outs(h, 2)
    assert min(o2) == 0 and max(o2) == 4095
    ys = [r["y"] for r in h.outputs if r["ch"] == 2]
    dut._log.info("full-scale: Y range %.3f .. %.3f ADC (unclamped), out range %d .. %d",
                  min(ys) / 256 + 2048, max(ys) / 256 + 2048, min(o2), max(o2))
    assert max(ys) / 256 + 2048 > 4095 and min(ys) / 256 + 2048 < 0, "overshoot not reached: clamp untested"

    # single +/- pulses on each channel from a mid-scale baseline
    h.outputs.clear()
    items = []
    for ch, p in ((0, 4095), (1, 0), (2, 4095)):
        items += [(ch, 2048)] * 4 + [(ch, p)] + [(ch, 2048)] * 60
    await h.send(items)
    await h.drain()
    h.check("V2 pulses")


# -----------------------------------------------------------------------------
# V10 / R2b / R3: timing in clocks
# -----------------------------------------------------------------------------
@cocotb.test()
async def v10_r2b_handshake_timing(dut):
    """R2 step on ch0 with real 25,000-clock spacing after n = 0; R2b in clocks."""
    h = await make(dut)
    await h.send([(0, 1024)] * 512)                 # preamble: spacing does not affect values
    await h.drain()
    base = len(h.outputs)
    t0 = None
    for n in range(12):
        await h.send([(0, 3072)])
        if n == 0:
            t0 = h.accept_cycles[-1]
        target = t0 + (n + 1) * SAMPLE_CLKS - 1      # send() accepts on the edge after this one
        await Timer((target - now()) * CLK_NS - CLK_NS // 2, unit="ns")
        await RisingEdge(dut.clk)
    await h.drain()
    h.check("V10")
    rec = next(r for r in h.outputs[base:] if r["out"] >= 2048)
    n = rec["idx"] - 512
    r2b = rec["t_hs"] - t0
    dut._log.info("R2: n = %d (limit 8); R2b = %d clocks (limit %d, %.5f ms); "
                  "R3 latency of that sample = %d clocks", n, r2b, R2B_MAX, r2b * CLK_NS / 1e6,
                  rec["t_valid"] - rec["t_acc"])
    assert n <= 8 and r2b <= R2B_MAX


@cocotb.test()
async def r3_latency_and_interval(dut):
    h = await make(dut)
    rng = random.Random(7)
    await h.send([(i % 3, rng.randrange(4096)) for i in range(300)])
    await h.drain()
    h.check("R3")
    lat = {r["t_valid"] - r["t_acc"] for r in h.outputs}
    gaps = {b - a for a, b in zip(h.accept_cycles, h.accept_cycles[1:])}
    # t_valid is the first edge that samples m_valid = 1, i.e. the earliest output handshake (C11);
    # m_valid itself rises right after C10.
    dut._log.info("R3: accept edge -> first edge with m_valid = %s clocks (limit %d); "
                  "accept interval = %s clocks (limit %d)",
                  sorted(lat), R3_LATENCY_MAX, sorted(gaps), R3_INTERVAL_MAX)
    assert max(lat) <= R3_LATENCY_MAX and max(gaps) <= R3_INTERVAL_MAX


# -----------------------------------------------------------------------------
# V3: tone sweep (bit-exact over every sample incl. warm-up; gain logged)
# -----------------------------------------------------------------------------
FREQS = [1, 10, 20, 30, 50, 60, 100, 200, 490]


def coef_db(f):
    z = np.exp(-2j * np.pi * f / 1000)
    return 20 * math.log10(abs((B0 + B1 * z + B2 * z * z) / (65536 + A1 * z + A2 * z * z)))


@cocotb.test()
async def v3_tone_sweep(dut):
    h = await make(dut)
    n_warm, n_meas = 512, 1000
    n = np.arange(n_warm + n_meas)
    for k in range(0, len(FREQS), 3):
        group = FREQS[k:k + 3]
        await h.reset()
        h.outputs.clear()
        tones = {ch: [int(round(2048 + 1000 * math.sin(2 * math.pi * f * i / 1000))) for i in n]
                 for ch, f in enumerate(group)}
        items = [(ch, tones[ch][i]) for i in n for ch in tones]
        await h.send(items)
        await h.drain()
        h.check(f"V3 {group} Hz")
        for ch, f in enumerate(group):
            x = np.array(tones[ch][n_warm:], float) - 2048
            y = np.array(outs(h, ch)[n_warm:], float) - 2048
            w = np.exp(-2j * np.pi * f * np.arange(n_meas) / 1000)
            g = np.sum(y * w) / np.sum(x * w)
            if abs(g) == 0:     # output constant: response is below 1 output LSB
                dut._log.info("V3 %4d Hz: output constant (< 1 LSB, gain < %.1f dB) | coefficient response %8.3f dB",
                              f, 20 * math.log10(0.5 / 1000), coef_db(f))
                assert coef_db(f) < 20 * math.log10(0.5 / 1000)
                continue
            dut._log.info("V3 %4d Hz: measured %8.3f dB %8.2f deg | coefficient response %8.3f dB",
                          f, 20 * math.log10(abs(g)), math.degrees(np.angle(g)), coef_db(f))


# -----------------------------------------------------------------------------
# V4: fixed-input convergence / limit cycles (subset of codes; model covers all 4096)
# -----------------------------------------------------------------------------
def preamble(kind):
    if kind == 0:
        return [0] * 512
    if kind == 1:
        return [4095] * 512
    if kind == 2:
        return [4095 * (i % 2) for i in range(512)]
    return [2048] * 511 + [4095]


V4_CODES = [0, 1, 1024, 2047, 2048, 2049, 3071, 4094, 4095]


@cocotb.test()
async def v4_fixed_input_convergence(dut):
    h = await make(dut)
    rng = random.Random(4)
    codes = V4_CODES + sorted(rng.sample(range(4096), 3))
    hist = [(p, c) for c in codes for p in range(4)]
    worst_y = 0.0
    for k in range(0, len(hist), 3):
        group = hist[k:k + 3]
        await h.reset()                               # spec: every history starts from reset
        h.outputs.clear()
        seqs = {ch: preamble(p) + [c] * 1280 for ch, (p, c) in enumerate(group)}
        await h.send([(ch, seqs[ch][i]) for i in range(1792) for ch in seqs])
        await h.drain()
        h.check(f"V4 {group}")
        for ch, (p, c) in enumerate(group):
            recs = [r for r in h.outputs if r["ch"] == ch][512 + 256:]
            assert all(r["out"] == c for r in recs), f"V4 preamble {p} code {c}: output != C"
            err = max(abs(r["y"] / 256 + 2048 - c) for r in recs)
            worst_y = max(worst_y, err)
            assert err <= 0.25, f"V4 preamble {p} code {c}: internal error {err}"
    dut._log.info("V4: %d histories, %d codes, worst |Y/256 + 2048 - C| = %.6f LSB, output p-p 0",
                  len(hist), len(codes), worst_y)


# -----------------------------------------------------------------------------
# V5: random traffic, interleaved + same-channel runs, input idles, back-pressure
# -----------------------------------------------------------------------------
@cocotb.test()
async def v5_random_traffic(dut):
    h = await make(dut)
    per_ch = 1500
    for seed in (0, 1, 2):
        rng = random.Random(seed)
        await h.reset()
        h.outputs.clear()
        chans = [c for c in range(3) for _ in range(per_ch)]
        rng.shuffle(chans)
        # also force some long same-channel runs
        for start in rng.sample(range(len(chans) - 40), 5):
            c = rng.randrange(3)
            for j in range(start, start + 30):
                chans[j] = c
        items = [(c, rng.randrange(4096)) for c in chans]
        stall_at = now() + 3000
        h.stall = lambda: (stall_at <= now() < stall_at + 1024) or rng.random() < 0.3
        await h.send(items, idle=lambda: rng.randrange(32) if rng.random() < 0.3 else 0)
        await h.drain(timeout=50_000)
        h.stall = lambda: False
        h.check(f"V5 seed {seed}")
        assert len(h.outputs) == len(items), "lost or duplicated samples"
        assert [r["idx"] for r in h.outputs] == sorted(r["idx"] for r in h.outputs)
    neg = sum(1 for s, _ in h.y_cover if s)
    dut._log.info("Y split coverage this test: %d / 256 low bytes with Y < 0, %d / 256 with Y >= 0",
                  neg, len(h.y_cover) - neg)


# -----------------------------------------------------------------------------
# V8: worst-case aligned sequences for Y, D1, D2 (both polarities)
# -----------------------------------------------------------------------------
def impulse(num, n=192):
    a1, a2 = A1 / 65536, A2 / 65536
    h = []
    for i in range(n):
        v = num[i] if i < len(num) else 0.0
        if i:
            v -= a1 * h[-1]
        if i > 1:
            v -= a2 * h[-2]
        h.append(v)
    return h


@cocotb.test()
async def v8_worst_case_alignment(dut):
    import json
    bounds = json.loads((REPO_ROOT / "reports/biquad_iir/summary.json").read_text())["bounds"]
    h = await make(dut)
    hy = impulse([B0 / 65536, B1 / 65536, B2 / 65536])
    a2 = A2 / 65536
    taps = {"y": hy, "d1": [0.0] + hy[1:], "d2": [0.0, B2 / 65536 - a2 * hy[0]] + [-a2 * v for v in hy[1:-1]]}
    for name, t in taps.items():
        for pol in (1, -1):
            seq = [4095 if pol * v >= 0 else 0 for v in reversed(t)]
            await h.reset()
            h.outputs.clear()
            await h.send([(0, c) for c in seq])
            await h.drain()
            h.check(f"V8 {name} {pol:+d}")
            if name == "y":
                peak = h.outputs[-1]["y"] / 256
            else:   # state written after input 190, read for input 191
                peak = h.outputs[-2]["n1" if name == "d1" else "n2"] / 2**24
            lim = bounds[name]["bound"]
            dut._log.info("V8 %-2s %+d: RTL peak %10.3f ADC, analytic bound %.3f", name, pol, peak, lim)
            assert abs(peak) <= lim and abs(peak) >= lim - 3


def test_biquad_iir_sim():
    run_ip(IP, test_module="test_biquad_iir")
