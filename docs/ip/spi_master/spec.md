# spi_master — Interface Specification

| | |
|---|---|
| Tier | 2 |
| Roadmap step | 7 |
| Status | approved (Claude draft) |
| Owner | engineer（草稿：Claude） |
| Acceptance | Communicates with MAX11125 behavioral model (tb/bfm/max11125_model.py) |

> **狀態：Claude 起草，工程師已核准**（2026-12-21）。依 docs/architecture.md D1–D8。
> 這份不是工程師自己設計的；核准代表你看過、同意每個決策，review_questions 仍要自己能回答。
> MAX11125 數據來源：規格書 MAX11120–MAX11128（Rev. 本機 `~/Desktop/重要技術文件/1.FPGA_sensor_processing/`），頁碼引用於下。

## 1. Purpose
單一 16-bit 全雙工 SPI 交易：送出一個 16-bit 命令，同時收回 16-bit 資料。給 sensor_acquisition 控制板載 MAX11125。
不知道 ADC 命令的意義，只負責波形與時序。

## 2. Requirements（MAX11125 規格書 Electrical Characteristics、3-Wire Serial Interface 章節）
| ID | Requirement | 數值 / 依據 |
|----|-------------|-------------|
| R1 | SPI 模式 | CPOL = 1、CPHA = 1：「operate with SCLK idling high, and thus operate with CPOL = CPHA = 1」。DIN 在 SCLK 上升緣被 ADC 鎖存，DOUT 在 SCLK 下降緣更新 |
| R2 | SCLK 頻率 | 0.16–16 MHz（fSCLK）。預設 25 MHz / 8 = 3.125 MHz |
| R3 | 每幀 | 恰好 16 個 SCLK；「A frame is defined as the time between two falling edges of CS」，至少 16 bits |
| R4 | CS 時序 | tCSS（CS↓ 到 SCLK↓）≥ 4 ns；CS 高電位寬度 tCSBW ≥ 5 ns；CHAN_ID = 1 時 CS↓ 前 SCLK 應維持高電位至少一個 SCLK 週期（Figure 2b）。本設計：CS↓ 到 SCLK↓ = H（160 ns）；CS 高、SCLK 高 ≥ 2H（一個 SCLK 週期，320 ns） |
| R5 | 吞吐量 | 一幀 ≤ 16 × CLK_DIV + 2 × CLK_DIV cycles（預設 144 cycles = 5.76 µs） |

## 3. Parameters
| Name | Default | Legal range | 說明 |
|------|---------|-------------|------|
| CLK_DIV | 8 | 偶數，6–156 | SCLK = clk / CLK_DIV；25 MHz 下 6 → 4.17 MHz、156 → 160 kHz。下限 6 來自 §6（H ≥ 3） |
| WIDTH | 16 | 16 | 幀長（固定） |

## 4. Ports
| Port | Dir | Width | 說明 |
|------|-----|-------|------|
| clk, rst | in | 1 | sync, active high |
| start | in | 1 | busy = 0 時拉高一拍開始交易；busy = 1 時忽略 |
| tx_data | in | 16 | start 那一拍鎖存，MSB 先送 |
| rx_data | out | 16 | done 時有效，保持到下一次 done |
| busy | out | 1 | 從 start 的下一拍到 done 那一拍為 1 |
| done | out | 1 | 一拍脈衝：交易完成、CS 已回到高 |
| sclk, mosi, csn | out | 1 | 到 ADC；idle：sclk = 1、csn = 1、mosi = 0 |
| miso | in | 1 | 來自 ADC DOUT（由 top 經 sync_2ff 同步，見 §6） |

## 5. 波形（H = CLK_DIV/2 clocks，半個 SCLK 週期）
```
csn   ‾‾‾\_________________________________________/‾‾‾‾‾‾‾‾
sclk  ‾‾‾‾‾‾‾\___/‾‾‾\___/‾‾‾ ... \___/‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾
mosi  ____X b15       X b14      ... b0  X______________
miso        sample↑b15  ↑b14         ↑b0
      |H  |H  |H  |H  |                |H |H  (CS 高至少 H 才 done)
```
1. start → csn↓（sclk 保持高）→ 等 H → 16 次：sclk↓（mosi 換下一位）→ 等 H → sclk↑（取樣 miso）→ 等 H。
2. 第 16 次上升緣後等 H → csn↑ → 再等 2H → done（保證下一次 csn↓ 前 CS 與 SCLK 都已高 ≥ 一個 SCLK 週期，Figure 2b）。
3. mosi 在 csn↓ 同時就放 b15，之後每個下降緣換下一位，對 ADC 的上升緣有 H 的 setup。

## 6. MISO 取樣與同步
miso 是外部非同步訊號，top 用 sync_2ff 同步，延遲 2 clocks。spi_master 在 SCLK 上升緣之後 **H − 1 clocks**（下一個下降緣之前）才取樣同步後的 miso：
ADC 在下降緣後 ≤ 15 ns（tDOT）更新 DOUT，到下一個上升緣有 H = 160 ns；同步延遲 80 ns + tDOT 15 ns 遠小於 H。
等效於「在 SCLK 高電位結束前取樣」，資料已穩定一整個半週期。

## 7. Latency / Throughput
| Config | 一幀 cycles | 備註 |
|--------|------------|------|
| CLK_DIV = 8 | H × (1 + 32 + 1 + 2) + 2 ≈ 146 | 確切值由測試量測，寫回本表 |

## 8. Verification Plan
| ID | Test | Stimulus | Pass criterion | Covers |
|----|------|----------|----------------|--------|
| V1 | reset idle | | csn = 1、sclk = 1、busy = 0、done = 0 | §4 |
| V2 | 單幀 | BFM 回固定字 | 送出的 16 bit 與 BFM 收到的相同；rx_data = BFM 送出的字 | R1 |
| V3 | 時序斷言 | 每幀 | 恰好 16 個上升緣；SCLK 週期 = CLK_DIV；CS↓ 到第一個 SCLK↓ ≥ H；CS 高 ≥ 2H | R2–R4 |
| V4 | 連續交易 | done 當拍立刻 start | 每幀都正確 | R5 |
| V5 | 隨機資料 | 200 幀隨機 tx/rx | 全部一致 | R1 |
| V6 | busy 時 start | | 被忽略 | §4 |
| V7 | CLK_DIV = 6 | | V2、V3 通過 | §3 |

**Not verified:** 真實 IO 延遲與訊號完整性（只在板上以 CHAN_ID 檢查間接驗證）。

## 9. Open Questions
- CLK_DIV = 8 是保守選擇；一幀 5.8 µs，3 幀 < 20 µs，遠低於 1 ms，不需要更快。
