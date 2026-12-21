# dsp_sequencer — Interface Specification

| | |
|---|---|
| Tier | 2（系統 glue） |
| Roadmap step | 9 |
| Status | approved (Claude draft) |
| Owner | engineer（草稿：Claude） |
| Acceptance | Every record's IIR/FIR/RMS/dP/dt/event fields equal the golden models fed with the record's RAW |

> **狀態：Claude 起草，工程師已核准**（2026-12-21）。依 docs/architecture.md D4、D5。
> 這份不是工程師自己設計的；核准代表你看過、同意每個決策，review_questions 仍要自己能回答。

## 1. Purpose
每收到一筆 (ch, raw)，依序把它送過 biquad_iir、fir_filter、rms_engine、derivative、contact_detector，
收齊結果後組成一筆記錄交給 packet_formatter。同時提供測試圖樣來源與每通道 SEQ。
DSP IP 都在 sequencer 外面（top 例化），sequencer 只透過各自的 valid/ready 介面驅動它們。

## 2. Requirements
| ID | Requirement | 數值 / 依據 |
|----|-------------|-------------|
| R1 | 順序 | 一次只處理一筆；每個 IP 都等結果回來才進下一步（D4） |
| R2 | 正確配對 | 記錄中所有欄位屬於同一筆輸入；檢查各 IP 回傳的 m_ch = 目前通道 |
| R3 | 來源 | cfg_src = 1 時 raw 改用測試圖樣（§6），通道與時序不變 |
| R4 | 時間 | 不含封包送出，一筆 ≤ 200 cycles；含封包（受 uart 限制）3 通道 ≤ 15,000 cycles < 25,000 |
| R5 | SEQ | 每通道 8-bit 計數，每送出一筆記錄 +1；reset 清 0 |

## 3. Parameters
| Name | Default | 說明 |
|------|---------|------|
| N_CH | 3 | |

## 4. Ports
| 群組 | 訊號 | 說明 |
|------|------|------|
| clk, rst | | rst = pipe_rst |
| 輸入 | s_valid, s_ready, s_ch[1:0], s_data[11:0] | 來自 sensor_acquisition |
| 設定 | cfg_src | 0 = ADC，1 = 測試圖樣 |
| 狀態輸入 | st_overrun, st_chid_err | 放進 FLAGS |
| 每個 IP 一組 | `<ip>_s_valid/_s_ready/_s_data/_s_ch`、`<ip>_m_valid/_m_ready/_m_data/_m_ch` | iir、fir、rms、der；cd 另有 `cd_s_pressure/_s_dpdt`、`cd_m_event/_m_contact` |
| 輸出 | r_valid, r_ready, r_ch, r_seq, r_raw, r_iir, r_fir, r_rms, r_dpdt, r_flags | 到 packet_formatter |
| 除錯 | err_ch | sticky：R2 檢查失敗（不應發生；LED 顯示） |

## 5. 流程
| 步 | 動作 |
|----|------|
| ACCEPT | s_valid && s_ready：鎖存 ch；raw = cfg_src ? pattern(ch, n[ch]) : s_data |
| IIR | 送 raw → 等 iir 結果 → y |
| FIR | 送 raw → 等 fir 結果 → f |
| RMS | 送 f → 等 r |
| DER | 送 y → 等 d |
| CD | 送 (y, d) → 等 (event, contact) |
| REC | r_valid = 1，FLAGS = {0, chid_err, overrun, cfg_src_used, event[2:0], contact}，等 r_ready；n[ch]++、seq[ch]++ |

每一步「送」：x_s_valid = 1 直到 x_s_ready；「等」：x_m_ready = 1 直到 x_m_valid。

## 6. 測試圖樣（n = 該通道樣本計數，16 bit，reset 清 0）
| 通道 | 波形 | 定義 |
|------|------|------|
| 0 | 方波 500 ↔ 3500，週期 256 ms | n[7] ? 3500 : 500 |
| 1 | 三角波 0 ↔ 4088，週期 1024 ms | n[9] ? 4088 − 8·n[8:0] : 8·n[8:0] |
| 2 | 雜訊方波，週期 512 ms | (n[8] ? 3000 : 1000) + lfsr[5:0] − 32；lfsr 為 16-bit Fibonacci LFSR（x¹⁶+x¹⁴+x¹³+x¹¹+1）：lfsr ← ((lfsr << 1) | (b15 ⊕ b13 ⊕ b12 ⊕ b10)) mod 2¹⁶，種子 0xACE1；先用目前值，再前進一步（只在 ch2 且 SRC = 1 時） |

封包 RAW 就是送進 DSP 的值，所以 PC 不需要知道圖樣定義也能比對。

## 7. Verification Plan
| ID | Test | Pass criterion |
|----|------|----------------|
| V1 | 與真實 IP 整合（tb 例化全部 DSP IP），隨機 raw 3 通道 | 每筆記錄等於 golden models（biquad、fir、rms、derivative、contact）逐筆結果 |
| V2 | 測試圖樣 | RAW 等於 §6 定義；其餘欄位同 V1 |
| V3 | 下游背壓 | 記錄不遺失、不重複，SEQ 連續 |
| V4 | 時間 | 量測一筆 cycles，寫回 R4 |
| V5 | 中途 pipe_rst | 之後 SEQ、n 從 0 開始，與 golden 重新從零狀態一致 |

## 8. Open Questions
- 序列化讓 FIR 與 biquad 不同時運算；若未來 sample rate 提高 10 倍以上，再改成平行分流 + join。
