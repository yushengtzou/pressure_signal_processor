# spi_master — Microarchitecture

> **Claude 起草，工程師已核准**（2026-12-21）。

## Block Diagram
```
start,tx_data ─► [shift_tx 16] ─► mosi (MSB)
                 [shift_rx 16] ◄─ miso（同步後）
 FSM + half-period counter (H = CLK_DIV/2) + edge counter (0..32)
   └─► csn, sclk, busy, done
```

## Datapath
| 元件 | 寬度 | 功能 |
|------|------|------|
| tx_sr | 16 | start 時載入 tx_data；每個 SCLK 下降緣左移，mosi = tx_sr[15] |
| rx_sr | 16 | 每個取樣點左移並移入 miso |
| rx_data | 16 | done 時 ← rx_sr |
| hcnt | $clog2(H) | 半週期計數 |
| edge | 6 | 已產生的 SCLK 邊緣數 0–32 |

## Control (FSM)
| State | csn | sclk | 做什麼 | 轉移 |
|-------|-----|------|--------|------|
| IDLE | 1 | 1 | busy = 0 | start → LEAD（載入 tx_sr） |
| LEAD | 0 | 1 | 等 H（CS↓ 到第一個 SCLK↓） | → SHIFT |
| SHIFT | 0 | 切換 | 每 H 翻轉 sclk；下降緣（edge 偶數 > 0）左移 tx_sr；上升緣後 H−1 拍取樣 miso | 第 32 個邊緣後等 H → TRAIL |
| TRAIL | 1 | 1 | CS 高，等 2H | → DONE |
| DONE | 1 | 1 | done = 1 一拍，rx_data ← rx_sr | → IDLE |

取樣點：上升緣出現後，在 sclk = 1 的最後一拍取 miso（同步後），即下一個下降緣的前一拍。

## Alternatives Considered
| Option | Pros | Cons | 決定 |
|--------|------|------|------|
| CPOL/CPHA 參數化 | 通用 | 本專案只有 MAX11125；多一組要驗證的組合 | 固定 mode 3 |
| 在 SCLK 上升緣當拍取樣 miso | 標準做法 | 同步器有 2 拍延遲，當拍取到的是舊值 | |
| 上升緣後延遲 H−1 拍取樣 | 吸收同步器 + tDOT | 要求 H ≥ 3 → CLK_DIV ≥ 6；預設 8 | ✅ |

## Expected Resources
| Resource | 預測 | 實際 | 差異原因 |
|----------|------|------|----------|
| LUT4 | 50–80 | | |
| TRELLIS_FF | 約 60 | | |
| MULT18X18D / DP16KD | 0 / 0 | | |
| Fmax | > 150 MHz | | |
