"""Run the RTL experiments of the biquad_iir report (Verilator + cocotb) -> build/report/biquad_iir/rtl_results.json.

Called by `make report IP=biquad_iir` with the simulation Python (the one `make sim` uses).
"""
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = HERE.parents[1]
OUT = R / "build" / "report" / "biquad_iir" / "rtl_results.json"
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.unlink(missing_ok=True)
os.environ["REPORT_OUT"] = str(OUT)
# cocotb's runner passes this process's sys.path to the simulator as PYTHONPATH
sys.path[:0] = [str(HERE), str(R / "tb/dsp/biquad_iir"), str(R / "tb"), str(R / "models")]
from common.runner import run_ip  # noqa: E402

t0 = time.perf_counter()
run_ip("biquad_iir", test_module="biquad_iir_rtl_tests")
need = {"steps", "impulse_offset", "sweep", "fixed", "worst", "timing", "random"}
missing = need - (set(json.load(open(OUT))) if OUT.exists() else set())
if missing:
    sys.exit(f"RTL experiments incomplete, missing {sorted(missing)} (see cocotb output above)")
print(f"RTL experiments done in {time.perf_counter() - t0:.1f} s -> {OUT.relative_to(R)}")
