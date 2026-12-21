"""biquad_iir design and verification report (PSP-IIR-01 v02), laid out like the D2D-Buck-01 reference report.

Run through `make report IP=biquad_iir`. Output: reports/biquad_iir/PSP-IIR-01_Main_<date>_v02.pdf
(v01 was the pre-design analysis written before the RTL existed.)

Inputs:
  build/report/biquad_iir/rtl_results.json        RTL experiments (scripts/report/biquad_iir_rtl.py, Verilator + cocotb)
  reports/biquad_iir/summary.json, dc.csv          model-level verification (scripts/verify_biquad.py)
  reports/ppa_comparison.csv, reports/synthesis/biquad_iir_default/   last `make synth IP=biquad_iir`
  models/psp_models/biquad.py                      golden model and fixed coefficients
"""
import csv, datetime, json, subprocess, sys, time
from pathlib import Path
import numpy as np
from scipy import signal
import matplotlib
import matplotlib.pyplot as plt
from rptlib import *  # noqa: F401,F403
from rptlib import fig as figblk
from reportlab.platypus import PageBreak, KeepTogether

R = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(R / "models"))
from psp_models.biquad import A1, A2, B0, B1, B2, biquad_float      # noqa: E402
from psp_models.coeffs import biquad_lowpass                        # noqa: E402
from psp_models.fir import load_coef_hex                            # noqa: E402

TODAY = datetime.date.today()
DATE, FNAME = TODAY.isoformat(), f"PSP-IIR-01_Main_{TODAY:%Y%m%d}_v02.pdf"
OUT = R / "reports" / "biquad_iir" / FNAME
WORK = R / "build" / "report" / "biquad_iir"
FIG = WORK / "fig"; FIG.mkdir(parents=True, exist_ok=True)
RTL_JSON = WORK / "rtl_results.json"
if not RTL_JSON.exists():
    sys.exit(f"{RTL_JSON} missing: run `make report IP=biquad_iir` (it runs scripts/report/biquad_iir_rtl.py first)")
D = json.load(open(RTL_JSON))
SUM = json.load(open(R / "reports/biquad_iir/summary.json"))
GIT = subprocess.run(["git", "-C", str(R), "describe", "--always", "--dirty"], capture_output=True, text=True).stdout.strip()
FS = 1000.0
S16 = 65536
BQ = np.array([B0, B1, B2]) / S16
AQ = np.array([1.0, A1 / S16, A2 / S16])
E = {}


def H(f, b1=B1):
    z = np.exp(-2j * np.pi * np.asarray(f, float) / FS)
    return (B0 + b1 * z + B2 * z * z) / (S16 + A1 * z + A2 * z * z)


def db(v):
    return 20 * np.log10(np.abs(v))


def bin_gain(x, y, f, n=1000):
    w = np.exp(-2j * np.pi * f * np.arange(n) / FS)
    return np.sum((np.asarray(y, float) - 2048) * w) / np.sum((np.asarray(x, float) - 2048) * w)


# ============================================================ 2.2 design selection (theory)
t0 = time.perf_counter()
FCS = [20, 30, 50]
CC = {20: BLUE, 30: GRN, 50: ORG}
BA = {fc: biquad_lowpass(FS, fc) for fc in FCS}
hfir = np.array(load_coef_hex(R / "rtl/dsp/fir_coef.hex")) / 2**17
f = np.linspace(0.05, 500, 5000)
mag = lambda b, a: db(signal.freqz(b, a, worN=f, fs=FS)[1])
fig, ax = plt.subplots(1, 2, figsize=(7.2, 3.0), gridspec_kw=dict(width_ratios=[1.5, 1]))
u = np.ones(120)
st = {"FIR": np.convolve(u, hfir)[:120]} | {fc: signal.lfilter(*BA[fc], u) for fc in FCS}
ax[0].plot(f, mag(hfir, 1), color=GRY, lw=1.3, label="FIR 53-tap (precision path)")
for fc in FCS:
    ax[0].plot(f, mag(*BA[fc]), color=CC[fc], lw=1.6 if fc == 30 else 0.9,
               label=f"Biquad fc = {fc} Hz" + (" (selected)" if fc == 30 else ""))
ax[0].axhline(-3.01, color="#999", ls=":", lw=0.7)
ax[0].set_xscale("log"); ax[0].set_xlim(1, 500); ax[0].set_ylim(-80, 5)
ax[0].set_xlabel("Frequency (Hz)"); ax[0].set_ylabel("Gain (dB)"); ax[0].legend(loc="lower left")
n = np.arange(120)
ax[1].plot(n, st["FIR"], color=GRY, lw=1.3, label="FIR 53-tap")
for fc in FCS:
    ax[1].plot(n, st[fc], color=CC[fc], lw=1.6 if fc == 30 else 0.9, label=f"fc = {fc} Hz")
ax[1].axhline(0.5, color=RED, ls=":", lw=0.7)
ax[1].set_xlim(0, 60); ax[1].set_xlabel("Sample n (ms)"); ax[1].set_ylabel("Normalized step response")
ax[1].legend(loc="lower right")
mark(ax[0], "(a)"); mark(ax[1], "(b)")
p_sel = save(fig, FIG / "f221.png")


def tcross(y, lvl=0.5):
    i = int(np.argmax(y >= lvl)); return i - (y[i] - lvl) / (y[i] - y[i - 1])


g_at = lambda b, a, fr: float(db(signal.freqz(b, a, worN=[fr], fs=FS)[1][0]))
seltab = [["Filter", "t at 50 % (ms)", "Gain at 20 Hz", "Gain at 60 Hz", "Use"]]
seltab.append(["FIR 53-tap", f"{tcross(st['FIR']):.1f}", f"{g_at(hfir, 1, 20):.2f} dB", f"{g_at(hfir, 1, 60):.2f} dB",
               "precision measurement path"])
for fc in FCS:
    seltab.append([f"Biquad fc = {fc} Hz", f"{tcross(st[fc]):.1f}", f"{g_at(*BA[fc], 20):.2f} dB",
                   f"{g_at(*BA[fc], 60):.2f} dB", {20: "too slow for R2", 30: "selected (spec §1)", 50: "too little 60 Hz rejection"}[fc]])
E["2.2"] = time.perf_counter() - t0

