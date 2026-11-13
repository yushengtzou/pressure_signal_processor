"""fir_bitexact 的檢查：使用正式係數（rtl/dsp/fir_coef.hex）。"""
from pathlib import Path

import numpy as np
import pytest

from psp_models.coeffs import load_coef_hex
from psp_models.fir import fir_bitexact, fir_float

HEX = Path(__file__).resolve().parents[2] / "rtl" / "dsp" / "fir_coef.hex"
KW = dict(data_w=13, coef_w=18, acc_w=31, out_w=12)    # spec §3、§6


@pytest.fixture(scope="module")
def H():
    return load_coef_hex(HEX)


def test_coef_dc_gain(H):
    """係數總和恰為 2^17（spec §6 係數）"""
    assert sum(H) == 1 << 17


def test_dc_gain_exact(H):
    """步階穩態：輸入 4095，輸出恰為 4095"""
    assert fir_bitexact([4095] * 200, H, **KW)[-1] == 4095


def test_impulse(H):
    """脈衝 2047：輸出等於 clamp(round(2047 × h / 2^17))"""
    y = fir_bitexact([2047] + [0] * 60, H, **KW)
    expect = [min(max((2047 * h + (1 << 16)) >> 17, 0), 4095) for h in H]
    assert y[:len(H)] == expect

def test_close_to_float(H):
    """與（飽和後的）浮點模型差距 ≤ 0.5 LSB，差距只來自捨入"""
    x = np.random.default_rng(0).integers(500, 3500, 1000)
    yb = np.array(fir_bitexact(x, H, **KW))
    yf = np.clip(fir_float(x, np.array(H) / 2**17), 0, 4095)
    assert np.max(np.abs(yb - yf)) <= 0.5 + 1e-9