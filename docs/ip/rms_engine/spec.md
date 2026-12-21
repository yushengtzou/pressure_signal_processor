# rms_engine — Interface Specification

| | |
|---|---|
| Tier | 1 |
| Roadmap step | 4 |
| Status | spec draft |
| Owner | engineer |
| Acceptance | Fixed-point error within spec bound vs float reference |

> 規則（CLAUDE.md §1）：以下標記 `TODO(engineer)` 的章節全部填完、自己確認過之前，AI 不寫 RTL。

## 1. Purpose
這個 IP 計算每個通道最近 N 個樣本的均方根（RMS），把 FIR 濾波後的壓力訊號轉成「一段時間內的壓力大小」，提供穩定、平滑的壓力估計，用於記錄、顯示與後續判斷。
上游是 fir_filter（12 bit 無號、3 通道交錯輸出），下游是 contact_detector 或 packet_formatter。
本路徑延遲較大（FIR 群延遲加上 RMS 視窗），不用於需要毫秒級反應的接觸偵測，見 §9。

## 2. Requirements
| ID | Requirement | 數值 / 依據 |
|----|-------------|-------------|
| R1 | 取樣率 | 與 FIR 輸出相同：3 通道 × 1 kHz |
| R2 | 延遲 | 視窗 N = 32 樣本，群延遲約 (N−1)/2 ≈ 15.5 ms；運算 ≤ 20 cycles |
| R3 | 吞吐量 | 每通道每輸入一筆即輸出一筆；每樣本預算約 25,000 ÷ 3 ≈ 8,333 cycles |
| R4 | 數值精度 | 與浮點 RMS 比較：0 ≤ RMS_float − RMS_hw < 1 LSB（開根號取整數部分，結果只會偏低、不會偏高） |

## 3. Parameters
| Name | Default | Legal range | 說明 |
|------|---------|-------------|------|
| N_CH | 3 | 1–4 | 通道數，分時處理，每通道獨立視窗 |
| IN_W | 12 | ≤ 12 | 輸入寬度，對應 FIR 輸出 0–4095 |
| WIN_LOG2 | 5 | 3–6 | 視窗長度 N = 2^WIN_LOG2；預設 N = 32 |
| OUT_W | 12 | = IN_W | RMS 輸出寬度，與輸入同單位 |

## 4. Ports
| Port | Dir | Width | Signed | Q-format | 說明 |
|------|-----|-------|--------|----------|------|
| clk | in | 1 | | | Clock |
| rst | in | 1 | | | Synchronous, active high |
| s_valid | in | 1 | | | 上游表示 s_data、s_ch 有效 |
| s_ready | out | 1 | | | 可接收下一筆時為 1 |
| s_data | in | 12 | 無號 | UQ12.0 | FIR 輸出的壓力值 |
| s_ch | in | 2 | 無號 | | 通道編號 0–2 |
| m_valid | out | 1 | | | m_data、m_ch 有效 |
| m_ready | in | 1 | | | 下游可接收時為 1 |
| m_data | out | 12 | 無號 | UQ12.0 | 該通道最近 N 個樣本的 RMS |
| m_ch | out | 2 | 無號 | | 對應的通道編號 |

## 5. Handshake & Timing
1. **交接條件**：輸入端 s_valid 且 s_ready 的上升緣接收一筆；輸出端 m_valid 且 m_ready 的上升緣交出一筆。
2. **一進一出**：每接收一筆樣本，產生該通道的一筆 RMS 輸出。接收後 s_ready 降為 0，直到結果被下游取走才回到 1。
3. **輸出保持**：m_valid 為 1 後，m_data、m_ch 保持不變直到被取走。
4. **背壓**：下游未取走結果時停住，s_ready 維持 0，內部不丟資料。
5. **組合路徑**：s_ready 只由內部狀態決定，不組合依賴 m_ready；m_valid 不組合依賴 s_valid。
6. **Reset**：rst = 1 期間 s_ready = 0、m_valid = 0；所有通道的視窗內容與總和清為 0。rst 放開後下一個 cycle s_ready = 1。
7. **暖機期**：reset 後每個通道的前 N − 1 筆輸出，視窗中尚未填入的位置以 0 計算，輸出會偏低，屬正常暫態（見 §9）。
8. **s_ch**：僅允許 0 到 N_CH − 1，由上游保證。
9. **Latency**：接收樣本到 m_valid ≤ 20 cycles，確切值由 microarch 決定（平方、更新總和、平均、開根號、輸出）。

