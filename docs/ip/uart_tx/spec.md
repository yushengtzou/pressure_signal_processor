# uart_tx — Interface Specification

| | |
|---|---|
| Tier | 1 |
| Roadmap step | 1 |
| Status | spec draft |
| Owner | engineer |
| Acceptance | PC receives bytes sent by the FPGA at the configured baud rate |

> 規則（CLAUDE.md §1）：以下標記 `TODO(engineer)` 的章節全部填完、自己確認過之前，AI 不寫 RTL。

## 1. Purpose
這個 IP 在 pipeline 裡解決訊號傳送到 PC 端的問題。上游是 DSP IP Block、下游是 PC。

## 2. Requirements
| ID | Requirement | 數值 / 依據 |
|----|-------------|-------------|
| R1 | Sample rate | 1kHz/每通道 x 3通道 |
| R2 | Latency budget | s_valid 被接受(s_valid 且 s_ready 同時為 1 的那個 cycle) → tx 線出現 start bit ≤ 2 cycles |
| R3 | Throughput (cycles/byte) | 2170 cycles/byte |
| R4 | Baud 誤差 ≤ 2% | 8N1 收發兩端總容許誤差 |
| R5 | 資料量 | 3 ch × 1 kHz × 2 B/sample = 6000 B/s |
| R6 | UART 頻寬餘裕 | 容量 = 115200 ÷ 10 bit/byte = 11520 B/s；使用率 = 6000 ÷ 11520 = 52%（目標 ≤ 70%） |


## 3. Parameters
| Name | Default | Legal range | 說明 |
|------|---------|-------------|------|
| CLK_FREQ | 25MHz | | |
| BAUD | 115200bits/s | | |
| 除頻值 | 217 | | 推導值 = CLK_FREQ ÷ BAUD，取整數 |

## 4. Ports

| Port | Dir | Width | 說明 |
|------|-----|-------|------|
| clk | in | 1 | Clock |
| rst | in | 1 | Synchronous, active high |
| s_data | in | 8 | 上游要送的一個 byte |
| s_valid | in | 1 | 上游表示 s_data 有效 |
| s_ready | out | 1 | UART transmitter 可以接收下一個 byte 時為 1 |
| tx | out | 1 | 接到 USB-UART 晶片；idle 時為 1 (logic high) |


## 5. Handshake & Timing

1. 交接條件：在 clk 上升緣時 s_valid 與 s_ready 同時為 1，即完成一筆交接。
2. 上游義務：s_valid 拉高後、交接完成前，上游必須維持 s_valid = 1，且 s_data 不得改變。
3. s_ready 行為：交接後的下一個 cycle，s_ready 降為 0，維持到 stop bit 結束後才回到 1。每個 byte 期間 s_ready 為 0 約 2170 cycles（= R3）。byte 與 byte 之間會有 1 至 2 cycles 的間隙，相對於 2170 cycles/byte 可忽略。
4. 組合路徑：s_ready 只由 uart_tx 內部狀態決定，不以組合邏輯依賴 s_valid。
5. 背壓：uart_tx 內部不丟資料，也不緩衝資料；上游送得比 UART 快時，以 s_ready = 0 讓上游等待。
6. Reset：rst = 1 期間，tx = 1（idle），s_ready = 0。rst 放開後的下一個 cycle，s_ready 變為 1，開始可接受資料。

時序圖一：正常傳送

```
cycle     0    1    2   ...  218 ... 2171  2172
clk      _/‾\_/‾\_/‾\_  ...      ...  _/‾\_/‾\_
s_valid  ‾‾‾‾\_____________________________________
s_ready  ‾‾‾‾\__________________________/‾‾‾‾‾‾‾‾‾
tx       ‾‾‾‾‾‾‾‾\________ ... data ... /‾‾ stop ‾‾
              ^交接  ^start bit（latency = 1 cycle，符合 R2）
                     |<-------- 2170 cycles -------->|
```

時序圖二：背壓

```
s_valid  ____________/‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾\_______
s_ready  ___________________________________/‾‾‾\___
                     ^上游拉起 valid       ^ready 回來，交接完成
                     |<-- 上游等待，s_data 保持不變 -->|
```

## 6. Fixed-point & Numerics
N/A：uart_tx 只負責傳送 8-bit 資料，不做任何運算，無定點數值問題。樣本如何切成 bytes 屬於封包格式。

## 7. Latency / Throughput
| Config | Latency (cycles) | Throughput (samples/cycle) | Max sample rate @ 25 MHz |
|--------|------------------|----------------------------|--------------------------|
| 115200 baud, 8N1 | 1（交接 → start bit） | 約 2170 cycles/byte | 11520 B/s；3 通道 × 2 B 時，每通道最高約 1920 Hz |

## 8. Verification Plan

| ID | Test | Stimulus | Pass criterion | Covers |
|----|------|----------|----------------|--------|
| V1 | Reset 狀態 | rst 拉高數個 cycle 後放開 | rst 期間 tx = 1、s_ready = 0；放開後下一個 cycle s_ready = 1 | §5-6 |
| V2 | 資料正確性 | 隨機 bytes | testbench 的 UART 接收模型解出的 byte 與輸入完全一致 | 功能 |
| V3 | 邊界資料 | 0x00、0xFF、0x55、0xAA | 同 V2；確認 LSB 先送 | frame 格式 |
| V4 | 背壓 | 上游在 s_ready = 0 時拉起 s_valid，隨機插入空檔 | 不遺失、不重複；等待期間 s_data 不變 | §5-2、§5-5 |
| V5 | Bit 時間 | 任意 byte | 每個 bit 持續 217 cycles | R3、R4 |
| V6 | Latency | 單一 byte | 交接到 start bit ≤ 2 cycles | R2 |
| V7 | 連續傳送 | 連送 1000 bytes | 總 cycle 數符合 2170 × 1000 加上間隙 | R3 |
| V8 | 實機驗收 | FPGA 循環送 0x00–0xFF | PC 端 Python 連續接收 N 分鐘，錯誤數為 0 | Acceptance |

## 9. Open Questions
- 端到端延遲受 USB 驅動 latency timer 影響，不在本 IP 範圍內
- 樣本如何封包（同步 header、通道編號）由獨立的 packetizer 負責，格式待定
- 上游是否需要 FIFO 吸收突發資料，由上游決定
- 擴展到 9 通道時資料量超過 115200 baud 容量，需提高 BAUD
- 若需 byte 間零間隙，可改為 stop bit 期間預先接收（目前不需要）
