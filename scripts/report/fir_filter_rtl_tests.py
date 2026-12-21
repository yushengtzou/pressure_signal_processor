"""cocotb experiments behind the fir_filter report (not a pass/fail testbench; see tb/dsp/fir_filter for that).

Drives the Verilator model with the send/recv helpers of tb/dsp/fir_filter/test_fir_filter.py and stores the raw RTL
outputs, the RTL-vs-golden mismatch count and the wall-clock time of each experiment in $REPORT_OUT (JSON).
Started by scripts/report/fir_filter_rtl.py."""
import json, math, os, sys, time
from pathlib import Path
R = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(R / "tb/dsp/fir_filter"), str(R / "tb"), str(R / "models")]
import cocotb
from test_fir_filter import setup, run_stream, golden

OUT = os.environ["REPORT_OUT"]
FS, N, WARM, OFF = 1000, 1000, 52, 2048
FREQS = [1, 2, 5, 10, 15, 20, 25, 30, 40, 50, 60, 80, 100, 150, 200, 300, 400, 490]

def save(key, val):
    d = json.load(open(OUT)) if os.path.exists(OUT) else {}
    d[key] = val
    json.dump(d, open(OUT, "w"))

def sine(f, A, n):
    return [int(round(OFF + A * math.sin(2 * math.pi * f * i / FS))) for i in range(n)]

@cocotb.test()
async def sweep(dut):
    """Small-signal sine sweep, A = 1000 LSB; three frequencies at once, one per channel."""
    t0 = time.perf_counter(); res = []; mism = 0
    for g in range(0, len(FREQS), 3):
        fs3 = FREQS[g:g + 3]
        await setup(dut)
        xs = [sine(f, 1000, N + WARM) for f in fs3]
        items = [(ch, xs[ch][i]) for i in range(N + WARM) for ch in range(len(fs3))]
        got = await run_stream(dut, items)
        exp = golden(items)
        mism += sum(a != b for a, b in zip(got, exp))
        for ch, f in enumerate(fs3):
            y = [d for (d, c) in got if c == ch]
            res.append(dict(f=f, x=xs[ch], y=y))
    save("sweep", dict(points=res, mismatches=mism, seconds=time.perf_counter() - t0))

@cocotb.test()
async def impulse_step(dut):
    t0 = time.perf_counter()
    await setup(dut)
    imp = [2047] + [0] * 59
    stp = [0] * 10 + [4095] * 70 + [0] * 70
    got_i = await run_stream(dut, [(0, v) for v in imp])
    await setup(dut)
    got_s = await run_stream(dut, [(1, v) for v in stp])
    mi = sum(a != b for a, b in zip(got_i, golden([(0, v) for v in imp])))
    ms = sum(a != b for a, b in zip(got_s, golden([(1, v) for v in stp])))
    save("impulse", dict(x=imp, y=[d for d, _ in got_i], mismatches=mi))
    save("step", dict(x=stp, y=[d for d, _ in got_s], mismatches=ms, seconds=time.perf_counter() - t0))

@cocotb.test()
async def large_signal(dut):
    """Full-scale 10 Hz sine (A = 2047): passband gain > 0 dB drives the output into saturation."""
    t0 = time.perf_counter()
    await setup(dut)
    x = sine(10, 2047, 300)
    items = [(2, v) for v in x]
    got = await run_stream(dut, items)
    m = sum(a != b for a, b in zip(got, golden(items)))
    save("large", dict(x=x, y=[d for d, _ in got], mismatches=m, seconds=time.perf_counter() - t0))

@cocotb.test()
async def impulse_offset(dut):
    """Impulse of +2047 on a 2048 baseline, so negative taps are not clipped (system identification)."""
    t0 = time.perf_counter()
    await setup(dut)
    x = [2048] * 60 + [4095] + [2048] * 70
    items = [(0, v) for v in x]
    got = await run_stream(dut, items)
    m = sum(a != b for a, b in zip(got, golden(items)))
    save("impulse_offset", dict(x=x, y=[d for d, _ in got], mismatches=m, seconds=time.perf_counter() - t0))
