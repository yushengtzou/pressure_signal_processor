"""Derivative golden model (docs/ip/derivative/spec.md §2, §6)."""
from __future__ import annotations

import numpy as np


def first_difference_float(x, x_prev: float = 0.0) -> np.ndarray:
    """d[n] = x[n] - x[n-1], with x[-1] = x_prev."""
    x = np.asarray(x, float)
    return np.diff(np.concatenate([[x_prev], x]))


class Derivative:
    def __init__(self, n_ch: int = 3):
        self.n_ch = n_ch
        self.reset()

    def reset(self):
        self.prev = [None] * self.n_ch      # None = not primed (spec R5)

    def step(self, ch: int, x: int) -> int:
        assert 0 <= x < 4096
        p = self.prev[ch]
        self.prev[ch] = x
        d = 0 if p is None else x - p
        assert -4096 <= d <= 4095            # 13-bit signed, no saturation needed (§6)
        return d


def derivative_bitexact(samples, *, n_ch: int = 3):
    """samples: iterable of (ch, x)."""
    m = Derivative(n_ch)
    return [m.step(c, x) for c, x in samples]
