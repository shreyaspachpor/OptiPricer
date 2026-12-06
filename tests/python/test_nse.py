import inspect
import math

import pytest

import optipricer
from optipricer import nse


class _Strat:
    def total_value(self):
        return 2.5


def test_lot_size_has_no_default():
    sig = inspect.signature(nse.contract_value)
    assert sig.parameters["lot_size"].default is inspect.Parameter.empty
    with pytest.raises(TypeError):
        nse.contract_value(_Strat())


def test_contract_value_scales():
    assert nse.contract_value(_Strat(), lot_size=75) == pytest.approx(187.5)
    assert nse.contract_value(_Strat(), 10) == pytest.approx(25.0)


def test_contract_value_real_strategy():
    s = optipricer.strategies.LongCall(100.0, 0.25, 0.05, 0.25, 100.0)
    assert nse.contract_value(s, lot_size=50) == pytest.approx(s.total_value() * 50)


@pytest.mark.parametrize("bad", [0, -1, -50, 50.5, 50.0, "50", None, True, float("nan")])
def test_contract_value_rejects_bad_lot_size(bad):
    with pytest.raises(ValueError, match="lot_size"):
        nse.contract_value(_Strat(), lot_size=bad)


def test_round_to_tick_basic():
    assert nse.round_to_tick(100.02) == pytest.approx(100.0)
    assert nse.round_to_tick(100.03) == pytest.approx(100.05)
    assert nse.round_to_tick(100.076) == pytest.approx(100.10)
    assert nse.round_to_tick(100.12, tick=0.1) == pytest.approx(100.10)


def test_round_to_tick_float_edge_cases():
    # exact halves round up, not to banker's/binary-error results
    assert nse.round_to_tick(100.025, 0.05) == pytest.approx(100.05)
    assert nse.round_to_tick(0.025, 0.05) == pytest.approx(0.05)
    assert nse.round_to_tick(0.075, 0.05) == pytest.approx(0.10)
    # result is clean: a multiple of the tick without float noise
    assert nse.round_to_tick(1234.567, 0.05) == 1234.55
    assert nse.round_to_tick(0.0) == 0.0


@pytest.mark.parametrize("tick", [0, -0.05, float("nan"), float("inf")])
def test_round_to_tick_rejects_bad_tick(tick):
    with pytest.raises(ValueError, match="Tick size"):
        nse.round_to_tick(100.0, tick=tick)


@pytest.mark.parametrize("price", [float("nan"), float("inf")])
def test_round_to_tick_rejects_nonfinite_price(price):
    with pytest.raises(ValueError):
        nse.round_to_tick(price)
    assert math.isfinite(nse.round_to_tick(1.0))
