"""biquad_iir pre-design (pre-RTL) analysis report (PSP-IIR-01), laid out like the D2D-Buck-01 reference report.

Run through `make report IP=biquad_iir`. Output: reports/biquad_iir/PSP-IIR-01_Main_<date>_v01.pdf

Theory only. No RTL, no golden model, no synthesis exists for this IP yet; the report says so.
Inputs: models/psp_models/coeffs.py (Butterworth design + quantize), rtl/dsp/fir_coef.hex (FIR reference).
"""
import datetime, sys, time, subprocess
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
from psp_models.coeffs import biquad_lowpass, quantize           # noqa: E402
from psp_models.fir import load_coef_hex                          # noqa: E402

TODAY = datetime.date.today()
DATE, FNAME = TODAY.isoformat(), f"PSP-IIR-01_Main_{TODAY:%Y%m%d}_v01.pdf"
OUT = R / "reports" / "biquad_iir" / FNAME
FIG = R / "build" / "report" / "biquad_iir" / "fig"; FIG.mkdir(parents=True, exist_ok=True)
GIT = subprocess.run(["git", "-C", str(R), "describe", "--always", "--dirty"], capture_output=True, text=True).stdout.strip()
FS = 1000.0
FCS = [20, 30, 50]
CC = {20: BLUE, 30: GRN, 50: ORG}
hfir = np.array(load_coef_hex(R / "rtl/dsp/fir_coef.hex")) / 2**17
BA = {fc: biquad_lowpass(FS, fc) for fc in FCS}
E = {}

# ============================================================ 2.2 magnitude
t0 = time.perf_counter()
f = np.linspace(0.05, 500, 5000)
mag = lambda b, a: 20 * np.log10(np.abs(signal.freqz(b, a, worN=f, fs=FS)[1]))
mfir = mag(hfir, 1)
fig, ax = plt.subplots(1, 2, figsize=(7.2, 3.0), gridspec_kw=dict(width_ratios=[1.5, 1]))
for a_, xl, yl, lg in ((ax[0], (1, 500), (-80, 5), True), (ax[1], (0, 100), (-30, 2), False)):
    a_.fill_between([60, 500], -40, 5, color="#fde3cf", lw=0)
    a_.plot(f, mfir, color=GRY, lw=1.3, label="FIR 53-tap (reference)")
    for fc in FCS:
        a_.plot(f, mag(*BA[fc]), color=CC[fc], label=f"Biquad Butterworth fc = {fc} Hz")
    a_.axhline(-40, color=RED, ls="--", lw=0.8, label="FIR requirement R2: −40 dB from 60 Hz")
    a_.axhline(-3.01, color="#999", ls=":", lw=0.7)
    a_.set_xlim(*xl); a_.set_ylim(*yl); a_.set_xlabel("Frequency (Hz)")
ax[0].set_xscale("log"); ax[0].set_ylabel("Gain (dB)"); ax[0].legend(loc="lower left")
mark(ax[0], "(a)"); mark(ax[1], "(b)")
p_mag = save(fig, FIG / "f221.png")
g_at = lambda b, a, fr: 20 * np.log10(np.abs(signal.freqz(b, a, worN=[fr], fs=FS)[1][0]))
ftab = [["Filter", "Gain at 10 Hz", "Gain at 20 Hz", "Gain at 60 Hz", "Gain at 200 Hz", "−3 dB frequency"]]
def f3(b, a):
    m = mag(b, a); return f[np.argmax(m < -3.0103)]
ftab.append(["FIR 53-tap", *[f"{g_at(hfir, 1, x):.2f} dB" for x in (10, 20, 60, 200)], f"{f3(hfir, 1):.1f} Hz"])
for fc in FCS:
    b, a = BA[fc]; ftab.append([f"Biquad fc = {fc} Hz", *[f"{g_at(b, a, x):.2f} dB" for x in (10, 20, 60, 200)], f"{f3(b, a):.1f} Hz"])
E["2.2"] = time.perf_counter() - t0

