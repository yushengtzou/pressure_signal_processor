# Verification Plan (project level)

## 原則
- 每個 IP 獨立驗證（`tb/<category>/<ip>/`），整合測試在 `tb/integration/`。
- 數值 IP 一律比對 `models/psp_models/*_bitexact`，且 golden model **從 spec 寫，不從 RTL 抄**。
- Float reference（`*_float`）用來量化「定點化損失多少」，bit-exact model 用來判斷「RTL 對不對」 — 兩件事分開。
- Simulation pass ≠ 正確。每份 verification report 都要列出「沒測到什麼」。

## 層級
| Level | 內容 | 工具 |
|-------|------|------|
| Model | golden model 自身的 sanity test（DC gain、impulse response、穩定性） | `make models` |
| Unit | 每個 IP 的 cocotb test | `make sim IP=...` |
| Integration | 多 IP 串接：acquisition → DSP → detector → UART，以 MAX11125 BFM 驅動 | `tb/integration/` |
| Hardware | 板上：UART loopback、已知訊號、FSR 按壓 | `host/python_monitor` |

## 每個數值 IP 至少要有的 stimulus
- impulse、step、DC（正負 full-scale）
- 隨機（固定 seed，失敗時印 seed）
- 正弦掃頻：通帶 / 截止 / 阻帶（濾波器）
- 背壓與 bubbles：隨機 `s_valid` 空檔、隨機 `m_ready` 拉低
- reset 中途插入

## Benchmark（Demo 4）的公平性
- 相同資料、相同 sample rate、相同精度（或明確寫出差異）。
- Latency（每個 sample 從輸入到結果）與 throughput（批次吞吐）分開報告。
- FPGA 端到端 latency 包含 UART 傳輸時間。
- 不預設 FPGA 比較快；結論由數據決定。
