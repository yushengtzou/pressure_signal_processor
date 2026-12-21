# uart_rx — Interface Specification

| | |
|---|---|
| Tier | 2 |
| Roadmap step | 10 |
| Status | approved (Claude draft) |
| Owner | engineer（草稿：Claude） |
| Acceptance | Receives bytes with ±2% baud error; framing error detected |

> **狀態：Claude 起草，工程師已核准**（2026-12-21）。依 docs/architecture.md D1–D8。
> 這份不是工程師自己設計的；核准代表你看過、同意每個決策，review_questions 仍要自己能回答。

## 1. Purpose
接收 PC 經 FT231X 送來的 8N1 byte（設定指令，docs/protocol.md），交給 cmd_decoder。

## 2. Requirements
| ID | Requirement | 數值 / 依據 |
|----|-------------|-------------|
| R1 | 格式 | 8N1，LSB 先，idle = 1 |
| R2 | 鮑率 | 1,000,000（CLKS_PER_BIT = 25），可容忍 ±2% 誤差 |
| R3 | framing error | stop bit 取樣為 0 → frame_err 一拍脈衝，不輸出資料 |
| R4 | 雜訊 | start bit 在中點仍為 0 才算開始；每個資料位取 3 點多數決 |
| R5 | 無背壓 | 下游必須在 m_valid 那一拍接收（UART 無法暫停對方） |

## 3. Parameters
| Name | Default | Legal range | 說明 |
|------|---------|-------------|------|
| CLK_HZ | 25,000,000 | | |
| BAUD | 1,000,000 | CLK_HZ / BAUD ≥ 8 | |

推導：CLKS_PER_BIT = CLK_HZ / BAUD（整數除法），MID = CLKS_PER_BIT / 2。

## 4. Ports
| Port | Dir | Width | 說明 |
|------|-----|-------|------|
| clk, rst | in | 1 | |
| rx | in | 1 | **已在 top 以 sync_2ff 同步**（conventions：板子輸入只在 top 同步） |
| m_valid | out | 1 | 一拍脈衝 |
| m_data | out | 8 | m_valid 時有效，保持到下一個 byte |
| frame_err | out | 1 | 一拍脈衝 |

## 5. Timing
- IDLE 偵測到 rx = 0 → 計時 MID 拍，在 start bit 中點再取樣；仍為 0 → 開始；否則視為突波回 IDLE。
- 之後每 CLKS_PER_BIT 拍到達一個位元中點；在中點前一拍、中點、後一拍取 3 點，多數決為該位元值。
- stop bit 中點：1 → m_valid；0 → frame_err，然後等 rx 回到 1 才回 IDLE（避免 break 被當成連續 start bit）。
- stop bit 中點之後立即回 IDLE（不等 stop bit 結束），讓對方鮑率偏快時仍能抓到下一個 start bit。
- Reset：m_valid = 0、frame_err = 0、回 IDLE。

**±2% 推導**：從 start 下降緣到 stop bit 中點共 9.5 bits。發送端快/慢 2% 時偏移 0.19 bit；
取樣窗是中點 ±1 拍 = ±0.04 bit，加上偵測 start 的量化誤差 1 拍（0.04 bit）+ 同步器延遲固定 2 拍（不影響相對位置），
總偏移 < 0.3 bit，仍落在位元內。

## 6. Fixed-point
無。

## 7. Latency
stop bit 中點後 1 拍出 m_valid（從 start 下降緣算約 9.5 × 25 + 3 ≈ 240 cycles）。

## 8. Verification Plan
| ID | Test | Stimulus | Pass criterion | Covers |
|----|------|----------|----------------|--------|
| V1 | reset | | 無輸出 | |
| V2 | 全部 256 值 | 標準鮑率，連續送 | 全部正確，順序正確 | R1 |
| V3 | 鮑率誤差 | 發送端 ±2%、±3% | ±2% 全對；±3% 記錄結果 | R2 |
| V4 | framing error | stop bit = 0 | frame_err = 1、m_valid = 0；之後下一個正常 byte 收對 | R3 |
| V5 | start 突波 | 0 只維持 5 拍 | 不輸出 | R4 |
| V6 | 位元內單點突波 | 在中點注入 1 拍反相 | 多數決修正，資料正確 | R4 |
| V7 | 背對背 | stop bit 後立刻 start | 全收 | §5 |

**Not verified:** 超過 ±3% 的鮑率；長時間 break 以外的線路異常。