# ============================================================ 3.1 step & impulse
t0 = time.perf_counter()
n = np.arange(120)
u = np.ones_like(n, float)
st = {"FIR": np.convolve(u, hfir)[:len(n)]}
for fc in FCS: st[fc] = signal.lfilter(*BA[fc], u)
fig, ax = plt.subplots(2, 1, figsize=(7.2, 4.6), sharex=True)
ax[0].plot(n, u, color="#bbb", drawstyle="steps-post", label="Input step")
ax[0].plot(n, st["FIR"], color=GRY, lw=1.3, label="FIR 53-tap")
for fc in FCS: ax[0].plot(n, st[fc], color=CC[fc], label=f"Biquad fc = {fc} Hz")
ax[0].axhline(0.5, color=RED, ls=":", lw=0.7); ax[0].text(100, 0.53, "50 % threshold", fontsize=6.5, color=RED)
ax[0].set_ylabel("Normalized output"); ax[0].legend(loc="lower right")
imp = {"FIR": np.r_[hfir, np.zeros(len(n) - 53)]}
d = np.zeros(len(n)); d[0] = 1
for fc in FCS: imp[fc] = signal.lfilter(*BA[fc], d)
ax[1].plot(n, imp["FIR"], color=GRY, lw=1.3, label="FIR 53-tap (finite, 53 samples)")
for fc in FCS: ax[1].plot(n, imp[fc], color=CC[fc], label=f"Biquad fc = {fc} Hz (infinite tail)")
ax[1].set_ylabel("Impulse response h[n]"); ax[1].set_xlabel("Sample index n (1 sample = 1 ms)"); ax[1].legend(loc="upper right")
mark(ax[0], "(a)", y=-0.08); mark(ax[1], "(b)", y=-0.22)
p_step = save(fig, FIG / "f311.png")

def tcross(y, lvl):
    i = np.argmax(y >= lvl); return i - (y[i] - lvl) / (y[i] - y[i - 1]) if i > 0 else 0.0
def settle(y, tol=0.01):
    out = np.where(np.abs(y - 1) > tol)[0]; return out[-1] + 1 if len(out) else 0
def tail(fc, lvl=2.0**-12):
    dd = np.zeros(2000); dd[0] = 1; hh = np.abs(signal.lfilter(*BA[fc], dd)); return int(np.where(hh > lvl)[0][-1]) + 1
stab = [["Filter", "t at 50 % (ms)", "t at 90 % (ms)", "Overshoot", "Settling to ±1 % (ms)", "Impulse length above 2^-12"]]
for k in ["FIR", *FCS]:
    y = st[k]
    stab.append(["FIR 53-tap" if k == "FIR" else f"Biquad fc = {k} Hz", f"{tcross(y, .5):.1f}", f"{tcross(y, .9):.1f}",
                 f"{(y.max() - 1) * 100:.1f} %", f"{settle(y)}", "53 samples" if k == "FIR" else f"{tail(k)} samples"])
E["3.1"] = time.perf_counter() - t0

# ============================================================ 4.1 phase & group delay
t0 = time.perf_counter()
fg = np.linspace(0.1, 100, 1000)
fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.9))
ax[0].plot(fg, np.degrees(np.unwrap(np.angle(signal.freqz(hfir, 1, worN=fg, fs=FS)[1]))), color=GRY, lw=1.3, label="FIR 53-tap")
for fc in FCS:
    ax[0].plot(fg, np.degrees(np.unwrap(np.angle(signal.freqz(*BA[fc], worN=fg, fs=FS)[1]))), color=CC[fc], label=f"Biquad fc = {fc} Hz")
ax[0].set_xlabel("Frequency (Hz)"); ax[0].set_ylabel("Phase (degree)"); ax[0].legend(loc="lower left")
ax[0].set_ylim(-1000, 10)
fgd = np.linspace(0.1, 100, 1000)
ax[1].plot(fgd, signal.group_delay((hfir, [1]), w=fgd, fs=FS)[1], color=GRY, lw=1.3, label="FIR 53-tap")
gd0 = {}
for fc in FCS:
    g = signal.group_delay(BA[fc], w=fgd, fs=FS)[1]; gd0[fc] = g[0]
    ax[1].plot(fgd, g, color=CC[fc], label=f"Biquad fc = {fc} Hz")
ax[1].set_xlabel("Frequency (Hz)"); ax[1].set_ylabel("Group delay (samples = ms)"); ax[1].set_ylim(0, 32)
mark(ax[0], "(a)"); mark(ax[1], "(b)")
p_gd = save(fig, FIG / "f411.png")
E["4.1"] = time.perf_counter() - t0

