#!/usr/bin/env python3
"""Live demo of the ULX3S pressure pipeline: waveforms, contact events and runtime control.

  make demo                                   (finds /dev/cu.usbserial-*, uses build/demo-venv)
  python scripts/demo.py --port /dev/cu.usbserial-XXXX [--source adc|pattern] [--window 3]
  python scripts/demo.py --port ... --save demo.png --seconds 4     (headless snapshot)

One row per channel, last --window seconds:
  grey = RAW (ADC or test pattern), orange = biquad IIR (low latency), blue = FIR (smooth, 26 ms delay)
  green band = CONTACT state, ▲ CONTACT_ON, ▼ CONTACT_OFF, ● PRESSURE_RISE, dashed = ON / OFF thresholds

Keys:  p  ADC ⇄ test pattern (with pipeline reset)      r  pipeline reset
       ↑/↓  ON threshold ±100     ←/→  OFF threshold ±100     [/]  RISE threshold ∓/±8
       d  debounce 1 → 3 → 8      q  quit
Every change is sent to the FPGA as a 5-byte command (docs/protocol.md).
"""
from __future__ import annotations

import argparse
import collections
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import serial  # noqa: E402

from host.python_monitor.packet import (CTRL_PIPE_RST, CTRL_SRC_PATTERN, F_CHID_ERR, F_OVERRUN,  # noqa: E402
                                        F_SRC_PAT, REG_CTRL, REG_DEBOUNCE, REG_OFF_TH, REG_ON_TH,
                                        REG_RISE_TH, PacketDecoder, Sample, encode_cmd)

FS = 1000
N_CH = 3


class Board:
    """Serial reader thread + command writer. Keeps the last `window` seconds per channel."""

    def __init__(self, port: str, window: float):
        self.ser = serial.Serial(port, 1_000_000, timeout=0.02)
        self.n = int(window * FS)
        self.lock = threading.Lock()
        self.ch = [{k: collections.deque(maxlen=self.n) for k in ("t", "raw", "iir", "fir", "dpdt", "contact")}
                   for _ in range(N_CH)]
        self.events = [collections.deque(maxlen=200) for _ in range(N_CH)]   # (t, kind, value)
        self.count = [0] * N_CH
        self.flags = 0
        self.dec = PacketDecoder()
        self.rate = 0.0
        self.cfg = dict(on=2400, off=1600, rise=64, deb=3, src=1)
        self._stop = False
        threading.Thread(target=self._reader, daemon=True).start()

    # ---- commands ---------------------------------------------------------------
    def send_cfg(self, reset: bool = False):
        c = self.cfg
        for reg, v in ((REG_ON_TH, c["on"]), (REG_OFF_TH, c["off"]), (REG_RISE_TH, c["rise"]),
                       (REG_DEBOUNCE, c["deb"])):
            self.ser.write(encode_cmd(reg, v))
        ctrl = (CTRL_SRC_PATTERN if c["src"] else 0) | (CTRL_PIPE_RST if reset else 0)
        self.ser.write(encode_cmd(REG_CTRL, ctrl))
        self.ser.flush()
        if reset:
            with self.lock:
                for d in self.ch:
                    for q in d.values():
                        q.clear()
                for e in self.events:
                    e.clear()
                self.count = [0] * N_CH

    # ---- reader -------------------------------------------------------------------
    def _reader(self):
        n_last, t_last = 0, time.time()
        while not self._stop:
            data = self.ser.read(4096)
            if not data:
                continue
            with self.lock:
                for s in self.dec.feed(data):
                    if not isinstance(s, Sample):
                        continue
                    c, k = s.channel, self.count[s.channel]
                    t = k / FS
                    d = self.ch[c]
                    d["t"].append(t)
                    d["raw"].append(s.raw)
                    d["iir"].append(s.iir)
                    d["fir"].append(s.fir)
                    d["dpdt"].append(s.dpdt)
                    d["contact"].append(s.flags & 1)
                    for bit, kind in ((1, "on"), (2, "off"), (4, "rise")):
                        if s.event & bit:
                            self.events[c].append((t, kind, s.iir))
                    self.count[c] += 1
                    self.flags = s.flags
            now = time.time()
            if now - t_last > 1:
                tot = self.dec.packets
                self.rate = (tot - n_last) / (now - t_last) / N_CH
                n_last, t_last = tot, now

    def close(self):
        self._stop = True
        time.sleep(0.05)
        self.ser.close()


