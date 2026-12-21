"""cocotb tests for uart_rx — docs/ip/uart_rx/spec.md §8 (V1–V7). 1 Mbaud, 25 MHz."""
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge, Timer

from common.runner import run_ip, skip_if_stub
from common.stream import reset
from common.uart import uart_send

IP = "uart_rx"
pytestmark = skip_if_stub(IP)
BIT_NS = 1000.0


class Rx:
    def __init__(self, dut):
        self.dut, self.data, self.ferr = dut, [], 0

    async def run(self):
        while True:
            await RisingEdge(self.dut.clk)
            if int(self.dut.m_valid.value):
                self.data.append(int(self.dut.m_data.value))
            if int(self.dut.frame_err.value):
                self.ferr += 1


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())
    dut.rx.value = 1
    await reset(dut)
    rx = Rx(dut)
    cocotb.start_soon(rx.run())
    return rx


@cocotb.test()
async def v1_reset_no_output(dut):
    rx = await setup(dut)
    await ClockCycles(dut.clk, 500)
    assert rx.data == [] and rx.ferr == 0


@cocotb.test()
async def v2_all_bytes_and_v7_back_to_back(dut):
    rx = await setup(dut)
    data = bytes(range(256))
    await uart_send(dut.rx, data, BIT_NS)
    await Timer(3000, unit="ns")
    assert bytes(rx.data) == data and rx.ferr == 0


@cocotb.test()
async def v3_baud_error(dut):
    rx = await setup(dut)
    data = bytes([0x00, 0xFF, 0x55, 0xAA, 0x5A, 0xA5, 0x01, 0x80] * 4)
    for err in (-0.02, 0.02, -0.03, 0.03):
        rx.data.clear()
        await uart_send(dut.rx, data, BIT_NS * (1 + err))
        await Timer(3000, unit="ns")
        dut._log.info(f"baud error {err:+.0%}: {'OK' if bytes(rx.data) == data else 'FAIL'}")
        assert bytes(rx.data) == data, f"baud error {err:+.0%}"


@cocotb.test()
async def v4_framing_error(dut):
    rx = await setup(dut)
    await uart_send(dut.rx, b"\x3C", BIT_NS, bad_stop=True)
    await Timer(2000, unit="ns")
    assert rx.ferr == 1 and rx.data == []
    await uart_send(dut.rx, b"\xC3", BIT_NS)
    await Timer(2000, unit="ns")
    assert rx.data == [0xC3]


@cocotb.test()
async def v5_start_glitch(dut):
    rx = await setup(dut)
    dut.rx.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rx.value = 1
    await Timer(20000, unit="ns")
    assert rx.data == [] and rx.ferr == 0


@cocotb.test()
async def v6_single_sample_glitch(dut):
    rx = await setup(dut)

    async def glitch():
        # 0x00: data bits low; flip the line for one clock at the centre of bit 3
        await Timer(BIT_NS * 4.5 - 20, unit="ns")
        dut.rx.value = 1
        await Timer(40, unit="ns")
        dut.rx.value = 0
    cocotb.start_soon(glitch())
    await uart_send(dut.rx, b"\x00", BIT_NS)
    await Timer(2000, unit="ns")
    assert rx.data == [0x00]


def test_uart_rx_sim():
    run_ip(IP, test_module="test_uart_rx")
