"""cocotb tests for fir_filter.

Requirements and corner cases come from docs/ip/fir_filter/spec.md §8 (Verification Plan).
Every output is compared bit-exactly against the golden model psp_models.fir.fir_bitexact,
which reads the same coefficient file as the RTL (rtl/dsp/fir_coef.hex).
"""
import math
import random
import sys

import cocotb
import pytest
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge

from common.runner import REPO_ROOT, run_ip, skip_if_stub
from common.stream import reset

# 讓模擬器內的 Python 也找得到 golden model
if str(REPO_ROOT / "models") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "models"))
from psp_models.coeffs import load_coef_hex  # noqa: E402
from psp_models.fir import fir_bitexact      # noqa: E402

IP = "fir_filter"
pytestmark = skip_if_stub(IP)

COEF = REPO_ROOT / "rtl" / "dsp" / "fir_coef.hex"   # 唯一係數來源：RTL 與 golden 共用
KW = dict(data_w=13, coef_w=18, acc_w=31, out_w=12)  # spec §3、§6
N_CH = 3
TIMEOUT = 2000                                       # cycles；一筆樣本約需 58 cycles


# -----------------------------------------------------------------------------
# 輔助函式
# -----------------------------------------------------------------------------
async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())  # 25 MHz
    dut.s_valid.value = 0
    dut.s_data.value = 0
    dut.s_ch.value = 0
    dut.m_ready.value = 1
    await reset(dut)


async def send(dut, data, ch, idle_cycles=0):
    """送一筆樣本。在下降緣驅動，在上升緣之前判斷 s_ready，避免讀到交接後才變化的值。"""
    await FallingEdge(dut.clk)
    for _ in range(idle_cycles):                 # 模擬上游的空拍
        await FallingEdge(dut.clk)
    dut.s_data.value = data
    dut.s_ch.value = ch
    dut.s_valid.value = 1
    for _ in range(TIMEOUT):
        await ReadOnly()
        accepted = dut.s_ready.value == 1        # 這一拍結束的上升緣會完成交接
        await RisingEdge(dut.clk)
        if accepted:
            break
        await FallingEdge(dut.clk)
    else:
        raise AssertionError("send 逾時：s_ready 一直沒有變成 1")
    await FallingEdge(dut.clk)
    dut.s_valid.value = 0


async def recv(dut, rng=None, ready_prob=1.0):
    """等一筆輸出，回傳 (m_data, m_ch)。ready_prob < 1 時隨機拉低 m_ready 製造背壓。"""
    for _ in range(TIMEOUT):
        await FallingEdge(dut.clk)
        ready = 1 if (rng is None or rng.random() < ready_prob) else 0
        dut.m_ready.value = ready
        await ReadOnly()
        if dut.m_valid.value == 1 and ready == 1:
            data, ch = int(dut.m_data.value), int(dut.m_ch.value)
            await RisingEdge(dut.clk)            # 交接在這個上升緣完成
            return data, ch
        await RisingEdge(dut.clk)
    raise AssertionError("recv 逾時：m_valid 一直沒有變成 1（FSM 可能卡住）")


async def run_stream(dut, items, rng=None, gap_max=0, ready_prob=1.0):
    """依序送出 [(ch, x), ...]，每送一筆收一筆，回傳 [(m_data, m_ch), ...]。"""
    got = []
    for ch, x in items:
        gap = rng.randint(0, gap_max) if (rng is not None and gap_max) else 0
        await send(dut, x, ch, idle_cycles=gap)
        got.append(await recv(dut, rng, ready_prob))
    dut.m_ready.value = 1
    return got


def golden(items):
    """每個通道各自跑 golden model（延遲線從 0 開始），再依送出順序排回去。"""
    h = load_coef_hex(COEF)
    per_ch = {c: [x for ch, x in items if ch == c] for c in range(N_CH)}
    outs = {c: iter(fir_bitexact(per_ch[c], h, **KW)) for c in range(N_CH)}
    return [(next(outs[ch]), ch) for ch, _ in items]


def check(got, exp, name):
    assert len(got) == len(exp), f"{name}：筆數不同，RTL={len(got)}，golden={len(exp)}"
    for i, (g, e) in enumerate(zip(got, exp)):
        assert g == e, f"{name}：第 {i} 筆不同，RTL={g}，golden={e}（格式為 (m_data, m_ch)）"


