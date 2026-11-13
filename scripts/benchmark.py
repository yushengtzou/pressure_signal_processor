#!/usr/bin/env python3
"""CPU baseline for the CPU-vs-FPGA comparison (Demo 4).

Measures how long the host CPU takes to run the same processing as the FPGA pipeline on the
same data. Fair-comparison rules (docs/verification_plan.md §Benchmark):
  - same input data, same sample rate, same numeric precision where possible
  - report latency per sample (streaming) AND throughput (batch) separately — they are different claims
  - include the FPGA's UART transfer time when comparing end-to-end latency

  python scripts/benchmark.py --channels 80 --taps 32 --seconds 10
"""
from __future__ import annotations

import argparse
import platform
import time

import numpy as np
from scipy import signal


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--channels", type=int, default=80)   # 5 fingers x 16 taxels
    ap.add_argument("--fs", type=float, default=1000.0)
    ap.add_argument("--taps", type=int, default=32)
    ap.add_argument("--seconds", type=float, default=10.0)
    a = ap.parse_args()

    n = int(a.fs * a.seconds)
    rng = np.random.default_rng(0)
    x = rng.integers(0, 4096, size=(a.channels, n)).astype(np.float64)
    h = signal.firwin(a.taps, 50, fs=a.fs)

    # Batch throughput
    t0 = time.perf_counter()
    signal.lfilter(h, [1.0], x, axis=1)
    t_batch = time.perf_counter() - t0

    # Streaming: one sample frame (all channels) at a time, as a real-time loop would
    zi = np.zeros((a.channels, a.taps - 1))
    frames = min(n, 2000)
    lat = np.empty(frames)
    for i in range(frames):
        t = time.perf_counter()
        _, zi = signal.lfilter(h, [1.0], x[:, i : i + 1], axis=1, zi=zi)
        lat[i] = time.perf_counter() - t

    print(f"host: {platform.processor() or platform.machine()}  python {platform.python_version()}")
    print(f"batch:  {a.channels * n / t_batch / 1e6:.2f} Msamples/s")
    print(f"stream: per-frame latency p50 {np.median(lat) * 1e6:.1f} us, p99 {np.percentile(lat, 99) * 1e6:.1f} us "
          f"(budget {1e6 / a.fs:.0f} us/frame)")


if __name__ == "__main__":
    main()
