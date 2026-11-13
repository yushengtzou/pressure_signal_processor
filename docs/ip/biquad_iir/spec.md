# biquad_iir — Interface Specification

| | |
|---|---|
| Tier | 1 |
| Roadmap step | 3 |
| Status | spec draft |
| Owner | engineer |
| Acceptance | Bit-exact vs golden model; stable for step / impulse / full-scale inputs |

> 規則（CLAUDE.md §1）：以下標記 `TODO(engineer)` 的章節全部填完、自己確認過之前，AI 不寫 RTL。

## 1. Purpose
TODO(engineer): 這個 IP 在 pipeline 裡解決什麼問題？上游是誰、下游是誰？

## 2. Requirements
| ID | Requirement | 數值 / 依據 |
|----|-------------|-------------|
| R1 | Sample rate | TODO(engineer) |
| R2 | Latency budget | TODO(engineer) |
| R3 | Throughput (samples / clock) | TODO(engineer) |
| R4 | Numerical accuracy | TODO(engineer) |

## 3. Parameters
| Name | Default | Legal range | 說明 |
|------|---------|-------------|------|
| TODO(engineer) | | | |

## 4. Ports
| Port | Dir | Width | Signed | Q-format | 說明 |
|------|-----|-------|--------|----------|------|
| clk | in | 1 | | | |
| rst | in | 1 | | | sync, active high |
| TODO(engineer) | | | | | |

## 5. Handshake & Timing
TODO(engineer): valid/ready 規則、背壓（backpressure）行為、reset 後第一個輸出何時出現。
畫 cycle-by-cycle timing（WaveDrom 或 ASCII）：

```
clk      _/‾\_/‾\_/‾\_/‾\_/‾\_
s_valid  ___/‾‾‾\___________
m_valid  ___________/‾‾‾\___   latency = ? cycles
```

## 6. Fixed-point & Numerics
> **DRAFT (AI-written) — engineer 尚未確認。** 確認每一行都能自己解釋之後，刪掉這個標記。

### 6.1 係數符號慣例：MATLAB / scipy
分母寫成 `1 + a1·z⁻¹ + a2·z⁻²`，差分方程式中 a 項為**減號**：

```
y[n] = b0·x[n] + b1·x[n-1] + b2·x[n-2] − a1·y[n-1] − a2·y[n-2]
```

`scipy.signal.butter(..., output='ba')` 回傳的 `a[1]`、`a[2]` 直接就是 A1、A2，不需要取負號。
低通濾波器典型值：a1 ≈ −1.9、a2 ≈ +0.9。

### 6.2 結構：DF-II Transposed
```
y[n]  = b0·x[n] + d1[n-1]
d1[n] = b1·x[n] − a1·y[n] + d2[n-1]
d2[n] = b2·x[n] − a2·y[n]
```
`d1[n-1]`、`d2[n-1]` 是暫存器目前的值；`d1[n]`、`d2[n]` 是這筆樣本被接收時寫入的新值。

### 6.3 各訊號格式

| 訊號 | 寬度 | Q 格式 | 推導 |
|---|---|---|---|
| x（`s_data`） | 16 | Q1.15 | 定義，範圍 [-1, 1) |
| 係數 B0..A2 | 18 | Q2.16 | 範圍 [-2, 2)，對應 MULT18X18D 的 18 bit 輸入 |
| 乘積 | 34 | Q3.31 | Q1.15 × Q2.16 → Q(1+2).(15+16) |
| d2 | 36 | Q5.31 | 見 6.4 |
| d1 | 36 | Q5.31 | 見 6.4 |
| y_full（rounding 前） | 36 | Q5.31 | 見 6.4 |
| y（`m_data`，也是回授值） | 16 | Q1.15 | y_full 經 round + saturate |

**規則：** 整數位元由最大值決定，小數位元由要保留的精度決定，兩者分開推導。

### 6.4 最大值分析（對任何合法係數都成立）
前提：|x| ≤ 1，|y| ≤ 1（y 有 saturate），|b0|、|b1|、|b2| < 2，|a1| < 2，|a2| < 1（穩定條件）。

```
|d2|     ≤ |b2| + |a2|         < 2 + 1     = 3
|d1|     ≤ |b1| + |a1| + |d2|  < 2 + 2 + 3 = 7
|y_full| ≤ |b0| + |d1|         < 2 + 7     = 9
```

±9 需要能表示到 ±16，也就是 5 個整數位元（含符號）→ Q5.31。
迴圈內部（d1、d2）**不做 rounding**，保留乘積完整的 31 個小數位元。

### 6.5 Rounding 與 saturation（只在 y 做）
1. **Round**：y_full 加上 2⁻¹⁶（第 15 位的 1），然後去掉低 16 個小數位元，這是 round-half-up。結果是 Q5.15。
2. **Saturate**：超出 [-1, 1 − 2⁻¹⁵] 就鉗位到 `16'sh7FFF` / `16'sh8000`。
3. **不用 wrap**：y 會回授，wrap 會把 +1.01 變成 −0.99，造成 overflow oscillation。

### 6.6 參數化（x 寬度改變時）
小數位元 F = (DATA_W − 1) + COEF_FRAC，整數位元固定為 5。
例如 x = Q1.17 時：乘積是 Q3.33（36b），d1、d2、y_full 是 Q5.33（38b）。

### 6.7 已知數值限制
- 回授的 y 只有 16 bit，截止頻率很低時量化誤差會被放大。見 §9。
- 迴圈內有 rounding，輸入為 0 時可能出現 ±1 LSB 的 limit cycle。

## 7. Latency / Throughput
| Config | Latency (cycles) | Throughput (samples/cycle) | Max sample rate @ 25 MHz |
|--------|------------------|----------------------------|--------------------------|
| TODO(engineer) | | | |

## 8. Verification Plan
| ID | Test | Stimulus | Pass criterion | Covers |
|----|------|----------|----------------|--------|
| V1 | reset state | | | |
| V2 | golden-model compare, random | | bit-exact | R4 |
| V3 | corner: full-scale +/- | | | overflow |
| V4 | backpressure / bubbles | | no loss, no dup | handshake |
| TODO(engineer) | | | | |

**Not verified (known gaps):** TODO

## 9. Open Questions
- TODO
- （DRAFT）回授 y 用 16 bit 還是 18 bit？18 bit 精度較好，仍放得進 MULT18X18D，但 `m_data` 和回授值要分成兩個訊號。
- （DRAFT）Zero-input limit cycle 是否可以接受？可接受的話，V-test 要定義允許的幅度（例如 ≤ 1 LSB）。
- （DRAFT）`coeffs.py` 必須檢查：|a2| < 1、所有係數都在 Q2.16 範圍內，超出就報錯，不能默默 wrap。
