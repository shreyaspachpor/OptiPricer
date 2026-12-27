import math

import numpy as np
import pytest

import optipricer as op
from optipricer import MarketChain, VolatilitySurface, american, batch

F, R, T = 21600.0, 0.07, 30 / 365


@pytest.fixture
def quotes():
    strikes = np.arange(20600, 22601, 100.0)
    vols = 0.14 + 2.0 * (strikes / F - 1) ** 2
    spot = F * math.exp(-R * T)
    calls = batch.price(spot, strikes, R, T, vols)
    puts = batch.price(spot, strikes, R, T, vols, option="put")
    return strikes, vols, calls, puts


def test_market_chain_recovers_forward_and_smile(quotes):
    strikes, vols, calls, puts = quotes
    chain = MarketChain(T, R, strikes[::-1], calls[::-1], puts[::-1])  # any order
    assert chain.forward == pytest.approx(F)
    np.testing.assert_allclose(chain.implied_vols(), vols, rtol=1e-8)
    assert chain.atm_vol() == pytest.approx(0.14)
    assert chain.expected_move() == pytest.approx(F * 0.14 * math.sqrt(T))
    assert VolatilitySurface.from_chain_data([chain.smile()]).get_iv(21600, T) == pytest.approx(0.14)


def test_market_chain_tolerates_missing_quotes(quotes):
    strikes, vols, calls, puts = quotes
    puts[0], calls[-1] = np.nan, 0.0
    ivs = MarketChain(T, R, strikes, calls, puts).implied_vols()
    assert np.isnan(ivs[[0, -1]]).all()
    np.testing.assert_allclose(ivs[1:-1], vols[1:-1], rtol=1e-8)


def test_max_pain_and_pcr():
    K = [90, 100, 110]
    c_oi, p_oi = [10, 50, 40], [60, 30, 5]
    chain = MarketChain(T, R, K, [11, 4, 1], [1, 4, 11], c_oi, p_oi)
    payout = [sum(c * max(s - k, 0) + p * max(k - s, 0) for k, c, p in zip(K, c_oi, p_oi)) for s in K]
    assert chain.max_pain() == K[payout.index(min(payout))]
    assert chain.pcr() == pytest.approx(0.95)
    with pytest.raises(ValueError, match="required"):
        MarketChain(T, R, K, [11, 4, 1], [1, 4, 11]).max_pain()


def test_market_chain_validation():
    for args in ((0, R, [100], [1], [1]), (T, R, [], [], []), (T, R, [100, 100], [1, 1], [1, 1]), (T, R, [100], [1, 2], [1])):
        with pytest.raises(ValueError):
            MarketChain(*args)


def crr(S, K, r, T, vol, q, w, n):
    """Plain binomial tree, independent of the library."""
    dt = T / n
    u = math.exp(vol * math.sqrt(dt))
    p = (math.exp((r - q) * dt) - 1 / u) / (u - 1 / u)
    v = np.maximum(w * (S * u ** (2.0 * np.arange(n + 1) - n) - K), 0)
    for i in range(n - 1, -1, -1):
        spots = S * u ** (2.0 * np.arange(i + 1) - i)
        v = np.maximum(w * (spots - K), math.exp(-r * dt) * (p * v[1:] + (1 - p) * v[:-1]))
    return v[0]


@pytest.mark.parametrize("S", [80, 100, 125])
@pytest.mark.parametrize("option", ["call", "put"])
def test_american_against_plain_tree(S, option):
    args = (S, 100, 0.06, 0.75, 0.3, 0.04)
    reference = crr(*args, 1 if option == "call" else -1, 3000)
    assert american.price(*args, option=option) == pytest.approx(reference, abs=0.004)


def test_american_properties():
    # A call without dividends is never exercised early
    assert american.price(100, 100, 0.05, 1, 0.2) == pytest.approx(op.price(100, 100, 0.05, 1, 0.2), abs=1e-4)
    assert american.early_exercise_premium(100, 110, 0.08, 1, 0.2, option="put") > 0.5
    assert american.price(50, 100, 0.08, 1, 0.2, option="put") == 50
    for bad in ({"vol": -1}, {"T": 0}, {"vol": 0}, {"steps": 1}, {"S": float("nan")}):
        with pytest.raises(ValueError):
            american.price(**{"S": 100, "K": 100, "r": 0.05, "T": 1, "vol": 0.2, **bad})


def test_surface_vectorized_and_arbitrage():
    K = np.array([90.0, 100.0, 110.0])
    s = VolatilitySurface(K, np.array([0.1, 0.5]), [[0.3, float("nan"), 0.28], [0.25, 0.22, 0.1]])
    grid = s.get_iv(np.array([85, 100, 105])[:, None], [0.05, 0.1, 0.3, 2])
    assert grid.shape == (3, 4)
    assert grid[1, 1] == pytest.approx(0.29)  # across the missing quote
    assert grid[2, 2] == pytest.approx(s.get_iv(105, 0.3))
    (violation,) = s.calendar_arbitrage()
    assert (violation["strike"], violation["near_expiry"], violation["far_expiry"]) == (110, 0.1, 0.5)
    assert violation["variance_drop"] == pytest.approx(0.28**2 * 0.1 - 0.1**2 * 0.5)


def test_chain_accepts_numpy_strikes():
    assert len(op.OptionChain(100, 0.05, 0.1, np.array([90.0, 100.0, 110.0])).build()) == 3
