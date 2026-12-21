# System Architecture

## 資料路徑

```
           ULX3S ECP5-12F (25 MHz)
 ┌──────────────────────────────────────────────────────────────────────────────────┐
 │                                                                                  │
 │  MAX11125 ──SPI──> spi_master <──> sensor_acquisition ──(chan, 12b)──┐           │
 │  (on-board)                        ▲ sample_tick (1 kHz?)            │           │
 │                                                                      v           │
 │                     ┌──────────── DSP pipeline (per channel, time-multiplexed) ─┐ │
 │                     │ biquad_iir / fir_filter ──> rms_engine                   │ │
 │                     │                         └─> derivative                   │ │
 │                     └──────────────────────────────┬───────────────────────────┘ │
 │                                                    v                             │
 │                                           contact_detector ──(events)──┐         │
 │                                                                        v         │
 │                        packet_formatter ──> sync_fifo ──> uart_tx ──> FT231X ────┼──> PC
 │                                                                                  │   python_monitor
 │                                                           uart_rx <── (config) ──┼──  / ROS 2 node
 └──────────────────────────────────────────────────────────────────────────────────┘
```

## 系統決策（v1 草案）

> **狀態：Claude 起草，工程師已核准**（2026-12-21）。2026-12-21 核准，開始實作。
> 每一條附理由與代價；不同意哪一條，改這裡，下游 spec 跟著改。

### D1 多通道：一份硬體分時共用，per-channel state
3 ch × 1 kHz = 3,000 筆/s，25 MHz 下每筆有 8,333 cycles。fir_filter、biquad_iir、rms_engine 已經都是「一份運算硬體 + 每通道狀態」，
其餘 IP 照同樣做法：s_ch / m_ch 跟著資料走，狀態以通道編號索引。
代價：控制較複雜、每筆有幾十 cycles 延遲；好處是乘法器與 BRAM 用量與通道數無關。三份硬體在 12F 也放得下，但只是把閒置時間乘三。

### D2 循序 MAC 足夠；PPA 比較要在相同 throughput 下比
最慢的 IP 是 FIR（PARALLEL=1，約 60 cycles/筆），佔預算 0.7%。PARALLEL = 4/8/32 換來的 throughput 本系統用不到，
所以 FIR 三種架構的比較結論是：**在本系統的需求下 PARALLEL=1 最好**（最少 LUT/DSP，throughput 仍有 100 倍以上餘裕）；
平行版本只在「需求 throughput 更高」的假設下才有意義，報告中要分開寫。

### D3 FIR 與 biquad：並列，用途不同，不串接
同一筆 ADC 樣本同時送兩路（biquad spec §1 已規定「禁止串接」）：

| 路徑 | 延遲 | 用途 | 下游 |
|------|------|------|------|
| biquad_iir（30 Hz） | 步階 50% 交越 ≤ 8 樣本 | 低延遲接觸偵測 | derivative → contact_detector |
| fir_filter（53 taps） | 群延遲 26 ms | 精密壓力量測、記錄 | rms_engine |

### D4 整條 pipeline 由一個 sequencer 逐筆、依序驅動
新增 glue module `dsp_sequencer`（rtl/processing，Tier 2，spec 在 `docs/ip/dsp_sequencer/`）。每收到一筆樣本 (ch, raw)：
`biquad → fir → rms(fir) → derivative(biquad) → contact_detector(biquad, dpdt) → packet_formatter`，一步完成才做下一步。
- 每個 IP 都是一進一出的 valid/ready 介面，sequencer 一次只送一筆、等結果回來，所以不需要 fork/join 對齊邏輯。
- 一筆約 120 cycles + 封包送出時間；遠低於 8,333 cycles/筆。
- 代價：沒有平行，各 IP 大部分時間閒置（本來就是）。好處：每筆資料的所有特徵在同一個點會合，封包組裝很直接。
- contact_detector 因此也必須一進一出：每筆都輸出（事件旗標可以全 0）。

### D5 Sample clock 與資料來源
- 1 kHz `sample_tick` 由 top 的計數器產生（25,000 cycles）。sensor_acquisition 每個 tick 讀 ch0、ch1、ch2。
- **測試圖樣（test pattern）**：sequencer 內建可選的合成訊號，取代 ADC 數值（CTRL 暫存器選擇）。用途：沒有 FSR 時讓接觸事件、步階、斜坡在板上真的發生。
  封包裡永遠帶「實際送入 DSP 的 raw 值」，所以不論來源，PC 端都能用 golden model 逐筆重算比對（見 D7）。

### D6 UART：1 Mbaud，固定 15 byte 樣本封包
- 每通道每樣本一個封包，3 × 15 B × 1 kHz = 45 kB/s。115,200 baud（11.5 kB/s）放不下 → uart_tx BAUD 改 1,000,000。
  25 MHz / 1 MHz = 25 整除，誤差 0；FT231X 3 MHz / 3 也是整除。使用率 45%。
