# sync_fifo — Interface Specification

| | |
|---|---|
| Tier | 1 |
| Roadmap step | 2 |
| Status | spec draft |
| Owner | engineer |
| Acceptance | No data loss / duplication under random push/pop, full & empty correct |

> 規則（CLAUDE.md §1）：以下標記 `TODO(engineer)` 的章節全部填完、自己確認過之前，AI 不寫 RTL。

## 1. Purpose
緩衝 packet_formatter 輸出的 byte，吸收每 1 ms 一次的突發資料，使上游不因 uart_tx 的背壓而延誤 ADC 取樣。上游：packet_formatter；下游：uart_tx。單一時脈域（25 MHz）。

## 2. Requirements
| ID | Requirement | 數值 / 依據 |
|----|-------------|-------------|
| R1 | 寫入突發量 | 每 1 ms 一次 7 bytes（假設封包 = 1 B header + 3 ch × 2 B；最終格式見 packet_formatter spec） |
| R2 | 讀取速率 | 每 byte 約 2172 cycles（uart_tx V3 實測：2170 cycles/frame + 1–2 cycles 間隙） |
| R3 | 深度 | 清空一次突發需 7 × 2172 = 15,204 cycles < 25,000 cycles（突發間隔），不會累積；最小深度 7，選定 DEPTH = 8 |
| R4 | 資料完整性 | 先進先出，順序不變、不遺失、不重複 |

## 3. Parameters
| Name | Default | Legal range | 說明 |
|------|---------|-------------|------|
| WIDTH | 8 | ≥ 1 | 資料寬度（bit）；存放 packet_formatter 輸出的 byte |
| DEPTH | 8 | 2 的冪次，≥ 2 | 可存放筆數；由 R3 推導。限制為 2 的冪次以簡化指標繞回（見 microarch） |

推導值：ADDR_W = $clog2(DEPTH)，以 localparam 實作。

## 4. Ports：兩組 valid/ready
| Port | Dir | Width | 說明 |
|------|-----|-------|------|
| clk | in | 1 | Clock |
| rst | in | 1 | Synchronous, active high |
| s_valid | in | 1 | 上游表示 s_data 有效 |
| s_ready | out | 1 | FIFO 未滿時為 1，可接收資料 |
| s_data | in | WIDTH | 寫入的資料 |
| m_valid | out | 1 | FIFO 非空時為 1，m_data 有效 |
| m_ready | in | 1 | 下游表示可接收資料 |
| m_data | out | WIDTH | FIFO 中最舊的一筆資料 |

## 5. Handshake & Timing
1. **交接條件**：寫入於 s_valid 且 s_ready 的上升緣發生；讀出於 m_valid 且 m_ready 的上升緣發生。兩端可在同一拍同時發生。
2. **FWFT**：m_valid 為 1 時，m_data 即為 FIFO 中最舊的一筆（first-word fall-through）。
3. **Latency**：1 cycle。FIFO 為空時寫入一筆，下一拍 m_valid 變為 1。不採 0 cycle 穿透，以避免輸入到輸出的組合路徑。
4. **滿時同拍讀寫**：s_ready = 未滿；FIFO 滿時即使同一拍有讀出，也不接收寫入。代價為滿的那一拍少收一筆；本系統 FIFO 平均佔用遠低於深度（R3），影響可忽略，換取較簡單的邏輯。
5. **組合路徑**：s_ready 只由 FIFO 內部狀態決定，不組合依賴 m_ready；m_valid 不組合依賴 s_valid。
6. **背壓**：上游送入速度大於下游取用時，FIFO 填滿後以 s_ready = 0 讓上游等待；FIFO 內部不丟資料。
7. **Reset**：rst = 1 期間 s_ready = 0、m_valid = 0，FIFO 清空。rst 放開後的下一個 cycle s_ready 變為 1。

時序圖一：空 → 寫一筆 → 讀出

```
cycle     0     1     2     3
clk      _/‾\__/‾\__/‾\__/‾\_
s_valid  ‾‾‾‾‾\______________
s_ready  ‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾      FIFO 未滿，一直為 1
s_data   = D0 =X_____________
m_valid  ______/‾‾‾‾‾\_______
m_data   ------<  D0 >-------
m_ready  ‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾      下游一直可以收
              ^              cycle 0 結束：寫入 D0
                    ^        cycle 1 結束：讀出 D0
```

時序圖二：寫滿 → 背壓 → 讀一筆 → 恢復

```
cycle     0  1 ... 7  8  9  10 11 12
s_valid  ‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾
s_ready  ‾‾‾‾‾‾‾‾‾‾‾\________/‾‾\____
m_ready  _________________/‾‾\_______
m_valid  ___/‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾
筆數      0  1 ... 7  8  8  8  7  8
                    ^滿     ^讀一筆（寫入仍被擋）
                               ^寫入一筆 → 又滿
```

## 6. Fixed-point & Numerics
N/A：FIFO 只儲存與轉發資料，不做運算

## 7. Latency / Throughput
| Config | Latency (cycles) | Throughput | 最大資料率 @ 25 MHz |
|--------|------------------|------------|---------------------|
| WIDTH=8, DEPTH=8 | 1（寫入 → m_valid） | 每端每 cycle 1 筆 | 25 M 筆/s；遠高於本系統需求 |

## 8. Verification Plan
| ID | Test | Stimulus | Pass criterion | Covers |
|----|------|----------|----------------|--------|
| V1 | Reset 狀態 | rst 拉高數個 cycle 後放開 | rst 期間 s_ready = 0、m_valid = 0；放開後下一拍 s_ready = 1、m_valid = 0 | §5-7 |
| V2 | Golden model 隨機比對 | 隨機寫入與讀取，以 Python `collections.deque` 為參考模型 | 每次讀出值與 deque 彈出值完全一致 | R4 |
| V3 | 資料樣式 | 寫入 0x00、0xFF、0x55、0xAA 後讀出 | 每個 bit 正確儲存 | 儲存完整性 |
| V4 | 雙端隨機背壓 | 寫入端與讀取端各自隨機插入空檔與背壓 | 不遺失、不重複、順序正確 | §5-1、§5-6 |
| V5 | 剛好寫滿 | 不讀取，連續寫入 DEPTH 筆，再嘗試寫第 DEPTH+1 筆 | 寫滿後 s_ready = 0；第 DEPTH+1 筆被擋住，之後讀出時不出現 | Full |
| V6 | 剛好讀空 | 讀到空後再嘗試讀取 | 讀空後 m_valid = 0 | Empty |
| V7 | 邊界同時讀寫 | FIFO 滿時同拍讀寫；FIFO 剩 1 筆時同拍讀寫 | 滿時寫入被擋（時序圖二 cycle 10–12）；所有情況不遺失、不重複 | §5-4、Boundary |
| V8 | 指標繞回 | 連續寫讀遠多於 DEPTH 筆 | 繞回後資料仍正確 | Wraparound |
| V9 | Latency | 空 FIFO 寫入一筆 | 下一拍 m_valid = 1，m_data 為該筆資料 | §5-3、§7 |

**Not verified (known gaps):** 跨時脈域（本 IP 僅適用單一時脈）；非 2 的冪次深度（Legal range 已排除）。

**Not verified (known gaps):** TODO

## 9. Open Questions
- 封包格式（header 長度）待 packet_formatter spec 確定；若封包超過 8 bytes，DEPTH 需調整
- 是否額外輸出 count / full / empty 供除錯，需要時再擴充
