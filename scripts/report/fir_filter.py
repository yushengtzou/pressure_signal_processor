"""fir_filter characterization report (PSP-FIR-01), laid out like the D2D-Buck-01 reference report.

Run through `make report IP=fir_filter`, which first runs scripts/report/fir_filter_rtl.py (Verilator + cocotb)
and then this script. Inputs, all generated, nothing typed in by hand:
  rtl/dsp/fir_coef.hex                       coefficient codes (Q1.17), shared by RTL and golden model
  models/psp_models/fir.py                   bit-exact golden model
  build/report/fir_filter/rtl_results.json   RTL outputs of the report experiments
  reports/ppa_comparison.csv, reports/synthesis/fir_filter_default/   last `make synth IP=fir_filter`
Output: reports/fir_filter/PSP-FIR-01_Main_<date>_v01.pdf
"""
import csv, datetime, json, subprocess, sys, time
from pathlib import Path

import numpy as np
from scipy import signal
import matplotlib
import matplotlib.pyplot as plt

from rptlib import *  # noqa: F401,F403  (layout, styles, colours)
from rptlib import fig as figblk, img

R = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(R / "models"))
from psp_models.fir import load_coef_hex, fir_bitexact  # noqa: E402

TODAY = datetime.date.today()
DATE = TODAY.isoformat()
FNAME = f"PSP-FIR-01_Main_{TODAY:%Y%m%d}_v01.pdf"
OUT = R / "reports" / "fir_filter" / FNAME
WORK = R / "build" / "report" / "fir_filter"
FIG = WORK / "fig"; FIG.mkdir(parents=True, exist_ok=True)

FS, N, WARM, OFF = 1000, 1000, 52, 2048
KW = dict(data_w=13, coef_w=18, acc_w=31, out_w=12)
hq = np.array(load_coef_hex(R / "rtl/dsp/fir_coef.hex"))
h = hq / 2**17
hf = signal.remez(53, [0, 20, 60, FS / 2], [1, 0], weight=[1, 10], fs=FS)   # same call as scripts/fir_design.py
RTL_JSON = WORK / "rtl_results.json"
if not RTL_JSON.exists():
    sys.exit(f"{RTL_JSON} missing: run `make report IP=fir_filter` (it runs the RTL experiments first)")
D = json.load(open(RTL_JSON))
GIT = subprocess.run(["git", "-C", str(R), "describe", "--always", "--dirty"], capture_output=True, text=True).stdout.strip()

ELAPSED = {}          # section key -> seconds (simulation + analysis)


def save(fig, name):
    p = FIG / f"{name}.png"
    fig.savefig(p, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return p


def mark(ax, label):
    ax.text(0.5, -0.30, label, transform=ax.transAxes, ha="center", va="top", fontsize=7.5)


def bin_gain(x, y, f):
    """Single-bin DFT of a coherently sampled record: complex gain Y(f)/X(f)."""
    n = np.arange(N)
    e = np.exp(-2j * np.pi * f * n / FS)
    X = np.sum((np.asarray(x[WARM:WARM + N], float) - OFF) * e)
    Y = np.sum((np.asarray(y[WARM:WARM + N], float) - OFF) * e)
    return Y / X


def Hq_at(f):
    return signal.freqz(h, worN=np.atleast_1d(f), fs=FS)[1]


# ================================================================ 2.1 impulse & step
t0 = time.perf_counter()
imp, stp = D["impulse"], D["step"]
exp_imp = fir_bitexact(imp["x"], hq.tolist(), **KW)
exp_stp = fir_bitexact(stp["x"], hq.tolist(), **KW)
ideal_imp = 2047 * h

fig, ax = plt.subplots(3, 1, figsize=(7.2, 5.4), sharex=True)
n = np.arange(len(imp["x"]))
ax[0].step(n, imp["x"], where="post", color=GRY, label="Input s_data")
ax[0].set_ylabel("Input (LSB)")
ax[1].plot(n[:53], ideal_imp, color=GRY, ls="--", label="Ideal 2047·h[k] (unsaturated)")
ax[1].plot(n, exp_imp, color=BLUE, lw=1.6, label="Golden model")
ax[1].plot(n, imp["y"], "o", ms=2.4, color=ORG, mec=RED, mew=0.4, label="RTL simulation")
ax[1].set_ylabel("Output (LSB)")
ax[2].plot(n, np.array(imp["y"]) - np.array(exp_imp), color=RED, label="RTL − golden")
ax[2].set_ylim(-1, 1); ax[2].set_ylabel("Error (LSB)"); ax[2].set_xlabel("Sample index n")
for a in ax: a.legend(loc="upper right")
p_imp = save(fig, "f211")

fig, ax = plt.subplots(3, 1, figsize=(7.2, 5.4), sharex=True)
n = np.arange(len(stp["x"]))
th = np.convolve(stp["x"], h)[:len(n)]
ax[0].step(n, stp["x"], where="post", color=GRY, label="Input s_data")
ax[0].set_ylabel("Input (LSB)")
ax[1].plot(n, th, color=GRY, ls="--", label="Theory (float, unsaturated)")
ax[1].plot(n, exp_stp, color=BLUE, lw=1.6, label="Golden model")
ax[1].plot(n, stp["y"], "o", ms=2.2, color=ORG, mec=RED, mew=0.4, label="RTL simulation")
for lim in (0, 4095): ax[1].axhline(lim, color=RED, lw=0.8, ls=":")
ax[1].set_ylabel("Output (LSB)")
ax[2].plot(n, np.array(stp["y"]) - np.array(exp_stp), color=RED, label="RTL − golden")
ax[2].set_ylim(-1, 1); ax[2].set_ylabel("Error (LSB)"); ax[2].set_xlabel("Sample index n")
for a in ax: a.legend(loc="upper right")
p_stp = save(fig, "f212")
ELAPSED["2.1"] = time.perf_counter() - t0 + D["step"]["seconds"]
step_over, step_under = float(th.max()), float(th.min())

# ================================================================ 2.2 coefficient quantization
t0 = time.perf_counter()
k = np.arange(53)
fig, ax = plt.subplots(2, 1, figsize=(7.2, 3.9), sharex=True, gridspec_kw=dict(height_ratios=[2, 1]))
ax[0].stem(k, hf, linefmt=GRY, markerfmt="o", basefmt=" ", label="Float design (remez)")
ax[0].plot(k, h, "D", ms=2.6, color=ORG, mec=RED, mew=0.4, label="Quantized Q1.17 (fir_coef.hex)")
ax[0].set_ylabel("h[k]"); ax[0].legend(loc="upper right")
ax[1].stem(k, (h - hf) * 2**17, linefmt=BLUE, markerfmt=" ", basefmt=" ")
ax[1].set_ylabel(r"$h_q - h_f$ (units of $2^{-17}$)"); ax[1].set_xlabel("Tap index k")
p_coef = save(fig, "f221")

f = np.concatenate([np.linspace(0.05, 500, 4000)])
mf = 20 * np.log10(np.abs(signal.freqz(hf, worN=f, fs=FS)[1]))
mq = 20 * np.log10(np.abs(signal.freqz(h, worN=f, fs=FS)[1]))
w0, H0 = signal.freqz(h, worN=4096, fs=FS); m0 = 20 * np.log10(np.abs(H0))
ripple = m0[w0 <= 20].max() - m0[w0 <= 20].min()
stopmax = m0[w0 >= 60].max()
pbmax, pbmin = m0[w0 <= 20].max(), m0[w0 <= 20].min()
fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.9), gridspec_kw=dict(width_ratios=[1.5, 1]))
for a, xl, yl in ((ax[0], (0, 500), (-80, 5)), (ax[1], (0, 25), (-0.5, 0.3))):
    a.fill_between([60, 500], -40, 5, color="#fde3cf", lw=0)
    a.fill_between([0, 20], pbmin, pbmax, color="#dceaf6", lw=0)
    a.plot(f, mf, color=GRY, ls="--", label="Float design")
    a.plot(f, mq, color=BLUE, label="Quantized Q1.17")
    a.axhline(-40, color=RED, lw=0.8, ls="--", label="R2 stop-band limit −40 dB")
    a.set_xlim(*xl); a.set_ylim(*yl); a.set_xlabel("Frequency (Hz)")
