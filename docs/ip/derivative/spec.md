# derivative — Interface Specification

| | |
|---|---|
| Tier | 1 |
| Roadmap step | 5 |
| Status | approved (Claude draft) |
| Owner | engineer（草稿：Claude） |
| Acceptance | Correct at boundaries: first sample after reset, full-scale steps, saturation |

> **狀態：Claude 起草，工程師已核准**（2026-12-21）。依 docs/architecture.md D1–D8。
> 這份不是工程師自己設計的；核准代表你看過、同意每個決策，review_questions 仍要自己能回答。

## 1. Purpose
計算每個通道 biquad_iir 輸出的一階差分 dP/dt（單位：ADC LSB / 樣本 = LSB/ms），供 contact_detector 判斷「壓力快速上升」。
上游：dsp_sequencer 送入 biquad 輸出（12 bit 無號，3 通道交錯）。下游：dsp_sequencer → contact_detector 與封包。
biquad 已把 30 Hz 以上雜訊壓掉，所以用最簡單的一階差分，不另外平滑（見 §9）。

## 2. Requirements
| ID | Requirement | 數值 / 依據 |
|----|-------------|-------------|
| R1 | 取樣率 | 3 通道 × 1 kHz，任意交錯 |
| R2 | Latency | 接收到 m_valid ≤ 2 cycles |
| R3 | 吞吐量 | 一進一出；下游持續 ready 時每 2 cycles 可收一筆 |
| R4 | 數值 | d[n] = x[n] − x[n−1]，**完全精確**，無捨入、無飽和；每通道獨立 |
| R5 | 第一筆 | reset 後每通道第一筆輸出 0（視 x[−1] = x[0]），避免 0 → 2000 的假上升 |

## 3. Parameters
| Name | Default | Legal range | 說明 |
|------|---------|-------------|------|
| N_CH | 3 | 1–4 | 通道數 |
| IN_W | 12 | 2–16 | 輸入寬度（無號） |

推導：OUT_W = IN_W + 1（有號）。

## 4. Ports
| Port | Dir | Width | Signed | Q-format | 說明 |
|------|-----|-------|--------|----------|------|
| clk | in | 1 | | | |
| rst | in | 1 | | | sync, active high |
| s_valid | in | 1 | | | |
| s_ready | out | 1 | | | |
| s_data | in | IN_W | 無號 | UQ12.0 | biquad 輸出 |
| s_ch | in | 2 | 無號 | | 0 – N_CH−1，由上游保證 |
| m_valid | out | 1 | | | |
| m_ready | in | 1 | | | |
| m_data | out | IN_W+1 | 有號 | Q13.0 | x[n] − x[n−1] |
| m_ch | out | 2 | 無號 | | |

## 5. Handshake & Timing
1. 交接於 valid && ready 的上升緣。一次只持有一筆：接收後 s_ready = 0，直到輸出被取走。
2. 交接那一拍同時算出差分並寫入輸出暫存器、更新該通道的 prev；下一拍 m_valid = 1（latency 1 cycle）。
3. m_valid 期間 m_data、m_ch 不變；背壓時停住，不丟資料。
4. s_ready = !m_valid，只由內部狀態決定，不依賴 m_ready。
5. Reset：rst 期間 s_ready = 0、m_valid = 0；每通道 primed 旗標清 0。放開後下一拍 s_ready = 1。

```
cycle    0    1    2    3
s_valid  ‾‾‾‾\_______________
s_ready  ‾‾‾‾\____/‾‾‾‾‾‾‾‾‾‾      交接 @0
m_valid  ____/‾‾‾‾\__________      輸出 @1，同拍被取走
m_ready  ‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾
```

## 6. Fixed-point & Numerics
- x ∈ [0, 4095]，d = x − prev ∈ [−4095, +4095]，13 bit 有號恰好放得下（−4096…4095），不需要飽和。
- primed[ch] = 0 時 d = 0，並把 prev[ch] = x、primed[ch] = 1。
- prev 只在交接時更新，所以背壓不影響數值。

## 7. Latency / Throughput
| Config | Latency (cycles) | Throughput | Max sample rate @ 25 MHz |
|--------|------------------|------------|--------------------------|
| 預設 | 1 | 1 筆 / 2 cycles | 12.5 M 筆/s |

## 8. Verification Plan
| ID | Test | Stimulus | Pass criterion | Covers |
|----|------|----------|----------------|--------|
| V1 | reset 狀態 | rst 數拍後放開 | rst 期間 s_ready = 0、m_valid = 0；放開下一拍 s_ready = 1 | §5-5 |
| V2 | golden 隨機比對 | 3 通道交錯、隨機 0–4095 | 與 derivative_bitexact 完全一致 | R4 |
| V3 | 滿刻度步階 | 0 → 4095 → 0 | +4095、−4095 正確，無 wrap | §6 |
| V4 | 第一筆 | reset 後各通道第一筆 = 2000 | 輸出 0 | R5 |
| V5 | 背壓 / 空檔 | 隨機 s_valid、m_ready | 不遺失、不重複，與 golden 一致 | §5-3 |
| V6 | 中途 reset | 處理中拉 rst | 之後每通道又從 0 開始 | R5 |
| V7 | 通道隔離 | 各通道不同斜率 | 各自正確 | D1 |

**Not verified (known gaps):** N_CH ≠ 3、IN_W ≠ 12 只做 lint；s_ch ≥ N_CH 未定義。

## 9. Open Questions
- 一階差分的雜訊增益 √2；若實際 FSR 雜訊讓 RISE 誤觸發，可改 x[n] − x[n−K]（K = 4）或對差分再平滑，代價是延遲 K/2 樣本。
- 單位是 LSB/ms；若要物理單位（kPa/s）需要 FSR 校正，留到 Phase 2。
