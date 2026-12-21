"""RMS golden model (docs/ip/rms_engine/spec.md §6, microarch §Datapath).

Written from the spec, not from the RTL.
"""
from __future__ import annotations

import math

import numpy as np


def rms_block_float(x, window: int) -> np.ndarray:
    """Non-overlapping (tumbling) window RMS: one output per `window` inputs."""
    x = np.asarray(x, float)
    n = len(x) // window
    return np.sqrt(np.mean(x[: n * window].reshape(n, window) ** 2, axis=1))


def rms_sliding_float(x, window: int) -> np.ndarray:
    """Sliding window RMS, one output per input, zero history before the first sample."""
    x2 = np.concatenate([np.zeros(window - 1), np.asarray(x, float) ** 2])
    c = np.cumsum(np.concatenate([[0.0], x2]))
    return np.sqrt((c[window:] - c[:-window]) / window)


def isqrt24(v: int) -> int:
    """Bit-serial restoring square root, 12 iterations (microarch). Equals math.isqrt for v < 2^24."""
    assert 0 <= v < 1 << 24
    rem = root = 0
    for i in range(12):
        rem = (rem << 2) | ((v >> (22 - 2 * i)) & 3)
        assert rem < 1 << 14
        trial = (root << 2) | 1
        if rem >= trial:
            rem -= trial
            root = (root << 1) | 1
        else:
            root <<= 1
    return root


class Rms:
    """Per-channel sliding window of squares. Call step() once per accepted input."""

    def __init__(self, n_ch: int = 3, win_log2: int = 5):
        self.n_ch, self.win_log2, self.n = n_ch, win_log2, 1 << win_log2
        self.reset()

    def reset(self):
        self.hist = [[0] * self.n for _ in range(self.n_ch)]  # zero history (spec §5-7)
        self.sum = [0] * self.n_ch

    def step(self, ch: int, x: int) -> int:
        assert 0 <= x < 4096 and 0 <= ch < self.n_ch
        sq = x * x
        old = self.hist[ch].pop(0)
        s = self.sum[ch] - old              # subtract first (microarch): never negative
        assert s >= 0
        s += sq
        assert s < 1 << (24 + self.win_log2)
        self.sum[ch] = s
        self.hist[ch].append(sq)
        return isqrt24(s >> self.win_log2)


def rms_bitexact(samples, *, win_log2: int = 5, n_ch: int = 3):
    """samples: iterable of (ch, x). Returns RMS codes in the same order."""
    m = Rms(n_ch, win_log2)
    return [m.step(c, x) for c, x in samples]


def _selfcheck():
    for v in [0, 1, 15, 16, 4095 ** 2, (1 << 24) - 1]:
        assert isqrt24(v) == math.isqrt(v)
