# cmd_decoder — Interface Specification

| | |
|---|---|
| Tier | 2（系統 glue） |
| Roadmap step | 10 |
| Status | approved (Claude draft) |
| Owner | engineer（草稿：Claude） |
| Acceptance | Valid 5-byte commands write registers; bad CHK / framing errors are dropped |

> **狀態：Claude 起草，工程師已核准**（2026-12-21）。依 docs/protocol.md「PC → FPGA」。
> 這份不是工程師自己設計的；核准代表你看過、同意每個決策，review_questions 仍要自己能回答。

## 1. Purpose
解析 uart_rx 收到的 5-byte 設定指令，寫入設定暫存器（protocol.md 暫存器表），輸出 cfg_* 與 pipe_rst_req。

## 2. Requirements
| ID | Requirement |
|----|-------------|
| R1 | 只有 SYNC = 0x5A 開頭、CHK 正確、位址存在的指令才寫入 |
| R2 | frame_err 或 CHK 錯：丟棄目前指令，回到等待 SYNC |
| R3 | 暫存器 reset 值依 protocol.md；只受 rst（POR）重置，不受 pipe_rst 影響 |
| R4 | CTRL.PIPE_RST 寫 1 → pipe_rst_req 一拍脈衝；CTRL.SRC 寫入保存 |
| R5 | 寫入在 CHK byte 收到的下一拍生效 |

## 3. Ports
| Port | Dir | Width | 說明 |
|------|-----|-------|------|
| clk, rst | in | 1 | |
| s_valid, s_data | in | 1, 8 | 來自 uart_rx（無背壓） |
| s_frame_err | in | 1 | |
| cfg_src | out | 1 | |
| cfg_on_th, cfg_off_th, cfg_rise_th | out | 12 each | |
| cfg_debounce | out | 4 | |
| pipe_rst_req | out | 1 | 脈衝 |
| cmd_count | out | 8 | 成功寫入次數（除錯，LED 不用） |

## 4. Control
`WAIT_SYNC → ADDR → LO → HI → CHK → WAIT_SYNC`；每收一個 byte 前進一步，CHK 步驗證後寫入。
WAIT_SYNC 收到非 0x5A 的 byte 留在原地。任何步驟收到 frame_err → WAIT_SYNC。

## 5. Verification Plan
| ID | Test | Pass criterion |
|----|------|----------------|
| V1 | reset 值 | 依 protocol.md |
| V2 | 每個暫存器寫入 | 值正確、多餘高位忽略 |
| V3 | CHK 錯 | 不寫入 |
| V4 | 未知位址 | 不寫入 |
| V5 | 指令前有雜訊 byte | 正常解析 |
| V6 | frame_err 中途 | 丟棄，下一筆正常 |
| V7 | PIPE_RST | 一拍脈衝，SRC 不變 |
