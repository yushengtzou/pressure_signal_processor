# uart_rx — Microarchitecture

> **Claude 起草，工程師已核准**（2026-12-21）。

## Block Diagram
```
rx ─► [3-sample window: s0 s1 s2] ─► majority ─► [shift_q 8] ─► m_data
         bit timer (0..CLKS_PER_BIT-1)、bit index (0..9)、FSM
```

## Datapath
| 元件 | 寬度 | 功能 |
|------|------|------|
| cnt | $clog2(CLKS_PER_BIT) | 位元內計時；在 MID−1、MID、MID+1 取樣 |
| votes | 2 | 已取到的 1 的個數（0–3） |
| bitn | 4 | 0 = start、1–8 = data、9 = stop |
| shift_q | 8 | 右移，新位元進 MSB（LSB 先到） |
| m_data | 8 | stop 正確時 ← shift_q |

## Control (FSM)
| State | 做什麼 | 轉移 |
|-------|--------|------|
| IDLE | | rx = 0 → START（cnt = 0） |
| START | 計到 MID：rx = 0 → BITS（cnt 從 MID 算起的下一位元）；否則 → IDLE | |
| BITS | 每位元在 MID−1、MID、MID+1 累計 votes；cnt = CLKS_PER_BIT−1 時移入 votes ≥ 2 | 8 bits 後 → STOP |
| STOP | 在 MID+1 判斷多數決 | 1 → m_valid、IDLE；0 → frame_err、WAIT_HI |
| WAIT_HI | | rx = 1 → IDLE |

為了讓 cnt 對齊到中點：START 在 cnt = MID 時確認 start bit，然後把 cnt 清 0，從此「cnt = MID」對應下一個位元中點。

## Alternatives Considered
| Option | Pros | Cons | 決定 |
|--------|------|------|------|
| 16× 過取樣 | 教科書做法 | 25 MHz / 1 MHz = 25，不是 16 的倍數；要另一個分頻器 | |
| 直接用 clk 計時（25 拍/位元） | 解析度 1/25 bit，最精確 | 計數器寬度依參數 | ✅ |
| 單點取樣 | 簡單 | 對單拍突波敏感 | |
| 3 點多數決 | 抗單點突波 | 多 2 bit 計數 | ✅ |
| 同步器放在模組內 | 自給自足 | 違反 conventions（同步只在 top） | |

## Expected Resources
| Resource | 預測 | 實際 | 差異原因 |
|----------|------|------|----------|
| LUT4 | 30–50 | | |
| TRELLIS_FF | 約 30 | | |
| Fmax | > 200 MHz | | |
