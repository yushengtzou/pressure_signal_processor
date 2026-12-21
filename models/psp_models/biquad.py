"""PSP-IIR-01. Sample-domain oracle, independent of the RTL scheduler."""
from typing import NamedTuple
from operator import index

B0, B1, B2, A1, A2 = 513, 1024, 513, -113687, 50201
S = 1 << 16


class Trace(NamedTuple):
    u: int
    y: int
    d1: int
    d2: int
    raw: int
    out: int


def recurrence(x, d1, d2, b1=B1, frac=8):
    """Exact DF2T for Python integers or bounded int64 vectors. x is centered."""
    u = (B0*x << frac) + d1
    y = (u + 32768) >> 16
    n1 = (b1*x << frac) - A1*y + d2
    n2 = (B2*x << frac) - A2*y
    raw = ((y + (1 << (frac-1))) >> frac) + 2048
    return u, y, n1, n2, raw


def checked(v, bits):
    if not -(1 << (bits-1)) <= v < (1 << (bits-1)):
        raise OverflowError((v, bits))
    return v


class Biquad:
    """Call step only on accepted input. One state pair per channel."""
    def __init__(self, b1=B1):
        self.b1 = index(b1)
        self.reset()

    def reset(self):
        self.states = [(0, 0)] * 3

    def step(self, ch, adc):
        ch, adc = index(ch), index(adc)
        if not 0 <= ch < 3 or not 0 <= adc < 4096:
            raise ValueError((ch, adc))
        x = adc - 2048
        d1, d2 = self.states[ch]
        u, y, n1, n2, raw = recurrence(x, d1, d2, self.b1)
        checked(y, 21)
        for v in (u, u+32768, self.b1*x*256+d2, A1*y, A2*y,
                  n1, n2, y+128):
            checked(v, 44)
        self.states[ch] = checked(n1, 37), checked(n2, 37)
        return Trace(u, y, n1, n2, raw, min(4095, max(0, raw)))


def biquad_bitexact(samples, *, b1=B1):
    """Single-channel ADC codes in, saturated integer ADC codes out."""
    model = Biquad(b1)
    return [model.step(0, adc).out for adc in samples]


def biquad_float(samples, *, b1=B1):
    """Independent direct form I. Return unclipped ADC-domain floats."""
    x1 = x2 = y1 = y2 = 0.0
    result = []
    for adc in samples:
        x = float(adc) - 2048.0
        y = (B0*x + b1*x1 + B2*x2 - A1*y1 - A2*y2) / S
        result.append(y + 2048.0)
        x2, x1, y2, y1 = x1, x, y1, y
    return result
