# Hardware Setup — ULX3S rev 3.1.18

## Phase 1（不需焊接）
1. USB 線接 ULX3S 的 **US1**（FT231X，供電 + UART + JTAG 燒錄）。
2. `make bit && make prog`（燒到 SRAM，斷電消失；`make flash` 寫入 SPI flash）。
3. `python -m host.python_monitor.monitor --list` 找到 serial port（macOS：`/dev/cu.usbserial-*`）。
   線要接 **US1**（FT231X）；接 US2 時系統只看到「ULX3S FPGA (DFU)」，燒錄與 UART 都不通。
4. `python scripts/hw_test.py --port /dev/cu.usbserial-XXXX` → 5 組測試（ADC、測試圖樣、不同門檻）全部 PASS。
   結果寫到 `build/hw_test/summary.json`（2026-12-21 的結果存於 `reports/hw_test/`）。
5. 即時觀察：`python -m host.python_monitor.monitor --port ... --plot`（1 Mbaud，畫 IIR 輸出）。

LED：[2:0] 各通道接觸狀態、[3] overrun、[4] CHAN_ID 錯誤、[5] 測試圖樣來源、[6] sequencer 通道錯誤、[7] 1 Hz 心跳。

**AIN0–2 的 FPGA 腳位**：J2 GN14/GP14/GN15 同時接到 FPGA U17/U18/P16。未使用的 FPGA 腳位預設有弱下拉，
會把浮接的類比輸入拉到 0（2026-12-21 實測：三通道恆為 0）。LPF 已把這三腳宣告為 `PULLMODE=NONE` 的輸入。
驗證 ADC 有在轉換：暫時把 U18 改成 `PULLMODE=UP` → ch1 讀到 4082–4095（實測平均 4092.9），其他通道浮接。

## Phase 2（感測器）
> ⚠ 焊接前：對照 **PCB 3.1.18 原理圖** 確認 J1/J2 pin 1 位置與排針方向。ADC 通道是專用 GP/GN 腳位，不是任意 GPIO。

- 板載 MAX11125 的類比輸入與 J2 GP/GN14–17 共用。
- FSR 分壓：`3.3 V — FSR — node — 10 kΩ — GND`，node 接 ADC 輸入。
  - **（Claude 草稿，已核准）節點電壓**：V = 3.3 V × 10 kΩ / (10 kΩ + R_FSR)。ADC 範圍：原理圖 U8 的 REF+ 接 ADC3V3、REF− 接地，單極性 0–3.3 V → code = V / 3.3 × 4096。
    | 狀態 | R_FSR（典型 FSR 402，需以實物量測） | V | code |
    |------|------|---|------|
    | 無壓 | > 1 MΩ | < 33 mV | < 41 |
    | 輕觸 | ≈ 100 kΩ | 0.30 V | ≈ 372 |
    | 用力 | ≈ 2 kΩ | 2.75 V | ≈ 3413 |
    | 極限 | → 0 | → 3.3 V | 4095（不會超出範圍，最多飽和） |
  - **（Claude 草稿，已核准）anti-aliasing**：每個 node 對 GND 加 100 nF。源阻抗 10 kΩ ∥ R_FSR ≤ 10 kΩ → fc ≥ 159 Hz（低於 Nyquist 500 Hz，高於訊號頻寬 30 Hz），
    同時提供 ADC 取樣電容充電所需的電荷（MAX11125 是開關電容輸入）。高於 500 Hz 的干擾在 1 kHz 取樣下會折返，這顆電容是唯一的類比防線。
- 先接 **單一通道** 驗證，再擴到三通道。

## 採購清單
2×20 雙排公排針 ×2 · 杜邦線（母對母）· 830-point 麵包板 · 3× FSR · 10 kΩ 電阻 · 烙鐵 · 萬用表

## Pin 對照（constraints/ulx3s.lpf）
| Signal | Site | 備註 |
|--------|------|------|
| clk_25mhz | G2 | |
| led[7:0] | H3 E1 E2 D1 D2 C1 C2 B2 | |
| ftdi_rxd | L4 | FPGA → PC |
| ftdi_txd | M1 | PC → FPGA |
| adc_csn / sclk / mosi / miso | R17 / P17 / R16 / U16 | 板載 MAX11125 |
| wifi_gpio0 | L2 | 拉高，避免 ESP32 干擾 |
