# sensor_acquisition — Microarchitecture

> 自己畫、自己寫。AI 可以 review，但不替你決定（CLAUDE.md §1）。

## Block Diagram
TODO(engineer): datapath + control（ASCII、Mermaid，或 docs/ip/sensor_acquisition/*.svg）

```
s_data ──> [ ? ] ──> [ ? ] ──> m_data
             ^
          control FSM
```

## Datapath
TODO(engineer): 每個 register / multiplier / adder 的寬度與功能。

## Control (FSM)
TODO(engineer): states、transitions、每個 state 的輸出。

## Pipeline
| Stage | 做什麼 | Register 寬度 |
|-------|--------|---------------|
| 0 | | |

## Alternatives Considered
| Option | Pros | Cons | 決定 |
|--------|------|------|------|
| A | | | |
| B | | | |

## Expected Resources (synthesis 前先預測，之後跟 report 比對)
| Resource | 預測 | 實際 | 差異原因 |
|----------|------|------|----------|
| LUT4 | | | |
| TRELLIS_FF | | | |
| MULT18X18D | | | |
| DP16KD | | | |
| Fmax | | | |
