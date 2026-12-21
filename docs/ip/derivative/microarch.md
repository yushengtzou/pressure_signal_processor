# derivative — Microarchitecture

> **Claude 起草，工程師已核准**（2026-12-21）。

## Block Diagram
```
s_data ─┬────────────────► (−) ──► [m_data_q] ──► m_data
        │                   ▲
        │   prev[ch] ───────┘   primed[ch]=0 → 輸出 0
        └──► prev[ch] ← s_data（交接時寫入）
```

## Datapath
| 元件 | 寬度 | 功能 |
|------|------|------|
| prev[0..N_CH−1] | 12 bit × 3 | 每通道上一筆輸入；不 reset（primed 管有效性） |
| primed[0..N_CH−1] | 1 bit × 3 | reset 清 0；第一筆後設 1 |
| 減法器 | 13 bit 有號 | {1'b0, s_data} − {1'b0, prev[s_ch]} |
| m_data_q / m_ch_q | 13 / 2 bit | 輸出暫存器 |

## Control (FSM)
只有一個 m_valid 暫存器，不需要 FSM 名稱：
| 狀態 | s_ready | m_valid | 轉移 |
|------|---------|---------|------|
| EMPTY | 1 | 0 | s_valid → FULL（寫 m_data_q、prev、primed） |
| FULL | 0 | 1 | m_ready → EMPTY |

## Pipeline
| Stage | 做什麼 | Register |
|-------|--------|----------|
| 0（交接拍） | 讀 prev[s_ch]、相減、選 0 或差值 | m_data_q 13、m_ch_q 2、prev 12、primed 1 |

## Alternatives Considered
| Option | Pros | Cons | 決定 |
|--------|------|------|------|
| 一階差分 | 0 延遲、無乘法、精確 | 雜訊增益 √2 | ✅（biquad 已濾波） |
| 中央差分 (x[n+1]−x[n−1])/2 | 雜訊較低 | 多 1 樣本延遲、要除 2（捨入） | |
| 5 點平滑微分 | 雜訊最低 | 4 筆歷史 × 3 通道、乘法、2 樣本延遲 | |
| 第一筆視 x[−1] = 0 | 最簡單 | reset 後必出現巨大假上升 | |
| 第一筆輸出 0（x[−1] = x[0]） | 無假事件 | 多一個 primed bit | ✅ |

## Expected Resources
| Resource | 預測 | 實際 | 差異原因 |
|----------|------|------|----------|
| LUT4 | 40–60 | | 12-bit 4 選 1 mux、13-bit 減法 |
| TRELLIS_FF | 約 55 | | prev 36 + primed 3 + 輸出 15 + valid 1 |
| MULT18X18D | 0 | | |
| DP16KD | 0 | | |
| Fmax | > 150 MHz | | |
