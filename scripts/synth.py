#!/usr/bin/env python3
"""Out-of-context synthesis + place & route of one IP, and PPA bookkeeping.

  python scripts/synth.py --ip fir_filter --param PARALLEL=4 --tag par4
  python scripts/synth.py --ip fir_filter --param PARALLEL=1 --no-pnr     # Yosys only

Outputs
  build/synth/<ip>/<tag>/            netlist, logs (not committed)
  reports/synthesis/<ip>_<tag>/      yosys_stat.txt, nextpnr_report.json, critical_path.txt
  reports/ppa_comparison.csv         one row appended per run

Latency / throughput columns are left blank: fill them from simulation
(they are architectural facts, not something P&R can tell you).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEVICE = ["--12k", "--package", "CABGA381"]
CSV_FIELDS = [
    "date", "ip", "tag", "params", "LUT4", "TRELLIS_FF", "CCU2C", "MULT18X18D", "DP16KD",
    "TRELLIS_DPR16X4", "slices_used", "slices_avail", "fmax_mhz", "target_mhz",
    "latency_cycles", "throughput_samples_per_cycle", "notes",
]


def run(cmd: list[str], log: Path, cwd: Path) -> None:
    print("+", " ".join(cmd))
    with open(log, "w") as f:
        p = subprocess.run(cmd, cwd=cwd, stdout=f, stderr=subprocess.STDOUT)
    if p.returncode != 0:
        print(log.read_text()[-3000:])
        sys.exit(f"command failed (see {log})")


def yosys_cells(stat_json: Path, top: str) -> dict[str, int]:
    d = json.loads(stat_json.read_text())
    if "design" in d and "num_cells_by_type" in d["design"]:
        return d["design"]["num_cells_by_type"]
    mods = d.get("modules", {})
    key = next((k for k in mods if k.strip("\\") == top), None)
    return mods[key]["num_cells_by_type"] if key else {}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ip", required=True)
    ap.add_argument("--param", action="append", default=[], help="NAME=VALUE (repeatable)")
    ap.add_argument("--tag", default=None)
    ap.add_argument("--freq", type=float, default=25.0, help="target clock MHz for P&R")
    ap.add_argument("--no-pnr", action="store_true")
    ap.add_argument("--notes", default="")
    a = ap.parse_args()

    for tool in ["yosys"] + ([] if a.no_pnr else ["nextpnr-ecp5"]):
        if shutil.which(tool) is None:
            sys.exit(f"{tool} not found — see docs/toolchain.md")

    manifest = tomllib.loads((ROOT / "ips.toml").read_text())
    if a.ip not in manifest:
        sys.exit(f"unknown IP {a.ip}")
    e = manifest[a.ip]
    top = e["top"]
    params = dict(p.split("=", 1) for p in a.param)
    tag = a.tag or ("_".join(f"{k}{v}" for k, v in sorted(params.items())) or "default")

    out = ROOT / "build" / "synth" / a.ip / tag
    rep = ROOT / "reports" / "synthesis" / f"{a.ip}_{tag}"
    out.mkdir(parents=True, exist_ok=True)
    rep.mkdir(parents=True, exist_ok=True)

    chparam = " ".join(
        f"-chparam {k} {v}" if re.fullmatch(r"-?\d+", v) else f'-chparam {k} "{v}"'
        for k, v in params.items()
    )
    srcs = " ".join(str(ROOT / s) for s in e["sources"])
    ys = out / "synth.ys"
    ys.write_text(
        f"read_verilog -sv {srcs}\n"
        f"hierarchy -check -top {top} {chparam}\n"
        f"synth_ecp5 -top {top} -json {out/'netlist.json'}\n"
        f"tee -o {rep/'yosys_stat.txt'} stat\n"
        f"tee -q -o {out/'stat.json'} stat -json\n"
    )
    # COEF_FILE etc. are resolved relative to the RTL directory of the IP
    rtl_dir = ROOT / Path(e["sources"][-1]).parent
    run(["yosys", "-q", "-l", str(out / "yosys.log"), "-s", str(ys)], out / "yosys.stdout", rtl_dir)
    cells = yosys_cells(out / "stat.json", top)

    fmax = slices_used = slices_avail = ""
    if not a.no_pnr:
        report = rep / "nextpnr_report.json"
        run(["nextpnr-ecp5", *DEVICE, "--json", str(out / "netlist.json"), "--out-of-context",
             "--freq", str(a.freq), "--report", str(report), "--log", str(out / "nextpnr.log")],
            out / "nextpnr.stdout", rtl_dir)
        r = json.loads(report.read_text())
        fm = r.get("fmax", {})
        if fm:
            fmax = f"{min(v['achieved'] for v in fm.values()):.2f}"
        sl = r.get("utilization", {}).get("TRELLIS_SLICE") or r.get("utilization", {}).get("TRELLIS_COMB", {})
        slices_used, slices_avail = sl.get("used", ""), sl.get("available", "")
        log = (out / "nextpnr.log").read_text()
        m = re.search(r"Info: Critical path report.*?(?=\nInfo: Max frequency|\Z)", log, re.S)
        (rep / "critical_path.txt").write_text(m.group(0) if m else "critical path section not found\n")

    row = {
        "date": dt.date.today().isoformat(), "ip": a.ip, "tag": tag,
        "params": ";".join(f"{k}={v}" for k, v in params.items()),
        "LUT4": cells.get("LUT4", 0), "TRELLIS_FF": cells.get("TRELLIS_FF", 0),
        "CCU2C": cells.get("CCU2C", 0), "MULT18X18D": cells.get("MULT18X18D", 0),
        "DP16KD": cells.get("DP16KD", 0), "TRELLIS_DPR16X4": cells.get("TRELLIS_DPR16X4", 0),
        "slices_used": slices_used, "slices_avail": slices_avail,
        "fmax_mhz": fmax, "target_mhz": a.freq,
        "latency_cycles": "", "throughput_samples_per_cycle": "", "notes": a.notes,
    }
    csv_path = ROOT / "reports" / "ppa_comparison.csv"
    new = not csv_path.exists() or csv_path.stat().st_size == 0
    with open(csv_path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        if new:
            w.writeheader()
        w.writerow(row)
    print(json.dumps(row, indent=2))


if __name__ == "__main__":
    main()