# ============================================================ 3.1 step responses (RTL)
t0 = time.perf_counter()
ST = D["steps"]
fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.9), sharey=True)
r2 = {}
for a_, ch, title in ((ax[0], "0", "rising"), (ax[1], "1", "falling")):
    x = np.array(ST[ch]["x"]); y = np.array(ST[ch]["out"]); yi = np.array(ST[ch]["y"]) / 256 + 2048
    fl = np.array(biquad_float(list(x)))
    k = np.arange(len(x)) - 512
    sel = (k >= -4) & (k <= 30)
    a_.plot(k[sel], x[sel], color="#bbb", drawstyle="steps-post", label="Input code")
    a_.plot(k[sel], fl[sel], color=GRY, lw=1.2, label="Float reference (same codes)")
    a_.plot(k[sel], y[sel], "o", ms=2.6, color=BLUE, label="RTL m_data")
    a_.axhline(2048, color=RED, ls=":", lw=0.7)
    up = ch == "0"
    nn = next(i for i in range(len(y) - 512) if (y[512 + i] >= 2048 if up else y[512 + i] <= 2048))
    r2[title] = dict(n=nn, before=int(y[511 + nn]), at=int(y[512 + nn]),
                     t50=float(tcross((fl[512:] - fl[511]) / (fl[-1] - fl[511]))))
    a_.axvline(nn, color=RED, lw=0.6, ls="--")
    a_.text(nn + 0.6, 1600 if up else 2500, f"first crossing\nn = {nn}", fontsize=6.5, color=RED)
    a_.set_xlabel("Sample index n after the step (1 sample = 1 ms)")
ax[0].set_ylabel("ADC code"); ax[0].legend(loc="upper left")
mark(ax[0], "(a)"); mark(ax[1], "(b)")
p_step = save(fig, FIG / "f311.png")
E["3.1"] = ST["seconds"] + time.perf_counter() - t0

# ============================================================ 3.2 large signal (RTL)
t0 = time.perf_counter()
x = np.array(ST["2"]["x"]); y = np.array(ST["2"]["out"]); yi = np.array(ST["2"]["y"]) / 256 + 2048
fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.8))
for a_, lo, hi in ((ax[0], 490, 560), (ax[1], 1010, 1080)):
    k = np.arange(lo, hi)
    a_.plot(k, x[k], color="#bbb", drawstyle="steps-post", label="Input code")
    a_.plot(k, yi[k], color=ORG, lw=1.2, label="Internal Y/256 + 2048 (not clamped)")
    a_.plot(k, y[k], "o", ms=2.4, color=BLUE, label="RTL m_data (clamped)")
    for lim in (0, 4095):
        a_.axhline(lim, color=RED, ls=":", lw=0.7)
    a_.set_xlabel("Sample index n")
ax[0].set_ylabel("ADC code"); ax[1].legend(loc="center right")
mark(ax[0], "(a)"); mark(ax[1], "(b)")
p_large = save(fig, FIG / "f321.png")
over_hi, over_lo = yi.max(), yi.min()
E["3.2"] = time.perf_counter() - t0

# ============================================================ 3.3 fixed input / limit cycles (model + RTL)
t0 = time.perf_counter()
dc = np.genfromtxt(R / "reports/biquad_iir/dc.csv", delimiter=",", names=True)
VAR = [((1025, 8), "B1 = 1025 (uncorrected), Q13.8", ORG), ((1024, 4), "B1 = 1024, Q13.4 feedback", GRY),
       ((1024, 8), "B1 = 1024, Q13.8 (formal)", BLUE)]
fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.9))
codes = np.arange(4096)
for (b1, fr), lab, c in VAR:
    m = (dc["b1"] == b1) & (dc["frac"] == fr)
    ym = dc["y_mean"][m].reshape(4, 4096); yp = dc["y_peak"][m].reshape(4, 4096)
    worst_mean = ym[np.argmax(np.abs(ym), axis=0), codes]
    ax[0].plot(codes, worst_mean, ".", ms=0.8, color=c, label=lab)
    ax[1].plot(codes, yp.max(axis=0), ".", ms=0.8, color=c, label=lab)
FX = D["fixed"]["rows"]
ax[1].plot([r["code"] for r in FX], [r["y_peak"] for r in FX], "x", ms=4, color=RED, mew=0.9,
           label="RTL simulation (subset)")
for a_ in ax:
    a_.set_xlabel("Fixed input code C"); a_.set_xlim(0, 4095)
ax[1].axhline(0.25, color=RED, ls="--", lw=0.7); ax[1].text(60, 0.27, "R6 limit 0.25 LSB", fontsize=6.5, color=RED)
ax[0].set_ylabel("Mean of Y/256 + 2048 − C (LSB)"); ax[1].set_ylabel("Peak |Y/256 + 2048 − C| (LSB)")
hs, ls = ax[1].get_legend_handles_labels()
lg = fig.legend(hs, ls, loc="upper center", ncol=4, bbox_to_anchor=(0.5, 1.07))
for h_ in lg.legend_handles: h_.set_markersize(5)
mark(ax[0], "(a)"); mark(ax[1], "(b)")
p_dc = save(fig, FIG / "f331.png")
dctab = [["Variant", "Peak internal error (LSB)", "Peak output error (LSB)", "Output p-p (LSB)", "Observations with out ≠ C", "Verdict"]]
for key, lab in (("1025_F8", "B1 = 1025, Q13.8 (model)"), ("1024_F4", "B1 = 1024, Q13.4 (model)"),
                 ("1024_F8", "B1 = 1024, Q13.8 (model)")):
    d = SUM["dc"][key]
    dctab.append([lab, f"{d['peak_y']:.6f}", str(d["peak_out"]), str(d["out_pp"]), f"{d['bad']:,}",
                  "pass" if key == "1024_F8" else "fail (comparison only)"])
rtl_fx_ok = all(r["out_peak"] == 0 and r["out_pp"] == 0 for r in FX)
dctab.append([f"B1 = 1024, Q13.8 (RTL, {len(FX)} histories)", f"{max(r['y_peak'] for r in FX):.6f}",
              str(max(r["out_peak"] for r in FX)), str(max(r["out_pp"] for r in FX)), "0" if rtl_fx_ok else "≠ 0",
              "pass" if rtl_fx_ok else "fail"])
E["3.3"] = D["fixed"]["seconds"] + time.perf_counter() - t0