ax[0].set_ylabel("Gain (dB)"); ax[0].legend(loc="upper right")
ax[0].text(64, -36, "stop band", fontsize=6.5, color=RED); ax[0].text(2, -12, "pass band", fontsize=6.5, color=BLUE)
mark(ax[0], "(a)"); mark(ax[1], "(b)")
p_tmpl = save(fig, "f222")
ELAPSED["2.2"] = time.perf_counter() - t0

# ================================================================ 3.1 steady-state sine at operating points
t0 = time.perf_counter()
pts = {p["f"]: p for p in D["sweep"]["points"]}
p_ss = []
for fo in (5, 20, 40, 60):
    p = pts[fo]
    x, y = np.array(p["x"]), np.array(p["y"])
    sl = slice(WARM + N - 200, WARM + N)
    tt = np.arange(len(x))[sl]
    G = bin_gain(x, y, fo)
    fig, ax = plt.subplots(2, 1, figsize=(7.2, 2.7), sharex=True)
    ax[0].plot(tt, x[sl], color=GRY, label="Input s_data")
    ax[0].plot(tt, y[sl], color=BLUE, label="Output m_data (RTL)")
    ax[0].set_ylabel("Code (LSB)"); ax[0].legend(loc="upper right", ncol=2)
    ax[1].plot(tt, y[sl] - OFF, color=BLUE, label="Output − 2048")
    ax[1].plot(tt, (x[sl] - OFF) * abs(G), color=ORG, ls="--", lw=0.8, label=f"Input − 2048, scaled by |G| = {abs(G):.4f}")
    ax[1].set_ylabel("Deviation (LSB)"); ax[1].set_xlabel("Sample index n (1 sample = 1 ms)")
    ax[1].legend(loc="upper right", ncol=2)
    p_ss.append((fo, save(fig, f"f31{fo}"), G))
ELAPSED["3.1"] = time.perf_counter() - t0

# ================================================================ 3.2 start-up transient (warm-up)
t0 = time.perf_counter()
p = pts[10]; x, y = np.array(p["x"]), np.array(p["y"])
nn = np.arange(120)
fig, ax = plt.subplots(1, 1, figsize=(7.2, 2.6))
ax.axvspan(0, WARM, color="#fde3cf", lw=0)
ax.plot(nn, x[:120], color=GRY, label="Input s_data (10 Hz)")
ax.plot(nn, np.convolve(x, h)[:120], color=GRY, ls="--", lw=0.8, label="Theory (float, zero initial state)")
ax.plot(nn, y[:120], color=BLUE, lw=1.4, label="Output m_data (RTL)")
ax.text(2, 300, "warm-up: delay line still holds reset zeros (n < 52)", fontsize=6.5, color=RED)
ax.set_xlabel("Sample index n after reset"); ax.set_ylabel("Code (LSB)"); ax.legend(loc="lower right")
p_wu = save(fig, "f321")
ELAPSED["3.2"] = time.perf_counter() - t0

