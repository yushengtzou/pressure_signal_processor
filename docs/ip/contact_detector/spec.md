# contact_detector — Interface Specification

| | |
|---|---|
| Tier | 1 |
| Roadmap step | 6 |
| Status | approved (Claude draft) |
| Owner | engineer（草稿：Claude） |
| Acceptance | CONTACT_ON / CONTACT_OFF events match golden model on recorded & synthetic traces |

> **狀態：Claude 起草，工程師已核准**（2026-12-21）。依 docs/architecture.md D1–D8。
> 這份不是工程師自己設計的；核准代表你看過、同意每個決策，review_questions 仍要自己能回答。

## 1. Purpose
對每個通道，從低延遲壓力（biquad 輸出）與 dP/dt（derivative 輸出）判斷接觸狀態，產生三種事件：
CONTACT_ON、CONTACT_OFF（有遲滯與去抖）、PRESSURE_RISE（dP/dt 超過門檻的上升緣）。
上游與下游都是 dsp_sequencer。一進一出：每筆輸入都產生一筆輸出，沒有事件時旗標全 0（architecture D4）。

## 2. Requirements
| ID | Requirement | 數值 / 依據 |
|----|-------------|-------------|
| R1 | 取樣率 | 3 通道 × 1 kHz，任意交錯 |
| R2 | 偵測延遲 | 壓力第一次越過門檻後，第 DEBOUNCE 筆輸出 EV_ON/EV_OFF（DEBOUNCE = 1 時就是同一筆） |
| R3 | Latency | 接收到 m_valid = 1 cycle |
| R4 | 正確性 | 事件、狀態與 contact_bitexact golden model 逐筆一致 |
| R5 | 設定 | 門檻與去抖由 cfg_* 輸入，可在執行期改；新值從下一筆交接開始生效 |

## 3. Parameters
| Name | Default | Legal range | 說明 |
|------|---------|-------------|------|
| N_CH | 3 | 1–4 | |
| P_W | 12 | | 壓力寬度（無號） |
| D_W | 13 | | dP/dt 寬度（有號），= derivative OUT_W |

## 4. Ports
| Port | Dir | Width | Signed | 說明 |
|------|-----|-------|--------|------|
| clk, rst | in | 1 | | sync, active high |
| cfg_on_th | in | 12 | 無號 | p ≥ on_th 算「壓下」 |
| cfg_off_th | in | 12 | 無號 | p ≤ off_th 算「放開」；應 < on_th |
| cfg_rise_th | in | 12 | 無號 | d ≥ rise_th 算「快速上升」 |
| cfg_debounce | in | 4 | 無號 | 連續筆數，0 視為 1 |
| s_valid / s_ready | in / out | 1 | | |
| s_ch | in | 2 | | |
| s_pressure | in | 12 | 無號 | biquad 輸出 |
| s_dpdt | in | 13 | 有號 | derivative 輸出 |
| m_valid / m_ready | out / in | 1 | | |
| m_ch | out | 2 | | |
| m_event | out | 3 | | bitmask：[0] ON、[1] OFF、[2] RISE；可同時多個 |
| m_contact | out | 1 | | 處理完本筆後的該通道接觸狀態 |
| contact_state | out | N_CH | | 所有通道目前狀態（給 LED） |

## 5. Handshake & Timing
1. 交接於 valid && ready 上升緣；交接拍內算完並寫入輸出暫存器與該通道狀態；下一拍 m_valid = 1。
2. s_ready = !m_valid；m_valid 期間輸出保持；背壓停住不丟。
3. Reset：每通道 state = RELEASED、cnt = 0、rise_armed = 1；s_ready = 0、m_valid = 0，放開後下一拍 s_ready = 1。
4. 事件歸屬：事件標在「使條件成立的那一筆」的輸出上。

## 6. 演算法（每通道，交接時執行一次；p = s_pressure、d = s_dpdt）
```
deb = max(cfg_debounce, 1)
if state == RELEASED:
    cnt = cnt + 1 if p >= on_th  else 0
    if cnt >= deb: state = PRESSED; cnt = 0; ON = 1
else:  # PRESSED
    cnt = cnt + 1 if p <= off_th else 0
    if cnt >= deb: state = RELEASED; cnt = 0; OFF = 1
if rise_armed and d >= rise_th:  RISE = 1; rise_armed = 0
elif d < (rise_th >> 1):         rise_armed = 1          # 遲滯：降到門檻一半以下才重新武裝
m_contact = state
```
- cnt 4 bit，最大 15，cnt ≥ deb 時立刻清 0，所以不會溢位。
- d 與 rise_th 比較時 rise_th 視為正數（零擴展成 13 bit 有號）。
- 所有比較都是整數精確比較，無捨入。

## 7. Latency / Throughput
| Config | Latency | Throughput |
|--------|---------|------------|
| 預設 | 1 cycle | 1 筆 / 2 cycles |

## 8. Verification Plan
| ID | Test | Stimulus | Pass criterion | Covers |
|----|------|----------|----------------|--------|
| V1 | reset 狀態 | | s_ready/m_valid/contact_state 正確 | §5-3 |
| V2 | 合成軌跡比對 | 3 通道方波、斜坡、雜訊方波（含門檻附近抖動） | 與 golden 逐筆一致 | R4 |
| V3 | 遲滯 | p 在 off_th 與 on_th 之間來回 | 不產生事件 | §6 |
| V4 | 去抖 | 長度 1…deb 的突波 | 長度 < deb 不觸發，= deb 觸發 | R2 |
| V5 | RISE 武裝 | d 高 → 中間值 → 低於一半 → 高 | 只在重新武裝後再觸發 | §6 |
| V6 | 執行期改門檻 | 中途改 cfg | 從下一筆生效，與 golden 一致 | R5 |
| V7 | 背壓 | 隨機 m_ready | 不遺失、不重複 | §5-2 |
| V8 | debounce = 0 | | 與 1 相同 | §6 |
| V9 | 板上比對 | hw_test.py 以封包資料重算 | 0 差異 | R4 |

**Not verified:** 真實 FSR 的門檻是否合適（Phase 2）；off_th ≥ on_th 的設定只保證行為與 golden 一致，不保證有意義。

## 9. Open Questions
- 門檻預設值是為測試圖樣選的，FSR 上線後要以實測雜訊與按壓曲線重定。
- 是否需要「最短接觸時間」或事件時間戳（目前時間戳 = 封包 SEQ）。
