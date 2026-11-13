"""RMS golden model."""
from __future__ import annotations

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


def rms_bitexact(x_codes, *, data_w: int, window: int, out_w: int):
    """TODO(engineer): window type, accumulator width, sqrt algorithm & its rounding."""
    raise NotImplementedError
