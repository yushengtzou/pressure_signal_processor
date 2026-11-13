"""cocotb tests for uart_tx.

Requirements and corner cases come from docs/ip/uart_tx/spec.md §8 (Verification Plan) —
write that table first, then one @cocotb.test per row.
"""
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, FallingEdge, ReadOnly, ClockCycles
from common.runner import run_ip, skip_if_stub

IP = "uart_tx"
pytestmark = skip_if_stub(IP)

CLKS_PER_BIT = 25_000_000 // 115_200   # 217，和 RTL 用同一條公式

async def reset_dut(dut, cycles=5):
    Clock(dut.clk, 40, unit="ns").start()
    dut.rst.value = 1
    dut.s_valid.value = 0
    dut.s_data.value = 0
    for _ in range(cycles):
        await RisingEdge(dut.clk)
    dut.rst.value = 0
    await RisingEdge(dut.clk)

@cocotb.test()
async def v1_reset_state(dut):
    """V1: rst 期間 tx=1、s_ready=0；rst 放開後 s_ready=1（spec §5-6）"""
    Clock(dut.clk, 40, unit="ns").start()      # 25 MHz

    dut.rst.value = 1
    dut.s_valid.value = 0
    dut.s_data.value = 0

    # reset 期間每一拍都檢查
    for _ in range(5):
        await RisingEdge(dut.clk)
        await ReadOnly()
        assert dut.tx.value == 1, "reset 期間 tx 必須為 idle (1)"
        assert dut.s_ready.value == 0, "reset 期間 s_ready 必須為 0"

    # 放開 reset
    await RisingEdge(dut.clk)
    dut.rst.value = 0

    await RisingEdge(dut.clk)
    await ReadOnly()
    assert dut.s_ready.value == 1, "reset 放開後 s_ready 應為 1"
    assert dut.tx.value == 1, "reset 放開後 tx 應維持 idle"


# TODO(engineer): V2.. golden-model comparison, corner cases, backpressure.
# Golden model: from psp_models.<model> import ..._bitexact
async def send_byte(dut, value):
    await RisingEdge(dut.clk)
    dut.s_data.value = value
    dut.s_valid.value = 1
    while True:
        await ReadOnly()
        ready = (dut.s_ready.value == 1)
        await RisingEdge(dut.clk)        # ready 為 1 的話，這個邊緣完成交接
        if ready:
            break
    dut.s_valid.value = 0

async def uart_receive(dut):
    await FallingEdge(dut.tx)                        # start bit 開始
    await ClockCycles(dut.clk, CLKS_PER_BIT // 2)    # 走到 start bit 正中間
    assert dut.tx.value == 0, "start bit 應為 0"

    value = 0
    for i in range(8):
        await ClockCycles(dut.clk, CLKS_PER_BIT)     # 下一個 bit 的正中間
        value |= int(dut.tx.value) << i              # LSB 先送
    await ClockCycles(dut.clk, CLKS_PER_BIT)
    assert dut.tx.value == 1, "stop bit 應為 1"
    return value

@cocotb.test()
async def v2_single_byte(dut):
    """V2: 送 0x41，接收模型解回來應完全一致"""
    await reset_dut(dut)
    rx = cocotb.start_soon(uart_receive(dut))   # 接收器先開始等
    await send_byte(dut, 0x55)
    got = await rx
    assert got == 0x55, f"預期 0x55，收到 {got:#04x}"

@cocotb.test()
async def v3_corner_bytes(dut):
    """V3: 0x00、0xFF、0x55、0xAA 皆能正確收發；確認 LSB 先送"""
    await reset_dut(dut)
    for value in [0x00, 0xFF, 0x55, 0xAA]:
        rx = cocotb.start_soon(uart_receive(dut))
        await send_byte(dut, value)
        got = await rx
        assert got == value, f"預期 {value:#04x}，收到 {got:#04x}"

import random

async def uart_monitor(dut, out, n):
    """背景持續接收 n 個 byte"""
    for _ in range(n):
        out.append(await uart_receive(dut))

@cocotb.test()
async def v4_backpressure(dut):
    """V4: 上游在 s_ready=0 時拉起 s_valid 等待；不遺失、不重複（§5-2、§5-5）"""
    await reset_dut(dut)
    data = [random.randrange(256) for _ in range(20)]
    got = []
    mon = cocotb.start_soon(uart_monitor(dut, got, len(data)))

    for value in data:
        await send_byte(dut, value)          # 立刻送下一筆：會在 s_ready=0 時等待
        if random.random() < 0.3:
            await ClockCycles(dut.clk, random.randint(1, 500))   # 偶爾插入空檔

    await mon
    assert got == data, f"送出 {data}\n收到 {got}"

@cocotb.test()
async def v5_bit_timing(dut):
    """V5: 每個 bit 恰好持續 CLKS_PER_BIT cycles（R3、R4）"""
    await reset_dut(dut)
    cocotb.start_soon(send_byte(dut, 0x55))

    # 0x55 的 frame：tx 在每個 bit 邊界都會翻轉，共 10 次
    edges, cycle, prev = [], 0, 1
    while len(edges) < 10:
        await RisingEdge(dut.clk)
        cycle += 1
        await ReadOnly()
        cur = int(dut.tx.value)
        if cur != prev:
            edges.append(cycle)
            prev = cur

    widths = [b - a for a, b in zip(edges, edges[1:])]
    assert all(w == CLKS_PER_BIT for w in widths), f"bit 長度不符：{widths}"

@cocotb.test()
async def v6_latency(dut):
    """V6: 交接到 start bit ≤ 2 cycles（R2）"""
    await reset_dut(dut)
    await RisingEdge(dut.clk)
    dut.s_data.value = 0x41
    dut.s_valid.value = 1
    await ReadOnly()
    assert dut.s_ready.value == 1, "測試前提：uart_tx 應為 idle"

    await RisingEdge(dut.clk)        # 交接發生在這個邊緣
    dut.s_valid.value = 0
    cycles = 0
    while True:
        await ReadOnly()
        if dut.tx.value == 0:
            break
        await RisingEdge(dut.clk)
        cycles += 1
        assert cycles <= 10, "start bit 一直沒出現"

    assert cycles <= 2, f"latency = {cycles} cycles，超過 R2"

def test_uart_tx_sim():
    run_ip(IP, test_module="test_uart_tx")
