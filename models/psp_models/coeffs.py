"""Filter coefficient design + quantisation + export for RTL.

  python -m psp_models.coeffs fir  --taps 32 --fs 1000 --fc 50 --coef-w 18 --frac 17
  python -m psp_models.coeffs biquad --fs 1000 --fc 50 --coef-w 18 --frac 16

TODO(engineer): fs and fc are placeholders. Choose them from the sensor bandwidth and the
ADC sample rate (docs/ip/fir_filter/spec.md §Requirements) and record the reasoning there.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from scipy import signal

from .fixed_point import Round, from_fixed, to_fixed

RTL_COEF_DIR = Path(__file__).resolve().parents[2] / "rtl" / "dsp" / "coeffs"


def fir_lowpass(taps: int, fs: float, fc: float, window: str = "hamming") -> np.ndarray:
    return signal.firwin(taps, fc, fs=fs, window=window)


def biquad_lowpass(fs: float, fc: float, q: float = 1 / np.sqrt(2)) -> tuple[np.ndarray, np.ndarray]:
    """2nd-order Butterworth (q = 1/sqrt(2)) via bilinear transform. Returns (b, a), a[0] == 1."""
    b, a = signal.iirfilter(2, fc, fs=fs, btype="low", ftype="butter")
    return b, a


def quantize(c: np.ndarray, width: int, frac: int) -> np.ndarray:
    return to_fixed(c, frac, width, signed=True, mode=Round.HALF_UP, sat=True)


def write_hex(codes, width: int, path: Path) -> None:
    digits = (width + 3) // 4
    mask = (1 << width) - 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{int(c) & mask:0{digits}x}\n" for c in codes))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["fir", "biquad"])
    ap.add_argument("--taps", type=int, default=32)
    ap.add_argument("--fs", type=float, default=1000.0)
    ap.add_argument("--fc", type=float, default=50.0)
    ap.add_argument("--coef-w", type=int, default=18)
    ap.add_argument("--frac", type=int, default=None)
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()

    if a.kind == "fir":
        frac = a.frac if a.frac is not None else a.coef_w - 1
        h = fir_lowpass(a.taps, a.fs, a.fc)
        q = quantize(h, a.coef_w, frac)
        out = a.out or RTL_COEF_DIR / f"fir_lp{a.taps}.hex"
        write_hex(q, a.coef_w, out)
        err = np.max(np.abs(from_fixed(q, frac) - h))
        print(f"wrote {out}  ({a.taps} taps, Q{a.coef_w - frac}.{frac}, max coef error {err:.3e})")
    else:
        frac = a.frac if a.frac is not None else a.coef_w - 2
        b, aa = biquad_lowpass(a.fs, a.fc)
        names = ["B0", "B1", "B2", "A1", "A2"]
        vals = [*b, aa[1], aa[2]]
        q = quantize(np.array(vals), a.coef_w, frac)
        print(f"// biquad LPF fs={a.fs} fc={a.fc}  Q{a.coef_w - frac}.{frac}  (a-coefficient sign: y -= a1*y1 + a2*y2)")
        for n, v, c in zip(names, vals, q):
            lit = f"-{a.coef_w}'sd{-int(c)}" if c < 0 else f"{a.coef_w}'sd{int(c)}"
            print(f".{n}({lit}),   // {v:+.8f}")

if __name__ == "__main__":
    main()

def load_coef_hex(path, coef_w: int = 18) -> list[int]:
    """讀取 scripts/fir_design.py 產生的 fir_coef.hex，轉回有號整數（二補數）。

    這是 FIR 正式係數的唯一來源：RTL（$readmemh）與 golden model 讀同一份檔案。
    """
    coefs = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            v = int(line, 16)
            if v >= 1 << (coef_w - 1):          # 最高位為 1 → 負數
                v -= 1 << coef_w
            coefs.append(v)
    return coefs