# Hardware Setup — ULX3S rev 3.1.18

## Phase 1（不需焊接）
1. USB 線接 ULX3S 的 **US1**（FT231X，供電 + UART + JTAG 燒錄）。
2. `make bit && make prog` → LED 應該每 1/8 秒跑馬燈一格。這證明 toolchain、clock pin、LED pin 都對。
3. `python -m host.python_monitor.monitor --list` 找到 serial port（macOS：`/dev/cu.usbserial-*`）。

## Phase 2（感測器）
> ⚠ 焊接前：對照 **PCB 3.1.18 原理圖** 確認 J1/J2 pin 1 位置與排針方向。ADC 通道是專用 GP/GN 腳位，不是任意 GPIO。

- 板載 MAX11125 的類比輸入與 J2 GP/GN14–17 共用。
- FSR 分壓：`3.3 V — FSR — node — 10 kΩ — GND`，node 接 ADC 輸入。
  - TODO(engineer)：計算 FSR 無壓 / 滿壓時的 node 電壓，確認在 ADC 輸入範圍內（看 MAX11125 datasheet 的 REF 與輸入範圍）。
  - TODO(engineer)：是否需要類比 anti-aliasing RC？截止頻率依 sample rate 決定（Nyquist）。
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
