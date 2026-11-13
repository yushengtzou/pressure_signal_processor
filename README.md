# FPGA Robotics Sensor Processing Accelerator

在 ULX3S（Lattice ECP5-12F）上做多通道觸覺／力感測的即時處理：擷取、濾波、特徵擷取與接觸事件偵測。
核心 DSP IP 自己手刻；所有設計都要附上驗證結果與 PPA 數據。

## System Architecture

```mermaid
flowchart LR
    subgraph SENSOR["Sensor Front-end"]
        FSR["3× FSR<br/>10 kΩ divider"]
        ADC["MAX11125<br/>12-bit ADC (on-board)"]
        FSR -->|analog| ADC
    end

    subgraph FPGA["ULX3S · ECP5-12F · 25 MHz"]
        direction LR
        SPI["spi_master"]
        ACQ["sensor_acquisition<br/>multi-channel scheduler"]
        TICK(["sample_tick"])

        subgraph DSP["DSP pipeline (time-multiplexed per channel)"]
            direction LR
            LPF["biquad_iir / fir_filter<br/>low-pass"]
            RMS["rms_engine"]
            DER["derivative<br/>dP/dt"]
            LPF --> RMS
            LPF --> DER
        end

        DET["contact_detector<br/>FSM + hysteresis"]
        PKT["packet_formatter"]
        FIFO["sync_fifo"]
        TX["uart_tx"]
        RX["uart_rx<br/>runtime config"]

        TICK --> ACQ
        SPI <--> ACQ
        ACQ -->|chan, sample| LPF
        LPF -->|pressure| DET
        DER -->|dP/dt| DET
        LPF -->|filtered| PKT
        RMS -->|features| PKT
        DET -->|events| PKT
        PKT --> FIFO --> TX
        RX -.->|thresholds| DET
    end

    subgraph HOST["PC"]
        FTDI["FT231X<br/>USB-UART"]
        MON["python_monitor<br/>decode · plot · log"]
        ROS["ROS 2 node<br/>(Phase 3)"]
        FTDI --> MON
        FTDI -.-> ROS
    end

    ADC <-->|SPI| SPI
    TX -->|serial| FTDI
    FTDI -->|serial| RX
```

| Layer | 對應 | 本專案範圍 |
|-------|------|------------|
| AI Layer | VLA · motion planning · policy：接收 tactile features 與 event stream | Phase 4 實驗 |
| **Real-time sensor processing** | **FPGA：擷取、濾波、特徵擷取、接觸偵測** | **Phase 1–2 核心** |
| Physical Layer | tactile · force · IMU · encoders · motors | 以 3× FSR 模擬 |

實線 = 資料路徑、虛線 = 設定 / 後續階段。多通道共用策略、FIR 與 biquad 的關係等未定決策見 [docs/architecture.md](docs/architecture.md)。

## Quick start
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt          # cocotb, numpy, scipy, pyserial, matplotlib
make ips                                 # IP 清單與狀態
make test                                # smoke test + golden model（stub IP 會被 skip）
make lint-all
# 安裝 OSS CAD Suite 之後（docs/toolchain.md）：
make bit && make prog                    # Phase 0：LED 跑馬燈，證明 toolchain 能用
```

## 開發一個 IP
```bash
$EDITOR docs/ip/uart_tx/spec.md docs/ip/uart_tx/microarch.md    # 1. 自己寫 spec 與 microarchitecture
# 2. 在 ips.toml 把 status 從 "stub" 改成 "rtl" → testbench 不再被 skip
make lint IP=uart_tx                                             # 3. RTL
make sim  IP=uart_tx WAVES=1                                     # 4. 驗證
make synth IP=uart_tx                                            # 5. PPA → reports/
```
完整流程與 AI 協作規則：[docs/dev_workflow.md](docs/dev_workflow.md)、[CLAUDE.md](CLAUDE.md)。

## Layout
| Path | 內容 |
|------|------|
| `ips.toml` | IP manifest（source、tier、順序、驗收條件、狀態）— lint / sim / synth 都讀它 |
| `rtl/` | `common/` `interface/` `memory/` `dsp/` `processing/` `top/` |
| `tb/` | cocotb tests（`common/` runner 與 stream driver、`bfm/` MAX11125 model、`smoke/`、per-IP） |
| `models/psp_models/` | golden model：`*_float` 理想參考、`*_bitexact` 定點硬體模型、`coeffs.py` 濾波器係數 |
| `constraints/ulx3s.lpf` | pin constraints |
| `scripts/` | `synth.py`（OOC synth + P&R + PPA CSV）、`new_ip.py`（scaffold）、`benchmark.py`（CPU baseline） |
| `reports/` | 合成 / timing report、`ppa_comparison.csv` |
| `host/python_monitor/` | serial monitor、封包解碼、即時圖表、資料記錄 |
| `docs/` | architecture、conventions、verification plan、hardware setup、toolchain、protocol、per-IP 文件 |
| `ros2/` | Phase 3 |

## Deliverables
1. RTL — SystemVerilog：ADC、DSP、feature、UART
2. Verification — cocotb + MAX11125 BFM + Python golden model
3. PPA report — 三種 FIR 架構（`make fir-sweep`）：LUT / FF / DSP / BRAM / Fmax / latency / throughput
4. FPGA prototype — 在 ULX3S 實機上執行
5. Sensor demo — 3× FSR 濾波、接觸偵測、特徵擷取
6. PC monitor — 即時顯示與資料記錄
