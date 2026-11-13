# fir_filter — Review Questions

接受 AI 協助的 RTL 之前，每一題都要能不看 code 回答（CLAUDE.md §5）。
答案寫在這裡，之後 reconstruction 時用來對照。

| # | Question | My answer | 確認方式（sim / synth / 推導） |
|---|----------|-----------|-------------------------------|
| 1 | reset 後每個 output 的值是什麼？為什麼？ | | |
| 2 | 從 s_valid 到 m_valid 幾個 cycle？每個 cycle 資料在哪個 register？ | | |
| 3 | 每個內部訊號的寬度怎麼來的？哪裡可能 overflow？ | | |
| 4 | m_ready 拉低時，pipeline 裡的資料會怎樣？ | | |
| 5 | critical path 預期在哪裡？ | | |
| 6 | 為什麼 accumulator 要 ACC_W bits？從 DATA_W、COEF_W、N_TAPS 推導出來。 | | |
| 7 | 為什麼用 signed multiplication？unsigned ADC code 進來時要做什麼？ | | |
| 8 | PARALLEL=4 時，一個輸出需要幾個 cycle？partial sum 怎麼合併？ | | |
| 9 | 為什麼 fully parallel (PARALLEL=32) 時 DSP 不夠？Yosys 怎麼處理剩下的乘法？ | | |
| 10 | valid 為什麼要延遲 N 個 clock？N 由什麼決定？ | | |
| 11 | adder tree 每一層要不要 pipeline register？對 Fmax 與 latency 的影響？ | | |
| 12 | 對稱係數（linear phase）可以省幾個 multiplier？代價是什麼？ | | |