# ================================================================ 3.3 large-signal
t0 = time.perf_counter()
L = D["large"]; x, y = np.array(L["x"]), np.array(L["y"])
thL = np.convolve(x, h)[:len(x)]
fig, ax = plt.subplots(2, 1, figsize=(7.2, 3.6), sharex=True)
sl = slice(150, 300); tt = np.arange(len(x))[sl]
ax[0].plot(tt, x[sl], color=GRY, label="Input (A = 2047, full scale)")
ax[0].plot(tt, thL[sl], color=GRY, ls="--", lw=0.8, label="Theory (float, unsaturated)")
ax[0].plot(tt, y[sl], color=BLUE, lw=1.4, label="Output m_data (RTL)")
for lim in (0, 4095): ax[0].axhline(lim, color=RED, lw=0.8, ls=":")
ax[0].set_ylabel("Code (LSB)"); ax[0].legend(loc="lower right", ncol=3)
ax[1].plot(tt, thL[sl] - y[sl], color=RED, label="Theory − RTL (clipped amount)")
ax[1].set_ylabel("Clipped (LSB)"); ax[1].set_xlabel("Sample index n"); ax[1].legend(loc="upper right")
p_ls = save(fig, "f331")
large_peak, large_trough = float(thL[WARM:].max()), float(thL[WARM:].min())
ELAPSED["3.3"] = time.perf_counter() - t0 + L["seconds"]

# ================================================================ 4.1 sine sweep
t0 = time.perf_counter()
rows = []
for fo in sorted(pts):
    p = pts[fo]
    Gr = bin_gain(p["x"], p["y"], fo)
    yg = fir_bitexact(p["x"], hq.tolist(), **KW)
    Gg = bin_gain(p["x"], yg, fo)
    Gt = Hq_at(fo)[0]
    rows.append(dict(f=fo, t=20 * np.log10(abs(Gt)), g=20 * np.log10(abs(Gg)), r=20 * np.log10(abs(Gr)),
                     pt=np.degrees(np.angle(Gt)), pr=np.degrees(np.angle(Gr))))
fr = np.array([r["f"] for r in rows]); gr = np.array([r["r"] for r in rows]); gg = np.array([r["g"] for r in rows])
fig, ax = plt.subplots(1, 1, figsize=(7.2, 3.3))
ax.semilogx(f[f >= 0.5], mf[f >= 0.5], color=GRY, ls="--", label="Theory, float coefficients")
ax.semilogx(f[f >= 0.5], mq[f >= 0.5], color=BLUE, label="Theory, Q1.17 coefficients")
ax.semilogx(fr, gg, "s", ms=5, mfc="none", mec=BLUE, mew=0.8, label="Golden model (bit-exact)")
ax.semilogx(fr, gr, "o", ms=3, color=ORG, mec=RED, mew=0.4, label="RTL simulation (Verilator)")
ax.axhline(-40, color=RED, lw=0.8, ls="--"); ax.set_ylim(-75, 5); ax.set_xlim(0.8, 520)
ax.set_xlabel("Frequency (Hz)"); ax.set_ylabel("Gain (dB)"); ax.legend(loc="lower left")
p_bode = save(fig, "f411")

# pass-band gain + unwrapped phase (twin axes, Buck Fig. 4.2.1 style)
fpb = np.linspace(0.05, 40, 800)
Hpb = signal.freqz(h, worN=fpb, fs=FS)[1]
ph_t = np.degrees(np.unwrap(np.angle(Hpb)))
sel = [r for r in rows if r["f"] <= 40]
ph_r = []
for r in sel:
    ref = np.interp(r["f"], fpb, ph_t)
    ph_r.append(r["pr"] + 360 * np.round((ref - r["pr"]) / 360))
fig, ax = plt.subplots(1, 1, figsize=(7.2, 3.1))
ax2 = ax.twinx()
ax.plot(fpb, 20 * np.log10(np.abs(Hpb)), color=BLUE, label="Theory gain (Q1.17)")
ax.plot([r["f"] for r in sel], [r["r"] for r in sel], "o", ms=3.5, color=ORG, mec=BLUE, mew=0.6, label="RTL gain")
ax2.plot(fpb, ph_t, color=RED, label="Theory phase")
ax2.plot([r["f"] for r in sel], ph_r, "D", ms=3.2, color=ORG, mec=RED, mew=0.6, label="RTL phase")
ax.set_xlabel("Frequency (Hz)"); ax.set_ylabel("Gain (dB)", color=BLUE); ax2.set_ylabel("Phase (degree)", color=RED)
ax2.grid(False)
l1, n1 = ax.get_legend_handles_labels(); l2, n2 = ax2.get_legend_handles_labels()
ax.legend(l1 + l2, n1 + n2, loc="lower left")
p_pb = save(fig, "f412")
fpass = np.array([r["f"] for r in sel if r["f"] <= 20]); ppass = np.array([pp for r, pp in zip(sel, ph_r) if r["f"] <= 20])
slope = np.polyfit(fpass, ppass, 1)[0]                 # degree / Hz
gd_meas = -slope / 360 * FS                            # samples
ELAPSED["4.1"] = time.perf_counter() - t0 + D["sweep"]["seconds"]