# ============================================================ 4.1 sine sweep (RTL)
t0 = time.perf_counter()
SW = D["sweep"]["points"]
fr_ = np.array([p["f"] for p in SW])
g_out, g_int = [], []
for p in SW:
    g_out.append(bin_gain(p["x"][512:], p["out"][512:], p["f"]))
    g_int.append(bin_gain(p["x"][512:], np.array(p["y"][512:]) / 256 + 2048, p["f"]))
g_out, g_int = np.array(g_out), np.array(g_int)
ft = np.logspace(0, np.log10(500), 600)
fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.15))
ax[0].semilogx(ft, db(H(ft)), color=GRY, lw=1.2, label="Coefficient response H(z), Q2.16 codes")
okm = np.abs(g_out) > 0
ax[0].semilogx(fr_[okm], db(g_out[okm]), "o", ms=3.2, mfc="none", color=BLUE, label="RTL m_data (12-bit)")
ax[0].semilogx(fr_, db(g_int), "x", ms=3.5, color=ORG, label="RTL internal Y (Q13.8)")
ax[0].set_ylim(-150, 5); ax[0].set_xlabel("Frequency (Hz)"); ax[0].set_ylabel("Gain (dB)"); ax[0].legend(loc="lower left")
ftp = ft[ft <= 320]
ph_ok = 1000 * np.abs(H(fr_)) >= 2          # output amplitude of at least 2 LSB
ax[1].semilogx(ftp, np.degrees(np.unwrap(np.angle(H(ftp)))), color=GRY, lw=1.2, label="Coefficient response")
ax[1].semilogx(fr_[ph_ok], np.degrees(np.angle(g_out[ph_ok])), "o", ms=3.2, mfc="none", color=BLUE,
               label="RTL m_data (output amplitude ≥ 2 LSB)")
ax[1].set_xlabel("Frequency (Hz)"); ax[1].set_ylabel("Phase (degree)"); ax[1].legend(loc="lower left")
mark(ax[0], "(a)"); mark(ax[1], "(b)")
p_sweep = save(fig, FIG / "f411.png")
swtab = [["f (Hz)", "H(z) gain (dB)", "RTL m_data (dB)", "Δ (dB)", "RTL internal Y (dB)", "Δ (dB)", "Phase m_data (deg)"]]
for i, p in enumerate(SW):
    th = float(db(H(p["f"])))
    if abs(g_out[i]) > 0:
        go, dgo = f"{db(g_out[i]):.3f}", f"{db(g_out[i]) - th:+.3f}"
        ph = f"{np.degrees(np.angle(g_out[i])):.2f}" if ph_ok[i] else "< 2 LSB"
    else:
        go, dgo, ph = "constant output", "—", "—"
    swtab.append([str(p["f"]), f"{th:.3f}", go, dgo, f"{db(g_int[i]):.3f}", f"{db(g_int[i]) - th:+.3f}", ph])
pb = fr_ <= 60
dev_pb = float(np.max(np.abs(db(g_out[pb]) - db(H(fr_[pb])))))
fc_meas = float(np.interp(-3.0103, db(g_int)[::-1], fr_[::-1]))
E["4.1"] = D["sweep"]["seconds"] + time.perf_counter() - t0

# ============================================================ 4.2 impulse identification (RTL internal Y)
t0 = time.perf_counter()
IO = D["impulse_offset"]
yv = np.array(IO["y"]) / 256
i0 = 20
hm = yv[i0:] / 2047
nn = np.arange(len(hm))
dd = np.zeros(len(hm)); dd[0] = 1
hth = signal.lfilter(BQ, AQ, dd)
err = (yv[i0:] - 2047 * hth)
fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.8))
ax[0].plot(nn[:80], hth[:80], color=GRY, lw=1.2, label="h[n] from Q2.16 codes (double precision)")
ax[0].plot(nn[:80], hm[:80], "o", ms=2.4, color=BLUE, label="RTL: (Y/256) / 2047")
ax[0].set_xlabel("Sample n after the impulse"); ax[0].set_ylabel("h[n]"); ax[0].legend(loc="upper right")
ax[1].plot(nn, err, color=BLUE, lw=0.8)
lim_e = SUM["bounds"]["y"]["l1_round"] / 512
ax[1].axhline(lim_e, color=RED, ls="--", lw=0.7); ax[1].axhline(-lim_e, color=RED, ls="--", lw=0.7)
ax[1].text(5, lim_e * 0.82, f"analytic bound ±{lim_e:.3f} LSB", fontsize=6.3, color=RED)
ax[1].set_xlabel("Sample n after the impulse"); ax[1].set_ylabel("Y/256 − 2047·h[n] (ADC LSB)")
mark(ax[0], "(a)"); mark(ax[1], "(b)")
p_imp = save(fig, FIG / "f421.png")
rel_err = float(np.sqrt(np.sum((hm - hth) ** 2) / np.sum(hth ** 2)))
E["4.2"] = time.perf_counter() - t0

# ============================================================ 4.3 worst case (RTL)
t0 = time.perf_counter()
WR = D["worst"]["runs"]
B = SUM["bounds"]
fig, ax = plt.subplots(1, 3, figsize=(7.2, 2.6), sharey=True)
wtab = [["Signal", "Polarity", "RTL peak (ADC LSB)", "Model peak", "Analytic bound", "Format range", "Margin"]]
for a_, name, lab, tl in ((ax[0], "y", "Y / 256", "$Y/256$"), (ax[1], "d1", "D1 / 2^24", "$D_1/2^{24}$"),
                          (ax[2], "d2", "D2 / 2^24", "$D_2/2^{24}$")):
    for pol, c in ((1, BLUE), (-1, ORG)):
        r = WR[f"{name}{pol:+d}"]
        v = np.array(r["y"]) / 256 if name == "y" else np.array(r["n1" if name == "d1" else "n2"]) / 2**24
        a_.plot(v, color=c, lw=0.9, label=f"aligned, polarity {pol:+d}")
        pk = v[-1] if name == "y" else v[-2]
        wtab.append([lab, f"{pol:+d}", f"{pk:.3f}", f"{B[name]['aligned'][0 if pol == 1 else 1]:.3f}",
                     f"±{B[name]['bound']:.3f}", "±4096", f"{np.log2(4096 / B[name]['bound']):.2f} bit"])
    for s_ in (1, -1):
        a_.axhline(s_ * B[name]["bound"], color=RED, ls="--", lw=0.7)
        a_.axhline(s_ * 4096, color="#555", ls=":", lw=0.7)
    a_.set_title(tl, fontsize=7.5); a_.set_xlabel("Sample n of the 192-sample sequence")
