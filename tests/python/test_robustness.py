"""Extreme inputs, common mistakes, and comparisons with independent calculations."""
import math
import warnings

import numpy as np
import pytest

import optipricer as op

ARGS = dict(S=100.0, K=95.0, r=0.05, T=0.5, vol=0.25, q=0.01)


# --- Common mistakes -------------------------------------------------------

@pytest.mark.parametrize("call", [
    lambda: op.price(100, 95, 0.05, 0.5, 25),
    lambda: op.greeks(100, 95, 0.05, 0.5, 25),
    lambda: op.american.price(100, 95, 0.05, 0.5, 25),
    lambda: op.batch.price([100, 101], 95, 0.05, 0.5, [25, 26]),
    lambda: op.strategies.LongCall(100, 25, 0.05, 0.5, 95),
    lambda: op.strategies.IronCondor(100, 25, 0.05, 0.5, 80, 90, 110, 120),
    lambda: op.OptionChain(100, 0.05, 0.5, [95], vol=25).build(),
])
def test_percent_volatility_warns_at_the_callers_line(call):
    with pytest.warns(UserWarning, match="If you meant 25%, pass 0.25") as record:
        call()
    assert record[0].filename == __file__


def test_other_percentages_warn():
    with pytest.warns(UserWarning, match="r=5 means 500%"):
        op.implied_vol(99, 100, 95, 5, 0.5)
    with pytest.warns(UserWarning, match="q=2 means 200%"):
        op.price(100, 95, 0.05, 0.5, 0.25, q=2)
    with pytest.warns(UserWarning, match="iv=14"):
        op.VolatilitySurface([90, 100], [0.1], [[14, 13]])


def test_ordinary_inputs_do_not_warn():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        op.price(100, 95, -0.01, 0.5, 3.0)
        op.batch.greeks([100, 101], 95, 0.05, 0.5, 0.25)
        op.strategies.IronCondor(100, 0.25, 0.05, 0.5, 80, 90, 110, 120)


def test_arrays_point_to_batch():
    spots = np.array([100.0, 101.0])
    for name in ("price", "greeks", "implied_vol"):
        with pytest.raises(TypeError, match=f"S is a ndarray. Use optipricer.batch.{name}"):
            args = (5.0, spots) if name == "implied_vol" else (spots,)
            getattr(op, name)(*args, 95, 0.05, 0.5, **({} if name == "implied_vol" else {"vol": 0.2}))
    with pytest.raises(TypeError, match="K must be a number, got None"):
        op.price(100, None, 0.05, 0.5, 0.2)
    with pytest.raises(TypeError, match="option must be 'call' or 'put'"):
        op.price(100, 95, 0.05, 0.5, 0.2, option=1)


# --- Extreme inputs --------------------------------------------------------

@pytest.mark.parametrize("option", ["call", "put"])
@pytest.mark.filterwarnings("ignore:.*means")
def test_american_extremes_stay_within_bounds(option):
    for vol in (0.01, 1, 5, 20, 50):
        for T in (1e-300, 1e-6, 0.5, 100):
            for S in (1e-6, 95.0, 1e8):
                try:
                    value = op.american.price(S, 95, 0.0, T, vol, 0.02, option, steps=50)
                except ValueError:
                    continue  # volatility too small for the tree, reported as such
                european = op.price(S, 95, 0.0, T, vol, 0.02, option)
                assert european * (1 - 1e-9) <= value <= (S if option == "call" else 95) * (1 + 1e-9)


@pytest.mark.filterwarnings("ignore:.*means")
def test_american_overflow_branch_joins_the_ordinary_one():
    # Priced directly below, and through put-call symmetry above, a deviation of about 22
    values = [op.american.price(100, 95, 0.05, 1, vol, 0.0) for vol in (20, 22, 23, 25)]
    assert values == pytest.approx([op.price(100, 95, 0.05, 1, vol) for vol in (20, 22, 23, 25)], rel=1e-6)


def test_charm_keeps_dividend_term_without_volatility():
    g, near = op.greeks(100, 90, 0.05, 0.5, 0.0, 0.03), op.greeks(100, 90, 0.05, 0.5, 1e-4, 0.03)
    assert g["call_charm"] == pytest.approx(0.03 * math.exp(-0.015) / 365, rel=1e-12)
    assert g["call_charm"] == pytest.approx(near["call_charm"], rel=1e-9)
    assert op.batch.greeks([100.0], 90, 0.05, 0.5, 0.0, 0.03)["call_charm"][0] == g["call_charm"]


def test_greeks_finite_for_huge_moneyness():
    assert all(math.isfinite(v) for v in op.greeks(1e300, 1e-300, 0.05, 0.5, 0.25).values())


# --- Input checks ----------------------------------------------------------

@pytest.mark.parametrize("strikes, expiries, ivs", [
    ([90, 90], [0.1], [[0.2, 0.3]]),
    ([90, 100], [0.1, 0.1], [[0.2, 0.2], [0.3, 0.3]]),
    ([90, 100], [0.1, float("nan")], [[0.2, 0.2], [0.3, 0.3]]),
    ([-90, 100], [0.1], [[0.2, 0.2]]),
    ([90, 100], [0.1], [[0.2, float("inf")]]),
    ([90, 100], [0.1], [[0.2, -0.2]]),
])
def test_surface_rejects_bad_grids(strikes, expiries, ivs):
    with pytest.raises(ValueError):
        op.VolatilitySurface(strikes, expiries, ivs)


def test_surface_accepts_none_as_missing():
    s = op.VolatilitySurface([90, 100, 110], [0.1, 0.2], [[0.2, None, 0.3], [0.3, 0.3, 0.3]])
    assert s.get_iv(100, 0.1) == pytest.approx(0.25)
    assert s.calendar_arbitrage() == []


def test_leg_validation():
    with pytest.raises(ValueError, match="kind must be one of"):
        op.Leg("calls", 1, 1)
    with pytest.raises(ValueError, match="needs strike, T and vol"):
        op.Leg("call", 1, 1, strike=100)


def test_strike_generator_validation():
    for args in ((100, 0), (float("inf"),), (100, 50, 0)):
        with pytest.raises(ValueError):
            op.chain.generate_nifty_strikes(*args)


def test_infinite_quote_is_ignored():
    quotes = [90, 100, 110], [12, 5, 1.5], [1.6, 5, 11.5]
    clean = op.MarketChain(0.1, 0.0, *quotes)
    broken = op.MarketChain(0.1, 0.0, quotes[0], [float("inf"), 5, 1.5], quotes[2])
    assert broken.forward == pytest.approx(clean.forward, abs=0.2)
    assert math.isfinite(broken.atm_vol())


# --- Against brute force ---------------------------------------------------

def test_mixed_expiry_extremes_match_dense_grid():
    rng = np.random.default_rng(4)
    for _ in range(60):
        p = op.Portfolio(100, float(rng.uniform(0, 0.1)))
        for _ in range(4):
            add = p.add_call if rng.random() < 0.5 else p.add_put
            add(float(rng.integers(80, 121)), float(rng.choice([0.1, 0.2, 0.4])), float(rng.uniform(0.1, 0.8)),
                float(rng.choice([-2, -1, 1, 2])))
        days = p.horizon * 365
        pnl = p.pnl(np.linspace(0, 300, 200_001), days)
        a = p.analytics()
        assert a["max_profit"] >= pnl.max() - 1e-6 and a["max_loss"] <= pnl.min() + 1e-6
        for x in a["breakevens"]:
            assert p.pnl(x, days) == pytest.approx(0, abs=1e-6)
