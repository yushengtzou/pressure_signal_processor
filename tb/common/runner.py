"""Shared cocotb runner: builds an IP from ips.toml with Verilator and runs its cocotb tests.

Each tb/<category>/<ip>/test_<ip>.py calls `run_ip()` from a plain pytest function, so
`pytest tb/dsp/fir_filter` both builds and simulates. Parameter sweeps are done with
pytest.mark.parametrize; each parameter set gets its own build directory.
"""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Mapping

from cocotb_tools.runner import get_runner

REPO_ROOT = Path(__file__).resolve().parents[2]
BUILD_ROOT = REPO_ROOT / "build" / "sim"


def load_manifest() -> dict:
    with open(REPO_ROOT / "ips.toml", "rb") as f:
        return tomllib.load(f)


def ip_sources(ip: str) -> list[Path]:
    entry = load_manifest()[ip]
    return [REPO_ROOT / s for s in entry["sources"]]


def run_ip(
    ip: str,
    test_module: str,
    parameters: Mapping[str, int | str] | None = None,
    extra_sources: list[Path] | None = None,
    toplevel: str | None = None,
    testcase: str | None = None,
) -> None:
    """Build `ip` with Verilator and run cocotb tests in `test_module`.

    WAVES=1 in the environment enables waveform dump (open with gtkwave).
    """
    entry = load_manifest()[ip]
    top = toplevel or entry["top"]
    params = dict(parameters or {})
    tag = "_".join(f"{k}{v}" for k, v in sorted(params.items())) or "default"
    build_dir = BUILD_ROOT / ip / tag
    waves = os.environ.get("WAVES", "0") == "1"

    sources = ip_sources(ip) + list(extra_sources or [])

    runner = get_runner("verilator")
    runner.build(
        sources=sources,
        hdl_toplevel=top,
        parameters=params,
        build_dir=build_dir,
        build_args=["-Wall", "-Wno-fatal", "--trace-fst", "--trace-structs"],
        waves=waves,
        always=True,
    )
    runner.test(
        hdl_toplevel=top,
        test_module=test_module,
        build_dir=build_dir,
        test_dir=build_dir,
        waves=waves,
        testcase=testcase,
    )


def skip_if_stub(ip: str):
    """pytest mark: skip an IP's simulation while ips.toml still says status = "stub".

    Flip status to "rtl" in ips.toml when you start implementing — the tests then run (and fail
    until the design is right), which is the point.
    """
    import pytest

    status = load_manifest()[ip].get("status", "stub")
    return pytest.mark.skipif(status == "stub", reason=f"{ip} is still a stub (ips.toml status)")