# ============================================================ 4.2 pole-zero + coefficient quantization
t0 = time.perf_counter()
fracs = np.arange(6, 17)
def qba(fc, fr):
    b, a = BA[fc]
    v = np.asarray(quantize(np.array([*b, a[1], a[2]]), fr + 2, fr), dtype=float) / 2.0**fr          # Q2.fr, width fr + 2
    return v[:3], np.r_[1.0, v[3:]]
dc_err, mx_err, rad, fsh, codes = {}, {}, {}, {}, {}
fm = np.linspace(0.1, 100, 800)
ff3 = np.linspace(1, 150, 30000)
def f3db(b, a):
    m = 20 * np.log10(np.maximum(np.abs(signal.freqz(b, a, worN=ff3, fs=FS)[1]), 1e-12)); return ff3[np.argmax(m < -3.0103)]
for fc in FCS:
    b, a = BA[fc]; Hf = signal.freqz(b, a, worN=fm, fs=FS)[1]
    dc_err[fc], mx_err[fc], rad[fc], fsh[fc], codes[fc] = [], [], [], [], []
    f30 = f3db(b, a)
    for fr in fracs:
        bq, aq = qba(fc, fr)
        rad[fc].append(np.abs(np.roots(aq)).max())
        codes[fc].append((int(round(bq.sum() * 2**fr)), int(round(aq.sum() * 2**fr))))
        if not np.any(bq):
            dc_err[fc].append(np.nan); mx_err[fc].append(np.nan); fsh[fc].append(np.nan); continue
        Hq = signal.freqz(bq, aq, worN=fm, fs=FS)[1]
        dc_err[fc].append(abs(20 * np.log10(bq.sum() / aq.sum())))
        mx_err[fc].append(np.max(np.abs(20 * np.log10(np.abs(Hq) / np.abs(Hf)))))
        fsh[fc].append(abs(f3db(bq, aq) - f30))
fig, ax = plt.subplots(1, 2, figsize=(7.2, 3.1))
th = np.linspace(0, 2 * np.pi, 400)
ax[0].plot(np.cos(th), np.sin(th), color="#bbb", lw=0.6)
for fc in FCS:
    p = np.roots(BA[fc][1]); ax[0].plot(p.real, p.imag, "x", ms=6, mew=1.2, color=CC[fc], label=f"Poles fc = {fc} Hz")
ax[0].plot([-1], [0], "o", ms=7, mfc="none", mec=RED, mew=1.0, label="Double zero at z = −1 (all)")
ax[0].set_aspect("equal"); ax[0].set_xlim(-1.3, 1.3); ax[0].set_ylim(-1.15, 1.15)
ax[0].set_xlabel("Re z"); ax[0].set_ylabel("Im z"); ax[0].legend(loc="lower left")
# zoom: fc = 20 Hz poles for several Q formats
p0 = np.roots(BA[20][1])
ax[1].plot(np.cos(th), np.sin(th), color="#bbb", lw=0.6)
ax[1].plot(p0.real, p0.imag, "x", ms=8, mew=1.4, color=BLUE, label="Float")
for fr, mk, c in ((8, "s", RED), (10, "^", ORG), (12, "D", GRN), (16, "o", GRY)):
    pq = np.roots(qba(20, fr)[1]); ax[1].plot(pq.real, pq.imag, mk, ms=4.5, mfc="none", mec=c, mew=0.9, label=f"Q2.{fr} ({fr + 2} bit)")
pu = p0[np.argmax(p0.imag)]; ax[1].set_xlim(pu.real - 0.03, pu.real + 0.03); ax[1].set_ylim(pu.imag - 0.03, pu.imag + 0.03); ax[1].set_aspect("equal")
ax[1].set_xlabel("Re z"); ax[1].set_ylabel("Im z"); ax[1].legend(loc="upper left", fontsize=5.5)
mark(ax[0], "(a)"); mark(ax[1], "(b)")
p_pz = save(fig, FIG / "f421.png")
fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.8))
for fc in FCS:
    ax[0].semilogy(fracs, np.maximum(fsh[fc], 1e-4), "o-", ms=3, color=CC[fc], label=f"fc = {fc} Hz")
    ax[1].semilogy(fracs, mx_err[fc], "o-", ms=3, color=CC[fc], label=f"fc = {fc} Hz")
