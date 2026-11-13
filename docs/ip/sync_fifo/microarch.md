# sync_fifo — Microarchitecture

> 自己畫、自己寫。AI 可以 review，但不替你決定（CLAUDE.md §1）。

## Block Diagram

儲存陣列：DEPTH 格、每格 WIDTH bit
寫指標：決定這次寫入哪一格
讀指標：決定出口擺的是哪一格
讀出多工器：根據讀指標，從陣列裡選出一格送到 m_data
空滿判斷：比較兩個指標，產生 full 和 empty，再變成 s_ready 和 m_valid

```
                 push = s_valid && s_ready
s_valid ──┐      │
          ├──────┼──────────────────────┐
          │      v                      │
s_data ──────> [儲存陣列 8×8] ──> [讀出多工器] ──> m_data
                 ^ 寫位址               ^ 選擇
                 │                      │
             [寫指標 4b]            [讀指標 4b]
              +1 on push            +1 on pop
                 │                      │
                 └────> [空滿判斷] <────┘
                          │      │
                     full │      │ empty
                          v      v
                s_ready = !full   m_valid = !empty
                                    │
m_ready ────────────────────────────┴──> pop = m_valid && m_ready
```

## Datapath
資料路徑為儲存陣列與讀出多工器；控制部分為兩個指標與空滿判斷，無狀態機。

1. **儲存陣列**：DEPTH × WIDTH = 8 × 8 bit。push（= s_valid && s_ready）時，寫入 mem[wr_ptr[2:0]]。reset 不清除內容：無 m_valid 時 m_data 不被讀取，且不重置可讓工具推斷為分散式 RAM。
2. **寫指標、讀指標**：指標各 4 bit：低 3 bit 是格子編號，最高位是圈數記號（每繞一圈翻轉）。寫入一筆，寫指標加 1；讀出一筆，讀指標加 1；reset 時兩個都歸零。因為深度是 8（2 的冪次），計數器加到 1111 會自己溢位成 0000，不需要額外的繞回邏輯。
3. **讀出多工器**：m_data = mem[rd_ptr[2:0]]，組合邏輯讀出。讀指標恆指向最舊一筆，故 FIFO 非空時 m_data 即為正確資料，滿足 FWFT。
4. **空滿判斷**：
   - empty = (wr_ptr == rd_ptr)：4 bit 完全相同，讀指標追上寫指標
   - full = (wr_ptr[3] != rd_ptr[3]) && (wr_ptr[2:0] == rd_ptr[2:0])：指向同一格但寫指標多繞一圈
   - s_ready = !full && !rst；m_valid = !empty

## Control (FSM)
N/A：控制邏輯由指標比較構成，無狀態機。控制訊號：push、pop、full、empty、s_ready、m_valid，式子見 Datapath 第 2、4 項。

## Pipeline
無 pipeline 級。寫入於上升緣發生，寫指標同時更新；empty 由更新後的指標組合算出，故 m_valid 於下一拍變為 1（latency 1，對應 spec §5-3）。讀出端無暫存器，m_data 由讀指標組合選出。

## Alternatives Considered
| Option | Pros | Cons | 決定 |
|--------|------|------|------|
| 空滿判斷 A：指標多 1 bit | 僅多 2 FF；比較式簡單 | 無法直接得知筆數 | ✅ 採用 |
| 空滿判斷 B：獨立計數器 | 可直接輸出 count | 多 4 FF；push/pop 同拍時的更新邏輯較複雜 | 目前不需要 count（spec §9），不採用 |
| 陣列：FF / 分散式 RAM | 支援組合讀出，滿足 FWFT | FF 版較耗資源 | ✅ 由合成工具決定；陣列不 reset 以保留推斷為 RAM 的可能 |
| 陣列：block RAM（DP16KD） | 適合大容量 | 同步讀取，與組合讀出的 FWFT 不相容；8×8 僅用極小部分容量 | 不採用 |

## Expected Resources
| Resource | 預測 | 實際 | 差異原因 |
|----------|------|------|----------|
| TRELLIS_FF | ___（8 或 72） | | |
| TRELLIS_DPR16X4 | ___（2 或 0） | | |
| LUT4 | ___ | | |
| MULT18X18D | 0（無乘法） | | |
| DP16KD | 0（排除 block RAM，見 Alternatives） | | |
| Fmax | > 100 MHz（最長路徑預期為空滿比較或讀出選擇，邏輯層數少） | | |
