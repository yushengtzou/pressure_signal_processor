# fir_filter — Interface Specification

| | |
|---|---|
| Tier | 1 |
| Roadmap step | 3 |
| Status | spec draft |
| Owner | engineer |
| Acceptance | Bit-exact vs Python golden model for PARALLEL = 1 / 4 / 8 / 32 |

> 規則（CLAUDE.md §1）：以下標記 `TODO(engineer)` 的章節全部填完、自己確認過之前，AI 不寫 RTL。

## 1. Purpose
這個 IP 在 pipeline 裡解決資料有雜訊的問題，實作 N-tap FIR 低通濾波器，上游是 sensor_acquisition（SPI ADC 控制器），下游是 rms／derivative 和 contact_detector。

## 2. Requirements
| ID | Requirement | 數值 / 依據 |
|---|---|---|
| R1 | 取樣率 | 1 kHz／通道 × 3 通道 |
| R2 | 頻率規格 | 通帶 0–20 Hz，峰對峰漣波 ≤ 0.5 dB；60 Hz 起衰減 ≥ 40 dB |
| R3 | Tap 數 | 53（remez 設計並以量化係數驗證：漣波 0.435 dB、阻帶 −40.26 dB；harris 估算 45 未計入漣波限制，僅供參考） |
| R4 | 延遲（群延遲） | (53−1)/2 = 26 樣本 = 26 ms；26 ms，可接受：本路徑用於訊號品質與記錄；低延遲需求由另一條路徑處理，見 §9 |
| R5 | 運算時間 | 每樣本可用約 25,000 ÷ 3 ≈ 8,333 cycles |
| R6 | 數值精度 | 與 Python golden model bit-exact |

## 3. Parameters
| Name | Default | Legal range | 說明 |
|------|---------|-------------|------|
| N_TAPS | 53 | 奇數 | 由 R3 推導；係數來自 scripts/fir_design.py 產生的 fir_coef.hex |
| DATA_W（資料寬度） | 13 | | 12-bit ADC 無號數補一個 0 作為符號位 |
| COEF_W（係數寬度） | 18 | <= 18 | Q1.17；對應 ECP5 MULT18X18D 的 18-bit 輸入 |
| PARALLEL | 1 | 1, 4, 8, 32 | 每 cycle 的乘加數；N_TAPS 不足 PARALLEL 倍數時，係數補零 |
| N_CH（通道數） | 3 | | 分時處理，每通道獨立延遲線 |

## 4. Ports
| Port | Dir | Width | Signed | Q-format | 說明 |
|------|-----|-------|--------|----------|------|
| clk | in | 1 | | | Clock |
| rst | in | 1 | | | Synchronous, active high |
| s_valid | in | 1 | | | 上游表示 s_data、s_ch 有效 |
| s_ready | out | 1 | | | 濾波器可接收下一筆樣本時為 1 |
| s_data | in | 12 | 無號 | UQ12.0 | ADC 樣本；內部補一個 0 擴展為 13-bit 有號數（DATA_W） |
| s_ch | in | 2 | 無號 | | 通道編號 0–2 |
| m_valid | out | 1 | | | m_data、m_ch 有效 |
| m_ready | in | 1 | | | 下游可接收時為 1 |
| m_data | out | 12 | 無號 | UQ12.0 | 濾波結果，已捨入並飽和至 0–4095 |
| m_ch | out | 2 | 無號 | | 對應輸入樣本的通道編號 |

## 5. Handshake & Timing
1. **交接條件**：輸入端 s_valid 且 s_ready 的上升緣接收一筆樣本；輸出端 m_valid 且 m_ready 的上升緣交出一筆結果。
2. **計算期間**：接收一筆樣本後 s_ready 降為 0，直到該樣本的結果被下游取走才回到 1。一次只處理一筆樣本。
3. **輸出保持**：m_valid 為 1 後，m_data、m_ch 維持不變直到被取走。
4. **背壓**：下游未取走結果時，濾波器停住、s_ready 維持 0；內部不丟資料。上游需自行緩衝（每樣本預算 8,333 cycles，正常情況不會發生）。
5. **組合路徑**：s_ready 只由內部狀態決定，不組合依賴 m_ready；m_valid 不組合依賴 s_valid。
6. **Reset**：rst = 1 期間 s_ready = 0、m_valid = 0，**所有通道的延遲線清為 0**。rst 放開後的下一個 cycle s_ready 變為 1。
7. **暖機期**：reset 後每個通道的前 52 筆輸出包含延遲線初始的 0，屬於正常的濾波暫態（見 §9）。
8. **Latency**：接收樣本到 m_valid = ⌈N_TAPS / PARALLEL⌉ + K cycles，K 為 pipeline 級數，由 microarch 決定。

