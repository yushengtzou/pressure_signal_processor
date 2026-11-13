# uart_tx — Microarchitecture

> 自己畫、自己寫。AI 可以 review，但不替你決定（CLAUDE.md §1）。

## Block Diagram

1. 要送的資料還剩哪些 bit 沒送？
2. 目前這個 bit 已經送了多久（到 217 cycles 了沒）？
3. 已經送到第幾個 bit 了？

這三件事各對應一個暫存器或計數器，再加上一個 FSM 指揮它們

```
s_data ──> [Shift register 10b] ──LSB──> [tx FF] ──> tx
                 ^ load / shift
                 |
          [Control FSM] <── bit_done ── [Baud counter 8b]
                 ^
                 └──── last_bit ─────── [Bit counter 4b]
```

Baud counter 只負責數 clock，數滿一個 bit 的時間就發出一個脈衝（例如叫 bit_done）
Bit counter 只負責數 bit_done 出現了幾次，知道送到第幾個 bit
FSM 看這兩個計數器的結果，決定什麼時候叫 shift register 移位、什麼時候結束
tx 直接來自 shift register 的最低位（經過一個輸出 FF）

## Datapath

1. Shift register：10 bit = 1 start + 8 data + 1 stop。交接時載入 {1'b1, s_data, 1'b0}，bit 0 為 start bit；每次 bit_done 時右移一位，最高位補 1；bit 0 經輸出 FF 驅動 tx。

2. Baud counter：8 bit，需數 217 個狀態，2⁸ = 256 ≥ 217。從 0 數到 216，數到 216 時發出 bit_done 並歸零，因此每個 bit 恰好持續 217 cycles。

3. Bit counter：4 bit，推導是 2⁴ = 16 ≥ 10，從 0 數到 9，數到 9 時發出 last_bit 並歸零，每次 bit_done 時加 1

4. tx 輸出：直接從 flip-flop 輸出，避免組合邏輯毛刺被接收端誤判為 start bit。

這個 IP 沒有乘法器；加法器只負責兩個計數器的遞增。

## Control (FSM)
兩個狀態：IDLE、BUSY。

| State | tx | s_ready | 離開條件 | 下一狀態 | 轉移時 datapath 動作 |
|-------|-----|---------|----------|----------|----------------------|
| IDLE | 1 | 1 | s_valid 且 s_ready | BUSY | shift register 載入 {1'b1, s_data, 1'b0}；baud_cnt、bit_cnt 歸零 |
| BUSY | shift register bit 0 | 0 | bit_done 且 last_bit | IDLE | 無 |

BUSY 期間（未離開時）：

- 每個 clock：baud_cnt 加 1
- 每次 bit_done：shift register 右移一位、最高位補 1；bit_cnt 加 1；baud_cnt 歸零

Reset：進入 IDLE，tx = 1，s_ready = 0（rst 放開後下一個 cycle 變為 1，見 Interface Spec §5-6）。

與 Interface Spec 的一致性檢查：

- s_ready 只由 state 決定，不以組合邏輯依賴 s_valid（§5-4）
- 交接到 start bit 出現為 1 cycle（R2）
- 每個 frame 為 10 × 217 = 2170 cycles（R3

## Pipeline
| Stage | 做什麼 | Register 寬度 |
|-------|--------|---------------|
| 0 | | |

## Alternatives Considered
| Option | Pros | Cons | 決定 |
|--------|------|------|------|
| A：4 狀態 FSM + 8-bit shift register | | | |
| B：2 狀態 FSM + 10-bit shift register | | | |

## Expected Resources (synthesis 前先預測，之後跟 report 比對)
| Resource | 預測 | 實際 | 差異原因 |
|----------|------|------|----------|
| LUT4 | | | |
| TRELLIS_FF | | | |
| MULT18X18D | | | |
| DP16KD | | | |
| Fmax | | | |
