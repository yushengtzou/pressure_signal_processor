# Integration tests

Roadmap step 9. 以 `tb/bfm/max11125_model.py` 驅動 ADC 端，從 `sensor_acquisition` 一路到 `uart_tx`，
在 PC 端用 `host/python_monitor/packet.py` 解碼 UART 波形，並與 golden model pipeline 比對。

做法：在 `ips.toml` 新增一個 `[pipeline_top]` entry（sources 列出所有子模組），再用 `run_ip("pipeline_top", ...)`。
