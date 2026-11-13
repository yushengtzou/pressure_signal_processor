# FPGA → PC Packet Protocol

> Tier 2 設計題（packet_formatter）。TODO(engineer)：自己定義，然後 RTL 與 `host/python_monitor/packet.py` 同步實作。

要決定的事：
- Sync / framing：固定 header byte？COBS？如何在掉 byte 後重新同步？
- 封包類型：raw sample、filtered sample、feature（RMS / dP/dt）、event（CONTACT_ON / CONTACT_OFF / PRESSURE_RISE）
- 欄位：channel id、payload 寬度、timestamp（FPGA sample counter？）
- 完整性：checksum 還是 CRC-8？
- 頻寬預算：3 ch × 1 kHz × 每封包 N bytes × 10 bits/byte ≤ baud rate？

| Offset | Field | Width | 說明 |
|--------|-------|-------|------|
| 0 | TODO | | |
