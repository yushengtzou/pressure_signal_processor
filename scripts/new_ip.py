#!/usr/bin/env python3
"""Scaffold a new IP (or fill in missing pieces of an existing one). Never overwrites files.

  python scripts/new_ip.py dsp moving_average --tier 1 --order 11 --acceptance "..."

Creates (if missing):
  rtl/<category>/<name>.sv                 tied-off stub with valid/ready ports
  tb/<category>/<name>/test_<name>.py      cocotb skeleton (skipped while status = "stub")
  docs/ip/<name>/*.md                      from docs/ip/_template
  ips.toml entry
"""
from __future__ import annotations

import argparse
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATEGORIES = ["common", "interface", "memory", "dsp", "processing"]

RTL = """\
// -----------------------------------------------------------------------------
// {name}
// Tier {tier} · Roadmap step {order} · see docs/ip/{name}/spec.md
//
// STATUS: STUB. Ports and parameters below are a DRAFT starting point, not a
// decision. The engineer finalises them in spec.md before any RTL is written.
// -----------------------------------------------------------------------------
`default_nettype none

/* verilator lint_off UNUSEDSIGNAL */
/* verilator lint_off UNUSEDPARAM */
module {name} #(
    parameter int DATA_W = 16
) (
    input  wire                     clk,
    input  wire                     rst,

    input  wire                     s_valid,
    output logic                    s_ready,
    input  wire signed [DATA_W-1:0] s_data,

    output logic                    m_valid,
    input  wire                     m_ready,
    output logic signed [DATA_W-1:0] m_data
);

    assign s_ready = 1'b0;
    assign m_valid = 1'b0;
    assign m_data  = '0;

endmodule
/* verilator lint_on UNUSEDPARAM */
/* verilator lint_on UNUSEDSIGNAL */

`default_nettype wire
"""

TB = '''\
"""cocotb tests for {name}.

Requirements and corner cases come from docs/ip/{name}/spec.md §8 (Verification Plan) —
write that table first, then one @cocotb.test per row.
"""
import cocotb
from cocotb.clock import Clock

from common.runner import run_ip, skip_if_stub
from common.stream import reset

IP = "{name}"
pytestmark = skip_if_stub(IP)


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())  # 25 MHz
{inputs_idle}    await reset(dut)


@cocotb.test()
async def v1_reset_state(dut):
    await setup(dut)
    # TODO(engineer): assert the post-reset value of every output (spec.md §8 V1)
    raise NotImplementedError("V1 not written yet")


# TODO(engineer): V2.. golden-model comparison, corner cases, backpressure.
# Golden model: from psp_models.<model> import ..._bitexact


def test_{name}_sim():
    run_ip(IP, test_module="test_{name}")
'''


def render(path: Path, text: str) -> None:
    if path.exists():
        print(f"  keep   {path.relative_to(ROOT)}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    print(f"  create {path.relative_to(ROOT)}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("category", choices=CATEGORIES)
    ap.add_argument("name")
    ap.add_argument("--tier", type=int, default=1)
    ap.add_argument("--order", type=int, default=99)
    ap.add_argument("--acceptance", default="TODO")
    ap.add_argument("--idle", default="s_valid=0,m_ready=1",
                    help="input=value pairs driven before reset in the tb skeleton")
    a = ap.parse_args()

    manifest_path = ROOT / "ips.toml"
    manifest = tomllib.loads(manifest_path.read_text())
    if a.name in manifest:
        e = manifest[a.name]
        a.tier, a.order, a.acceptance = e["tier"], e["order"], e["acceptance"]
    else:
        with open(manifest_path, "a") as f:
            f.write(
                f'\n[{a.name}]\ncategory = "{a.category}"\ntier = {a.tier}\norder = {a.order}\n'
                f'top = "{a.name}"\nsources = ["rtl/{a.category}/{a.name}.sv"]\n'
                f'status = "stub"\nacceptance = "{a.acceptance}"\n'
            )
        print(f"  append ips.toml [{a.name}]")

    fmt = dict(name=a.name, ip=a.name, tier=a.tier, order=a.order,
               acceptance=a.acceptance, category=a.category)
    idle = "".join(f"    dut.{k}.value = {v}\n" for k, v in
                   (kv.split("=") for kv in a.idle.split(",") if kv))

    render(ROOT / "rtl" / a.category / f"{a.name}.sv", RTL.format(**fmt))
    render(ROOT / "tb" / a.category / a.name / f"test_{a.name}.py", TB.format(**fmt, inputs_idle=idle))
    for t in sorted((ROOT / "docs" / "ip" / "_template").glob("*.md")):
        render(ROOT / "docs" / "ip" / a.name / t.name, t.read_text().replace("{", "{{").replace("}", "}}")
               .replace("{{ip}}", "{ip}").replace("{{tier}}", "{tier}").replace("{{order}}", "{order}")
               .replace("{{acceptance}}", "{acceptance}").replace("{{category}}", "{category}")
               .format(**fmt))


if __name__ == "__main__":
    main()