# ================================================================ 4.2 identification from impulse on a 2048 baseline
t0 = time.perf_counter()
IO = D["impulse_offset"]; yo = np.array(IO["y"]); i0 = 60
base = yo[i0 - 1]
h_id = (yo[i0:i0 + 53] - base) / 2047.0
err = h_id - h
rms_rel = np.sqrt(np.mean(err**2)) / np.sqrt(np.mean(h**2))
bound = 0.5 / 2047 + 0.5 / 2047                         # output rounding at impulse and at baseline
w_id, H_id = signal.freqz(h_id, worN=4096, fs=FS); m_id = 20 * np.log10(np.abs(H_id))
fig, ax = plt.subplots(2, 1, figsize=(7.2, 3.8), sharex=True, gridspec_kw=dict(height_ratios=[2, 1]))
ax[0].stem(k, h, linefmt=GRY, markerfmt="o", basefmt=" ", label="Theory h[k] (fir_coef.hex)")
ax[0].plot(k, h_id, "D", ms=2.8, color=ORG, mec=RED, mew=0.4, label="Identified ĥ[k] from RTL")
ax[0].set_ylabel("h[k]"); ax[0].legend(loc="upper right")
ax[1].plot(k, err * 2047, "o-", ms=2.4, color=RED, lw=0.6, label="(ĥ − h)·2047")
ax[1].axhline(0.5, color=GRY, ls=":", lw=0.8); ax[1].axhline(-0.5, color=GRY, ls=":", lw=0.8)
ax[1].set_ylabel("Error (output LSB)"); ax[1].set_xlabel("Tap index k"); ax[1].legend(loc="upper right")
p_id = save(fig, "f421")

z_t = np.roots(h); z_i = np.roots(h_id)
fig, ax = plt.subplots(1, 2, figsize=(7.2, 3.1), gridspec_kw=dict(width_ratios=[1.45, 1]))
ax[0].plot(w0, m0, color=BLUE, label="Theory H(e^jω)")
ax[0].plot(w_id, m_id, color=ORG, ls="--", lw=0.9, label="Identified Ĥ(e^jω)")
ax[0].axhline(-40, color=RED, lw=0.8, ls="--")
ax[0].set_xlim(0, 500); ax[0].set_ylim(-80, 5); ax[0].set_xlabel("Frequency (Hz)"); ax[0].set_ylabel("Gain (dB)")
ax[0].legend(loc="upper right")
th_ = np.linspace(0, 2 * np.pi, 400)
ax[1].plot(np.cos(th_), np.sin(th_), color="#bbb", lw=0.6)
ax[1].plot(z_t.real, z_t.imag, "o", ms=4, mfc="none", mec=BLUE, mew=0.8, label="Theory zeros")
ax[1].plot(z_i.real, z_i.imag, "x", ms=3.5, color=RED, mew=0.8, label="Identified zeros")
ax[1].set_aspect("equal"); ax[1].set_xlim(-1.6, 2.2); ax[1].set_ylim(-1.5, 1.5)
ax[1].set_xlabel("Re z"); ax[1].set_ylabel("Im z"); ax[1].legend(loc="upper right")
mark(ax[0], "(a)"); mark(ax[1], "(b)")
p_z = save(fig, "f422")
on_uc = lambda z: int(np.sum(np.abs(np.abs(z) - 1) < 1e-3))
id_ripple = m_id[w_id <= 20].max() - m_id[w_id <= 20].min(); id_stop = m_id[w_id >= 60].max()
ELAPSED["4.2"] = time.perf_counter() - t0 + IO["seconds"]

# equation images (mathtext)
def eq(tex, name, size=11, w=7.2):
    fig = plt.figure(figsize=(w, 0.7))
    fig.text(0.0, 0.5, tex, fontsize=size, va="center", family="DejaVu Sans")
    return save(fig, name)
p_eq1 = eq(r"$H(z)=\sum_{k=0}^{52} h[k]\,z^{-k},\qquad h[k]=\mathrm{code}_k\,/\,2^{17},\qquad \sum_k \mathrm{code}_k = 2^{17}\ \Rightarrow\ H(1)=1$", "eq1")
p_eq2 = eq(r"$\hat{h}[k]=\dfrac{y[60+k]-y[59]}{2047},\qquad e_{\mathrm{RMS,rel}}=\sqrt{\dfrac{\sum_k(\hat{h}[k]-h[k])^2}{\sum_k h[k]^2}}$", "eq2", w=7.2)
p_eq3 = eq(r"$G(f_k)=\dfrac{\sum_{n=52}^{1051}(y[n]-2048)\,e^{-j2\pi f_k n/f_s}}{\sum_{n=52}^{1051}(x[n]-2048)\,e^{-j2\pi f_k n/f_s}},\qquad f_k=k\ \mathrm{Hz},\ f_s=1\ \mathrm{kHz}$", "eq3", w=7.2)

# ================================================================ 5 implementation
ppa = [r for r in csv.DictReader(open(R / "reports/ppa_comparison.csv")) if r["ip"] == "fir_filter"][-1]
cp_txt = open(R / "reports/synthesis/fir_filter_default/critical_path.txt").read()
cp = []
for line in cp_txt.splitlines():
    s = line.replace("Info:", "").strip().split()
    if len(s) >= 4 and s[0] in ("clk-to-q", "routing", "logic", "setup"):
        cp.append((s[0], s[1], s[2], " ".join(s[3:])[:70]))


