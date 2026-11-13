"""Fixed-point helpers (two's complement, Qm.n).

Convention: a signed Qm.n number has m integer bits *including* the sign bit and n fractional
bits, total width W = m + n. Value = int_code / 2**n. Range [-2**(m-1), 2**(m-1) - 2**-n].
"""
from __future__ import annotations

from enum import Enum

import numpy as np


class Round(Enum):
    TRUNCATE = "truncate"          # floor (drop LSBs) — free in hardware
    HALF_UP = "half_up"            # add 0.5 LSB then floor — one adder
    CONVERGENT = "convergent"      # round half to even — unbiased


def int_range(width: int, signed: bool = True) -> tuple[int, int]:
    if signed:
        return -(1 << (width - 1)), (1 << (width - 1)) - 1
    return 0, (1 << width) - 1


def saturate(x, width: int, signed: bool = True):
    lo, hi = int_range(width, signed)
    return np.clip(np.asarray(x, dtype=object), lo, hi) if np.ndim(x) else max(lo, min(hi, int(x)))


def wrap(x, width: int, signed: bool = True):
    """Two's-complement wrap-around (what RTL does when you *don't* saturate)."""
    def _w(v: int) -> int:
        v &= (1 << width) - 1
        if signed and v >> (width - 1):
            v -= 1 << width
        return v
    return np.vectorize(_w, otypes=[object])(x) if np.ndim(x) else _w(int(x))


def shift_round(x, shift: int, mode: Round = Round.HALF_UP):
    """Arithmetic right shift by `shift` bits with the given rounding (integer in, integer out)."""
    def _s(v: int) -> int:
        v = int(v)
        if shift <= 0:
            return v << -shift
        if mode is Round.TRUNCATE:
            return v >> shift
        if mode is Round.HALF_UP:
            return (v + (1 << (shift - 1))) >> shift
        # convergent
        q, r = v >> shift, v & ((1 << shift) - 1)
        half = 1 << (shift - 1)
        return q + (1 if (r > half or (r == half and (q & 1))) else 0)
    return np.vectorize(_s, otypes=[object])(x) if np.ndim(x) else _s(x)


def to_fixed(x, frac_bits: int, width: int, signed: bool = True,
             mode: Round = Round.HALF_UP, sat: bool = True):
    """float -> integer code."""
    scaled = np.asarray(x, dtype=float) * (1 << frac_bits)
    if mode is Round.TRUNCATE:
        q = np.floor(scaled)
    elif mode is Round.HALF_UP:
        q = np.floor(scaled + 0.5)
    else:
        q = np.round(scaled)  # numpy rounds half to even
    q = q.astype(np.int64).astype(object)
    q = saturate(q, width, signed) if sat else wrap(q, width, signed)
    return q if np.ndim(x) else int(q)


def from_fixed(code, frac_bits: int):
    """integer code -> float."""
    return np.asarray(code, dtype=float) / (1 << frac_bits)


def quantization_snr_db(ref, test) -> float:
    ref = np.asarray(ref, dtype=float)
    err = ref - np.asarray(test, dtype=float)
    return float(10 * np.log10(np.sum(ref ** 2) / max(np.sum(err ** 2), 1e-300)))