## 6. Fixed-point & Numerics
| 級 | 寬度 | 格式 | 說明 |
|----|------|------|------|
| 輸入 | 12 → 13 bit | UQ12.0 → Q13.0 | 補 0 作為符號位，數值不變；低通保留 DC，故不減中點 |
| 係數 | 18 bit | Q1.17 | 由 remez 設計後量化；中央 tap 校正使 Σhq = 2¹⁷（DC 增益恰為 1） |
| 乘積 | 31 bit | Q14.17 | 13 + 18 |
| 累加器 | 31 bit | Q14.17 | 最大絕對值 4095 × Σ\|h\| × 2¹⁷ = 4095 × 1.2464 × 2¹⁷ ≈ 6.69 × 10⁸ < 2³⁰；不會溢位。保守估計需 37 bit，以 Σ\|h\| 精確推導省 6 bit |
| 捨入 | — | — | 累加結果加 2¹⁶（0.5 LSB）後算術右移 17 bit，四捨五入 |
| 輸出 | 12 bit | UQ12.0 | 飽和至 0–4095。依據：過衝範圍實測約 −504 至 4,599，繞回會將過衝誤判為反向訊號 |

## 7. Latency / Throughput
| PARALLEL | 每樣本 cycles | 每樣本預算 8,333 的使用率 |
|---:|---:|---:|
| 1 | 53 | 0.64% |
| 4 | 14 | 0.17% |
| 8 | 7 | 0.08% |
| 32 | 2 | 0.02% |


## 8. Verification Plan
| ID | Test | Stimulus | Pass criterion | Covers |
|----|------|----------|----------------|--------|
| V1 | Reset 狀態 | rst 拉高數個 cycle 後放開 | rst 期間 s_ready = 0、m_valid = 0；放開後下一拍 s_ready = 1；之後的輸出與「延遲線從 0 開始」的 golden model 一致 | §5-6 |
| V2 | Golden model 隨機比對 | 3 通道交錯輸入隨機 12-bit 樣本 | 每筆輸出與 golden model bit-exact | R6 |
| V3 | 脈衝響應 | 單一通道輸入 2047，其後全為 0 | 53 筆輸出等於 clamp(round(2047 × hq ÷ 2¹⁷))，與 golden 一致 | 係數載入、tap 順序 |
| V4 | 步階響應與飽和 | 單一通道 0 → 4095 → 0 的步階 | 穩態輸出恰為 4095 與 0（DC 增益 = 1）；過衝與下衝飽和於 4095 與 0，不繞回 | §6 捨入、飽和 |
| V5 | 最壞情況累加 | 依係數正負號排列 0 / 4095，使累加值達最大與最小 | 輸出與 golden 一致，累加器無溢位 | §6 累加器寬度 |
| V6 | 頻率響應 | 10 Hz 與 60 Hz 正弦波（量測取暫態後的穩態振幅） | 10 Hz 增益在 ±0.5 dB 內；60 Hz 衰減 ≥ 40 dB | R2 |
| V7 | 雙端隨機背壓 | s_valid 與 m_ready 隨機停頓 | 不遺失、不重複，與 golden 一致 | §5-4 |
| V8 | 通道隔離 | 3 通道分別輸入不同訊號（直流、正弦、脈衝）交錯送入 | 每個通道的輸出只與自己的 golden 一致，互不干擾 | 延遲線分離 |
| V9 | PARALLEL 掃描 | PARALLEL = 1、4、8、32 各跑 V2、V3 | 全部 bit-exact | Acceptance |

**Not verified (known gaps):** 執行期更換係數（係數於合成時固定）；N_TAPS 以外的濾波器長度；真實 FSR 訊號的雜訊特性（留待上板驗證）。

## 9. Open Questions
- 低延遲路徑：接觸偵測所需的低延遲濾波（例如 biquad IIR，或原始訊號加遲滯），另立 IP 處理（R4）
- 暖機期處理：reset 後前 52 筆輸出是否需標記為無效，或由下游自行忽略
- 係數若需執行期可調，需改為可寫入的係數記憶體


