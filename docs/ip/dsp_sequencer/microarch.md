# dsp_sequencer — Microarchitecture

> **Claude 起草，工程師已核准**（2026-12-21）。

## Datapath
| 元件 | 寬度 | 功能 |
|------|------|------|
| ch_q | 2 | 目前通道 |
| raw_q, y_q, f_q, r_q | 12 each | 各步結果 |
| d_q | 13 有號 | |
| ev_q, contact_q | 3, 1 | |
| n[ch] | 16 × 3 | 每通道樣本計數（圖樣用）；SEQ = n[ch][7:0] |
| lfsr | 16 | ch2 圖樣用 |
| err_ch | 1 | sticky |

## Control (FSM)
`IDLE → IIR_S → IIR_W → FIR_S → FIR_W → RMS_S → RMS_W → DER_S → DER_W → CD_S → CD_W → REC → IDLE`
- `X_S`：X_s_valid = 1；X_s_ready → `X_W`
- `X_W`：X_m_ready = 1；X_m_valid → 存結果、比對 m_ch（不符 → err_ch = 1）→ 下一個 `_S`
- `REC`：r_valid = 1；r_ready → n[ch_q]++、IDLE
- `IDLE`：s_ready = 1。

## Alternatives Considered
| Option | Pros | Cons | 決定 |
|--------|------|------|------|
| 依序驅動（本設計） | 簡單、確定、易驗證 | IP 不重疊 | ✅ |
| 分流 + 每路 FIFO + join | 平行 | FIFO、對齊邏輯，throughput 用不到 | |
| IP 直接串接（無 sequencer） | 少一個模組 | biquad 輸出要同時給 derivative、contact_detector、封包：需要 fork/join | |

## Expected Resources
| Resource | 預測 | 實際 | 差異原因 |
|----------|------|------|----------|
| LUT4 | 150–250 | | |
| TRELLIS_FF | 約 130 | | |
| Fmax | > 100 MHz | | |
