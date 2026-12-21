"""cocotb experiments behind the biquad_iir report (not a pass/fail testbench; see tb/dsp/biquad_iir for that).

Uses the Harness of tb/dsp/biquad_iir/test_biquad_iir.py, so every output is compared bit-exactly with the golden
model on m_ch, m_data and the internal Y, N1, N2. Raw RTL outputs, mismatch counts and wall-clock times are stored
in $REPORT_OUT (JSON). Started by scripts/report/biquad_iir_rtl.py."""
import json, math, os, random, sys, time
from pathlib import Path
R = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(R / "tb/dsp/biquad_iir"), str(R / "tb"), str(R / "models")]
import cocotb
from cocotb.triggers import RisingEdge, Timer
from test_biquad_iir import make, now, impulse, preamble, CLK_NS, SAMPLE_CLKS
from psp_models.biquad import A2, B0, B1, B2

OUT = os.environ["REPORT_OUT"]
FS, N, WARM, OFF = 1000, 1000, 512, 2048
FREQS = [1, 2, 5, 10, 15, 20, 25, 30, 40, 50, 60, 80, 100, 150, 200, 300, 400, 490]


def save(key, val):
    d = json.loads(Path(OUT).read_text()) if os.path.exists(OUT) else {}
    d[key] = val
    Path(OUT).write_text(json.dumps(d))


def per_ch(h, ch, field="out"):
    return [r[field] for r in h.outputs if r["ch"] == ch]


@cocotb.test()
async def steps_fullscale(dut):
    """R2 rising (ch0) and falling (ch1) steps; 0 <-> 4095 full scale (ch2). Interleaved."""
    t0 = time.perf_counter()
    h = await make(dut)
    seqs = {0: [1024] * 512 + [3072] * 128, 1: [3072] * 512 + [1024] * 128,
            2: ([0] * 512 + [4095] * 512) * 2}
    n = max(map(len, seqs.values()))
    await h.send([(ch, s[i]) for i in range(n) for ch, s in seqs.items() if i < len(s)])
    await h.drain()
    save("steps", {str(ch): dict(x=s, out=per_ch(h, ch), y=per_ch(h, ch, "y")) for ch, s in seqs.items()}
         | dict(mismatches=len(h.mismatches), seconds=time.perf_counter() - t0))


@cocotb.test()
async def impulse_offset(dut):
    """+2047 impulse on the 2048 baseline; internal Y (Q13.8) gives h[n] with 1/256 LSB resolution."""
    t0 = time.perf_counter()
    h = await make(dut)
    x = [2048] * 20 + [4095] + [2048] * 200
    await h.send([(0, v) for v in x])
    await h.drain()
    save("impulse_offset", dict(x=x, out=per_ch(h, 0), y=per_ch(h, 0, "y"), mismatches=len(h.mismatches),
                                seconds=time.perf_counter() - t0))


@cocotb.test()
async def sweep(dut):
    """Sine sweep, A = 1000 around 2048, three tones at once (one per channel)."""
    t0 = time.perf_counter()
    h = await make(dut)
    res, mism = [], 0
    for g in range(0, len(FREQS), 3):
        fs3 = FREQS[g:g + 3]
        await h.reset()
        h.outputs.clear(); h.mismatches.clear()
        xs = [[int(round(OFF + 1000 * math.sin(2 * math.pi * f * i / FS))) for i in range(N + WARM)] for f in fs3]
        await h.send([(ch, xs[ch][i]) for i in range(N + WARM) for ch in range(len(fs3))])
        await h.drain()
        mism += len(h.mismatches)
        for ch, f in enumerate(fs3):
            res.append(dict(f=f, x=xs[ch], out=per_ch(h, ch), y=per_ch(h, ch, "y")))
    save("sweep", dict(points=res, mismatches=mism, seconds=time.perf_counter() - t0))


@cocotb.test()
async def fixed_input(dut):
    """V4 subset in RTL: 4 preambles x 12 codes, 1280 samples of the fixed code, statistics over n = 256..1279."""
    t0 = time.perf_counter()
    h = await make(dut)
    rng = random.Random(4)
    codes = [0, 1, 1024, 2047, 2048, 2049, 3071, 4094, 4095] + sorted(rng.sample(range(4096), 3))
    hist = [(p, c) for c in codes for p in range(4)]
    rows, mism = [], 0
    for k in range(0, len(hist), 3):
        group = hist[k:k + 3]
        await h.reset()
        h.outputs.clear(); h.mismatches.clear()
        seqs = {ch: preamble(p) + [c] * 1280 for ch, (p, c) in enumerate(group)}
        await h.send([(ch, seqs[ch][i]) for i in range(1792) for ch in seqs])
        await h.drain()
        mism += len(h.mismatches)
        for ch, (p, c) in enumerate(group):
            recs = [r for r in h.outputs if r["ch"] == ch][512 + 256:]
            ye = [r["y"] / 256 + 2048 - c for r in recs]
            oe = [r["out"] - c for r in recs]
            rows.append(dict(pre=p, code=c, y_peak=max(map(abs, ye)), y_pp=max(ye) - min(ye),
                             out_peak=max(map(abs, oe)), out_pp=max(oe) - min(oe)))
    save("fixed", dict(rows=rows, mismatches=mism, seconds=time.perf_counter() - t0))


