# biquad_iir — Microarchitecture

> 自己畫、自己寫。AI 可以 review，但不替你決定（CLAUDE.md §1）。

## Block Diagram

Each Biquad stage implements a second order filter using the difference equation:

```
   y[n] = b0 * x[n] + d1
   d1 = b1 * x[n] + a1 * y[n] + d2
   d2 = b2 * x[n] + a2 * y[n]
```

where d1 and d2 represent the two state values.

A Biquad filter using a transposed Direct Form II structure is shown below.

![alt text](IIR_filter_block_diagram_transposed.png)


## Datapath
TODO(engineer): 每個 register / multiplier / adder 的寬度與功能。


| Feature | Direct Form I (DF1) | Direct Form II (DF2) | Transposed DF2 (DF2t) |
|---|---|---|---|
| Delay Registers | 4 registers | 2 registers | 2 registers |
| Multiplier Count | 5 multipliers | 5 multipliers | 5 multipliers |
| Quantization Risk | Low (single accumulator) | High (prone to internal overflow) | Medium |
| Pipelining Ease | Harder | Harder | Easiest (delays split the adders) |
| Best Application | Fixed-point DSP / Audio | Memory-constrained systems | Floating-point DSP / FPGAs |

One note: register and multiplier counts here assume a second-order (biquad) section. For an Nth-order IIR, DF1 needs 2N delays and DF2/DF2t need N, with 2N+1 multipliers in all three forms.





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
