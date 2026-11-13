"""cocotb tests for sync_fifo.

Requirements and corner cases come from docs/ip/sync_fifo/spec.md §8 (Verification Plan) —
write that table first, then one @cocotb.test per row.
"""
import cocotb
from cocotb.clock import Clock

from common.runner import run_ip, skip_if_stub
from common.stream import reset

IP = "sync_fifo"
DEPTH = 8   
pytestmark = skip_if_stub(IP)

import random
from cocotb.triggers import RisingEdge, ReadOnly

@cocotb.test()
async def v1_reset_state(dut):
    """V1: rst 期間 s_ready=0、m_valid=0；放開後下一拍 s_ready=1、m_valid=0（§5-7）"""
    Clock(dut.clk, 40, unit="ns").start()
    dut.rst.value = 1
    dut.s_valid.value = 0
    dut.s_data.value = 0
    dut.m_ready.value = 0

    for _ in range(5):
        await RisingEdge(dut.clk)
        await ReadOnly()
        assert dut.s_ready.value == 0, "reset 期間 s_ready 必須為 0"
        assert dut.m_valid.value == 0, "reset 期間 m_valid 必須為 0"

    await RisingEdge(dut.clk)
    dut.rst.value = 0
    await RisingEdge(dut.clk)
    await ReadOnly()
    assert dut.s_ready.value == 1, "reset 放開後 s_ready 應為 1"
    assert dut.m_valid.value == 0, "reset 放開後 FIFO 應為空"


# TODO(engineer): V2.. golden-model comparison, corner cases, backpressure.
# Golden model: from psp_models.<model> import ..._bitexact
async def reset_dut(dut, cycles=5):
    Clock(dut.clk, 40, unit="ns").start()
    dut.rst.value = 1
    dut.s_valid.value = 0
    dut.s_data.value = 0
    dut.m_ready.value = 0
    for _ in range(cycles):
        await RisingEdge(dut.clk)
    dut.rst.value = 0
    await RisingEdge(dut.clk)

async def writer(dut, data, gap_prob):
    """上游：依序送出 data，偶爾停頓；遵守 §5 的交接規則"""
    for v in data:
        while random.random() < gap_prob:          # 隨機空檔
            dut.s_valid.value = 0
            await RisingEdge(dut.clk)
        dut.s_data.value = v
        dut.s_valid.value = 1
        while True:                                # 等到被接受
            await ReadOnly()
            ok = (dut.s_ready.value == 1)
            await RisingEdge(dut.clk)
            if ok:
                break
    dut.s_valid.value = 0

async def reader(dut, n, ready_prob, got):
    """下游：隨機決定要不要收，收到的依序存進 got"""
    while len(got) < n:
        dut.m_ready.value = 1 if random.random() < ready_prob else 0
        await ReadOnly()
        if dut.m_valid.value == 1 and dut.m_ready.value == 1:
            got.append(int(dut.m_data.value))      # 這拍結束時被讀走
        await RisingEdge(dut.clk)
    dut.m_ready.value = 0

@cocotb.test()
async def v2_random_golden(dut):
    """V2: 隨機寫讀 500 筆，讀出順序與寫入完全一致（R4）"""
    await reset_dut(dut)
    data = [random.randrange(256) for _ in range(500)]
    got = []
    rd = cocotb.start_soon(reader(dut, len(data), 0.5, got))
    await writer(dut, data, 0.3)
    await rd
    assert got == data, f"第一個不符的位置：{next(i for i, (a, b) in enumerate(zip(got, data)) if a != b)}"

@cocotb.test()
async def v5_v6_full_then_empty(dut):
    """V5: 寫滿後 s_ready=0，第 DEPTH+1 筆被擋；V6: 讀空後 m_valid=0"""
    await reset_dut(dut)

    # 不讀取，連續寫入 DEPTH 筆
    for i in range(DEPTH):
        dut.s_data.value = i
        dut.s_valid.value = 1
        await ReadOnly()
        assert dut.s_ready.value == 1, f"第 {i} 筆時不應已滿"
        await RisingEdge(dut.clk)

    # 第 DEPTH+1 筆：應被擋住
    dut.s_data.value = 0xEE
    await ReadOnly()
    assert dut.s_ready.value == 0, "寫滿後 s_ready 應為 0"
    await RisingEdge(dut.clk)
    dut.s_valid.value = 0

    # 讀到空
    got = []
    dut.m_ready.value = 1
    while True:
        await ReadOnly()
        if dut.m_valid.value == 0:
            break
        got.append(int(dut.m_data.value))
        await RisingEdge(dut.clk)

    assert got == list(range(DEPTH)), f"讀出 {got}，0xEE 不應出現"

@cocotb.test()
async def v7_full_simultaneous(dut):
    """V7: 滿時同拍讀寫，只讀出、不寫入；下一拍才收（§5-4，時序圖二 cycle 10–12）"""
    await reset_dut(dut)

    # 寫滿：0..7
    for i in range(DEPTH):
        dut.s_data.value = i
        dut.s_valid.value = 1
        await RisingEdge(dut.clk)

    # 同一拍：上游要寫 0xEE，下游要讀
    dut.s_data.value = 0xEE
    dut.s_valid.value = 1
    dut.m_ready.value = 1
    await ReadOnly()
    assert dut.s_ready.value == 0, "滿時 s_ready 應為 0，即使同拍有讀出"
    assert int(dut.m_data.value) == 0, "出口應為最舊的 0"
    await RisingEdge(dut.clk)          # 這個邊緣：0 被讀走，0xEE 沒被收

    dut.m_ready.value = 0
    await ReadOnly()
    assert dut.s_ready.value == 1, "讀走一筆後，下一拍 s_ready 應回到 1"
    await RisingEdge(dut.clk)          # 這個邊緣：0xEE 寫入
    dut.s_valid.value = 0

    # 讀空，檢查順序
    got = []
    dut.m_ready.value = 1
    while True:
        await ReadOnly()
        if dut.m_valid.value == 0:
            break
        got.append(int(dut.m_data.value))
        await RisingEdge(dut.clk)

    assert got == list(range(1, DEPTH)) + [0xEE], f"讀出 {got}"

@cocotb.test()
async def v9_latency(dut):
    """V9: 空 FIFO 寫入一筆，下一拍 m_valid=1 且 m_data 為該筆（§5-3）"""
    await reset_dut(dut)
    dut.s_data.value = 0x5A
    dut.s_valid.value = 1
    await ReadOnly()
    assert dut.m_valid.value == 0, "寫入前應為空"

    await RisingEdge(dut.clk)          # 寫入發生在這個邊緣
    dut.s_valid.value = 0
    await ReadOnly()
    assert dut.m_valid.value == 1, "寫入後下一拍 m_valid 應為 1"
    assert int(dut.m_data.value) == 0x5A, "m_data 應為剛寫入的值（FWFT）"


def test_sync_fifo_sim():
    run_ip(IP, test_module="test_sync_fifo")
