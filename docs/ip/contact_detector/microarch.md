# contact_detector — Microarchitecture

> **Claude 起草，工程師已核准**（2026-12-21）。

## Block Diagram
```
s_ch ──► 讀 state/cnt/armed[ch] ──┐
s_pressure ─► (≥ on_th) (≤ off_th) ─► 次狀態邏輯 ──► 寫回 [ch]
s_dpdt ────► (≥ rise_th) (< rise_th>>1)  │
                                         └──► [m_event_q, m_contact_q, m_ch_q] ──► m_*
```

## Datapath / 狀態
| 元件 | 寬度 | 功能 |
|------|------|------|
| state[ch] | 1 × 3 | 0 = RELEASED、1 = PRESSED；reset 0；也直接輸出為 contact_state |
| cnt[ch] | 4 × 3 | 去抖計數；reset 0 |
| armed[ch] | 1 × 3 | RISE 武裝；reset 1 |
| 比較器 | 12-bit × 2、13-bit 有號 × 2 | p ≥ on、p ≤ off、d ≥ rise、d < rise>>1 |
| 輸出暫存器 | event 3、contact 1、ch 2 | |

全部狀態用 FF（3 通道 × 6 bit = 18 FF），讀寫都在交接那一拍完成，沒有 RAM 讀取延遲。

## Control
與 derivative 相同的 EMPTY/FULL 單暫存器握手：EMPTY（s_ready=1）收到 → FULL（m_valid=1）→ m_ready → EMPTY。

## Alternatives Considered
| Option | Pros | Cons | 決定 |
|--------|------|------|------|
| 一進一出、旗標全 0 表示無事件 | sequencer 不必猜會不會有輸出 | 每筆多一次握手 | ✅ |
| 只在有事件時輸出 | 輸出少 | 上游無法知道何時完成，需要另一條 done | |
| 事件編碼 2 bit（互斥） | 窄 | ON 與 RISE 同筆時要丟一個 | |
| 事件 bitmask 3 bit | 不丟事件 | 多 1 bit | ✅ |
| RISE 用遲滯重新武裝 | 斜坡上不會連續觸發 | 多 1 bit 狀態 | ✅ |

## Expected Resources
| Resource | 預測 | 實際 | 差異原因 |
|----------|------|------|----------|
| LUT4 | 60–100 | | 4 個比較器、去抖邏輯、通道 mux |
| TRELLIS_FF | 約 25 | | |
| MULT18X18D / DP16KD | 0 / 0 | | |
| Fmax | > 120 MHz | | |
