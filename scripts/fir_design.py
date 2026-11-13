"""FIR 低通濾波器設計：Parks-McClellan（remez），量化為 Q1.17。

輸出 fir_coef.hex 供 RTL ($readmemh) 與 golden model 共用。
規格來源：docs/ip/fir_filter/spec.md §2
"""
from pathlib import Path
import numpy as np
from scipy import signal

FS        = 1000       # R1：取樣率 (Hz)
F_PASS    = 20         # R2：通帶邊緣 (Hz)
F_STOP    = 60         # R2：阻帶起點 (Hz)
ATTEN_DB  = 40         # R2：阻帶衰減 (dB)
RIPPLE_DB = 0.5        # R2：通帶峰對峰漣波上限 (dB)
COEF_W    = 18         # Q1.17
FRAC      = COEF_W - 1

OUT = Path(__file__).resolve().parent.parent / "rtl" / "dsp" / "fir_coef.hex"


def design(n):
    """設計 n tap 的 FIR，回傳量化係數與（量化後的）通帶漣波、阻帶最大增益。"""
    h = signal.remez(n, [0, F_PASS, F_STOP, FS / 2], [1, 0],
                     weight=[1, 10], fs=FS)            # 阻帶權重較高
    hq = np.round(h * 2**FRAC).astype(int)
    hq[n // 2] += 2**FRAC - hq.sum()                   # DC 增益 = 1
    w, H = signal.freqz(hq / 2**FRAC, worN=4096, fs=FS)
    mag_db = 20 * np.log10(np.abs(H) + 1e-12)
    pb = mag_db[w <= F_PASS]
    return hq, pb.max() - pb.min(), mag_db[w >= F_STOP].max()


# 從小的 N 往上試，找第一個「量化後」仍達標的設計
for n in range(31, 101, 2):                            # 只試奇數（線性相位）
    hq, ripple, stop = design(n)
    if stop <= -ATTEN_DB and ripple <= RIPPLE_DB:
        break
else:
    raise SystemExit("N ≤ 99 都達不到 R2，請放寬規格或擴大搜尋範圍")

pos = hq[hq > 0].sum() / 2**FRAC
neg = hq[hq < 0].sum() / 2**FRAC

print(f"N_TAPS          = {n}")
print(f"群延遲          = {(n - 1) // 2} 樣本 = {(n - 1) / 2 / FS * 1000:.0f} ms")
print(f"sum(hq)         = {hq.sum()}  (應為 {2**FRAC})")
print(f"sum(|h|)        = {np.abs(hq).sum() / 2**FRAC:.4f}")
print(f"通帶漣波 (p-p)  = {ripple:.3f} dB  (R2 要求 ≤ {RIPPLE_DB})")
print(f"阻帶最大增益    = {stop:.2f} dB  (R2 要求 ≤ -{ATTEN_DB})")
print(f"輸出範圍（輸入 0–4095）≈ {4095 * neg:.0f} ~ {4095 * pos:.0f}")

OUT.parent.mkdir(parents=True, exist_ok=True)
with open(OUT, "w") as f:
    for c in hq:
        f.write(f"{c & (2**COEF_W - 1):05x}\n")
print(f"係數已寫入 {OUT}")