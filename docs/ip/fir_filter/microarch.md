# fir_filter — Microarchitecture

> 自己畫、自己寫。AI 可以 review，但不替你決定（CLAUDE.md §1）。

## Block Diagram
延遲線記憶體：存 3 個通道各 53 筆歷史樣本
係數 ROM：53 個係數，從 fir_coef.hex 用 $readmemh 載入
乘法器：1 個（PARALLEL = 1），13-bit × 18-bit
累加器：31 bit（spec §6 推導的）
捨入與飽和：加 2¹⁶、右移 17、夾到 0–4095
輸出暫存器：m_data、m_ch
控制：tap 計數器、位址產生、FSM

![alt text](image.png)

## Datapath
| 元件 | 寬度 | 推導 | 功能 |
|------|------|------|------|
| 延遲線（DP16KD） | 192 × 13 bit，位址 8 bit | 3 通道 × 64 格；位址 = {ch 2b, 格子 6b}，2⁸ ≥ 192 | 存各通道最近的樣本；不 reset |
| 讀出暫存器 | 13 bit | block RAM 同步讀取 | 延遲線讀出值，晚一拍有效 |
| 寫指標 × 3 | 各 6 bit | 格子 0–63 | 該通道寫入一筆時 +1，63 後自然繞回 0；reset 為 0 |
| 已寫入筆數 × 3 | 各 6 bit | 最大 53 | 該通道寫入一筆時 +1，到 53 停住；reset 為 0；k ≥ 筆數時 d 當 0 |
| 係數 ROM | 53 × 18 bit | Q1.17，954 bit | $readmemh 載入 fir_coef.hex；LUT 實作，讀出經一級暫存器 |
| tap 計數器 k | 6 bit | 0–52，2⁶ ≥ 53 | 同時決定讀位址（寫指標 − k）與 ROM 位址 |
| 乘法器 | 13 × 18 → 31 bit | 13 + 18 | 1 個 MULT18X18D |
| 累加器 | 31 bit | spec §6，Σ\|h\| 推導 | k = 0 載入乘積，其餘累加 |
| 捨入飽和 | 31 → 12 bit | spec §6 | 組合邏輯：(acc + 2¹⁶) >>> 17，夾到 0–4095 |
| 輸出暫存器 | m_data 12 bit、m_ch 2 bit | spec §4 | 結果在 m_valid 期間保持不變 |

## Control (FSM)

| State | s_ready | m_valid | 做什麼 | 離開條件 → 下一狀態 |
|---|---|---|---|---|
| IDLE | 1 | 0 | 等樣本 | s_valid 且 s_ready → WRITE |
| WRITE | 0 | 0 | 樣本寫進 BRAM、寫指標 +1、筆數 +1、記下 ch | 下一拍 → MAC |
| MAC | 0 | 0 | k 從 0 數到 52，每拍送出一個讀位址 | k = 52 → ___ |
| DRAIN | 0 | 0 | 等 pipeline 裡最後幾個乘積加完、捨入飽和 | ___ |
| OUT | 0 | 1 | 結果放在 m_data 等人拿 | m_valid 且 m_ready → IDLE |

兩個空格是你要想的：MAC 結束後要等3拍才能確定最後一個乘積已經進累加器

另外確認一件事：WRITE 和 MAC 分成兩個狀態，剛好避開了「同一拍對同一格又寫又讀」的問題。

## Pipeline
一個乘積從送出位址到加進累加器，經過 3 級暫存器。

| Stage | 做什麼 | Register 寬度 |
|---|---|---|
| 0 | 產生讀位址（寫指標 − k）、ROM 位址 k；產生 valid、first、last | 位址 8 bit |
| 1 | BRAM 讀出 d、ROM 讀出 h；判斷 k ≥ 筆數 | d 13、h 18、遮罩 1 |
| 2 | 乘法 d × h（遮罩時當 0） | 乘積 31 |
| 3 | 累加：first 時載入，其餘累加 | 累加器 31 |
| 4 | 捨入、飽和，存進輸出暫存器 | m_data 12、m_ch 2 |

**控制旗標對齊**
- valid、first、last 在 stage 0 產生，經 3 級移位暫存器延遲 3 拍，與乘積同時抵達 stage 3
- 遮罩旗標在 stage 1 產生，延遲 1 拍至 stage 2
- 通道編號於 WRITE 時鎖存，處理期間不變，不需 pipeline

**Latency（PARALLEL = 1）**
WRITE 1 + MAC 53 + 排空 3 + 輸出 1 = 58 cycles

## Alternatives Considered
延遲線用 FF、分散式 RAM，還是 block RAM + 筆數計數器：上一則那張比較表直接搬進來
每通道 53 格還是 64 格：53 格省空間，但「寫指標 − k」要自己處理繞回；64 格取低 6 bit 自然繞回

## Expected Resources (synthesis 前先預測，之後跟 report 比對)
MULT18X18D：PARALLEL = 1，應該是幾個？
DP16KD：延遲線 1 塊；ROM 如果用 LUT 就不算
TRELLIS_FF：把 Datapath 裡每個暫存器的寬度加起來，加上 pipeline 的 valid、first、last、遮罩旗標，以及 FSM 狀態。估出來應該在一百多個左右，比用 FF 存延遲線的兩千多個少非常多，這就是選 block RAM 的效果
LUT4：位址減法、比較器、捨入飽和、FSM，粗估幾十到一百多
Fmax：最長路徑可能在 31-bit 累加器的加法，或捨入加法接飽和比較。目標只要 25 MHz，應該很寬裕