"""Toolchain smoke test: proves Verilator + cocotb + the runner work on this machine.

Checks only the Phase-0 top: after power-on reset the heartbeat starts at LED0 and every
external interface sits in its safe idle state.
"""
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles

from common.runner import run_ip


@cocotb.test()
async def idle_state_after_por(dut):
    cocotb.start_soon(Clock(dut.clk_25mhz, 40, unit="ns").start())
    dut.btn.value = 0
    dut.ftdi_txd.value = 1
    dut.adc_miso.value = 0
    await ClockCycles(dut.clk_25mhz, 300)  # por holds reset for 256 cycles

    assert int(dut.led.value) == 0b0000_0001
    assert int(dut.ftdi_rxd.value) == 1, "UART must idle high"
    assert int(dut.adc_csn.value) == 1, "ADC must be deselected"
    assert int(dut.wifi_gpio0.value) == 1, "ESP32 GPIO0 must be held high"


def test_top_ulx3s_smoke():
    run_ip("top_ulx3s", test_module="test_top_ulx3s")
