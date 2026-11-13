# contact_detector — Interface Specification

| | |
|---|---|
| Tier | 1 |
| Roadmap step | 6 |
| Status | spec draft |
| Owner | engineer |
| Acceptance | CONTACT_ON / CONTACT_OFF events match golden model on recorded & synthetic traces |

> 規則（CLAUDE.md §1）：以下標記 `TODO(engineer)` 的章節全部填完、自己確認過之前，AI 不寫 RTL。

## 1. Purpose
TODO(engineer): 這個 IP 在 pipeline 裡解決什麼問題？上游是誰、下游是誰？

## 2. Requirements
| ID | Requirement | 數值 / 依據 |
|----|-------------|-------------|
| R1 | Sample rate | TODO(engineer) |
| R2 | Latency budget | TODO(engineer) |
| R3 | Throughput (samples / clock) | TODO(engineer) |
| R4 | Numerical accuracy | TODO(engineer) |

## 3. Parameters
| Name | Default | Legal range | 說明 |
|------|---------|-------------|------|
| TODO(engineer) | | | |

## 4. Ports
| Port | Dir | Width | Signed | Q-format | 說明 |
|------|-----|-------|--------|----------|------|
| clk | in | 1 | | | |
| rst | in | 1 | | | sync, active high |
| TODO(engineer) | | | | | |

## 5. Handshake & Timing
TODO(engineer): valid/ready 規則、背壓（backpressure）行為、reset 後第一個輸出何時出現。
畫 cycle-by-cycle timing（WaveDrom 或 ASCII）：

```
clk      _/‾\_/‾\_/‾\_/‾\_/‾\_
s_valid  ___/‾‾‾\___________
m_valid  ___________/‾‾‾\___   latency = ? cycles
```

## 6. Fixed-point & Numerics
TODO(engineer): 每一級的 Qm.n、bit growth 推導、rounding 位置與模式、saturation vs wrap、overflow 是否可能。

## 7. Latency / Throughput
| Config | Latency (cycles) | Throughput (samples/cycle) | Max sample rate @ 25 MHz |
|--------|------------------|----------------------------|--------------------------|
| TODO(engineer) | | | |

## 8. Verification Plan
| ID | Test | Stimulus | Pass criterion | Covers |
|----|------|----------|----------------|--------|
| V1 | reset state | | | |
| V2 | golden-model compare, random | | bit-exact | R4 |
| V3 | corner: full-scale +/- | | | overflow |
| V4 | backpressure / bubbles | | no loss, no dup | handshake |
| TODO(engineer) | | | | |

**Not verified (known gaps):** TODO

## 9. Open Questions
- TODO