def build_figure(plt):
    fig, axes = plt.subplots(N_CH, 1, figsize=(12, 8), sharex=False)
    fig.subplots_adjust(left=0.06, right=0.98, top=0.90, bottom=0.06, hspace=0.35)
    rows = []
    for c, ax in enumerate(axes):
        ax.set_ylim(-100, 4200)
        ax.set_ylabel(f"ch{c}  code")
        ax.grid(alpha=0.3)
        r = {
            "raw": ax.plot([], [], color="0.6", lw=0.8, label="RAW")[0],
            "fir": ax.plot([], [], color="tab:blue", lw=1.4, label="FIR (26 ms delay)")[0],
            "iir": ax.plot([], [], color="tab:orange", lw=1.4, label="IIR (low latency)")[0],
            "on_th": ax.axhline(0, color="tab:green", ls="--", lw=0.8),
            "off_th": ax.axhline(0, color="tab:red", ls="--", lw=0.8),
            "on": ax.plot([], [], "^", color="tab:green", ms=9, label="CONTACT_ON")[0],
            "off": ax.plot([], [], "v", color="tab:red", ms=9, label="CONTACT_OFF")[0],
            "rise": ax.plot([], [], "o", color="tab:purple", ms=5, label="PRESSURE_RISE")[0],
            "band": None, "ax": ax,
        }
        rows.append(r)
    axes[0].legend(loc="upper left", ncol=6, fontsize=8, framealpha=0.9)
    axes[-1].set_xlabel("time since pipeline reset (s)")
    title = fig.suptitle("", fontsize=10, family="monospace")
    return fig, rows, title


def update(board: Board, rows, title, window: float):
    with board.lock:
        snap = [{k: list(v) for k, v in d.items()} for d in board.ch]
        evs = [list(e) for e in board.events]
        flags, rate, errs = board.flags, board.rate, board.dec.errors
    cfg = board.cfg
    for c, r in enumerate(rows):
        d = snap[c]
        t = d["t"]
        for k in ("raw", "fir", "iir"):
            r[k].set_data(t, d[k])
        r["on_th"].set_ydata([cfg["on"]] * 2)
        r["off_th"].set_ydata([cfg["off"]] * 2)
        for kind in ("on", "off", "rise"):
            pts = [(et, v) for et, k, v in evs[c] if k == kind and (not t or et >= t[0])]
            r[kind].set_data([p[0] for p in pts], [p[1] for p in pts])
        if r["band"] is not None:
            r["band"].remove()
        r["band"] = r["ax"].fill_between(t, 0, 4095, where=[bool(x) for x in d["contact"]],
                                         color="tab:green", alpha=0.12, step="post", lw=0)
        if t:
            right = max(t[-1], window)
            r["ax"].set_xlim(right - window, right)
    src = "TEST PATTERN" if flags & F_SRC_PAT else "ADC (AIN0-2)"
    warn = ("  OVERRUN" if flags & F_OVERRUN else "") + ("  CHAN_ID ERR" if flags & F_CHID_ERR else "")
    title.set_text(
        f"source: {src}   ON {cfg['on']}  OFF {cfg['off']}  RISE {cfg['rise']}  debounce {cfg['deb']}   "
        f"{rate:6.0f} Hz/ch  CRC err {errs}{warn}\n"
        "p: ADC/pattern  r: reset  ↑↓ ON  ←→ OFF  [ ] RISE  d: debounce  q: quit")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", required=True)
    ap.add_argument("--source", choices=["adc", "pattern"], default="pattern")
    ap.add_argument("--window", type=float, default=3.0, help="seconds shown")
    ap.add_argument("--save", help="headless: capture --seconds, save a PNG, exit")
    ap.add_argument("--seconds", type=float, default=4.0)
    a = ap.parse_args()

    import matplotlib
    if a.save:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    for k in [k for k in plt.rcParams if k.startswith("keymap.")]:
        plt.rcParams[k] = []                         # free p, r, arrows, [ ], d for our controls

    board = Board(a.port, a.window)
    board.cfg["src"] = int(a.source == "pattern")
    board.send_cfg(reset=True)
    fig, rows, title = build_figure(plt)

    if a.save:
        time.sleep(a.seconds)
        update(board, rows, title, a.window)
        fig.savefig(a.save, dpi=110)
        board.close()
        print(f"saved {a.save}: {board.dec.packets} packets, CRC errors {board.dec.errors}")
        return 0

    def on_key(ev):
        c = board.cfg
        reset = False
        if ev.key == "p":
            c["src"] ^= 1
            reset = True
        elif ev.key == "r":
            reset = True
        elif ev.key == "up":
            c["on"] = min(4095, c["on"] + 100)
        elif ev.key == "down":
            c["on"] = max(c["off"] + 100, c["on"] - 100)
        elif ev.key == "right":
            c["off"] = min(c["on"] - 100, c["off"] + 100)
        elif ev.key == "left":
            c["off"] = max(0, c["off"] - 100)
        elif ev.key == "]":
            c["rise"] = min(4095, c["rise"] + 8)
        elif ev.key == "[":
            c["rise"] = max(0, c["rise"] - 8)
        elif ev.key == "d":
            c["deb"] = {1: 3, 3: 8}.get(c["deb"], 1)
        elif ev.key == "q":
            plt.close(fig)
            return
        else:
            return
        board.send_cfg(reset=reset)

    fig.canvas.mpl_connect("key_press_event", on_key)
    timer = fig.canvas.new_timer(interval=80)
    timer.add_callback(lambda: (update(board, rows, title, a.window), fig.canvas.draw_idle()))
    timer.start()
    plt.show()
    board.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
