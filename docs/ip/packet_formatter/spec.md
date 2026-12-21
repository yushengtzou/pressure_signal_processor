# packet_formatter — Interface Specification

| | |
|---|---|
| Tier | 2 |
| Roadmap step | 10 |
| Status | approved (Claude draft) |
| Owner | engineer（草稿：Claude） |
| Acceptance | Packets decode correctly in host/python_monitor/packet.py |

> **狀態：Claude 起草，工程師已核准**（2026-12-21）。依 docs/architecture.md D1–D8。
> 這份不是工程師自己設計的；核准代表你看過、同意每個決策，review_questions 仍要自己能回答。

## 1. Purpose
把 dsp_sequencer 給的一筆「樣本記錄」轉成 docs/protocol.md 的 15-byte 樣本封包（含 CRC-8），逐 byte 經 sync_fifo 送 uart_tx。

## 2. Requirements
| ID | Requirement | 數值 / 依據 |
|----|-------------|-------------|
| R1 | 格式 | 與 docs/protocol.md 逐 byte 一致 |
| R2 | CRC | CRC-8，poly 0x07，init 0x00，範圍 byte 1–13 |
| R3 | 背壓 | 下游 m_ready = 0 時停住；一筆記錄的 15 bytes 不中斷、不重排 |
| R4 | 吞吐量 | 下游常 ready 時每拍 1 byte |

## 3. Parameters
無（格式固定）。

## 4. Ports
| Port | Dir | Width | 說明 |
|------|-----|-------|------|
| clk, rst | in | 1 | |
| s_valid / s_ready | in / out | 1 | 一次一筆記錄；交接時全部欄位鎖存 |
| s_ch | in | 2 | |
| s_seq | in | 8 | |
| s_raw, s_iir, s_fir, s_rms | in | 12 each | 無號 |
| s_dpdt | in | 13 | 有號 |
| s_flags | in | 8 | protocol.md FLAGS |
| m_valid / m_ready | out / in | 1 | byte 串流 |
| m_data | out | 8 | |

## 5. Handshake & Timing
- IDLE 時 s_ready = 1；交接後 s_ready = 0，直到第 15 個 byte（CRC）被取走。
- 交接後下一拍 m_valid = 1、m_data = 0xA5；每個 byte 在 m_valid && m_ready 時前進。
- CRC 在 byte 1–13 被取走時更新；byte 14 輸出 CRC 暫存器。
- Reset：s_ready = 0、m_valid = 0；放開後下一拍 s_ready = 1。

## 6. Numerics
- 16-bit 欄位 little-endian；12-bit 欄位高 4 bit 補 0；dpdt 符號擴展到 16 bit。
- CRC-8 位元串列定義：對每個 byte，crc ^= byte；做 8 次：crc = (crc << 1) ^ (0x07 if crc[7] else 0)，取低 8 bit。RTL 以組合邏輯一拍算完一個 byte。

## 7. Latency / Throughput
| Config | 首 byte | 一筆記錄 |
|--------|---------|----------|
| 下游常 ready | 1 cycle | 15 cycles（之後受 uart_tx 限制：15 × 250 = 3,750 cycles） |

## 8. Verification Plan
| ID | Test | Stimulus | Pass criterion | Covers |
|----|------|----------|----------------|--------|
| V1 | reset | | | |
| V2 | 隨機記錄 | 500 筆隨機欄位 | 以 packet.py 的 PacketDecoder 解出相同欄位，CRC 正確 | R1、R2 |
| V3 | CRC 已知值 | 標準向量 "123456789" | 0xF4（CRC-8/SMBUS 檢查值），以模型函式驗證 | R2 |
| V4 | 背壓 | 隨機 m_ready | byte 序列不變 | R3 |
| V5 | 邊界值 | dpdt = −4096、+4095；全部欄位 0 / 最大 | 解碼正確 | §6 |

**Not verified:** PC 端長時間丟 byte 後的重新同步只在 packet.py 單元測試與板上驗證。
