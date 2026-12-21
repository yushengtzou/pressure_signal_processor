#!/usr/bin/env python3
"""On-board verification of the whole pipeline (docs/architecture.md D7).

  python scripts/hw_test.py --port /dev/cu.usbserial-XXXX [--seconds 3]

For each run: send CTRL (source + pipeline reset), capture packets, then check
  - CRC / framing (host/python_monitor/packet.py), per-channel SEQ continuity, ≈ 1 kHz per channel
  - FLAGS: no OVERRUN, no CHID_ERR, SRC_PAT as requested
  - IIR, FIR, RMS, DPDT, contact events: equal to psp_models.pipeline fed with the packets' RAW
  - pattern runs: RAW equals the dsp_sequencer spec §6 pattern
Exit code 0 only if every run passes. A JSON summary is written to build/hw_test/summary.json.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "models")]

import serial  # noqa: E402

from host.python_monitor.packet import (CTRL_PIPE_RST, CTRL_SRC_PATTERN, F_CHID_ERR, F_OVERRUN,  # noqa: E402
                                        F_SRC_PAT, REG_CTRL, REG_DEBOUNCE, REG_OFF_TH, REG_ON_TH,
                                        REG_RISE_TH, PacketDecoder, Sample, encode_cmd)
from psp_models.contact import Cfg  # noqa: E402
from psp_models.pipeline import Pattern, expected_records  # noqa: E402

BAUD = 1_000_000


def capture(ser, cfg: Cfg, src: int, seconds: float):
    for reg, val in ((REG_ON_TH, cfg.on_th), (REG_OFF_TH, cfg.off_th),
                     (REG_RISE_TH, cfg.rise_th), (REG_DEBOUNCE, cfg.debounce)):
        ser.write(encode_cmd(reg, val))
    ser.flush()
    time.sleep(0.05)
    ser.reset_input_buffer()
    ser.write(encode_cmd(REG_CTRL, (CTRL_SRC_PATTERN if src else 0) | CTRL_PIPE_RST))
    ser.flush()
    data = bytearray()
    t_end = time.time() + seconds
    while time.time() < t_end:
        data += ser.read(65536)
    dec = PacketDecoder()
    samples = [s for s in dec.feed(bytes(data)) if isinstance(s, Sample)]
    return bytes(data), samples, dec


def post_reset(samples, src):
    """Per channel: packets from our pipeline reset onwards.

    The serial driver may still hold earlier packets, which also contain SEQ = 0 every 256 ms.
    A reset is the last place where SEQ jumps to 0 without coming from 255.
    """
    per = defaultdict(list)
    for s in samples:
        per[s.channel].append(s)
    out = {}
    for c, ss in per.items():
        starts = [i for i, s in enumerate(ss)
                  if s.seq == 0 and (i == 0 or ss[i - 1].seq != 255)
                  and bool(s.flags & F_SRC_PAT) == bool(src)]
        out[c] = ss[starts[-1]:] if starts else []
    return out


def check(samples, cfg: Cfg, src: int, seconds: float, raw_bytes: int, dec_errors: int):
    res = {"src": "pattern" if src else "adc", "cfg": vars(cfg), "bytes": raw_bytes,
           "packets": len(samples), "crc_errors": dec_errors, "fail": []}
    per = post_reset(samples, src)
    if set(per) != {0, 1, 2}:
        res["fail"].append(f"channels seen: {sorted(per)}")
        return res
    exp = expected_records({c: [s.raw for s in ss] for c, ss in per.items()}, cfg)
    pat = Pattern()
    n = min(len(ss) for ss in per.values())
    if src:   # interleave like the hardware does: ch0, ch1, ch2 per tick
        want_raw = {c: [] for c in range(3)}
        for _ in range(n):
            for c in range(3):
                want_raw[c].append(pat.next(c))
    mism = defaultdict(int)
    events = defaultdict(int)
    for c, ss in per.items():
        res[f"ch{c}_packets"] = len(ss)
        if [s.seq for s in ss] != [k & 0xFF for k in range(len(ss))]:
            res["fail"].append(f"ch{c}: SEQ not contiguous")
        for k, (s, e) in enumerate(zip(ss, exp[c])):
            for name, got, want in (("iir", s.iir, e.iir), ("fir", s.fir, e.fir), ("rms", s.rms, e.rms),
                                    ("dpdt", s.dpdt, e.dpdt), ("event", s.event, e.event),
                                    ("contact", s.flags & 1, e.contact)):
                if got != want:
                    mism[name] += 1
            if s.flags & F_OVERRUN:
                mism["overrun_flag"] += 1
            if s.flags & F_CHID_ERR:
                mism["chid_err_flag"] += 1
            if src and k < n and s.raw != want_raw[c][k]:
                mism["pattern_raw"] += 1
            for bit, name in ((1, "on"), (2, "off"), (4, "rise")):
                if s.event & bit:
                    events[f"ch{c}_{name}"] += 1
        raws = [s.raw for s in ss]
        res[f"ch{c}_raw"] = {"min": min(raws), "max": max(raws), "mean": round(statistics.mean(raws), 1),
                             "stdev": round(statistics.pstdev(raws), 2)}
    # rate from the post-reset span only (the capture may begin with older buffered packets)
    rate = len(per[0]) / seconds
    res["rate_per_ch_hz"] = round(rate, 1)
    if not 0.9 * 1000 < rate <= 1000 * 1.01:
        res["fail"].append(f"rate {rate:.0f} Hz per channel")
    res["mismatches"] = dict(mism)
    res["events"] = dict(events)
    if mism:
        res["fail"].append(f"mismatches {dict(mism)}")
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", required=True)
    ap.add_argument("--seconds", type=float, default=3.0)
    a = ap.parse_args()
    runs = [(Cfg(), 0), (Cfg(), 1), (Cfg(on_th=2000, off_th=1200, rise_th=20, debounce=1), 1),
            (Cfg(debounce=8), 1), (Cfg(), 0)]
    results = []
    with serial.Serial(a.port, BAUD, timeout=0.05) as ser:
        for cfg, src in runs:
            raw, samples, dec = capture(ser, cfg, src, a.seconds)
            r = check(samples, cfg, src, a.seconds, len(raw), dec.errors)
            results.append(r)
            print(f"[{'PASS' if not r['fail'] else 'FAIL'}] src={r['src']:7} cfg={r['cfg']} packets={r['packets']} "
                  f"rate={r.get('rate_per_ch_hz')} Hz/ch crc_err={r['crc_errors']} events={r.get('events')}")
            for c in range(3):
                if f"ch{c}_raw" in r:
                    print(f"        ch{c} raw {r[f'ch{c}_raw']}")
            for f in r["fail"]:
                print("        FAIL:", f)
    out = ROOT / "build" / "hw_test"
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(json.dumps(results, indent=2))
    ok = all(not r["fail"] for r in results)
    print("ALL PASS" if ok else "SOME RUNS FAILED", f"→ {out / 'summary.json'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
