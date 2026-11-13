# RTL Coding Conventions

目標：Yosys `read_verilog -sv` 可合成、Verilator `-Wall` lint 乾淨、人看得懂。

## 檔案
- 一個檔案一個 module，檔名 = module 名，放在 `rtl/<category>/`。
- 檔案開頭 `` `default_nettype none ``，結尾 `` `default_nettype wire ``。
- 新 IP 一律用 `python scripts/new_ip.py <category> <name>` 產生，確保 rtl / tb / docs / ips.toml 一致。

## 命名
| 類型 | 規則 | 例子 |
|------|------|------|
| clock / reset | `clk`, `rst` | |
| stream 輸入 | `s_valid`, `s_ready`, `s_data`, `s_<field>` | `s_chan` |
| stream 輸出 | `m_valid`, `m_ready`, `m_data`, `m_<field>` | `m_event` |
| 設定輸入 | `cfg_<name>` | `cfg_on_threshold` |
| parameter | `UPPER_SNAKE` | `DATA_W`, `N_TAPS` |
| register 的下一個值 | `<name>_d` / `<name>_q`（需要時） | |
| pipeline stage | `<name>_s<N>` | `prod_s1` |

## Reset
- **同步、active-high** `rst`。reset 只清控制訊號（valid、state、counter）；純 datapath register 可以不 reset（省資源、改善 timing），但要在 spec 說明。
- 板子上的 reset 來源（`por`、按鈕）只在 `top_ulx3s` 處理。

## Handshake（valid/ready）
- 傳輸發生於 `valid && ready` 的 rising edge。
- `valid` 一旦拉高，在傳輸完成前不得撤下，`data` 不得改變。
- `valid` 不得依賴 `ready`（避免 combinational loop）；`ready` 可以依賴 `valid`。
- 不需要背壓的 IP（例如固定速率 DSP）可以省略 `ready`，但必須在 spec 寫明「下游必須永遠 ready」。

## 數值
- signed 訊號一律明確寫 `signed`。混合 signed/unsigned 運算前先手動 extend。
- 每個 datapath 訊號旁註記 Q-format：`logic signed [33:0] prod_s1; // Q2.32`
- 不依賴 Verilog 隱式寬度擴展；Verilator `WIDTH*` warning 一律修掉，不要關掉。
- Rounding / saturation 的位置與模式寫在 spec §6，RTL 與 golden model 必須一致。

## 合成相關
- `always_ff` 只放 non-blocking；`always_comb` 只放 blocking 且每條路徑都有賦值。
- 不寫 latch、不寫 `initial`（ROM 的 `$readmemh` 與 `por` 例外）。
- 乘法先用 `*` 讓 Yosys 推導 MULT18X18D；只有在 report 證明需要時才手動例化 primitive。
- 避免 SV interfaces / structs in ports / classes（Yosys 支援有限）。
- 不用 `parameter string`（Yosys 不支援）；字串參數寫成不帶型別的 `parameter NAME = "..."`。

## Lint 例外
- 只允許局部 `/* verilator lint_off X */ ... lint_on`，旁邊寫原因。stub 檔的 UNUSED 例外在實作時移除。
