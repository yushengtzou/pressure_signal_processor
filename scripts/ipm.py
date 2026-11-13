#!/usr/bin/env python3
"""Tiny ips.toml query helper used by the Makefile.

  ipm.py sources <ip>     space-separated source paths
  ipm.py top <ip>         top module name
  ipm.py tbdir <ip>       testbench directory
  ipm.py list             table of all IPs (order, tier, status)
"""
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    m = tomllib.loads((ROOT / "ips.toml").read_text())
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    cmd = sys.argv[1]
    if cmd == "list":
        print(f"{'order':>5}  {'tier':>4}  {'ip':<20} {'status':<11} acceptance")
        for name, e in sorted(m.items(), key=lambda kv: (kv[1]["order"], kv[0])):
            print(f"{e['order']:>5}  {e['tier']:>4}  {name:<20} {e['status']:<11} {e['acceptance']}")
        return 0
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    ip = sys.argv[2]
    if ip not in m:
        print(f"unknown IP '{ip}'. Known: {', '.join(m)}", file=sys.stderr)
        return 2
    e = m[ip]
    if cmd == "sources":
        print(" ".join(e["sources"]))
    elif cmd == "top":
        print(e["top"])
    elif cmd == "tbdir":
        print(f"tb/{e['category']}/{ip}")
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
