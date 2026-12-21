# sensor_acquisition — Interface Specification

| | |
|---|---|
| Tier | 1 |
| Roadmap step | 8 |
| Status | approved (Claude draft) |
| Owner | engineer（草稿：Claude） |
| Acceptance | Round-robin multi-channel samples tagged with correct channel id, no drops |

> **狀態：Claude 起草，工程師已核准**（2026-12-21）。依 docs/architecture.md D1–D8。
> 這份不是工程師自己設計的；核准代表你看過、同意每個決策，review_questions 仍要自己能回答。
> ADC 依據：MAX11120–MAX11128 規格書 Table 2（ADC Mode Control）、Table 3（Manual mode）、「External Clock」章節；ULX3S 3.1.x 原理圖 U8。

## 1. Purpose
每個 1 kHz sample_tick，經 spi_master 從 MAX11125 讀 AIN0、AIN1、AIN2（J2 GN14、GP14、GN15），
以 (ch, 12-bit code) 串流交給 dsp_sequencer。負責 ADC 初始化、通道輪詢、通道標記與漏拍偵測。
REF+ 接 ADC3V3、REF− 接地（原理圖 U8）：code = V_in / 3.3 V × 4096，單極性。

## 2. Requirements
| ID | Requirement | 數值 / 依據 |
|----|-------------|-------------|
| R1 | 取樣 | 每 tick 每通道恰好一筆，3 通道 |
| R2 | 通道標記 | m_chan 取自 ADC 回傳的 CHAN_ID（DOUT[15:12]），不是自己推算 |
| R3 | 無遺失 | 下游背壓只延後輸出；tick 到來時上一輪還沒做完 → 該 tick 跳過，overrun 設 1（sticky 到 reset） |
| R4 | 初始化 | reset 後先送軟體 reset，再送 2 個暖機幀，之後才處理 tick |
| R5 | 時間 | 一輪（3 幀）≤ 500 cycles（20 µs），遠小於 25,000 |

## 3. ADC 命令（ADC Mode Control，REG_CNTL = 0）
| 字 | SCAN[14:11] | CHSEL[10:7] | RESET[6:5] | PM[4:3] | CHAN_ID[2] | 值 |
|----|-------------|-------------|------------|---------|------------|----|
| 軟體 reset | 0000（維持） | 0 | 10（全部暫存器回預設） | 00 | 0 | `0x0040` |
| 選 ch N（manual） | 0001 | N | 00 | 00 | 1 | `0x0804 | N << 7`：ch0 `0x0804`、ch1 `0x0884`、ch2 `0x0904` |

Manual mode：「The next channel to be selected is identified in each SPI frame. The conversion results are sent out in the next frame.」
所以第 k 幀送出「選 ch(k+1)」，同時收回第 k−1 幀所選通道的結果。

## 4. 幀序列
| 時機 | 送出 | 收回（預期） | 輸出 |
|------|------|--------------|------|
| 初始化 1 | `0x0040` reset | 無意義 | 無 |
| 初始化 2、3 | 選 ch0 | 無意義 | 無 |
| 每 tick 幀 1 | 選 ch1 | ch0 結果 | (CHAN_ID, code) |
| 每 tick 幀 2 | 選 ch2 | ch1 結果 | (CHAN_ID, code) |
| 每 tick 幀 3 | 選 ch0 | ch2 結果 | (CHAN_ID, code) |

收回的 CHAN_ID ≥ N_CH：該筆丟棄，chid_err 設 1（sticky）。CHAN_ID 與「預期」不同但 < N_CH：照 CHAN_ID 標記輸出（R2），不算錯誤 —
這樣即使實際的結果延遲與上表假設差一幀，每通道仍然每 tick 一筆、標記正確。

## 5. Ports
| Port | Dir | Width | 說明 |
|------|-----|-------|------|
| clk, rst | in | 1 | |
| sample_tick | in | 1 | 1 kHz 一拍脈衝 |
| spi_start, spi_tx | out | 1, 16 | 到 spi_master |
| spi_rx, spi_busy, spi_done | in | 16, 1, 1 | |
| m_valid / m_ready | out / in | 1 | 一次一筆，等待期間 m_* 不變 |
| m_chan | out | 2 | CHAN_ID[1:0] |
| m_data | out | 12 | DOUT[11:0]，UQ12.0 |
| overrun | out | 1 | sticky |
| chid_err | out | 1 | sticky |

## 6. Handshake
- 每幀 done 後：若結果要輸出，m_valid = 1 直到 m_ready；之後才開始下一幀。所以下游背壓會延後後續幀，不會丟資料。
- reset：所有輸出 0；初始化完成前忽略 sample_tick（不算 overrun）。

## 7. Latency / Throughput
| Config | 一輪 cycles（下游常 ready） |
|--------|------------------------------|
| CLK_DIV = 8 | 約 3 × 146 + 6 ≈ 445 |

## 8. Verification Plan（以 tb/bfm/max11125_model.py 驅動；BFM 依規格書寫，不依 RTL）
| ID | Test | Stimulus | Pass criterion | Covers |
|----|------|----------|----------------|--------|
| V1 | 初始化 | reset 後 | BFM 依序收到 0x0040、0x0804、0x0804；初始化前 tick 不觸發 SPI | R4 |
| V2 | 通道輪詢 | BFM 各通道不同波形，10 tick | 每 tick ch0、ch1、ch2 各一筆，值等於 BFM 在該幀 CS↓ 取樣的值 | R1、R2 |
| V3 | 背壓 | 隨機 m_ready | 不遺失、不重複 | §6 |
| V4 | overrun | tick 間隔縮短到 < 一輪 | overrun = 1，被跳過的 tick 不輸出 | R3 |
| V5 | 錯誤 CHAN_ID | BFM 回 CHAN_ID = 5 | 該筆丟棄，chid_err = 1 | §4 |
| V6 | 板上 | hw_test.py | 封包 FLAGS.CHID_ERR = 0、OVERRUN = 0、每通道 SEQ 連續 | R1–R3 |

**Not verified:** 類比精度、雜訊、FSR 分壓（Phase 2）；manual mode 結果延遲只依規格書文字，板上以 CHAN_ID 間接確認。

## 9. Open Questions
- AIN0–2 沒接東西時是浮接，讀值無意義；FPGA 側同一組 GP/GN 腳位未使用，維持高阻抗輸入（不放進 LPF）。
- Phase 2 接上 FSR 後是否要在這裡做 offset 校正：目前不做，DSP 直接吃原始碼。
