"""cocotb tests for contact_detector.

Requirements and corner cases come from docs/ip/contact_detector/spec.md §8 (Verification Plan) —
write that table first, then one @cocotb.test per row.
"""
import cocotb
from cocotb.clock import Clock

from common.runner import run_ip, skip_if_stub
from common.stream import reset

IP = "contact_detector"
pytestmark = skip_if_stub(IP)


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())  # 25 MHz
    dut.s_valid.value = 0
    dut.m_ready.value = 1
    await reset(dut)


@cocotb.test()
async def v1_reset_state(dut):
    await setup(dut)
    # TODO(engineer): assert the post-reset value of every output (spec.md §8 V1)
    raise NotImplementedError("V1 not written yet")


# TODO(engineer): V2.. golden-model comparison, corner cases, backpressure.
# Golden model: from psp_models.<model> import ..._bitexact


def test_contact_detector_sim():
    run_ip(IP, test_module="test_contact_detector")
