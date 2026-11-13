"""FIR golden model."""
from __future__ import annotations

import numpy as np


def fir_float(x, h) -> np.ndarray:
    """Ideal causal FIR: y[n] = sum_k h[k] x[n-k], x[n<0] = 0. Same length as x."""
    return np.convolve(np.asarray(x, float), np.asarray(h, float))[: len(x)]


def load_coef_hex(path, coef_w: int = 18) -> list[int]:
    """讀取 fir_design.py 產生的 hex，轉回有號整數（二補數）。"""
    coefs = []
    for line in open(path):
        v = int(line.strip(), 16)
        if v >= 1 << (coef_w - 1):          # 最高位為 1 → 負數
            v -= 1 << coef_w
        coefs.append(v)
    return coefs


def fir_bitexact(x_codes, h_codes, *, data_w: int, coef_w: int, acc_w: int, out_w: int):
    """Integer model of fir_filter.sv（spec §6）。單一通道；多通道由呼叫端分開呼叫。

    - 延遲線 reset 後全為 0（§5-6）
    - 累加以 Python 整數全精度計算，並檢查不超出 acc_w（§6：不會溢位）
    - 捨入：加 2^(frac-1) 後算術右移 frac；飽和至 0 .. 2^out_w - 1
    """
    frac = coef_w - 1                        # Q1.17 → 17
    lo, hi = 0, (1 << out_w) - 1             # 輸出為無號數
    acc_max = 1 << (acc_w - 1)
    n_taps = len(h_codes)
    delay = [0] * n_taps                     # delay[0] 為最新樣本

    y = []
    for x in x_codes:
        assert 0 <= x < (1 << (data_w - 1)), f"輸入超出範圍：{x}"
        delay = [int(x)] + delay[:-1]        # 新樣本推入延遲線

        acc = sum(h * d for h, d in zip(h_codes, delay))
        assert -acc_max <= acc < acc_max, f"累加器溢位：{acc}（spec §6 推導有誤）"

        out = (acc + (1 << (frac - 1))) >> frac
        y.append(min(max(out, lo), hi))
    return y