## 6. Fixed-point & Numerics
全程無號數，所有中間值皆 ≥ 0。

| 級 | 寬度 | 格式 | 說明 |
|----|------|------|------|
| 輸入 | 12 bit | UQ12.0 | 0–4095 |
| 平方 | 24 bit | UQ24.0 | 4095² = 16,769,025 < 2²⁴ = 16,777,216 |
| 視窗總和 | 29 bit | UQ29.0 | 24 + WIN_LOG2；最壞情況 32 × 16,769,025 = 536,608,800 < 2²⁹ = 536,870,912，不會溢位 |
| 平均 | 24 bit | UQ24.0 | 總和右移 WIN_LOG2 位（÷ 32），捨去小數 |
| RMS | 12 bit | UQ12.0 | 對平均開根號，取整數部分；√16,769,025 = 4095，回到輸入範圍 |

- **滑動視窗更新**：新總和 = 舊總和 + 新樣本² − 被擠出樣本²。被擠出的值一定曾被加入總和，所以總和永遠 ≥ 0，不會發生借位。
- **溢位**：不會發生。總和最大值與 2²⁹ 只差 262,112，若 IN_W 或 WIN_LOG2 加大，總和寬度要跟著增加。
- **捨入**：平均與開根號都取整數部分（無條件捨去）。誤差只會讓結果偏低，最大不到 1 LSB，對應 R4。
- **飽和**：不需要，開根號結果最大 4095，剛好在 12 bit 範圍內。

## 7. Latency / Throughput
| Config | Latency (cycles) | Throughput (samples/cycle) | Max sample rate @ 25 MHz |
|--------|------------------|----------------------------|--------------------------|
| N = 32（預設） | ≤ 20（待 microarch） | 1 / latency | 約 1.25 M 樣本/秒（全部通道合計） |

每樣本預算 8,333 cycles，運算時間佔用不到 0.3%。

## 8. Verification Plan
| ID | Test | Stimulus | Pass criterion | Covers |
|----|------|----------|----------------|--------|
| V1 | Reset 狀態 | rst 拉高數個 cycle 後放開 | rst 期間 s_ready = 0、m_valid = 0；放開後下一拍 s_ready = 1；無輸入時不輸出 | §5-6 |
| V2 | Golden model 隨機比對 | 3 通道交錯、隨機 0–4095 樣本 | 與 bit-exact golden model 完全一致；與浮點 RMS 差 < 1 LSB | R4 |
| V3 | 直流精確值 | 單一通道固定 A（含 0、1、2047、4095），送滿 N 筆以上 | 視窗填滿後輸出**恰好等於 A** | §6 位移與寬度 |
| V4 | 滿刻度 | 全部 4095 | 輸出 4095，總和不溢位 | §6 溢位 |
| V5 | 正弦波 | 2048 + 1500·sin，10 Hz | 與浮點 RMS 差 < 1 LSB | R4 |
| V6 | 步階與暖機 | reset 後 0 → A 的步階 | 輸出在 N 筆內逐漸上升至 A，與 golden 一致 | §5-7 |
| V7 | 雙端隨機背壓 | s_valid、m_ready 隨機停頓 | 不遺失、不重複，與 golden 一致 | §5-4 |
| V8 | 通道隔離 | 3 通道分別送直流、正弦、步階交錯 | 各通道輸出只與自己的 golden 一致 | 視窗分離 |

**Not verified (known gaps):** WIN_LOG2 預設值以外的視窗長度；執行期更改視窗長度；與真實 FSR 訊號的對應關係（留待上板）。

## 9. Open Questions
- **用途與延遲**：本路徑延遲約為 FIR 26 ms 加上 RMS 視窗約 15.5 ms。若 contact_detector 需要毫秒級反應，應改接低延遲路徑；本 IP 定位為穩定的壓力估計與記錄
- **對 FIR 輸出算 RMS 的意義**：FIR 已濾至 0–20 Hz，RMS 結果接近視窗平均。若之後需要偵測滑動振動，應改對「扣除基準值後的變動部分」算 RMS，輸入將變成有號數
- **暖機期**：前 N − 1 筆輸出偏低，是否需要標記無效，由下游決定
- **開根號捨入**：目前取整數部分（平均偏低約 0.5 LSB）。若需要無偏，可改為四捨五入，代價是多一次比較
- **視窗長度**：N = 32 為初始選擇，待以實測 FSR 資料比較 N = 16、32、64 的平滑程度與延遲後確認