# -----------------------------------------------------------------------------
# V1 reset 狀態
# -----------------------------------------------------------------------------
@cocotb.test()
async def v1_reset_state(dut):
    """rst 期間 s_ready = 0、m_valid = 0；放開後下一拍 s_ready = 1；沒有輸入時不會有輸出。"""
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())
    dut.s_valid.value = 0
    dut.s_data.value = 0
    dut.s_ch.value = 0
    dut.m_ready.value = 1

    dut.rst.value = 1
    for cyc in range(5):
        await RisingEdge(dut.clk)
        await ReadOnly()
        assert dut.s_ready.value == 0, f"rst 期間第 {cyc} 拍 s_ready 應為 0"
        assert dut.m_valid.value == 0, f"rst 期間第 {cyc} 拍 m_valid 應為 0"

    await FallingEdge(dut.clk)
    dut.rst.value = 0
    await RisingEdge(dut.clk)
    await ReadOnly()
    assert dut.s_ready.value == 1, "rst 放開後下一拍 s_ready 應為 1"

    for cyc in range(100):                       # 沒有輸入時，不應該冒出輸出
        await RisingEdge(dut.clk)
        await ReadOnly()
        assert dut.m_valid.value == 0, f"沒有輸入，第 {cyc} 拍卻出現 m_valid"


# -----------------------------------------------------------------------------
# V3 脈衝響應：檢查係數載入、tap 順序、pipeline 對齊
# -----------------------------------------------------------------------------
@cocotb.test()
async def v3_impulse(dut):
    await setup(dut)
    items = [(0, 2047)] + [(0, 0)] * 60
    check(await run_stream(dut, items), golden(items), "V3 脈衝響應")


# -----------------------------------------------------------------------------
# V4 步階響應與飽和：穩態 = 輸入（DC 增益 1），過衝與下衝飽和不繞回
# -----------------------------------------------------------------------------
@cocotb.test()
async def v4_step_saturation(dut):
    await setup(dut)
    items = [(0, 0)] * 60 + [(0, 4095)] * 120 + [(0, 0)] * 120
    got = await run_stream(dut, items)
    check(got, golden(items), "V4 步階")
    assert got[179][0] == 4095, f"V4：輸入 4095 的穩態輸出應為 4095，實際 {got[179][0]}"
    assert got[-1][0] == 0, f"V4：輸入 0 的穩態輸出應為 0，實際 {got[-1][0]}"


# -----------------------------------------------------------------------------
# V5 最壞情況累加：依係數正負排列 0 / 4095，讓累加值達到最大與最小
# -----------------------------------------------------------------------------
@cocotb.test()
async def v5_worst_case(dut):
    await setup(dut)
    h = load_coef_hex(COEF)
    n = len(h)
    # 樣本由舊到新；最後一筆（最新）配 h[0]，所以第 i 筆配 h[n-1-i]
    hi = [4095 if h[n - 1 - i] > 0 else 0 for i in range(n)]
    lo = [0 if h[n - 1 - i] > 0 else 4095 for i in range(n)]
    items = [(0, x) for x in hi + lo]
    check(await run_stream(dut, items), golden(items), "V5 最壞情況")


# -----------------------------------------------------------------------------
# V2 golden model 隨機比對：3 通道交錯、隨機樣本
# -----------------------------------------------------------------------------
@cocotb.test()
async def v2_random(dut):
    await setup(dut)
    rng = random.Random(2)
    items = [(rng.randrange(N_CH), rng.randrange(4096)) for _ in range(300)]
    check(await run_stream(dut, items), golden(items), "V2 隨機")


# -----------------------------------------------------------------------------
# V7 雙端隨機背壓：上游隨機空拍、下游隨機拉低 m_ready
# -----------------------------------------------------------------------------
@cocotb.test()
async def v7_backpressure(dut):
    await setup(dut)
    rng = random.Random(7)
    items = [(rng.randrange(N_CH), rng.randrange(4096)) for _ in range(200)]
    got = await run_stream(dut, items, rng=rng, gap_max=5, ready_prob=0.4)
    check(got, golden(items), "V7 背壓")


# -----------------------------------------------------------------------------
# V8 通道隔離：三個通道各送不同訊號，輪流交錯
# -----------------------------------------------------------------------------
@cocotb.test()
async def v8_channel_isolation(dut):
    await setup(dut)
    items = []
    for i in range(100):
        items.append((0, 1000))                                                  # 直流
        items.append((1, int(2048 + 1500 * math.sin(2 * math.pi * 10 * i / 1000))))  # 10 Hz 正弦
        items.append((2, 2047 if i == 0 else 0))                                 # 脈衝
    check(await run_stream(dut, items), golden(items), "V8 通道隔離")


# -----------------------------------------------------------------------------
# V6 頻率響應：於 golden model 量測（RTL 由 V2 的 bit-exact 涵蓋），此處不重複
# V9 PARALLEL 掃描：目前 RTL 只實作 PARALLEL = 1
# -----------------------------------------------------------------------------
@pytest.mark.parametrize("parallel", [1])   # TODO：4、8、32 待實作後加回
def test_fir_filter_sim(parallel):
    # 同一組測試跑所有架構：不同 PARALLEL 的輸出必須完全相同
    run_ip(IP, test_module="test_fir_filter",
            parameters={"PARALLEL": parallel, "COEF_FILE": f'"{COEF}"'})
