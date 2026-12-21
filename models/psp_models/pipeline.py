"""Whole-pipeline golden model (docs/architecture.md D3/D4, dsp_sequencer spec).

Given the RAW value of every record, predict IIR, FIR, RMS(FIR), DPDT(IIR) and the contact
detector output. Every stage is per-channel independent, so channels are processed separately.
Built only from the per-IP golden models — never from RTL.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .biquad import Biquad
from .contact import Cfg, Contact
from .derivative import Derivative
from .fir import fir_bitexact, load_coef_hex
from .rms import Rms

FIR_COEF = Path(__file__).resolve().parents[2] / "rtl" / "dsp" / "fir_coef.hex"
FIR_KW = dict(data_w=13, coef_w=18, acc_w=31, out_w=12)   # fir_filter spec §3、§6


@dataclass(frozen=True)
class Expected:
    iir: int
    fir: int
    rms: int
    dpdt: int
    event: int
    contact: int


def expected_records(raws_per_ch: dict[int, list[int]], cfg: Cfg | None = None) -> dict[int, list[Expected]]:
    """raws_per_ch: channel → RAW values in order, starting from a pipeline reset."""
    cfg = cfg or Cfg()
    h = load_coef_hex(FIR_COEF)
    out: dict[int, list[Expected]] = {}
    for ch, raws in raws_per_ch.items():
        bq, rms, der, cd = Biquad(), Rms(n_ch=1), Derivative(n_ch=1), Contact(n_ch=1)
        firs = fir_bitexact(raws, h, **FIR_KW)
        recs = []
        for raw, f in zip(raws, firs):
            y = bq.step(ch, raw).out
            r = rms.step(0, f)
            d = der.step(0, y)
            ev, c = cd.step(0, y, d, cfg)
            recs.append(Expected(y, f, r, d, ev, c))
        out[ch] = recs
    return out


class Pattern:
    """Test pattern of dsp_sequencer spec §6 (n = per-channel sample count)."""

    def __init__(self):
        self.n = [0, 0, 0]
        self.lfsr = 0xACE1

    def next(self, ch: int) -> int:
        n = self.n[ch]
        if ch == 0:
            v = 3500 if n >> 7 & 1 else 500
        elif ch == 1:
            k = n & 0x1FF
            v = 4088 - 8 * k if n >> 9 & 1 else 8 * k
        else:
            v = (3000 if n >> 8 & 1 else 1000) + (self.lfsr & 0x3F) - 32
            fb = (self.lfsr >> 15 ^ self.lfsr >> 13 ^ self.lfsr >> 12 ^ self.lfsr >> 10) & 1
            self.lfsr = ((self.lfsr << 1) | fb) & 0xFFFF
        self.n[ch] += 1
        return v
