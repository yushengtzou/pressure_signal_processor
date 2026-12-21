"""Sanity checks of the *float* references against independent formulations."""
import numpy as np
from scipy import signal

from psp_models import coeffs
from psp_models.biquad import A1, A2, biquad_float
from psp_models.derivative import first_difference_float
from psp_models.fir import fir_float
from psp_models.rms import rms_block_float, rms_sliding_float


def test_fir_impulse_response_is_h():
    h = coeffs.fir_lowpass(32, fs=1000, fc=50)
    x = np.zeros(40); x[0] = 1
    assert np.allclose(fir_float(x, h)[:32], h)
    assert np.isclose(np.sum(h), 1.0)  # unity DC gain


def test_biquad_dc_gain_and_stability():
    # biquad_float uses the fixed spec coefficients (docs/ip/biquad_iir/spec.md §3), ADC codes in and out.
    assert np.all(np.abs(np.roots([1, A1 / 2**16, A2 / 2**16])) < 1)
    y = biquad_float([2048] * 10 + [3072] * 2000)          # +1024 step around the 2048 centre
    assert np.isclose(y[-1], 3072.0, atol=1e-6)           # DC gain exactly 1 after the B1 correction


def test_rms_sine():
    t = np.arange(1024)
    x = np.sin(2 * np.pi * t / 64)
    assert np.allclose(rms_block_float(x, 64), 1 / np.sqrt(2))
    assert np.isclose(rms_sliding_float(x, 64)[-1], 1 / np.sqrt(2))


def test_first_difference():
    assert list(first_difference_float([1, 3, 6])) == [1, 2, 3]
