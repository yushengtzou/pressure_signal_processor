# biquad_iir — Review Questions

接受 AI 協助的 RTL 之前，每一題都要能不看 code 回答（CLAUDE.md §5）。
答案寫在這裡，之後 reconstruction 時用來對照。

> **狀態註記（2026-12-21）**：RTL 先於本複習完成。工程師決定先寫 RTL、之後補考
> （放寬 CLAUDE.md §5 的順序）。spec / microarch / golden model 由另一個 AI 工具（Codex）產生，
> RTL 由 Claude 依 spec v1.2 撰寫。在下表全部填寫並確認之前，biquad_iir 不得升為 `verified`，
> 也不得進行 reconstruction。

| # | Question | My answer | 確認方式（sim / synth / 推導） |
|---|----------|-----------|-------------------------------|
| 1 | reset 後每個 output 的值是什麼？為什麼？ | | |
| 2 | 從 s_valid 到 m_valid 幾個 cycle？每個 cycle 資料在哪個 register？ | | |
| 3 | 每個內部訊號的寬度怎麼來的？哪裡可能 overflow？ | | |
| 4 | m_ready 拉低時，pipeline 裡的資料會怎樣？ | | |
| 5 | critical path 預期在哪裡？ | | |
| 6 | Direct Form I 與 II-Transposed 的 state 寬度與 overflow 行為差在哪？ | | |
| 7 | feedback 路徑（y[n-1] → 乘法 → 加法 → y[n]）為什麼不能隨意插 pipeline register？ | | |
| 8 | a1 ≈ -1.6 時需要幾個 integer bits？係數量化後 pole 會移到哪裡？還穩定嗎？ | | |
| 9 | 零輸入時會不會 limit cycle？rounding 模式如何影響？ | | |
| 10 | 1 kHz sample rate、25 MHz clock：共用一個 multiplier 跑 5 cycle 是否足夠？ | | |
