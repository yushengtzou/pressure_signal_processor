# ros2/ — Phase 3 placeholder

計畫內容：
- `psp_interfaces/`：message 定義（`TactileSample.msg`、`ContactEvent.msg`）
- `psp_bridge/`：serial → ROS 2 node，重用 `host/python_monitor/packet.py`
- timestamp sync（FPGA sample counter ↔ ROS time）、rosbag record / replay

開始前先向部門確認：既有 ROS 2 messages、observation schema、controller 架構（見計畫簡報「下一步」）。
