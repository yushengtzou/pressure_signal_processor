# FPGA ↔ PC Protocol

> **狀態：Claude 起草，工程師已核准**（2026-12-21）。對應 architecture.md D6、D7。
> RTL（packet_formatter、cmd_decoder）與 `host/python_monitor/packet.py` 必須同步修改。

## 實體層
- FT231X，**1,000,000 baud**，8N1，無流量控制。25 MHz / 25 = 1 MHz 整除。
- 頻寬：每 byte 10 bit → 100,000 B/s。樣本封包 45,000 B/s，使用率 45%。

## FPGA → PC：樣本封包（固定 15 bytes）

每處理完一筆樣本送一個封包（3 通道 × 1 kHz = 3,000 封包/s）。多 byte 欄位一律 little-endian。

| Offset | Field | Width | 說明 |
|--------|-------|-------|------|
| 0 | SYNC | 8 | 固定 `0xA5` |
| 1 | TYPE_CH | 8 | [7:4] TYPE = `0x1`（樣本）；[3:2] = 0；[1:0] 通道 0–2 |
| 2 | SEQ | 8 | 該通道的樣本序號 mod 256；pipeline reset 後從 0 開始 |
| 3–4 | RAW | 16 | 送入 DSP 的 12-bit 值（ADC 或測試圖樣），高 4 bit = 0 |
| 5–6 | IIR | 16 | biquad_iir 輸出，12-bit 無號 |
| 7–8 | FIR | 16 | fir_filter 輸出，12-bit 無號 |
| 9–10 | RMS | 16 | rms_engine 輸出（輸入為 FIR），12-bit 無號 |
| 11–12 | DPDT | 16 | derivative 輸出，13-bit 有號，符號擴展成 16 bit（二補數） |
| 13 | FLAGS | 8 | 見下表 |
| 14 | CRC | 8 | CRC-8，多項式 0x07（x⁸+x²+x+1），初值 0x00，不反射、不 XOR；範圍 offset 1–13 |

FLAGS：

| Bit | 名稱 | 說明 |
|-----|------|------|
| 0 | CONTACT | 處理完本樣本後，該通道的接觸狀態 |
| 1 | EV_ON | 本樣本觸發 CONTACT_ON |
| 2 | EV_OFF | 本樣本觸發 CONTACT_OFF |
| 3 | EV_RISE | 本樣本觸發 PRESSURE_RISE |
| 4 | SRC_PAT | 1 = RAW 來自測試圖樣，0 = 來自 ADC |
| 5 | OVERRUN | sticky：sensor_acquisition 曾漏掉 sample_tick（pipeline reset 清除） |
| 6 | CHID_ERR | sticky：ADC 回傳的 CHAN_ID 與預期通道不符（pipeline reset 清除） |
| 7 | — | 0 |

**重新同步**：接收端找 `0xA5`，收滿 15 bytes 後驗 CRC；失敗就從下一個 byte 重新找 `0xA5`。
資料中出現 `0xA5` 會造成假同步，但 CRC 會擋下（誤收機率約 1/256 × 每次假同步）；SEQ 連續性提供第二層檢查。

## PC → FPGA：設定指令（固定 5 bytes）

| Offset | Field | 說明 |
|--------|-------|------|
| 0 | SYNC | 固定 `0x5A` |
| 1 | ADDR | 暫存器位址 |
| 2 | DATA_LO | 資料 [7:0] |
| 3 | DATA_HI | 資料 [15:8] |
| 4 | CHK | `0x5A ^ ADDR ^ DATA_LO ^ DATA_HI` |

CHK 不符、位址不存在或 uart_rx 回報 framing error：整筆丟棄，回到等待 SYNC。沒有回應封包；
CTRL.SRC 寫入是否生效可由樣本封包 FLAGS.SRC_PAT 觀察。

| ADDR | 名稱 | 寬度 | Reset 值 | 說明 |
|------|------|------|----------|------|
| 0x00 | CTRL | 2 | 0 | bit0 SRC：0 = ADC、1 = 測試圖樣；bit1 PIPE_RST：寫 1 產生一拍 pipeline reset（自動清 0，讀不到） |
| 0x01 | ON_TH | 12 | 2400 | contact_detector 接觸門檻（≥） |
| 0x02 | OFF_TH | 12 | 1600 | 放開門檻（≤），應 < ON_TH |
| 0x03 | RISE_TH | 12 | 64 | PRESSURE_RISE 的 dP/dt 門檻（LSB/樣本，≥） |
| 0x04 | DEBOUNCE | 4 | 3 | 連續幾筆符合才切換狀態，0 視為 1 |

寫入多出的高位元忽略。預設值是為測試圖樣選的（方波 500 ↔ 3500）；真實 FSR 的門檻要等 Phase 2 實測後再定。
