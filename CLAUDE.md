# CLAUDE.md — FPGA Robotics Sensor Processing Accelerator

Target: ULX3S rev 3.1.x, Lattice ECP5 LFE5U-12F (CABGA381, 28 MULT18X18D, 32 DP16KD), 25 MHz on-board clock.
Toolchain: SystemVerilog (Yosys-synthesizable subset) · Verilator · cocotb 2.x · Yosys · nextpnr-ecp5 · Project Trellis · openFPGALoader.

This is a **learning project**. The engineer (Daniel) is training to be a digital design engineer.
Speed matters less than the engineer understanding every datapath. Read the rules below before touching `rtl/`.

---

## AI Collaboration Rules

### 1. Architecture Ownership
- The engineer defines the microarchitecture **before** RTL implementation.
  The source of truth is `docs/ip/<ip>/spec.md` and `docs/ip/<ip>/microarch.md`.
- If asked to implement an IP whose `spec.md` still has `TODO(engineer)` items in the Interface,
  Fixed-point, Latency/Throughput or Microarchitecture sections: **do not write the RTL.**
  Instead, ask the open questions, or review the engineer's draft and point out gaps.
- Never silently change an architectural decision (datapath, pipeline depth, FSM states, Q-format,
  handshake, latency). Every proposed change states its rationale and trade-offs and waits for approval.

### 2. RTL Development
- AI may generate, refactor and optimize SystemVerilog once the spec is approved.
- All RTL must be synthesizable by Yosys `read_verilog -sv` and lint-clean under `make lint`.
- Follow `docs/conventions.md` (naming, reset, valid/ready, signedness).
- No unnecessary abstraction. No vendor primitives unless the spec says so (Tier 3 items only).
- When generating RTL, explain the important `always_ff` / `always_comb` blocks, the FSM,
  and the cycle-by-cycle timing of valid/data through the pipeline.

### 3. Verification
- Every IP has an independent testbench in `tb/<category>/<ip>/`.
- Requirements and corner cases are written in `docs/ip/<ip>/spec.md` **before** implementation.
- Numerical IPs compare against the Python golden model in `models/psp_models/`.
  The golden model must not be derived from the RTL (no copy-pasting RTL logic into Python).
- Passing simulation alone does not establish correctness. Report what was **not** tested.

### 4. Hardware Analysis
- Every optimization claim is backed by `make synth` / `make pnr` output in `reports/`.
- Track LUT, FF, DSP (MULT18X18D), BRAM (DP16KD), critical path, Fmax, latency, throughput.
- Do not claim PPA improvements without measurements. Do not assume FPGA beats CPU.

### 5. Learning Requirement
- Prefer explaining design alternatives and trade-offs over just producing code.
- Before the engineer accepts generated RTL, they must be able to explain its datapath, control,
  timing and numerical behavior. When asked, quiz them (see `docs/ip/<ip>/review_questions.md`).
- Each finished IP gets an **AI-free reconstruction** (`docs/ip/<ip>/reconstruction_log.md`).
  Do not help with that step — not even hints — unless explicitly asked after the attempt.

### IP Tiers
| Tier | Policy | IPs |
|------|--------|-----|
| 1 | Engineer designs; AI may assist RTL after spec approval | uart_tx, sync_fifo, fir_filter, biquad_iir, rms_engine, derivative, contact_detector, sensor_acquisition |
| 2 | Engineer designs if time allows | spi_master, uart_rx, packet_formatter, event_scheduler |
| 3 | Use tools / primitives / libraries freely | PLL (ecppll), BRAM inference, DSP inference, FT231X, Python libs, ROS 2 |

Infrastructure (Makefile, scripts, cocotb runner, host tools, report parsing) is not part of the
learning goal — AI may write and change it freely.

---

## Repository Map
```
ips.toml                 Single source of truth: IP → top, sources, testbench, tier
rtl/<category>/*.sv      RTL (common, interface, memory, dsp, processing, top)
tb/<category>/<ip>/      cocotb tests (test_<ip>.py), run through tb/common/runner.py
tb/bfm/                  Bus-functional models of external parts (MAX11125 ADC) for cocotb
models/psp_models/       Python golden models (float reference + bit-exact fixed-point)
constraints/ulx3s.lpf    Pin constraints (verify against PCB schematic before use)
scripts/                 synth.py (Yosys+nextpnr+PPA), new_ip.py (scaffold), benchmark.py
reports/                 synthesis/, timing/, ppa_comparison.csv  (generated, committed)
host/python_monitor/     PC side: serial reader, packet decode, live plot
docs/                    architecture, conventions, verification plan, hardware setup, per-IP docs
ros2/                    Phase 3 placeholder
```

## Commands
```
make help                         list targets
make lint IP=fir_filter           verilator --lint-only -Wall
make sim  IP=fir_filter           run cocotb tests (WAVES=1 for FST dump)
make test                         run all testbenches + golden-model unit tests
make synth IP=fir_filter PARAMS="PARALLEL=4" TAG=par4    OOC synth + P&R, append PPA row
make bit                          full-chip bitstream (rtl/top/top_ulx3s.sv)
make prog                         program ULX3S SRAM via openFPGALoader
python scripts/new_ip.py <category> <name> --tier N    scaffold a new IP
```

## Conventions (summary — full version in docs/conventions.md)
- Clock `clk`, synchronous active-high reset `rst`. Inputs from board are synchronized in top only.
- Streaming interface: `s_valid/s_ready/s_data` in, `m_valid/m_ready/m_data` out (AXI-Stream-like, no tlast unless needed).
- Explicit `signed` on every signed signal. Fixed-point format documented as `Qm.n` next to the declaration.
- One module per file, file name == module name. `default_nettype none` at the top of every file.