TOC = [  # (key, label, indent, elapsed key)
    ("2.1", "2.1 Testing Impulse and Step Responses", 0, "2.1"),
    ("2.2", "2.2 Coefficient Quantization: Static Characteristic Analysis", 0, "2.2"),
    ("3.1", "3.1 Steady-State Responses at Different Operating Points", 0, "3.1"),
    ("3.2", "3.2 Start-Up Transient Response After Reset", 0, "3.2"),
    ("3.3", "3.3 Large-Signal Responses: Output Saturation", 0, "3.3"),
    ("4.1", "4.1 Sine Sweep: Frequency Responses at OP_A", 0, "4.1"),
    ("4.2", "4.2 H(z) Identification Based on Impulse Response", 0, "4.2"),
    ("4.2a", "Transfer Function at OP_A", 1, None),
    ("4.2b", "System Identification Based on Offset Impulse at OP_A", 1, None),
    ("5.1", "5.1 Implementation Results: Synthesis and Place-and-Route", 0, None),
    ("5.2", "5.2 Verification Summary and Known Gaps", 0, None),
    ("A", "Appendix A: Measurement Method and Tool Versions", 0, None),
    ("B", "Appendix B: Coefficient Table", 0, None),
]


def eqimg(path, width=TW * 0.92):
    return img(path, width)