- 格式在 `docs/protocol.md`（同步 byte + CRC-8）。PC → FPGA 的設定指令走 uart_rx → `cmd_decoder`。

### D7 板上驗證方式
PC 端 `scripts/hw_test.py`：送 pipeline reset → 收 N 秒封包 → 檢查 CRC、序號連續 → 以封包內 raw 值跑 golden model（biquad、fir、rms、derivative、contact），
與封包內的 iir/fir/rms/dpdt/事件逐筆比對。0 差異才算通過。這驗證的是「板上 RTL = 模擬 RTL = golden model」，不驗證 FSR 物理量。

### D8 時脈與 reset
- 全部 25 MHz 單一時脈，不用 PLL。所有 IP Fmax ≥ 72 MHz。
- `rst`（POR）重置全部；`pipe_rst` = rst | CTRL.reset 脈衝，只重置 acquisition、sequencer 與 DSP IP，不重置 UART 與設定暫存器。
- 板子輸入（ftdi_txd、btn）只在 top 以 sync_2ff 同步（conventions）。

### 實作結果（2026-12-21）
- 全晶片：LUT4 1,961（8%）、FF 1,468（6%）、MULT18X18D 3 / 28、DP16KD 2 / 56；Fmax 67.8 MHz（目標 25 MHz）。
- sequencer：一筆樣本從接收到記錄完成 92 cycles（規格 ≤ 200）。
- 模擬：`make test` 37 項全過，含 tb/smoke 全晶片測試（BFM → DSP → UART 封包 → golden 比對，50 ms）。
- 板上：`scripts/hw_test.py` 5 組 × 3 s（約 9,000 封包/組）全部 PASS：CRC 0 錯、SEQ 連續、每通道 1.00 kHz、
  IIR/FIR/RMS/dP/dt/事件與 golden model 0 差異（`reports/hw_test/summary_20261221.json`）。
- 未驗證：FSR 實際訊號與門檻、ADC 類比精度（輸入未接，只確認轉換與通道標記正確）。

### 修訂後資料路徑

```
 MAX11125 ─SPI─ spi_master ─ sensor_acquisition ─(ch,raw)─┐  sample_tick 1 kHz
                                                          v
                         ┌──────────────── dsp_sequencer ───────────────────┐
                         │ test pattern mux (CTRL.src)                       │
                         │  ├─> biquad_iir ─y─> derivative ─d─┐              │
                         │  │                 └──────y───────> contact_det ─ev─┐
                         │  └─> fir_filter ─f─> rms_engine ─r────────────────┤
                         └──────────────────────────────────── record ───────┘
                                                                  v
                     packet_formatter ─> sync_fifo(16) ─> uart_tx(1 Mbaud) ─> FT231X ─> PC
                     cmd_decoder <─ uart_rx <─ sync_2ff <─────────────────── FT231X <─ PC
                       └─> CTRL / 門檻設定 ─> dsp_sequencer, contact_detector
```

## IP Roadmap

依賴順序，一次做一個（`make ips` 看即時狀態）：

| # | IP | 驗收 | Tier |
|---|----|------|------|
| 1 | uart_tx | PC 收得到 FPGA 送出的資料 | 1 |
| 2 | sync_fifo | 緩衝正確，無遺失/重複 | 1 |
| 3 | fir_filter, biquad_iir | 與 Python golden model bit-exact | 1 |
| 4 | rms_engine | 固定點誤差在 spec 範圍內 | 1 |
| 5 | derivative | 邊界條件正確 | 1 |
| 6 | contact_detector | 接觸事件辨識正確 | 1 |
| 7 | spi_master | 與 MAX11125 BFM 通訊 | 2 |
| 8 | sensor_acquisition | 多通道資料整合 | 1 |
| 9 | dsp_sequencer, top integration | 整條 pipeline 在板子上運作；板上封包與 golden model 0 差異 | 2 / — |
| 10 | uart_rx, cmd_decoder, packet_formatter | runtime config、正式封包格式 | 2 |

每個 IP 的完成定義（Definition of Done）：
1. `docs/ip/<ip>/spec.md` + `microarch.md`（自己寫）
2. RTL 通過 `make lint`
3. `make sim` 通過，與 golden model 比對
4. `verification_report.md`
5. `make synth` → `synthesis_report.md`（含自己的分析）
6. `review_questions.md` 全部能回答
7. `reconstruction_log.md`（AI-free 重建）
8. `ips.toml` status → `signed_off`

## Phases
| Phase | 內容 | 需要焊接 |
|-------|------|----------|
| 1 | DSP IP foundation：UART、FIR/IIR/RMS/derivative、fixed-point、PPA | 否 |
| 2 | Real sensor：MAX11125 SPI、3× FSR、contact detection、Python dashboard | 是 |
| 3 | ROS 2 node：message 定義、event publishing、timestamp sync、record/replay | — |
| 4 | Robot learning：tactile observation、contact-aware policy 實驗 | — |