for a_, yl in ((ax[0], "|shift of −3 dB frequency| (Hz)"), (ax[1], "Max |gain error| 0–100 Hz (dB)")):
    a_.axvline(16, color=RED, ls=":", lw=0.8); a_.text(15.9, a_.get_ylim()[1] * 0.3, "18-bit MULT18X18D", fontsize=6, color=RED, ha="right")
    a_.set_xlabel("Fractional bits f of Q2.f coefficients"); a_.set_ylabel(yl); a_.legend(loc="upper right")
mark(ax[0], "(a)"); mark(ax[1], "(b)")
p_q = save(fig, FIG / "f422.png")
qtab = [["Filter", "Pole radius float / Q2.16", "b0 code Q2.16 (resolution)", "Σb vs 2^16+a1+a2 codes", "DC gain error Q2.16", "fc shift Q2.16", "fc shift Q2.10"]]
for fc in FCS:
    b, a = BA[fc]; bq, aq = qba(fc, 16); i16 = list(fracs).index(16); i10 = list(fracs).index(10)
    cb, ca = codes[fc][i16]
    qtab.append([f"fc = {fc} Hz", f"{np.abs(np.roots(a)).max():.6f} / {rad[fc][i16]:.6f}",
                 f"{int(round(bq[0] * 2**16))} ({100 / (bq[0] * 2**16):.2f} %)", f"{cb} vs {ca}",
                 f"{20 * np.log10(cb / ca):+.4f} dB", f"{fsh[fc][i16]:.3f} Hz", f"{fsh[fc][i10]:.3f} Hz"])
E["4.2"] = time.perf_counter() - t0

p_eq1 = eq(r"$H(z)=\dfrac{b_0+b_1z^{-1}+b_2z^{-2}}{1+a_1z^{-1}+a_2z^{-2}},\qquad y[n]=b_0x[n]+b_1x[n-1]+b_2x[n-2]-a_1y[n-1]-a_2y[n-2]$", FIG / "eq1.png")
p_eq2 = eq(r"$H(1)=\dfrac{b_0+b_1+b_2}{1+a_1+a_2},\qquad 1+a_1+a_2\approx(\omega_c T)^2\ \ \mathrm{small\ when}\ f_c\ll f_s$", FIG / "eq2.png")

OPEN = [
    ["§1 Purpose", "Is biquad_iir the low-latency path for contact_detector, running beside the FIR, or an alternative to it? (fir_filter spec §9 leaves this open.)", "Fig. 3.1.1, Table 3.1.1"],
    ["R1 Sample rate", "Same 1 kHz × 3 channels as the FIR? This report assumes so.", "Table 2.1.1"],
    ["R2 Latency budget", "What delay from a pressure step to the 50 % crossing can contact detection accept? FIR: 26 ms.", "Table 3.1.1"],
    ["R4 / fc", "Which cut-off? Lower fc removes more noise but adds delay and needs more coefficient bits.", "Tables 2.2.1, 3.1.1, 4.2.1"],
    ["Filter order", "Is one 2nd-order section enough? It attenuates 60 Hz far less than the FIR's −40 dB; a cascade doubles resources.", "Fig. 2.2.1"],
    ["§3 COEF_W, COEF_FRAC", "Q2.16 fits MULT18X18D. Same Q-format for b and a, or a separate scale for the small b coefficients?", "Fig. 4.2.2, Table 4.2.1"],
    ["DC gain correction", "Adjust one b code after rounding so that Σb = 2^f + a1 + a2 (DC gain exactly 1), as done for the FIR centre tap?", "Table 4.2.1, §4.2 observation"],
    ["Sign convention", "microarch.md writes d1 = b1·x + a1·y + d2 (a negated); coeffs.py prints y −= a1·y1 + a2·y2. Pick one and document it.", "Eq. 2.1.1"],
    ["§6 State width / rounding", "Width of d1, d2 in DF2T, where to round, and whether to saturate state. Not analysed here: needs the fixed-point structure model.", "—"],
    ["Limit cycles", "Behaviour with zero input after a large signal; acceptance limit. Not analysed here.", "—"],
    ["Multi-channel", "Per-channel state (2 registers × 3 channels) time-multiplexed like the FIR, or one instance per channel?", "—"],
    ["Golden model", "biquad_bitexact() must follow the chosen form (DF1 and DF2T are not bit-identical).", "models/psp_models/biquad.py"],
]

