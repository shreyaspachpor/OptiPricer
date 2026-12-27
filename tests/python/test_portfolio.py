import math

import numpy as np
import pytest

import optipricer as op
from optipricer import Portfolio
from optipricer.strategies import (
    BearCallSpread, BullPutSpread, IronButterfly, IronCondor, LongCall, LongCallButterfly, LongStraddle, ShortPut,
)

S, VOL, R, T, Q = 100.0, 0.25, 0.05, 0.25, 0.01


@pytest.fixture
def calendar():
    return Portfolio(100, 0.05).add_call(100, 30 / 365, 0.22, -1).add_call(100, 90 / 365, 0.20)


@pytest.mark.parametrize("strategy", [
    LongCall(S, VOL, R, T, 105.0, 2.0, Q),
    ShortPut(S, VOL, R, T, 95.0, 1.0, Q),
    LongStraddle(S, VOL, R, T, 100.0, 1.0, Q),
    IronCondor(S, VOL, R, T, 80, 90, 110, 120, q=Q),
    BearCallSpread(S, VOL, R, T, 100, 110, q=Q),
    BullPutSpread(S, VOL, R, T, 100, 90, q=Q),
    IronButterfly(S, VOL, R, T, 90, 100, 110, q=Q),
    LongCallButterfly(S, VOL, R, T, 90, 100, 110, q=Q),
], ids=lambda s: s.get_name())
def test_from_strategy_agrees(strategy):
    p = Portfolio.from_strategy(strategy)
    assert p.value() == pytest.approx(strategy.total_value())
    assert p.pnl() == pytest.approx(0, abs=1e-12)
    for name, value in p.greeks().items():
        assert value == pytest.approx(getattr(strategy, f"total_{name}")(), abs=1e-12), name
    a, b = p.analytics(), strategy.analytics()
    assert a.pop("breakevens") == pytest.approx(b.pop("breakevens"))
    assert a == pytest.approx(b)


def test_new_strategies_validate_strikes():
    for cls, strikes in [(BearCallSpread, (110, 100)), (BullPutSpread, (90, 100)),
                         (IronButterfly, (100, 90, 110)), (LongCallButterfly, (90, 120, 110))]:
        with pytest.raises(ValueError):
            cls(S, VOL, R, T, *strikes)


def test_credit_spreads_receive_premium():
    assert BearCallSpread(S, VOL, R, T, 100, 110).total_value() < 0
    assert BullPutSpread(S, VOL, R, T, 100, 90).total_value() < 0


def test_value_by_leg_with_shifts(calendar):
    for spot, days, shift in [(95, 0, 0), (100, 10, 0.03), (110, 30, -0.05)]:
        near_T = 30 / 365 - days / 365
        near = op.price(spot, 100, 0.05, near_T, 0.22 + shift) if near_T > 1e-12 else max(spot - 100, 0)
        far = op.price(spot, 100, 0.05, 90 / 365 - days / 365, 0.20 + shift)
        assert calendar.value(spot, days, shift) == pytest.approx(far - near)


def test_grids_broadcast(calendar):
    grid = calendar.pnl(np.array([95, 100, 105])[:, None], [0, 10, 20, 30])
    assert grid.shape == (3, 4)
    assert grid[2, 1] == pytest.approx(calendar.pnl(105, 10))
    stress = calendar.scenarios([-0.05, 0, 0.05], [-0.02, 0.02], days_forward=5)
    assert stress.shape == (2, 3)
    assert stress[1, 0] == pytest.approx(calendar.pnl(95, 5, 0.02))
    assert calendar.greeks([95, 100])["gamma"].shape == (2,)


def test_greeks_match_finite_differences(calendar):
    p, h = calendar.add_underlying(0.5), 1e-3
    g = p.greeks()
    assert g["delta"] == pytest.approx((p.value(100 + h) - p.value(100 - h)) / (2 * h), rel=1e-6)
    assert g["vega"] == pytest.approx((p.value(vol_shift=1e-5) - p.value(vol_shift=-1e-5)) / 2e-5 / 100, rel=1e-6)
    assert g["theta"] == pytest.approx((p.value(days_forward=1e-3) - p.value()) / 1e-3, rel=1e-3)


def test_calendar_analytics(calendar):
    a = calendar.analytics()
    assert len(a["breakevens"]) == 2
    for x in a["breakevens"]:
        assert calendar.pnl(x, 30) == pytest.approx(0, abs=1e-9)
    assert a["max_profit"] == pytest.approx(calendar.pnl(100, 30))
    assert a["max_loss"] == pytest.approx(-calendar.entry_cost, rel=1e-6)


def test_covered_call():
    p = Portfolio(100, 0.05).add_underlying(1).add_call(110, T, VOL, -1, entry_price=2.0)
    a = p.analytics()
    assert a["net_premium"] == 98
    assert a["breakevens"] == pytest.approx([98])
    assert a["max_profit"] == pytest.approx(12)
    assert a["max_loss"] == pytest.approx(-98)


def test_probability_of_profit_matches_simulation(calendar):
    condor = Portfolio.from_strategy(IronCondor(S, VOL, R, T, 80, 90, 110, 120, q=Q))
    z = np.random.default_rng(0).standard_normal(400_000)
    for p, vol in ((condor, VOL), (calendar, 0.22)):
        t = p.horizon
        spots = p.S * np.exp((p.r - p.q - vol**2 / 2) * t + vol * math.sqrt(t) * z)
        assert p.probability_of_profit() == pytest.approx((p.pnl(spots, t * 365) > 0).mean(), abs=0.004)


def test_errors(calendar):
    with pytest.raises(ValueError, match="nearest expiry"):
        calendar.value(days_forward=31)
    with pytest.raises(ValueError, match="non-negative"):
        calendar.value(days_forward=-1)
    with pytest.raises(ValueError, match="no legs"):
        Portfolio(100, 0.05).value()
    with pytest.raises(ValueError, match="no option legs"):
        Portfolio(100, 0.05).add_underlying().analytics()
    for bad in ({"strike": -1}, {"T": 0}, {"vol": -0.1}, {"quantity": 0}, {"entry_price": -1}):
        with pytest.raises(ValueError):
            Portfolio(100, 0.05).add_call(**{"strike": 100, "T": 1, "vol": 0.2, **bad})
