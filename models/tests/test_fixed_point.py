import numpy as np
import pytest

from psp_models.fixed_point import Round, from_fixed, saturate, shift_round, to_fixed, wrap


def test_saturate_and_wrap():
    assert saturate(200, 8) == 127
    assert saturate(-200, 8) == -128
    assert wrap(128, 8) == -128
    assert wrap(-129, 8) == 127
    assert wrap(256, 8, signed=False) == 0


@pytest.mark.parametrize("v,shift,mode,exp", [
    (5, 1, Round.TRUNCATE, 2),
    (-5, 1, Round.TRUNCATE, -3),       # arithmetic shift floors toward -inf
    (5, 1, Round.HALF_UP, 3),
    (-5, 1, Round.HALF_UP, -2),
    (5, 1, Round.CONVERGENT, 2),       # 2.5 -> 2
    (7, 1, Round.CONVERGENT, 4),       # 3.5 -> 4
])
def test_shift_round(v, shift, mode, exp):
    assert shift_round(v, shift, mode) == exp


def test_roundtrip_q1_15():
    x = np.linspace(-1, 1 - 2 ** -15, 101)
    q = to_fixed(x, 15, 16)
    assert np.max(np.abs(from_fixed(q, 15) - x)) <= 2 ** -16
    assert to_fixed(1.0, 15, 16) == 32767  # saturates