TOCI = [
    ("2.1", "2.1 Design Basis: Candidate Biquad Filters", 0, None),
    ("2.2", "2.2 Static Characteristics: Magnitude Responses", 0, "2.2"),
    ("3.1", "3.1 Step and Impulse Responses: Detection Delay", 0, "3.1"),
    ("4.1", "4.1 Phase and Group Delay", 0, "4.1"),
    ("4.2", "4.2 Pole-Zero Map and Coefficient Quantization Sensitivity", 0, "4.2"),
    ("5.1", "5.1 Open Questions for spec.md", 0, None),
    ("5.2", "5.2 Not Yet Analysed or Verified", 0, None),
    ("A", "Appendix A: Method and Tool Versions", 0, None),
    ("B", "Appendix B: Coefficient Table", 0, None),
]


def story():
    S = cover("Pre-Design Analysis of a Second-Order IIR<br/>(Biquad) Low-Pass Filter<br/>for Low-Latency Contact Detection",
              "Yu-Sheng Tzou", DATE, FNAME,
              "This report is a pre-design analysis for the <font face='Courier'>biquad_iir</font> IP of the pressure-signal-"
              "processor project, written before its specification is complete. No RTL, golden model or synthesis result "
              "exists for this IP yet, so every figure and table is a theoretical calculation, not a measurement. Three "
              "second-order Butterworth low-pass candidates (fc = 20, 30 and 50 Hz at fs = 1 kHz) are compared with the "
              "existing 53-tap FIR filter in magnitude, step and impulse response, detection delay, phase and group delay. "
              "The sensitivity of the pole positions and gain to coefficient word length is then quantified for Q2.f "
              "formats. The report ends with the open specification questions, each linked to the figure that informs it. "
              "Decisions on structure, word lengths and cut-off remain with the engineer. All results are generated by script "
              "from the repository state " + GIT + ".")
    S += toc(TOCI, E)

    S += [Mark("2.1"), P("2.1 Design Basis: Candidate Biquad Filters", "h1"), P("Circuit diagram", "h2"),
          figblk(R / "docs/ip/biquad_iir/IIR_filter_block_diagram_transposed.png",
              "Fig. 2.1.0 Transposed Direct Form II biquad, the structure currently proposed in docs/ip/biquad_iir/microarch.md. "
              "Datapath widths, control and pipeline are not yet defined.", width=TW * 0.5),
          img(p_eq1, TW * 0.95), P("Eq. 2.1.1 Transfer function and difference equation in the sign convention of scipy and "
                                   "models/psp_models/coeffs.py (a-coefficients subtracted).", "cap"),
          P("Parameter table", "h2"),
          table([["Parameter", "Value", "Source"],
                 ["Sample rate", "fs = 1 kHz per channel (assumed)", "fir_filter spec.md R1; biquad spec R1 is TODO"],
                 ["Filter type", "2nd-order Butterworth low-pass, bilinear transform", "models/psp_models/coeffs.py"],
                 ["Cut-off candidates", "fc = 20, 30, 50 Hz", "this report (20 Hz = FIR pass-band edge)"],
                 ["Coefficient format studied", "Q2.f, f = 6 … 16 (8 … 18 bit)", "coeffs.py default Q2.16; |a1| < 2"],
                 ["Rounding of coefficients", "round half up, saturate", "psp_models/fixed_point.py"],
                 ["Reference filter", "53-tap FIR, Q1.17 codes", "rtl/dsp/fir_coef.hex"],
                 ["Structure", "Transposed Direct Form II (proposed)", "docs/ip/biquad_iir/microarch.md"],
                 ["Data / state widths", "not defined", "spec.md §6 TODO"]],
                [TW * 0.27, TW * 0.38, TW * 0.35]),
          P("Table 2.1.1 Parameters. Rows marked assumed or not defined are inputs the specification still has to fix.", "cap"),
          PageBreak()]

    S += [Mark("2.2"), P("2.2 Static Characteristics: Magnitude Responses", "h1"),
          figblk(p_mag, "Fig. 2.2.1 Magnitude responses of the three biquad candidates and the 53-tap FIR: (a) 1–500 Hz, log "
                     "frequency, with the FIR stop-band requirement; (b) 0–100 Hz, linear. The dotted line marks −3 dB."),
          table(ftab, [TW * 0.22] + [TW * 0.156] * 5, cell="tcell"),
          P("Table 2.2.1 Gain at selected frequencies. A single second-order section reaches only "
            f"{g_at(*BA[20], 60):.1f} dB at 60 Hz even with fc = 20 Hz, so it cannot meet the FIR's 40 dB requirement; "
            "its purpose would be delay, not attenuation.", "cap"),
          PageBreak()]

    S += [Mark("3.1"), P("3.1 Step and Impulse Responses: Detection Delay", "h1"),
          P("A finger press on the force-sensitive resistor looks like a step. The time for the filtered signal to cross a "
            "threshold is the delay the filter adds to contact detection."),
          figblk(p_step, "Fig. 3.1.1 Normalized responses at fs = 1 kHz: (a) unit-step response with the 50 % threshold, "
                      "(b) impulse response. The FIR response is finite (53 samples) and symmetric; the biquad responses "
                      "decay exponentially and never end exactly."),
          table(stab, [TW * 0.19, TW * 0.14, TW * 0.14, TW * 0.13, TW * 0.18, TW * 0.22], cell="tcell"),
          P("Table 3.1.1 Step-response timing (1 sample = 1 ms). The last column counts samples until |h[n]| stays below "
            "2^-12, one LSB of a 12-bit output relative to full scale.", "cap"),
          PageBreak()]

    S += [Mark("4.1"), P("4.1 Phase and Group Delay", "h1"),
          figblk(p_gd, f"Fig. 4.1.1 (a) Unwrapped phase and (b) group delay, 0–100 Hz. The FIR delay is constant at 26 samples "
                    f"(linear phase). Biquad group delay at DC: {gd0[20]:.1f}, {gd0[30]:.1f} and {gd0[50]:.1f} samples for "
                    f"fc = 20, 30, 50 Hz; it varies with frequency, so the waveform shape is distorted."),
          P("Observation", "h3"),
          P("The biquad trades linear phase for delay. A pressure edge passes through the FIR without changing shape but 26 ms "
            "late; through the biquad it arrives earlier but rounded. For a threshold detector the earlier arrival matters; "
            "for recording the signal shape the FIR is better. This supports running both paths, as fir_filter spec §9 "
            "suggests, but the choice belongs in biquad_iir spec §1."),
          PageBreak()]

    S += [Mark("4.2"), P("4.2 Pole-Zero Map and Coefficient Quantization Sensitivity", "h1"),
          img(p_eq2, TW * 0.8), P("Eq. 4.2.1 DC gain. When fc is much lower than fs the denominator is a small difference of large numbers, "
                                  "so small coefficient errors give large gain errors.", "cap"),
          figblk(p_pz, "Fig. 4.2.1 (a) Poles and zeros of the three candidates; lower fc moves the poles toward z = 1. "
                    "(b) Upper pole of the fc = 20 Hz design after quantization to Q2.f (zoomed): coarse formats move the pole visibly, "
                    "changing cut-off and damping."),
          figblk(p_q, "Fig. 4.2.2 Effect of coefficient word length: (a) shift of the −3 dB frequency, (b) maximum gain "
                   "error over 0–100 Hz, for Q2.f with f = 6 … 16. Missing points: all b codes round to zero (no output). "
                   "The red line marks the 18-bit word that fits one MULT18X18D input."),
          KeepTogether([table(qtab, [TW * 0.12, TW * 0.15, TW * 0.15, TW * 0.13, TW * 0.13, TW * 0.16, TW * 0.16], cell="tcell"),
                        P("Table 4.2.1 Quantization at Q2.16 and Q2.10. All candidates stay stable (pole radius < 1). "
                          "The limiting coefficient is b0: it is small, so its relative resolution is coarse, which "
                          "motivates the question of a separate scale for the b coefficients.", "cap")]),
          P("Observation", "h3"),
          P("DC gain error is not a reliable figure of merit for word length. H(1) is exactly 1 whenever the rounded codes "
            "satisfy Σb = 2^f + a1 + a2, which happens by chance at some f and not at others; at Q2.16 the 20 Hz and 30 Hz "
            "candidates miss by one code. The FIR solved the same problem by correcting its centre tap so that Σh = 2^17 "
            "(fir_filter spec §6). An equivalent correction of b1 by one code would make the biquad DC gain exact; whether "
            "to apply it is listed in §5.1."),
          PageBreak()]

    S += [Mark("5.1"), P("5.1 Open Questions for spec.md", "h1"),
          P("Each question below must be answered in docs/ip/biquad_iir/spec.md or microarch.md before RTL is written "
            "(CLAUDE.md §1). The last column points to the evidence in this report; it does not answer the question."),
          table([["Spec item", "Question", "Evidence"]] + OPEN, [TW * 0.2, TW * 0.57, TW * 0.23], cell="tcell"),
          Mark("5.2"), P("5.2 Not Yet Analysed or Verified", "h1"),
          table([["Item", "Reason"],
                 ["Fixed-point DF1 vs DF2T behaviour (state overflow, noise gain)", "requires a structure-specific integer model; structure decision is the engineer's"],
                 ["Limit cycles and zero-input behaviour", "requires the integer model and rounding point"],
                 ["Bit-exact RTL comparison, sine sweep, saturation", "no RTL yet"],
                 ["Resources and Fmax", "no RTL to synthesize"],
                 ["Hardware measurement", "no RTL; needs test-signal generator"],
                 ["Real sensor noise spectrum (choice of fc)", "needs FSR wiring (Phase 2)"]],
                [TW * 0.45, TW * 0.55], cell="tcell"),
          PageBreak()]

    vers = [["Tool", "Version"],
            ["NumPy / SciPy / Matplotlib", f"{np.__version__} / {__import__('scipy').__version__} / {matplotlib.__version__}"],
            ["Coefficient design", "scipy.signal.iirfilter(2, fc, btype='low', ftype='butter', fs=1000)"],
            ["Repository commit", GIT]]
    S += [Mark("A"), P("Appendix A: Method and Tool Versions", "h1"),
          P("1. Coefficients come from biquad_lowpass() in models/psp_models/coeffs.py, the same function intended to produce "
            "the RTL parameters, and are quantized with its quantize() (round half up, saturate)."),
          P("2. Frequency, phase and group delay are evaluated with scipy.signal.freqz and group_delay on fixed grids; "
            "step and impulse responses with scipy.signal.lfilter in double precision. No fixed-point arithmetic of the "
            "datapath is modelled."),
          P("3. Quantization errors compare the quantized and float transfer functions on the same 0–100 Hz grid."),
          P("4. Elapsed times in the table of contents are the wall-clock analysis time of each section."),
          table(vers, [TW * 0.35, TW * 0.65]), PageBreak()]

    rows = [["fc", "b0", "b1", "b2", "a1", "a2", "Q2.16 codes (b0, b1, b2, a1, a2)"]]
    for fc in FCS:
        b, a = BA[fc]; bq, aq = qba(fc, 16)
        codes = ", ".join(str(int(round(v * 2**16))) for v in [*bq, *aq[1:]])
        rows.append([f"{fc} Hz", f"{b[0]:.8f}", f"{b[1]:.8f}", f"{b[2]:.8f}", f"{a[1]:+.8f}", f"{a[2]:+.8f}", codes])
    S += [Mark("B"), P("Appendix B: Coefficient Table", "h1"),
          table(rows, [TW * 0.07, TW * 0.12, TW * 0.12, TW * 0.12, TW * 0.13, TW * 0.13, TW * 0.31], cell="bcell"),
          P("Table B.1 Float coefficients (a0 = 1, scipy sign convention) and their Q2.16 codes. These are candidates for "
            "analysis, not chosen design values.", "cap")]
    return S


OUT.parent.mkdir(parents=True, exist_ok=True)
build(OUT, story, "Pre-Design Analysis of a Biquad IIR Low-Pass Filter", "Yu-Sheng Tzou")
print(f"wrote {OUT.relative_to(R)}  ({len(Mark.pages)} sections)")
