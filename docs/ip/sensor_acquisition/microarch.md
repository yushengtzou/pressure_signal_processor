# sensor_acquisition — Microarchitecture

> **Claude 起草，工程師已核准**（2026-12-21）。

## Block Diagram
```
sample_tick ─► FSM ─► spi_start, spi_tx = cmd_rom[frame]
spi_done, spi_rx ─► [m_chan_q, m_data_q] ─► m_*
                    └─► CHAN_ID 檢查 ─► chid_err
```

## Datapath
| 元件 | 寬度 | 功能 |
|------|------|------|
| frame | 2 | 目前幀號（初始化 0–2；每 tick 0–2） |
| spi_tx | 16 | 組合邏輯：init 幀 → 0x0040 / 0x0804；工作幀 k → 0x0804 \| ((k+1) mod 3) << 7 |
| m_data_q / m_chan_q | 12 / 2 | spi_rx[11:0] / spi_rx[13:12] |
| overrun、chid_err | 1、1 | sticky |

## Control (FSM)
| State | 做什麼 | 轉移 |
|-------|--------|------|
| INIT_START | spi_start，tx = init 字 | → INIT_WAIT |
| INIT_WAIT | 等 spi_done | frame < 2 → frame+1、INIT_START；否則 → IDLE |
| IDLE | 等 sample_tick | tick → START（frame = 0） |
| START | spi_start，tx = 選 ch(frame+1 mod 3) | → WAIT |
| WAIT | 等 spi_done；CHAN_ID ≥ 3 → chid_err、跳過輸出 | 有效 → OUT；無效 → NEXT |
| OUT | m_valid = 1 | m_ready → NEXT |
| NEXT | | frame < 2 → frame+1、START；否則 → IDLE |

除了 IDLE（及初始化），任何狀態收到 sample_tick → overrun = 1（tick 被忽略）。

## Alternatives Considered
| Option | Pros | Cons | 決定 |
|--------|------|------|------|
| Manual mode，每幀選下一通道 | 確定性、無 FIFO、無 EOC | 每通道一幀 | ✅ |
| Standard_Ext 掃描 | 少寫命令 | 從 ch0 掃到 N，掃到 7 才結束；要處理掃描邊界 | |
| 內部時脈 + FIFO | SPI 可讀批次 | 需要 CNVST/EOC 腳位（沒接或沒用）、非同步 | |
| 通道由 CHAN_ID 標記 | 不怕延遲假設錯 | 要 CHAN_ID=1 | ✅ |
| 通道由自己推算 | 不需 CHAN_ID | 延遲假設錯時全部錯位 | |

## Expected Resources
| Resource | 預測 | 實際 | 差異原因 |
|----------|------|------|----------|
| LUT4 | 30–60 | | |
| TRELLIS_FF | 約 25 | | |
| MULT18X18D / DP16KD | 0 / 0 | | |
| Fmax | > 150 MHz | | |
