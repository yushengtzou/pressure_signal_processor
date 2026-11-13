"""Derivative golden model."""
from __future__ import annotations

import numpy as np


def first_difference_float(x, x_prev: float = 0.0) -> np.ndarray:
    """d[n] = x[n] - x[n-1], with x[-1] = x_prev."""
    x = np.asarray(x, float)
    return np.diff(np.concatenate([[x_prev], x]))


def derivative_bitexact(x_codes, *, data_w: int, out_w: int):
    """TODO(engineer): differentiator type, first-sample policy, output width / saturation."""
    raise NotImplementedError
