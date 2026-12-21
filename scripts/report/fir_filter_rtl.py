"""Run the RTL experiments of the fir_filter report (Verilator + cocotb) -> build/report/fir_filter/rtl_results.json.

Called by `make report IP=fir_filter` with the simulation Python (the one `make sim` uses).
"""
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = HERE.parents[1]
OUT = R / "build" / "report" / "fir_filter" / "rtl_results.json"
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.unlink(missing_ok=True)
os.environ["REPORT_OUT"] = str(OUT)
# cocotb's runner passes this process's sys.path to the simulator as PYTHONPATH
sys.path[:0] = [str(HERE), str(R / "tb/dsp/fir_filter"), str(R / "tb"), str(R / "models")]
from common.runner import run_ip  # noqa: E402

t0 = time.perf_counter()
run_ip("fir_filter", test_module="fir_filter_rtl_tests",
       parameters={"PARALLEL": 1, "COEF_FILE": f'"{R / "rtl/dsp/fir_coef.hex"}"'})
import json  # noqa: E402
missing = {"sweep", "impulse", "step", "large", "impulse_offset"} - (set(json.load(open(OUT))) if OUT.exists() else set())
if missing:
    sys.exit(f"RTL experiments incomplete, missing {sorted(missing)} (see cocotb output above)")
print(f"RTL experiments done in {time.perf_counter() - t0:.1f} s -> {OUT.relative_to(R)}")