@cocotb.test()
async def worst_case(dut):
    """V8: input aligned with the sign of the impulse response to Y, D1, D2 (192 taps), both polarities."""
    t0 = time.perf_counter()
    h = await make(dut)
    hy = impulse([B0 / 65536, B1 / 65536, B2 / 65536])
    a2 = A2 / 65536
    taps = {"y": hy, "d1": [0.0] + hy[1:], "d2": [0.0, B2 / 65536 - a2 * hy[0]] + [-a2 * v for v in hy[1:-1]]}
    res, mism = {}, 0
    for name, t in taps.items():
        for pol in (1, -1):
            seq = [4095 if pol * v >= 0 else 0 for v in reversed(t)]
            await h.reset()
            h.outputs.clear(); h.mismatches.clear()
            await h.send([(0, c) for c in seq])
            await h.drain()
            mism += len(h.mismatches)
            res[f"{name}{pol:+d}"] = dict(x=seq, y=[r["y"] for r in h.outputs], n1=[r["n1"] for r in h.outputs],
                                          n2=[r["n2"] for r in h.outputs])
    save("worst", dict(runs=res, mismatches=mism, seconds=time.perf_counter() - t0))


@cocotb.test()
async def timing(dut):
    """Cycle trace of two back-to-back samples, R3 statistics under random traffic, and R2b with 25,000-clock spacing."""
    t0 = time.perf_counter()
    h = await make(dut)
    trace = []

    async def sampler(n):
        for _ in range(n):
            await RisingEdge(dut.clk)
            trace.append(dict(t=now(), s_valid=int(dut.s_valid.value), s_ready=int(dut.s_ready.value),
                              state=int(dut.state.value), step=int(dut.step.value),
                              m_valid=int(dut.m_valid.value), m_ready=int(dut.m_ready.value)))
    for _ in range(3):
        await RisingEdge(dut.clk)
    task = cocotb.start_soon(sampler(30))
    await h.send([(0, 3072), (1, 1024)])
    await task
    await h.drain()
    t_first = h.accept_cycles[0]

    # R3 under no back-pressure, continuous input
    await h.reset(); h.outputs.clear(); acc0 = len(h.accept_cycles)
    rng = random.Random(7)
    await h.send([(i % 3, rng.randrange(4096)) for i in range(300)])
    await h.drain()
    lat = [r["t_valid"] - r["t_acc"] for r in h.outputs]
    acc = h.accept_cycles[acc0:]
    gaps = [b - a for a, b in zip(acc, acc[1:])]

    # R2b: 512 x 1024 preamble, then 3072 at n = 0, 1, ... spaced 25,000 clocks
    await h.reset(); h.outputs.clear()
    await h.send([(0, 1024)] * 512)
    await h.drain()
    base = len(h.outputs); tn0 = None
    for n in range(12):
        await h.send([(0, 3072)])
        if n == 0:
            tn0 = h.accept_cycles[-1]
        target = tn0 + (n + 1) * SAMPLE_CLKS - 1
        await Timer((target - now()) * CLK_NS - CLK_NS // 2, unit="ns")
        await RisingEdge(dut.clk)
    await h.drain()
    post = h.outputs[base:]
    rec = next(r for r in post if r["out"] >= 2048)
    save("timing", dict(trace=trace, t_first=t_first, latency=lat, gaps=gaps,
                        r2b=dict(n=post.index(rec), clocks=rec["t_hs"] - tn0,
                                 accept=[r["t_acc"] - tn0 for r in post], handshake=[r["t_hs"] - tn0 for r in post],
                                 out=[r["out"] for r in post]),
                        mismatches=len(h.mismatches), seconds=time.perf_counter() - t0))


@cocotb.test()
async def random_traffic(dut):
    """V5: 3 seeds x 1,500 samples per channel, random idles 0..31, 30 % m_ready stalls plus one 1024-clock stall."""
    t0 = time.perf_counter()
    h = await make(dut)
    res = []
    for seed in (0, 1, 2):
        rng = random.Random(seed)
        await h.reset(); h.outputs.clear(); h.mismatches.clear()
        chans = [c for c in range(3) for _ in range(1500)]
        rng.shuffle(chans)
        for start in rng.sample(range(len(chans) - 40), 5):
            c = rng.randrange(3)
            chans[start:start + 30] = [c] * 30
        items = [(c, rng.randrange(4096)) for c in chans]
        stall_at = now() + 3000
        h.stall = lambda: (stall_at <= now() < stall_at + 1024) or rng.random() < 0.3
        c0 = now()
        await h.send(items, idle=lambda: rng.randrange(32) if rng.random() < 0.3 else 0)
        await h.drain(timeout=50_000)
        h.stall = lambda: False
        res.append(dict(seed=seed, n_in=len(items), n_out=len(h.outputs), mismatches=len(h.mismatches),
                        in_order=[r["idx"] for r in h.outputs] == sorted(r["idx"] for r in h.outputs),
                        clocks=now() - c0))
    neg = sum(1 for s, _ in h.y_cover if s)
    save("random", dict(runs=res, y_cover_neg=neg, y_cover_pos=len(h.y_cover) - neg,
                        seconds=time.perf_counter() - t0))
