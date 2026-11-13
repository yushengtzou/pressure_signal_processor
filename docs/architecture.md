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

> TODO(engineer)：這是起點，不是決定。以下問題要在整合前回答並記錄在這裡：
> - 多通道：每個 DSP IP 各通道一份？還是一份硬體 + per-channel state 分時共用？（資源 vs 複雜度）
> - Sample rate 與 clock：1 kHz × 3 ch 對 25 MHz 來說每個 sample 有 ~8000 cycles — sequential MAC 足夠嗎？
>   這對「FIR 三種架構比較」的結論有什麼意義？（提示：PPA 比較要在「同樣 throughput 需求」下比才公平）
> - FIR 與 biquad 是串接、二選一、還是並列做比較？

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
| 9 | top integration | 整條 pipeline 在板子上運作 | — |
| 10 | uart_rx, packet_formatter | runtime config、正式封包格式 | 2 |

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