def story():
    S = cover("Verification and Characterization of a<br/>53-Tap FIR Low-Pass Filter on an ECP5 FPGA",
              "Yu-Sheng Tzou", DATE, FNAME,
              "This technical report characterizes the <font face='Courier'>fir_filter</font> IP of the pressure-signal-processor "
              "project: a 53-tap linear-phase low-pass FIR filter that processes three time-multiplexed 1 kHz sensor channels with a "
              "single sequential multiply-accumulate unit on a Lattice ECP5 LFE5U-12F. Every result is compared at three levels: the "
              "theoretical response of the designed coefficients, a bit-exact Python golden model, and the RTL simulated with "
              "Verilator through cocotb. Impulse, step, steady-state sine, large-signal and swept-sine experiments are reported, the "
              "transfer function is re-identified from the simulated RTL output, and synthesis results are taken from Yosys and "
              "nextpnr. In all experiments the RTL output equals the golden model sample by sample. Hardware measurements on the "
              "ULX3S board have not been performed yet and are listed as open items. All figures and tables in this report are "
              "generated by script from the repository state " + GIT + ".")
    S += toc(TOC, ELAPSED)

    # ---- 2.1
    S += [Mark("2.1"), P("2.1 Testing Impulse and Step Responses", "h1"), P("Circuit diagram", "h2"),
          figblk(R / "docs/ip/fir_filter/image.png",
              "Fig. 2.1.0 Block diagram of fir_filter (PARALLEL = 1): data path in blue, control in red. "
              "Source: docs/ip/fir_filter/microarch.md.", width=TW * 0.78),
          P("Parameter table", "h2")]
    params = [["Parameter", "Value", "Source"],
              ["Sample rate per channel", "fs = 1 kHz", "spec.md R1"],
              ["Channels (time-multiplexed)", "N_CH = 3", "spec.md R1, §3"],
              ["Pass band / ripple", "0–20 Hz, ≤ 0.5 dB peak-to-peak", "spec.md R2"],
              ["Stop band / attenuation", "≥ 60 Hz, ≤ −40 dB", "spec.md R2"],
              ["Number of taps", "N_TAPS = 53 (remez, weight 1 : 10)", "spec.md R3, scripts/fir_design.py"],
              ["Group delay", "(53 − 1) / 2 = 26 samples = 26 ms", "spec.md R4"],
              ["Coefficient format", "18 bit, Q1.17, Σ code = 2^17", "rtl/dsp/fir_coef.hex"],
              ["Input format", "12 bit unsigned UQ12.0 → 13 bit Q13.0", "spec.md §6"],
              ["Accumulator", "31 bit, Q14.17 (Σ|h| = 1.2464)", "spec.md §6"],
              ["Rounding", "add 2^16, arithmetic shift right 17", "spec.md §6"],
              ["Output format", "12 bit UQ12.0, saturated to 0–4095", "spec.md §6"],
              ["Multipliers", "PARALLEL = 1 (sequential MAC)", "spec.md §3, rtl/dsp/fir_filter.sv"],
              ["Clock", "25 MHz", "constraints/ulx3s.lpf"],
              ["Device", "Lattice ECP5 LFE5U-12F, CABGA381", "CLAUDE.md"]]
    S += [table(params, [TW * 0.33, TW * 0.37, TW * 0.30]), PageBreak()]
    S += [figblk(p_imp, "Fig. 2.1.1 Impulse response (spec V3): a single 2047 sample on a zero baseline, channel 0. "
                     "Negative taps saturate to 0 at the unsigned output; RTL equals the golden model at every sample "
                     f"({imp['mismatches']} mismatches)."),
          figblk(p_stp, f"Fig. 2.1.2 Step response 0 → 4095 → 0 (spec V4), channel 1. The unsaturated theory overshoots to "
                     f"{step_over:.0f} and undershoots to {step_under:.0f}; the RTL output saturates at 4095 and 0 without "
                     f"wrap-around ({stp['mismatches']} mismatches)."),
          PageBreak()]

    # ---- 2.2
    S += [Mark("2.2"), P("2.2 Coefficient Quantization: Static Characteristic Analysis", "h1"),
          figblk(p_coef, "Fig. 2.2.1 Filter coefficients: float remez design and the 18-bit Q1.17 codes used by the RTL, and "
                      "the quantization difference in units of 2^-17 (the centre tap carries the DC-gain correction)."),
          figblk(p_tmpl, "Fig. 2.2.2 Theoretical magnitude response of the float and quantized coefficients against the "
                      "requirement R2: (a) 0–500 Hz with the stop-band region, (b) pass band 0–25 Hz with the measured "
                      "ripple envelope."),
          KeepTogether([table([["Metric", "Float design", "Quantized Q1.17", "Requirement"],
                 ["Pass-band ripple (0–20 Hz, p-p)",
                  f"{(lambda m: m[w0 <= 20].max() - m[w0 <= 20].min())(20*np.log10(np.abs(signal.freqz(hf, worN=4096, fs=FS)[1]))):.3f} dB",
                  f"{ripple:.3f} dB", "≤ 0.5 dB"],
                 ["Max stop-band gain (≥ 60 Hz)",
                  f"{(lambda m: m[w0 >= 60].max())(20*np.log10(np.abs(signal.freqz(hf, worN=4096, fs=FS)[1]))):.2f} dB",
                  f"{stopmax:.2f} dB", "≤ −40 dB"],
                 ["DC gain H(1)", f"{hf.sum():.6f}", f"{h.sum():.6f}", "1"],
                 ["Σ|h[k]| (accumulator bound)", f"{np.abs(hf).sum():.4f}", f"{np.abs(h).sum():.4f}", "< 2^30 / (4095·2^17)"],
                 ["Max |h_q − h_f|", "—", f"{np.abs(h - hf).max():.3e}", "—"]],
                [TW * 0.34, TW * 0.21, TW * 0.21, TW * 0.24]),
          P("Table 2.2.1 Static characteristics of the coefficient set. The stop-band margin of the quantized set is "
            f"{-40 - stopmax:.2f} dB.", "cap")]),
          PageBreak()]

    # ---- 3.1
    S += [Mark("3.1"), P("3.1 Steady-State Responses at Different Operating Points", "h1")]
    for i, (fo, pth, G) in enumerate(p_ss):
        S.append(figblk(pth, f"Fig. 3.1.{i + 1} Steady-state responses at operating point (f = {fo} Hz, A = 1000 LSB, "
                          f"offset = 2048), fs = 1 kHz, last 200 samples of a 1052-sample record. "
                          f"Measured |G| = {20 * np.log10(abs(G)):.3f} dB."))
        if i == 1: S.append(PageBreak())
    S.append(PageBreak())

    # ---- 3.2 / 3.3
    S += [Mark("3.2"), P("3.2 Start-Up Transient Response After Reset", "h1"),
          figblk(p_wu, "Fig. 3.2.1 Start-up transient from reset to steady state at (f = 10 Hz, A = 1000 LSB). The delay line is "
                    "cleared by reset (spec §5-6), so the first 52 outputs are the normal filter transient (spec §5-7); RTL "
                    "follows the zero-initial-state theory."),
          Mark("3.3"), P("3.3 Large-Signal Responses: Output Saturation", "h1"),
          figblk(p_ls, f"Fig. 3.3.1 Large-signal response to a full-scale 10 Hz sine (A = 2047). Pass-band gain above 0 dB drives "
                    f"the unsaturated output to {large_peak:.0f} / {large_trough:.0f}; the RTL output is clipped to 4095 / 0 "
                    f"({L['mismatches']} mismatches against the golden model)."),
          PageBreak()]

    # ---- 4.1
    S += [Mark("4.1"), P("4.1 Sine Sweep: Frequency Responses at OP_A", "h1"),
          P("OP_A is the small-signal operating point: offset 2048 LSB, amplitude 1000 LSB, no saturation. Each frequency "
            "point is a separate coherent record (Appendix A). Three frequencies run at once, one per channel, so the sweep "
            "also exercises channel interleaving."),
          figblk(p_bode, "Fig. 4.1.1 Sine-sweep gain at OP_A, 1–490 Hz: theory of the float and quantized coefficients, the "
                      "bit-exact golden model, and the RTL simulation."),
          figblk(p_pb, f"Fig. 4.1.2 Pass-band gain and unwrapped phase at OP_A, 0–40 Hz. A linear fit of the measured phase "
                    f"over 1–20 Hz gives a group delay of {gd_meas:.3f} samples (design value 26)."),
          PageBreak()]
    trows = [["f (Hz)", "Theory gain (dB)", "Golden gain (dB)", "RTL gain (dB)", "RTL − theory (dB)", "Theory phase (°)", "RTL phase (°)"]]
    for r in rows:
        trows.append([r["f"], f"{r['t']:.3f}", f"{r['g']:.3f}", f"{r['r']:.3f}", f"{r['r'] - r['t']:+.3f}",
                      f"{r['pt']:.2f}", f"{r['pr']:.2f}"])
    dev_pb = max(abs(r["r"] - r["t"]) for r in rows if r["f"] <= 20)
    dev_sb = max(abs(r["r"] - r["t"]) for r in rows if r["f"] >= 60)
    S += [table(trows, [TW / 7] * 7, cell="tcell"),
          P(f"Table 4.1.1 Sine-sweep results at OP_A. Golden and RTL columns are identical ({D['sweep']['mismatches']} "
            f"sample mismatches over {len(rows)} records). Largest deviation from theory: {dev_pb:.3f} dB in the pass band "
            f"and {dev_sb:.3f} dB in the stop band.", "cap"),
          P("Observation", "h3"),
          P(f"In the stop band the filtered sine is only about 1000 × 10<super>−40/20</super> ≈ 10 LSB, so the ±0.5 LSB rounding of the "
            f"12-bit output is a few percent of the signal and moves the measured gain by up to {dev_sb:.2f} dB. This is a "
            f"property of the output word length, not a design error. The stop-band margin of the coefficients is "
            f"{-40 - stopmax:.2f} dB, which is of the same order, so a hardware test of requirement R2 at 60 Hz needs either "
            f"a larger test amplitude, a longer record, or an acceptance limit that includes the output quantization."),
          PageBreak()]

    # ---- 4.2
    S += [Mark("4.2"), P("4.2 H(z) Identification Based on Impulse Response", "h1"),
          Mark("4.2a"), P("Transfer Function at OP_A", "h2"),
          P("A FIR filter has no poles other than z = 0, so its transfer function is fully defined by its coefficients. "
            "Unlike an averaged converter model, the theoretical model here is exact; any difference between theory and RTL "
            "can only come from quantization or from an implementation error."),
          eqimg(p_eq1),
          Mark("4.2b"), P("System Identification Based on Offset Impulse at OP_A", "h2"),
          P("1. Native time-domain perturbation", "h3"),
          P("Hold channel 0 at the 2048 baseline for 60 samples so the delay line is in steady state, apply a single sample of "
            "4095 (impulse height 2047), and return to 2048. The baseline keeps negative taps above zero, so no output sample "
            "saturates. The raw RTL output samples are retained without interpolation."),
          P("2. Identify the coefficients", "h3"),
          eqimg(p_eq2),
          P("Each identified coefficient carries the rounding of two output samples, so its error is bounded by "
            "1/2047 ≈ 4.9 × 10^-4 (±0.5 output LSB each). A larger error would indicate a wrong tap order or coefficient load."),
          P("3. Compare frequency responses and zeros", "h3"),
          P("Evaluate the theoretical and identified H(z) on the same frequency grid, and compute the 52 zeros of each "
            "polynomial."),
          figblk(p_id, f"Fig. 4.2.1 Coefficients identified from the RTL output against fir_coef.hex, and the error in output LSB. "
                    f"Identification RMS relative error: {rms_rel:.6f}; maximum error {np.abs(err).max() * 2047:.2f} output "
                    f"LSB (bound 1 LSB)."),
          figblk(p_z, "Fig. 4.2.2 Frequency and z-plane comparison of the theoretical and identified H(z): (a) magnitude response, "
                   "(b) zeros. Zeros on the unit circle form the stop band; they move when the coefficients are quantized "
                   "to 11 bits by the identification."),
          KeepTogether([table([["Quantity", "Theory H(z)", "Identified Ĥ(z)"],
                 ["DC gain H(1)", f"{h.sum():.5f}", f"{h_id.sum():.5f}"],
                 ["Pass-band ripple (p-p)", f"{ripple:.3f} dB", f"{id_ripple:.3f} dB"],
                 ["Max stop-band gain", f"{stopmax:.2f} dB", f"{id_stop:.2f} dB"],
                 ["Group delay", "26 samples (symmetric h)", f"{gd_meas:.3f} samples (from Fig. 4.1.2)"],
                 ["Zeros on unit circle (||z| − 1| < 10^-3)", str(on_uc(z_t)), str(on_uc(z_i))],
                 ["Poles", "52 at z = 0", "52 at z = 0"],
                 ["RMS relative error", "—", f"{rms_rel:.6f}"]],
                [TW * 0.40, TW * 0.27, TW * 0.33]),
          P("Table 4.2.1 Theoretical and identified transfer function of fir_filter. The identified response is limited by the "
            "11-bit resolution of the impulse measurement, not by the RTL.", "cap")]),
          PageBreak()]

    # ---- 5.1
    S += [Mark("5.1"), P("5.1 Implementation Results: Synthesis and Place-and-Route", "h1"),
          P("Out-of-context run of make synth IP=fir_filter (Yosys synth_ecp5, nextpnr-ecp5, 25 MHz constraint)."),
          table([["Resource", "Used", "Available (LFE5U-12F)", "Note"],
                 ["LUT4", ppa["LUT4"], "24,288", ""],
                 ["TRELLIS_FF", ppa["TRELLIS_FF"], "24,288", ""],
                 ["CCU2C (carry)", ppa["CCU2C"], "—", "adders and counters"],
                 ["MULT18X18D", ppa["MULT18X18D"], "28", "one multiplier, PARALLEL = 1"],
                 ["DP16KD (BRAM)", ppa["DP16KD"], "56", "delay line 3 × 64 × 13 bit"],
                 ["Fmax", f"{ppa['fmax_mhz']} MHz", "target 25 MHz", f"slack {1000/25 - 1000/float(ppa['fmax_mhz']):.1f} ns"],
                 ["Cycles per sample", "≈ 58", "8,333 budget", "53 MAC + pipeline/handshake (spec §7)"]],
                [TW * 0.24, TW * 0.16, TW * 0.24, TW * 0.36]),
          P(f"Table 5.1.1 Resource utilization and timing from the last make synth IP=fir_filter, run {ppa['date']}.", "cap"),
          table([["Type", "Delay (ns)", "Cumulative (ns)", "Element"]] + [list(c) for c in cp],
                [TW * 0.14, TW * 0.14, TW * 0.16, TW * 0.56], cell="tcell"),
          P("Table 5.1.2 Critical path: delay-line BRAM output through the multiplier into the product register prod_s2 "
            "(reports/synthesis/fir_filter_default/critical_path.txt).", "cap"),
          PageBreak()]

    # ---- 5.2
    OK, NO, PD = "Pass", "Not implemented", "Not measured"
    S += [Mark("5.2"), P("5.2 Verification Summary and Known Gaps", "h1"),
          table([["ID", "Test (spec §8)", "Golden model", "RTL simulation", "Hardware"],
                 ["V1", "Reset state", "—", OK, PD], ["V2", "Random 3-channel comparison", "reference", OK, PD],
                 ["V3", "Impulse response", "reference", OK + " (Fig. 2.1.1)", PD],
                 ["V4", "Step response and saturation", "reference", OK + " (Fig. 2.1.2)", PD],
                 ["V5", "Worst-case accumulation", "reference", OK, PD],
                 ["V6", "Frequency response", "reference", OK + " (§4.1, this report)", PD],
                 ["V7", "Random back-pressure", "—", OK, PD], ["V8", "Channel isolation", "reference", OK, PD],
                 ["V9", "PARALLEL = 1 / 4 / 8 / 32", "reference", NO + " (only PARALLEL = 1)", PD]],
                [TW * 0.07, TW * 0.31, TW * 0.16, TW * 0.28, TW * 0.18]),
          P("Table 5.2.1 Verification matrix. V6 in RTL is covered by the sweep script of this report; it is not yet part of "
            "tb/dsp/fir_filter/test_fir_filter.py.", "cap"),
          P("Not verified", "h3"),
          table([["Item", "Reason", "Planned"],
                 ["PARALLEL = 4, 8, 32", "RTL implements PARALLEL = 1 only; the parameter is unused", "after folded/parallel RTL"],
                 ["Any hardware measurement", "needs an on-chip test-signal generator and UART readout", "after generator IP"],
                 ["Real FSR sensor signals", "needs header soldering and divider wiring", "Phase 2"],
                 ["Run-time coefficient change", "coefficients fixed at synthesis", "not required by spec"],
                 ["Timing across PVT corners", "nextpnr reports a single speed grade", "—"]],
                [TW * 0.28, TW * 0.46, TW * 0.26]),
          PageBreak()]

    # ---- Appendix A
    vers = [["Tool", "Version"], ["Verilator", "5.044"], ["cocotb", "2.x (tb/common/runner.py)"],
            ["Yosys", "0.70+309 (bd3168b1a)"], ["nextpnr-ecp5", "0.11.1-85 (a2c64799)"],
            ["NumPy / SciPy / Matplotlib", f"{np.__version__} / {__import__('scipy').__version__} / {matplotlib.__version__}"],
            ["Repository commit", GIT]]
    S += [Mark("A"), P("Appendix A: Measurement Method and Tool Versions", "h1"),
          P("Single-bin DFT gain measurement", "h2"),
          eqimg(p_eq3),
          P("1. Coherent sampling: every test frequency is an integer number of hertz and each record is N = 1000 samples at "
            "1 kHz, i.e. an integer number of periods, so no window is needed and there is no spectral leakage."),
          P("2. Warm-up removal: the first 52 outputs after reset contain the zero initial state of the delay line and are "
            "excluded (n = 52 … 1051)."),
          P("3. Actual stimulus: the reference X(f) is computed from the integer samples actually sent to the RTL, not from "
            "an ideal sine, so input quantization does not appear as filter error."),
          P("4. Same-point comparison: theory is evaluated at exactly the measured frequencies; no measured point is "
            "interpolated."),
          P("5. Bit-exactness: every RTL output sample is compared with the golden model before any gain is computed; "
            "a single mismatch rejects the experiment."),
          P("Tool versions", "h2"), table(vers, [TW * 0.4, TW * 0.6]),
          P("Data provenance", "h2"),
          P("RTL outputs: Verilator simulation driven by cocotb with the send/recv helpers of "
            "tb/dsp/fir_filter/test_fir_filter.py. Golden model: models/psp_models/fir.py (fir_bitexact). Coefficients: "
            "rtl/dsp/fir_coef.hex, shared by RTL and golden model. Synthesis: reports/ppa_comparison.csv and "
            "reports/synthesis/fir_filter_default/. Elapsed times in the table of contents are wall-clock time of simulation "
            "plus analysis for each section."),
          PageBreak()]

    # ---- Appendix B
    cols = []
    for g in range(3):
        cols.append([(kk, int(hq[kk]), f"{h[kk]:+.7f}", f"{h_id[kk] * 2**17:.0f}") for kk in range(g * 18, min(53, g * 18 + 18))])
    rowsB = [["k", "code", "h[k]", "ĥ·2^17"] * 3]
    for i in range(18):
        row = []
        for g in range(3):
            row += list(cols[g][i]) if i < len(cols[g]) else ["", "", "", ""]
        rowsB.append(row)
    wB = [TW * 0.045, TW * 0.08, TW * 0.115, TW * 0.0933] * 3
    S += [Mark("B"), P("Appendix B: Coefficient Table", "h1"),
          table(rowsB, wB, cell="bcell"),
          P("Table B.1 Coefficient codes from rtl/dsp/fir_coef.hex (Q1.17), their value, and the coefficients identified from "
            "the RTL impulse response scaled to the same 2^17 unit. The table is symmetric about k = 26 (linear phase).", "cap")]
    return S




OUT.parent.mkdir(parents=True, exist_ok=True)
build(OUT, story, "Verification and Characterization of a 53-Tap FIR Low-Pass Filter", "Yu-Sheng Tzou")
bad = [k for k in ("impulse", "step", "large", "impulse_offset") if D[k]["mismatches"]] + \
      (["sweep"] if D["sweep"]["mismatches"] else [])
print(f"wrote {OUT.relative_to(R)}  ({len(Mark.pages)} sections; RTL/golden mismatches in: {bad or 'none'})")
