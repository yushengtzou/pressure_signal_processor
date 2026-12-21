# cmd_decoder — Microarchitecture

> **Claude 起草，工程師已核准**（2026-12-21）。

| 元件 | 寬度 | 功能 |
|------|------|------|
| state | 3 | WAIT_SYNC / ADDR / LO / HI / CHK |
| addr_q, lo_q, hi_q | 8 each | |
| 暫存器 | 1 + 12 × 3 + 4 | cfg_* |
| pipe_rst_req | 1 | 每拍預設 0 |

CHK 步：`s_data == 0x5A ^ addr_q ^ lo_q ^ hi_q` 且 addr_q ≤ 4 → 依位址寫入。

預估：LUT4 40–60、FF 約 75。