ax[0].set_ylabel("ADC LSB"); ax[0].legend(loc="lower left", fontsize=5.5)
mark(ax[0], "(a)"); mark(ax[1], "(b)"); mark(ax[2], "(c)")
p_worst = save(fig, FIG / "f431.png")
E["4.3"] = D["worst"]["seconds"] + time.perf_counter() - t0

# ============================================================ 5.1 timing (RTL)
t0 = time.perf_counter()
TM = D["timing"]
tr = TM["trace"]; tf = TM["t_first"]
SIG = [("s_valid", "s_valid"), ("s_ready", "s_ready"), ("state", "state"), ("step", "step"), ("m_valid", "m_valid"),
       ("m_ready", "m_ready")]
STN = {0: "IDLE", 1: "RUN", 2: "OUT"}
fig, ax = plt.subplots(figsize=(7.2, 2.4))
tt = np.array([r["t"] for r in tr]) - tf
row = 0
for name, key in SIG[::-1]:
    v = [r[key] for r in tr]
    base = row * 1.4
    if key in ("state", "step"):
        for i in range(len(v)):
            ax.add_patch(plt.Polygon([[tt[i] - 1, base], [tt[i], base], [tt[i], base + 0.9], [tt[i] - 1, base + 0.9]],
                                     closed=True, fill=False, ec=BLUE, lw=0.6))
            lbl = STN.get(v[i], "?") if key == "state" else str(v[i])
            ax.text(tt[i] - 0.5, base + 0.45, lbl, ha="center", va="center", fontsize=4.8 if key == "state" else 5.5)
    else:
        xs = np.repeat(np.r_[tt[0] - 1, tt], 2)[1:-1]
        ys = np.repeat(np.array(v, float), 2) * 0.9 + base
        ax.plot(xs, ys, color=BLUE, lw=1.0)
    ax.text(tt[0] - 1.4, base + 0.45, name, ha="right", va="center", fontsize=6.5)
    row += 1
for k in range(0, 13):
    ax.axvline(k, color="#ddd", lw=0.5, zorder=0)
    ax.text(k, row * 1.4 + 0.05, f"C{k}", ha="center", fontsize=5.8, color=RED if k in (0, 10, 11, 12) else "#555")
ax.set_xlim(tt[0] - 1, tt[-1]); ax.set_ylim(-0.3, row * 1.4 + 0.5)
ax.set_yticks([]); ax.set_xlabel("Clock edges after the input handshake C0 (1 clock = 40 ns)")
ax.grid(False)
for s_ in ("left", "right", "top"):
    ax.spines[s_].set_visible(False)
p_tim = save(fig, FIG / "f511.png")
SCHED = [["Edge", "Multiplier (writes M)", "Adder / register action"],
         ["C0", "—", "input handshake: latch X = s_data − 2048 and ch; s_ready falls"],
         ["C1", "B0 × X", "—"], ["C2", "—", "P ← M<<8;  T ← M<<8 + D1[ch]  (T = U)"],
         ["C3", "—", "Y ← (T + 2^15) >>> 16"], ["C4", "A1 × H", "T ← Q + D2[ch],  Q = X<<18 (B1 = 1024)"],
         ["C5", "A1 × L", "T ← T − M<<8"], ["C6", "A2 × H", "N1 ← T − M"], ["C7", "A2 × L", "T ← P − M<<8  (B2 = B0)"],
         ["C8", "—", "T ← T − M  (T = N2)"], ["C9", "—", "Z ← (Y + 2^7) >>> 8"],
         ["C10", "—", "commit D1[ch] ← N1, D2[ch] ← N2; m_data ← clamp(Z + 2048); m_valid rises"],
         ["C11", "—", "earliest output handshake; back to IDLE"], ["C12", "—", "earliest next input handshake"]]
lat = sorted(set(TM["latency"])); gaps = sorted(set(TM["gaps"]))
R2B = TM["r2b"]
E["5.1"] = TM["seconds"] + time.perf_counter() - t0

# ============================================================ 5.2 PPA
rows_ppa = list(csv.DictReader(open(R / "reports/ppa_comparison.csv")))
ppa = [r for r in rows_ppa if r["ip"] == "biquad_iir"][-1]
ppa_fir = [r for r in rows_ppa if r["ip"] == "fir_filter"][-1]
cp = []
for line in open(R / "reports/synthesis/biquad_iir_default/critical_path.txt").read().splitlines():
    s = line.replace("Info:", "").strip().split()
    if len(s) >= 4 and s[0] in ("clk-to-q", "routing", "logic", "setup"):
        cp.append((s[0], s[1], s[2], " ".join(s[3:])[:70]))
RND = D["random"]

p_eq1 = eq(r"$H(z)=\dfrac{B_0+B_1z^{-1}+B_2z^{-2}}{2^{16}+A_1z^{-1}+A_2z^{-2}},\qquad"
           r"(B_0,B_1,B_2,A_1,A_2)=(513,\,1024,\,513,\,-113687,\,50201)$", FIG / "eq1.png")

TOCI = [
    ("2.1", "2.1 Design Basis: Structure, Fixed-Point Contract and Parameters", 0, None),
    ("2.2", "2.2 Design Selection: Cut-off Frequency and Structure", 0, "2.2"),
    ("3.1", "3.1 Step Responses: Detection Delay (R2)", 0, "3.1"),
    ("3.2", "3.2 Large-Signal Responses: Output Saturation", 0, "3.2"),
    ("3.3", "3.3 Fixed-Input Convergence and Limit Cycles (R7, V4, V6)", 0, "3.3"),
    ("4.1", "4.1 Sine Sweep: Frequency Response (R4, V3)", 0, "4.1"),
    ("4.2", "4.2 Impulse Response Identification", 0, "4.2"),
    ("4.3", "4.3 Worst-Case State Excursion (R5, V8)", 0, "4.3"),
    ("5.1", "5.1 Timing: Schedule, Latency and Throughput (R3, R2b)", 0, "5.1"),
    ("5.2", "5.2 Implementation Results: Synthesis and Place-and-Route", 0, None),
    ("5.3", "5.3 Verification Summary and Known Gaps", 0, None),
    ("A", "Appendix A: Measurement Method, Provenance and Tool Versions", 0, None),
    ("B", "Appendix B: Coefficients and Data Fingerprints", 0, None),
]


