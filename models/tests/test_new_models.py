"""Sanity tests for the rms / derivative / contact / pipeline golden models and the host codec."""
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from host.python_monitor.packet import PacketDecoder, Sample, crc8, encode_sample  # noqa: E402
from psp_models.contact import EV_OFF, EV_ON, Cfg, contact_bitexact  # noqa: E402
from psp_models.derivative import derivative_bitexact  # noqa: E402
from psp_models.pipeline import Pattern  # noqa: E402
from psp_models.rms import isqrt24, rms_bitexact, rms_sliding_float  # noqa: E402


def test_isqrt24_matches_math():
    rng = random.Random(0)
    for v in [0, 1, 15, 16, 4095 ** 2, (1 << 24) - 1] + [rng.randrange(1 << 24) for _ in range(20000)]:
        assert isqrt24(v) == math.isqrt(v)


def test_rms_error_bound_and_dc():
    rng = random.Random(1)
    x = [rng.randrange(4096) for _ in range(2000)]
    hw = rms_bitexact([(0, v) for v in x])
    for f, h in zip(rms_sliding_float(x, 32), hw):
        assert 0 <= f - h < 1
    assert rms_bitexact([(0, 4095)] * 40)[-1] == 4095


def test_derivative_first_sample_and_range():
    assert derivative_bitexact([(0, 2000), (0, 0), (0, 4095), (1, 7)]) == [0, -2000, 4095, 0]


def test_contact_hysteresis_debounce():
    p = [3000] * 3 + [2000] * 5 + [1000] * 3
    out = contact_bitexact([(0, v, 0) for v in p], Cfg(debounce=3))
    assert [e for e, _ in out].count(EV_ON) == 1 and out[2] == (EV_ON, 1)
    assert out[-1] == (EV_OFF, 0)


def test_pattern_ranges():
    pat = Pattern()
    vals = [[pat.next(c) for c in range(3)] for _ in range(2048)]
    for c in range(3):
        col = [v[c] for v in vals]
        assert 0 <= min(col) and max(col) <= 4095
    assert {v[0] for v in vals} == {500, 3500}


def test_packet_roundtrip_and_resync():
    assert crc8(b"123456789") == 0xF4
    s = Sample(1, 200, 4095, 0, 1234, 77, -4096, 0x55)
    stream = b"\xa5\x13" + encode_sample(s) + b"\xa5" * 3 + encode_sample(s)
    got = [x for x in PacketDecoder().feed(stream) if isinstance(x, Sample)]
    assert got == [s, s]
