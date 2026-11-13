# Toolchain Setup (macOS / Apple Silicon)

| Tool | 用途 | 安裝 |
|------|------|------|
| Verilator ≥ 5.036 | RTL simulation / lint（cocotb 2.x 需要） | `brew install verilator` |
| cocotb 2.x | Python testbench | `pip install -r requirements.txt` |
| Yosys | Synthesis | OSS CAD Suite（推薦） |
| nextpnr-ecp5 | Place & route | OSS CAD Suite |
| Project Trellis (`ecppack`) | Bitstream | OSS CAD Suite |
| openFPGALoader | 燒錄 | `brew install openfpgaloader` |
| GTKWave / Surfer | 看波形 | `brew install --cask gtkwave` |

## OSS CAD Suite（一次裝好 yosys + nextpnr + trellis）
已安裝：`~/opt/oss-cad-suite`（release 2026-11-03：Yosys 0.70+309、nextpnr-0.11.1-85）。
- **Makefile 會自動找到它**（`OSS_CAD ?= ~/opt/oss-cad-suite`，加在 PATH 最後面），`make synth / bit` 不需要改 shell 設定。
- 想在 terminal 直接用 `yosys`：在 `~/.zshrc` **最後**加 `export PATH="$PATH:$HOME/opt/oss-cad-suite/bin"`。
- 不要 `source .../environment`：OSS CAD Suite 自帶 Python 與 Verilator，會蓋掉 brew 的 Verilator 與你的 venv。
- 更新：從 https://github.com/YosysHQ/oss-cad-suite-build/releases 下載新的 `darwin-arm64` tgz，解壓覆蓋。

## Python 環境
```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
make test        # smoke test 與 golden model 測試應該通過，其餘 IP 因為是 stub 會被 skip
```

## 波形
`make sim IP=fir_filter WAVES=1` → `build/sim/fir_filter/<params>/dump.fst`，用 `gtkwave` 開啟。
