#!/usr/bin/env python3
"""PC-side monitor for the ULX3S FT231X serial stream.

  python -m host.python_monitor.monitor --list
  python -m host.python_monitor.monitor --port /dev/cu.usbserial-XXXX --raw        # hex dump (UART TX bring-up)
  python -m host.python_monitor.monitor --port /dev/cu.usbserial-XXXX --plot       # live plot (needs packet.py)
  python -m host.python_monitor.monitor --port ... --log run1.csv                  # record for replay
"""
from __future__ import annotations

import argparse
import collections
import csv
import sys
import time

import serial
import serial.tools.list_ports

from .packet import Event, PacketDecoder, Sample


def raw_dump(ser: serial.Serial) -> None:
    n = 0
    t0 = time.time()
    while True:
        b = ser.read(64)
        if not b:
            continue
        n += len(b)
        print(b.hex(" "), f"   [{n / (time.time() - t0):.0f} B/s]")


def stream(ser: serial.Serial, log_path: str | None, plot: bool, n_ch: int, history: int) -> None:
    dec = PacketDecoder()
    buf = [collections.deque(maxlen=history) for _ in range(n_ch)]
    writer = None
    if log_path:
        f = open(log_path, "w", newline="")
        writer = csv.writer(f)
        writer.writerow(["t_host", "kind", "channel", "value"])

    if plot:
        import matplotlib.pyplot as plt
        plt.ion()
        fig, ax = plt.subplots()
        lines = [ax.plot([], [], label=f"ch{c}")[0] for c in range(n_ch)]
        ax.legend(loc="upper left")
        ax.set_xlabel("sample")
        ax.set_ylabel("value")

    last_draw = 0.0
    while True:
        for item in dec.feed(ser.read(256)):
            now = time.time()
            if isinstance(item, Sample):
                buf[item.channel].append(item.value)
                if writer:
                    writer.writerow([now, "sample", item.channel, item.value])
            elif isinstance(item, Event):
                print(f"{now:.3f} EVENT ch{item.channel} code={item.code}")
                if writer:
                    writer.writerow([now, "event", item.channel, item.code])
        if plot and time.time() - last_draw > 0.05:
            for c, ln in enumerate(lines):
                ln.set_data(range(len(buf[c])), list(buf[c]))
            ax.relim(); ax.autoscale_view()
            plt.pause(0.001)
            last_draw = time.time()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port")
    ap.add_argument("--baud", type=int, default=1_000_000)   # docs/protocol.md
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--raw", action="store_true")
    ap.add_argument("--plot", action="store_true")
    ap.add_argument("--log")
    ap.add_argument("--channels", type=int, default=3)
    ap.add_argument("--history", type=int, default=2000)
    a = ap.parse_args()

    if a.list or not a.port:
        for p in serial.tools.list_ports.comports():
            print(f"{p.device:30} {p.description}")
        return 0 if a.list else 1

    with serial.Serial(a.port, a.baud, timeout=0.05) as ser:
        if a.raw:
            raw_dump(ser)
        else:
            stream(ser, a.log, a.plot, a.channels, a.history)
    return 0


if __name__ == "__main__":
    sys.exit(main())
