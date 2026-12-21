"""cocotb tests for cmd_decoder — docs/ip/cmd_decoder/spec.md §5 (V1–V7)."""
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ReadOnly, RisingEdge

from common.fields import REPO_ROOT  # noqa: F401  (sets sys.path)
from common.runner import run_ip, skip_if_stub
from common.stream import reset
from host.python_monitor.packet import encode_cmd

IP = "cmd_decoder"
pytestmark = skip_if_stub(IP)


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())
    dut.s_valid.value = 0
    dut.s_data.value = 0
    dut.s_frame_err.value = 0
    await reset(dut)


async def send(dut, data: bytes, ferr_at: int | None = None):
    pulses = 0
    for i, b in enumerate(data):
        dut.s_valid.value = 1
        dut.s_data.value = b
        dut.s_frame_err.value = int(i == ferr_at)
        await RisingEdge(dut.clk)
        pulses += int(dut.pipe_rst_req.value)
        dut.s_valid.value = 0
        dut.s_frame_err.value = 0
        for _ in range(3):
            await RisingEdge(dut.clk)
            pulses += int(dut.pipe_rst_req.value)
    return pulses


def regs(dut):
    return (int(dut.cfg_src.value), int(dut.cfg_on_th.value), int(dut.cfg_off_th.value),
            int(dut.cfg_rise_th.value), int(dut.cfg_debounce.value))


DEFAULT = (0, 2400, 1600, 64, 3)


@cocotb.test()
async def v1_reset_values(dut):
    await setup(dut)
    await ReadOnly()
    assert regs(dut) == DEFAULT


@cocotb.test()
async def v2_write_each_and_mask(dut):
    await setup(dut)
    await send(dut, encode_cmd(1, 0xF123) + encode_cmd(2, 0x0456) + encode_cmd(3, 0x0789)
               + encode_cmd(4, 0x00FA) + encode_cmd(0, 0x0001))
    assert regs(dut) == (1, 0x123, 0x456, 0x789, 0xA)
    assert int(dut.cmd_count.value) == 5


@cocotb.test()
async def v3_v4_bad_chk_and_addr(dut):
    await setup(dut)
    bad = bytearray(encode_cmd(1, 1000))
    bad[4] ^= 1
    await send(dut, bytes(bad) + encode_cmd(7, 5))
    assert regs(dut) == DEFAULT and int(dut.cmd_count.value) == 0


@cocotb.test()
async def v5_noise_before_command(dut):
    await setup(dut)
    await send(dut, b"\x00\x13\xA5\xFF" + encode_cmd(1, 3000))
    assert regs(dut)[1] == 3000


@cocotb.test()
async def v6_frame_error_midway(dut):
    await setup(dut)
    await send(dut, encode_cmd(2, 1234)[:3], ferr_at=2)
    await send(dut, encode_cmd(2, 999))
    assert regs(dut)[2] == 999 and int(dut.cmd_count.value) == 1


@cocotb.test()
async def v7_pipe_reset_pulse(dut):
    await setup(dut)
    await send(dut, encode_cmd(0, 1))
    pulses = await send(dut, encode_cmd(0, 3))          # SRC = 1 kept, PIPE_RST pulse
    assert pulses == 1 and regs(dut)[0] == 1


def test_cmd_decoder_sim():
    run_ip(IP, test_module="test_cmd_decoder")
