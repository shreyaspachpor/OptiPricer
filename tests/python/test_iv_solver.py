import math

import pytest

import optipricer
from optipricer.models import BlackScholesModel, calculate_implied_volatility as iv_solve

S, R = 100.0, 0.03
Q = 0.01


def _price(K, vol, T, is_call, r=R, q=Q):
    m = BlackScholesModel(K, vol, r, T, S, q)
    return m.call_price() if is_call else m.put_price()


def _vega(K, vol, T, r=R, q=Q):
    d1 = (math.log(S / K) + (r - q + 0.5 * vol * vol) * T) / (vol * math.sqrt(T))
    return S * math.exp(-q * T) * math.exp(-0.5 * d1 * d1) / math.sqrt(2 * math.pi) * math.sqrt(T)


@pytest.mark.parametrize("is_call", [True, False])
@pytest.mark.parametrize("vol", [0.05, 0.2, 0.8, 2.0])
@pytest.mark.parametrize("T", [0.02, 0.25, 1.0, 5.0])
def test_round_trip_grid(T, vol, is_call):
    checked = 0
    for K in range(40, 301, 10):
        price = _price(K, vol, T, is_call)
        if price < 1e-8:
            continue
        try:
            got = iv_solve(price, K, R, T, S, Q, is_call)
        except ValueError:
            # Only acceptable when the price carries no vol information
            assert _vega(K, vol, T) < 1e-6 or price < 1e-6
            continue
        checked += 1
        if _vega(K, vol, T) > 1e-3:
            assert got == pytest.approx(vol, abs=1e-6)
        # Always: the recovered vol must reproduce the price
        assert _price(K, got, T, is_call) == pytest.approx(price, rel=1e-8, abs=1e-10)
    assert checked > 0


def test_deep_itm_and_far_otm_regressions():
    p = _price(40.0, 0.20, 1.0, True, q=0.0)
    assert iv_solve(p, 40.0, R, 1.0, S, 0.0, True) == pytest.approx(0.20, abs=1e-6)
    p = _price(300.0, 0.20, 1.0, False, q=0.0)
    assert iv_solve(p, 300.0, R, 1.0, S, 0.0, False) == pytest.approx(0.20, abs=1e-6)


def test_negative_rate_allowed():
    p = _price(100.0, 0.3, 1.0, True, r=-0.01)
    assert iv_solve(p, 100.0, -0.01, 1.0, S, Q, True) == pytest.approx(0.3, abs=1e-6)


def test_non_convergence_raises_runtime_error():
    p = _price(100.0, 0.3, 1.0, True)
    with pytest.raises(RuntimeError, match="did not converge"):
        iv_solve(p, 100.0, R, 1.0, S, Q, True, 1e-6, 2)


@pytest.mark.parametrize("is_call", [True, False])
def test_price_above_upper_bound_raises(is_call):
    upper = S * math.exp(-Q) if is_call else 100.0 * math.exp(-R)
    with pytest.raises(ValueError, match="outside theoretical"):
        iv_solve(upper * 1.01, 100.0, R, 1.0, S, Q, is_call)


def test_price_below_intrinsic_raises():
    intrinsic = S * math.exp(-Q) - 40.0 * math.exp(-R)
    with pytest.raises(ValueError, match="outside theoretical"):
        iv_solve(intrinsic - 1.0, 40.0, R, 1.0, S, Q, True)


def test_price_at_bounds_raises():
    with pytest.raises(ValueError, match="positive"):
        iv_solve(0.0, 150.0, R, 1.0, S, Q, True)
    intrinsic = S * math.exp(-Q) - 40.0 * math.exp(-R)
    with pytest.raises(ValueError, match="not uniquely defined"):
        iv_solve(intrinsic, 40.0, R, 1.0, S, Q, True)
    with pytest.raises(ValueError, match="not uniquely defined"):
        iv_solve(S * math.exp(-Q), 100.0, R, 1.0, S, Q, True)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf")])
def test_non_finite_rate_raises(bad):
    with pytest.raises(ValueError, match="Risk-free rate"):
        iv_solve(5.0, 100.0, bad, 1.0, S, Q, True)
    with pytest.raises(ValueError, match="Risk-free rate"):
        optipricer.implied_vol(5.0, S, 100.0, bad, 1.0, Q)


def test_nan_market_price_raises():
    with pytest.raises(ValueError):
        iv_solve(float("nan"), 100.0, R, 1.0, S, Q, True)
