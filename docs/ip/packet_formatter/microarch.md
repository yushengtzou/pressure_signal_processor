# packet_formatter — Microarchitecture

> **Claude 起草，工程師已核准**（2026-12-21）。

## Block Diagram
```
s_* ─► [record_q: ch seq raw iir fir rms dpdt flags] ─► byte mux[idx] ─┬─► m_data
                                                                        └─► CRC-8 update ─► crc_q
                         idx counter 0..14
```

## Datapath
| 元件 | 寬度 | 功能 |
|------|------|------|
| record_q | 2+8+12×4+13+8 = 79 | 交接時鎖存 |
| idx | 4 | 目前 byte 0–14 |
| byte mux | 8 | 0xA5、{4'h1,2'b0,ch}、seq、raw[7:0]、{4'b0,raw[11:8]}…、flags、crc_q |
| crc_q | 8 | idx = 0 時清 0；byte 1–13 被取走時 ← crc8(crc_q ^ byte) |

## Control
| State | s_ready | m_valid | 轉移 |
|-------|---------|---------|------|
| IDLE | 1 | 0 | s_valid → SEND（idx = 0） |
| SEND | 0 | 1 | m_ready：idx = 14 → IDLE，否則 idx+1 |

## Alternatives Considered
| Option | Pros | Cons | 決定 |
|--------|------|------|------|
| 一拍算一個 byte 的 CRC（組合邏輯 8 級 XOR） | 不影響吞吐量 | 約 20 LUT | ✅ |
| 逐位元 CRC（8 拍/byte） | 少 LUT | 每 byte 多 8 拍；要與握手協調 | |
| checksum（加總） | 最省 | 偵測不到交換順序 | |
| COBS 編碼 | 同步不會假觸發 | 長度可變、要緩衝整包 | |

## Expected Resources
| Resource | 預測 | 實際 | 差異原因 |
|----------|------|------|----------|
| LUT4 | 80–120 | | 15 選 1 byte mux + CRC |
| TRELLIS_FF | 約 95 | | |
| Fmax | > 120 MHz | | |