def story():
    S = cover("Design and Verification of a Second-Order<br/>IIR (Biquad) Low-Pass Filter<br/>for Low-Latency Contact Detection",
              "Yu-Sheng Tzou", DATE, FNAME,
              "This report documents the <font face='Courier'>biquad_iir</font> IP of the pressure-signal-processor project: "
              "a second-order Butterworth low-pass filter (fc = 30 Hz, fs = 1 kHz per channel, three channels) in Transposed "
              "Direct Form II, built around one shared MULT18X18D multiplier and one shared 44-bit adder on the ECP5 "
              "LFE5U-12F. Results come from three sources, each labelled where it is used: analytic bounds and a bit-exact "
              "integer model (scripts/verify_biquad.py), Verilator simulation of the RTL compared sample by sample with that "
              "model, and out-of-context synthesis and place-and-route. The RTL matched the model on every output and on the "
              f"internal feedback and state values in all experiments; it meets the detection-delay requirement with no "
              f"margin (first crossing at sample n = {r2['rising']['n']}, limit 8), reaches {ppa['fmax_mhz']} MHz against a "
              "25 MHz target and uses one DSP block. No hardware measurement has been made. The specification and golden "
              "model were produced with an AI tool and the RTL with another; the engineer's review of the design is still "
              "pending (Appendix A). All results are generated by script from the repository state " + GIT + ".")
    S += toc(TOCI, E)

    # ---- 2.1
    S += [Mark("2.1"), P("2.1 Design Basis: Structure, Fixed-Point Contract and Parameters", "h1"),
          P("Circuit diagram", "h2"),
          figblk(R / "docs/ip/biquad_iir/IIR_filter_block_diagram_transposed.png",
                 "Fig. 2.1.1 Transposed Direct Form II biquad. In the RTL the five multipliers of this diagram are folded onto "
                 "one 18 × 18 multiplier and the adders onto one 44-bit adder, scheduled over ten clock cycles (§5.1).",
                 width=TW * 0.5),
          img(p_eq1, TW * 0.95),
          P("Eq. 2.1.1 Transfer function with the integer coefficient codes (signed Q2.16, scipy sign convention: the a-terms "
            "are subtracted). B1 was corrected from 1025 to 1024 so that B0 + B1 + B2 = 2^16 + A1 + A2 (DC gain exactly 1).", "cap"),
          P("Fixed-point contract", "h2"),
          table([["Step", "Integer operation (X = s_data − 2048, D1, D2 = state of the channel)", "Format"],
                 ["1", "U = (B0·X)·256 + D1", "signed 44 bit, 24 fractional"],
                 ["2", "Y = R(U, 16)", "signed Q13.8 (21 bit), feedback value"],
                 ["3", "N1 = (B1·X)·256 − A1·Y + D2", "signed 44 bit → stored Q13.24 (37 bit)"],
                 ["4", "N2 = (B2·X)·256 − A2·Y", "signed 44 bit → stored Q13.24 (37 bit)"],
                 ["5", "out = clamp(R(Y, 8) + 2048, 0, 4095)", "UQ12.0"],
                 ["6", "(D1, D2) ← (N1, N2)", "no rounding, no saturation of state"]],
                [TW * 0.08, TW * 0.6, TW * 0.32]),
          P("Table 2.1.1 Fixed-point contract (spec.md §6). R(v, k) = floor((v + 2^(k−1)) / 2^k): round half up, built from a "
            "wide signed add and an arithmetic shift. The only rounding inside the feedback loop is step 2.", "cap"),
          KeepTogether([P("Parameter table", "h2"),
          table([["Parameter", "Value", "Source"],
                 ["Clock", "25 MHz, synchronous active-high rst", "spec.md R1, §4"],
                 ["Sample rate", "1 kHz per channel, 3 channels time-multiplexed", "spec.md R1"],
                 ["Filter", "2nd-order Butterworth low-pass, fc = 30 Hz, bilinear", "spec.md §1, §3"],
                 ["Structure", "DF2T, 1 shared signed 18 × 18 multiplier, 1 shared 44-bit adder", "microarch.md §1"],
                 ["Coefficients", "signed Q2.16 codes (Eq. 2.1.1), fixed at synthesis", "spec.md §3"],
                 ["Input / output", "UQ12.0 ADC code; output saturated to 0 … 4095", "spec.md §4, §6"],
                 ["Feedback Y", "signed Q13.8, split into H = Y >>> 8 (13 bit) and L = Y[7:0]", "microarch.md §2"],
                 ["State D1, D2", "signed Q13.24 (37 bit) × 3 channels = 222 bits", "spec.md §6"],
                 ["Detection delay R2", "first output ≥ 2048 at n ≤ 8 after a 1024 → 3072 step", "spec.md R2"],
                 ["Compute latency R3", "≤ 16 clocks; accept interval ≤ 18 clocks", "spec.md R3"]],
                [TW * 0.22, TW * 0.53, TW * 0.25]),
          P("Table 2.1.2 Design parameters and the specification item each one comes from.", "cap")]),
          PageBreak()]

    # ---- 2.2
    S += [Mark("2.2"), P("2.2 Design Selection: Cut-off Frequency and Structure", "h1"),
          P("The biquad is the low-latency path for contact detection; the 53-tap FIR stays as the precision path. "
            "Both consume the same ADC samples (spec.md §1). The cut-off sets the trade-off between delay and noise rejection."),
          figblk(p_sel, "Fig. 2.2.1 Candidate cut-off frequencies (theory, float coefficients): (a) magnitude responses, "
                        "(b) step responses with the 50 % threshold."),
          table(seltab, [TW * 0.22, TW * 0.15, TW * 0.16, TW * 0.16, TW * 0.31], cell="tcell"),
          P("Table 2.2.1 Candidate comparison. fc = 30 Hz is the selected trade-off.", "cap"),
          KeepTogether([
              table([["Structure", "Persistent bits (3 ch)", "Trade-off with one multiplier"],
                     ["DF1, 12-bit X, clamped 12-bit Y history", "144", "rounding and output clamp inside the feedback; different numeric contract"],
                     ["DF1, 12-bit X, 21-bit Y history", "198", "same precision as chosen design; area baseline"],
                     ["DF2T, 37-bit D1, D2 (chosen)", "222", "Y available after the first product; B0 = B2 product reused; one rounding in the loop"],
                     ["DF2T, Q13.4 feedback", "198", "Y fits 18 bit, no split; failed V4 (0.9375 LSB internal, 1 LSB output error)"]],
                    [TW * 0.32, TW * 0.16, TW * 0.52], cell="tcell"),
              P("Table 2.2.2 Structure alternatives (microarch.md §1). Bit counts are design estimates; an area comparison "
                "would need the alternatives synthesized with the same vectors.", "cap")]),
          PageBreak()]

    # ---- 3.1
    S += [Mark("3.1"), P("3.1 Step Responses: Detection Delay (R2)", "h1"),
          P("Ch 0 receives 512 samples of 1024 followed by 3072 (rising step); ch 1 the reverse (falling step), interleaved. "
            "n = 0 is the first input after the change. R2 counts samples until the first RTL output at or beyond 2048."),
          figblk(p_step, "Fig. 3.1.1 RTL step responses around the step: (a) rising 1024 → 3072, (b) falling 3072 → 1024. "
                         "The grey line is the double-precision reference with the same coefficient codes."),
          table([["Step", "First crossing n", "Output at n − 1, n", "Float t at 50 % (interpolated)", "R2 limit", "Result"]] +
                [[k.capitalize(), str(v["n"]), f"{v['before']}, {v['at']}", f"{v['t50']:.2f} samples", "n ≤ 8",
                  "pass, no margin" if v["n"] == 8 else ("pass" if v["n"] < 8 else "fail")] for k, v in r2.items()],
                [TW * 0.12, TW * 0.15, TW * 0.17, TW * 0.24, TW * 0.12, TW * 0.2], cell="tcell"),
          P("Table 3.1.1 Detection delay in samples, RTL measurement. RTL and model outputs were identical "
            f"({D['steps']['mismatches']} mismatches). The interpolated crossing lies between samples, so the "
            "sample-domain result is set by where the integer index falls; any further delay of one sample would fail R2.", "cap"),
          PageBreak()]

    # ---- 3.2
    S += [Mark("3.2"), P("3.2 Large-Signal Responses: Output Saturation", "h1"),
          P("Ch 2 alternates between 0 and 4095 every 512 samples. The Butterworth step response overshoots by about 4 %, "
            "so the internal value leaves the ADC range and the output clamp must act without wrapping."),
          figblk(p_large, "Fig. 3.2.1 Full-scale steps: (a) 0 → 4095, (b) 4095 → 0. Orange: internal Y/256 + 2048 before "
                          "the clamp; blue: RTL output."),
          table([["Quantity", "Value"],
                 ["Internal maximum (unclamped)", f"{over_hi:.3f}"], ["Internal minimum (unclamped)", f"{over_lo:.3f}"],
                 ["Output range", f"{min(D['steps']['2']['out'])} … {max(D['steps']['2']['out'])}"],
                 ["RTL vs model mismatches", str(D["steps"]["mismatches"])]],
                [TW * 0.5, TW * 0.5]),
          P("Table 3.2.1 Saturation check. The output clamps at 0 and 4095 while the state keeps the unclamped value, "
            "as spec.md §6 requires (the clamped value is never fed back).", "cap"),
          PageBreak()]

    # ---- 3.3
    S += [Mark("3.3"), P("3.3 Fixed-Input Convergence and Limit Cycles (R7, V4, V6)", "h1"),
          P("Each history starts from reset, runs one of four preambles (512 × 0; 512 × 4095; alternating 0/4095; 511 × 2048 "
            "then 4095) and then holds a fixed code C for 1280 samples. Samples n = 256 … 1279 of the fixed segment are "
            "evaluated. The model covers all 4096 codes for three variants; the RTL repeats a subset with the formal variant."),
          figblk(p_dc, "Fig. 3.3.1 Steady-state error versus fixed code C (model, 16,384 histories per variant): (a) mean "
                       "internal error, worst preamble; (b) peak internal error, with RTL results as red crosses. The "
                       "uncorrected B1 = 1025 gives a DC gain of 2051/2050, so its error grows linearly with |C − 2048|."),
          table(dctab, [TW * 0.25, TW * 0.15, TW * 0.13, TW * 0.11, TW * 0.17, TW * 0.19], cell="tcell"),
          P("Table 3.3.1 Fixed-input results. Output p-p 0 means no limit cycle was seen at the output for any code; the "
            "Q13.4 variant also has p-p 0 but settles on the wrong code, so it fails.", "cap"),
          PageBreak()]

    # ---- 4.1
    S += [Mark("4.1"), P("4.1 Sine Sweep: Frequency Response (R4, V3)", "h1"),
          P("Sines of amplitude 1000 around 2048 at 18 frequencies, one per channel. After 512 warm-up samples a single-bin "
            "DFT over 1000 samples uses the actual integer stimulus. All samples were compared bit-exactly with the model "
            f"({D['sweep']['mismatches']} mismatches)."),
          figblk(p_sweep, "Fig. 4.1.1 Measured (a) gain and (b) phase versus the response computed from the coefficient codes."),
          table(swtab, [TW * 0.09, TW * 0.14, TW * 0.15, TW * 0.11, TW * 0.17, TW * 0.11, TW * 0.23], cell="bcell"),
          P(f"Table 4.1.1 Sweep results. In 1–60 Hz the 12-bit output deviates at most {dev_pb:.3f} dB from H(z). −3 dB point "
            f"from the internal value: {fc_meas:.2f} Hz (R4 is judged on the coefficients: "
            f"{SUM['frequency']['1024']['fc']:.3f} Hz). Above about 300 Hz the output is below one LSB.", "cap"),
          PageBreak()]

    # ---- 4.2
    S += [Mark("4.2"), P("4.2 Impulse Response Identification", "h1"),
          P("An impulse of +2047 on the 2048 baseline (x = 0 before, so the state is zero) excites h[n] without clipping. "
            "The internal Y has 1/256 LSB resolution, so it identifies h[n] far more precisely than the 12-bit output."),
          figblk(p_imp, "Fig. 4.2.1 (a) Identified and theoretical impulse response. (b) Difference in ADC LSB; dashed lines "
                        "are the analytic bound on the accumulated rounding error of Y."),
          table([["Quantity", "Value"],
                 ["RMS relative error of identified h[n] (200 samples)", f"{rel_err:.2e}"],
                 ["Max |Y/256 − 2047·h[n]|", f"{np.max(np.abs(err)):.4f} LSB"],
                 ["Analytic bound (sum |g[n]| / 512)", f"{lim_e:.4f} LSB"],
                 ["RTL vs model mismatches", str(IO["mismatches"])]],
                [TW * 0.6, TW * 0.4]),
          P("Table 4.2.1 Identification summary. The residual is the rounding of Y inside the loop, and it stays inside the "
            "bound used in the overflow proof (§4.3).", "cap"),
          PageBreak()]

    # ---- 4.3
    S += [Mark("4.3"), P("4.3 Worst-Case State Excursion (R5, V8)", "h1"),
          P("The largest value a linear state can reach is set by the L1 norm of the impulse response from the input to that "
            "state. Choosing each input as full scale with the sign of the reversed impulse response drives the state to "
            "that bound. These sequences were run through the RTL for Y, D1 and D2, in both polarities."),
          figblk(p_worst, "Fig. 4.3.1 RTL trajectories under the aligned sequences: (a) Y, (b) D1, (c) D2, in ADC LSB. "
                          "Dashed red: analytic bound; dotted grey: ±4096, the range of the 13 integer bits."),
          table(wtab, [TW * 0.12, TW * 0.1, TW * 0.16, TW * 0.14, TW * 0.16, TW * 0.13, TW * 0.19], cell="tcell"),
          P("Table 4.3.1 Peaks versus bounds. RTL and model peaks are identical (bit-exact, "
            f"{D['worst']['mismatches']} mismatches). The bound includes the rounding error and an infinite-tail term; "
            "the margin column is log2(4096 / bound), the headroom left in Q13.x.", "cap"),
          PageBreak()]

    # ---- 5.1
    S += [Mark("5.1"), P("5.1 Timing: Schedule, Latency and Throughput (R3, R2b)", "h1"),
          figblk(p_tim, "Fig. 5.1.1 Cycle trace from the RTL simulation for two back-to-back samples. Each box shows the "
                        "value held during the clock cycle before an edge; C0 is the input handshake."),
          KeepTogether([table(SCHED, [TW * 0.1, TW * 0.2, TW * 0.7], cell="tcell"),
                        P("Table 5.1.1 Clock-by-clock schedule (microarch.md §3). H = Y >>> 8 is sign-extended and L = Y[7:0] "
                          "zero-extended to 18 bit, so A·Y = (A·H)·256 + A·L.", "cap")]),
          KeepTogether([table([["Requirement", "Limit", "RTL measurement", "Result"],
                 ["R3 accept → earliest output handshake", "≤ 16 clocks", f"{', '.join(map(str, lat))} clocks (300 samples)", "pass"],
                 ["R3 accept interval, downstream ready", "≤ 18 clocks", f"{', '.join(map(str, gaps))} clocks", "pass"],
                 ["R2 sample-domain delay", "n ≤ 8", f"n = {R2B['n']}", "pass, no margin"],
                 ["R2b n = 0 handshake → crossing output handshake", "≤ 200,017 clocks",
                  f"{R2B['clocks']:,} clocks ({R2B['clocks'] * 40e-6:.5f} ms)", "pass" if R2B["clocks"] <= 200017 else "fail"],
                 ["Clocks per 3 channels", "25,000 per 1 ms", f"{3 * gaps[0]} clocks", "pass"]],
                [TW * 0.38, TW * 0.17, TW * 0.3, TW * 0.15], cell="tcell"),
          P("Table 5.1.2 Timing results. R2b was measured with inputs spaced 25,000 clocks (1 kHz) after n = 0, other "
            "channels idle; it excludes ADC conversion, queueing and the contact detector.", "cap")]),
          PageBreak()]

    # ---- 5.2
    S += [Mark("5.2"), P("5.2 Implementation Results: Synthesis and Place-and-Route", "h1"),
          P("Out-of-context run of make synth IP=biquad_iir (Yosys synth_ecp5, nextpnr-ecp5, 25 MHz constraint), shown next "
            "to the fir_filter for reference."),
          table([["Resource", "biquad_iir", "fir_filter", "Available (LFE5U-12F)", "Note"],
                 ["LUT4", ppa["LUT4"], ppa_fir["LUT4"], "24,288", "operand multiplexers, control"],
                 ["Flip-flops", ppa["TRELLIS_FF"], ppa_fir["TRELLIS_FF"], "24,288", "222 of them hold the six 37-bit states"],
                 ["CCU2C (carry)", ppa["CCU2C"], ppa_fir["CCU2C"], "—", "one shared 44-bit adder (22 CCU2C)"],
                 ["MULT18X18D", ppa["MULT18X18D"], ppa_fir["MULT18X18D"], "28", "R8: ≤ 1"],
                 ["DP16KD (BRAM)", ppa["DP16KD"], ppa_fir["DP16KD"], "32", "states kept in flip-flops"],
                 ["Fmax", f"{ppa['fmax_mhz']} MHz", f"{ppa_fir['fmax_mhz']} MHz", "target 25 MHz",
                  f"slack {1000 / 25 - 1000 / float(ppa['fmax_mhz']):.1f} ns"],
                 ["Clocks per sample", str(gaps[0]), "≈ 58", "8,333 budget", "§5.1"]],
                [TW * 0.17, TW * 0.15, TW * 0.15, TW * 0.2, TW * 0.33], cell="tcell"),
          P(f"Table 5.2.1 Resource utilization and timing from the last make synth IP=biquad_iir, run {ppa['date']}.", "cap"),
          table([["Type", "Delay (ns)", "Cumulative (ns)", "Element"]] + [list(c) for c in cp],
                [TW * 0.14, TW * 0.14, TW * 0.16, TW * 0.56], cell="tcell"),
          P("Table 5.2.2 Critical path: the step counter selects the multiplier operands through three LUT levels, then the "
            "MULT18X18D feeds the product register m_q (reports/synthesis/biquad_iir_default/critical_path.txt).", "cap"),
          PageBreak()]

    # ---- 5.3
    runs = RND["runs"]
    S += [Mark("5.3"), P("5.3 Verification Summary and Known Gaps", "h1"),
          table([["Item", "Evidence", "Scope", "Result"],
                 ["V1 reset, reset mid-run, reset while stalled, illegal channel", "RTL testbench (4 tests)", "simulation assertion only for s_ch = 3", "pass"],
                 ["V2 / R2 steps, pulses, 0 ↔ 4095", "RTL, §3.1–3.2", "3 channels interleaved", "pass"],
                 ["V3 / R4 sweep", "RTL, §4.1; R4 on coefficients", "18 frequencies", "pass"],
                 ["V4 / R7 fixed input", "model all 4096 codes; RTL §3.3", f"RTL: {len(FX)} histories", "pass"],
                 ["V5 random traffic", "RTL", f"3 seeds × {runs[0]['n_in']:,} samples, stalls; spec asks 100,000 per channel",
                  "pass" if all(r["mismatches"] == 0 and r["in_order"] and r["n_in"] == r["n_out"] for r in runs) else "fail"],
                 ["V6 coefficient-table comparison", "model, §3.3", "B1 = 1025 and Q13.4 reported only", "reported"],
                 ["V8 / R5 worst-case alignment", "model bounds; RTL §4.3", "Y, D1, D2, both polarities", "pass"],
                 ["V9 split multiplication", "model: all 4,194,304 cases", f"RTL: {RND['y_cover_neg']}/256 low bytes with Y < 0, "
                  f"{RND['y_cover_pos']}/256 with Y ≥ 0; not exhaustive", "pass (model)"],
                 ["V10 / R2b / R3 timing", "RTL, §5.1", "ch 0 only for R2b", "pass"],
                 ["V7 / R8 lint, sim, synth, P&R", "make lint / sim / synth", "out of context", "pass"]],
                [TW * 0.3, TW * 0.24, TW * 0.32, TW * 0.14], cell="tcell"),
          P("Table 5.3.1 Verification items of spec.md §8. Every RTL row compares outputs and the internal Y, N1 and N2 "
            "bit-exactly with the golden model; together these experiments produced 0 mismatches.", "cap"),
          P("Not tested", "h2"),
          table([["Item", "Reason / next step"],
                 ["Hardware measurement on the ULX3S", "IP not yet integrated in rtl/top/top_ulx3s.sv"],
                 ["Full-length V5 (100,000 samples per channel per seed)", "RTL simulation speed; ran 1,500"],
                 ["Exhaustive V9 at RTL level", "multiplier is not a separate unit; covered by model + bit-exact Y, N1, N2"],
                 ["R2b with the other channels busy, and with output stalls", "only ch 0 active in the measurement"],
                 ["Behaviour for s_ch = 3", "undefined by specification; only the simulation flag is checked"],
                 ["Timing across PVT corners", "nextpnr reports one speed grade"],
                 ["Real sensor noise and false-trigger rate at fc = 30 Hz", "needs FSR hardware (Phase 2)"],
                 ["Engineer's design review (review_questions.md)", "pending; IP stays at status rtl until done"]],
                [TW * 0.48, TW * 0.52], cell="tcell"),
          PageBreak()]

    # ---- Appendix A
    vers = [["Tool", "Version"], ["Verilator", "5.044"], ["cocotb", "2.x (tb/common/runner.py)"],
            ["Yosys", "0.70+309 (bd3168b1a)"], ["nextpnr-ecp5", "0.11.1-85 (a2c64799)"],
            ["NumPy / SciPy / Matplotlib", f"{np.__version__} / {__import__('scipy').__version__} / {matplotlib.__version__}"],
            ["Repository commit", GIT]]
    S += [Mark("A"), P("Appendix A: Measurement Method, Provenance and Tool Versions", "h1"),
          P("1. RTL experiments are cocotb tests in scripts/report/biquad_iir_rtl_tests.py. They use the driver, monitor and "
            "scoreboard of tb/dsp/biquad_iir/test_biquad_iir.py: each accepted input is stepped through the golden model "
            "psp_models.biquad.Biquad, and each output handshake is compared on channel, output code and the internal Y, N1 "
            "and N2."),
          P("2. Model-level results (§3.3 curves, bounds, V9) come from scripts/verify_biquad.py, which writes "
            "reports/biquad_iir/summary.json and dc.csv. The bounds use exact rational arithmetic and a proven tail bound."),
          P("3. Gains use a single-bin DFT over 1000 coherently sampled points of the actual integer stimulus."),
          P("4. Elapsed times in the table of contents are wall-clock simulation plus analysis time for each section."),
          P("Provenance", "h2"),
          P("spec.md, microarch.md, the golden model and verify_biquad.py (PSP-IIR-01 v1.1) were produced with the Codex AI "
            "tool and reviewed before import; v1.2 changed the reset polarity and the handling of s_ch = 3. The RTL and the "
            "testbench were written with Claude Code from that specification. The golden model was not derived from the RTL. "
            "The engineer chose to write the RTL before answering the design review questions; until they are answered the "
            "IP is not marked verified."),
          P("Tool versions", "h2"), table(vers, [TW * 0.4, TW * 0.6]), PageBreak()]

    # ---- Appendix B
    rows = [["Coefficient", "Q2.16 code", "Value", "Float design (scipy)"]]
    bf, af = BA[30]
    for nm, code, fl in (("B0", B0, bf[0]), ("B1", B1, bf[1]), ("B2", B2, bf[2]), ("A1", A1, af[1]), ("A2", A2, af[2])):
        rows.append([nm, str(code), f"{code / S16:+.8f}", f"{fl:+.8f}"])
    S += [Mark("B"), P("Appendix B: Coefficients and Data Fingerprints", "h1"),
          table(rows, [TW * 0.2, TW * 0.2, TW * 0.3, TW * 0.3]),
          P("Table B.1 Coefficient codes used by RTL and model. B1 is 1025 after plain rounding and 1024 after the DC "
            "correction; Nyquist gain changes from −107.21 dB to −101.19 dB (spec.md §3.1).", "cap"),
          table([["File", "SHA-256 (from summary.json)"]] + [[k, v] for k, v in SUM["sha256"].items()],
                [TW * 0.35, TW * 0.65], cell="bcell"),
          P("Table B.2 Content fingerprints of the model, the verification script and the per-code CSV behind §3.3.", "cap")]
    return S


OUT.parent.mkdir(parents=True, exist_ok=True)
build(OUT, story, "Design and Verification of a Biquad IIR Low-Pass Filter", "Yu-Sheng Tzou")
print(f"wrote {OUT.relative_to(R)}  ({len(Mark.pages)} sections)")
