"""2nd-order IIR (biquad) golden model."""
from __future__ import annotations

import numpy as np
from scipy import signal


def biquad_float(x, b, a) -> np.ndarray:
    """Ideal biquad, zero initial state. a[0] must be 1."""
    return signal.lfilter(b, a, np.asarray(x, float))


def biquad_bitexact(x_codes, coef_codes, *, data_w: int, coef_w: int, coef_frac: int):
    """Integer model of biquad_iir.sv.

    TODO(engineer): Direct Form I or II-Transposed? state widths, rounding point(s), saturation.
    A DF-I and a DF-IIT model will NOT be bit-identical — the model must follow the chosen form.
    """
    raise NotImplementedError("biquad_bitexact: choose the filter structure first")
