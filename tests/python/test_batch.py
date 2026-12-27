"""The array kernels must agree with the scalar API, element by element."""
import numpy as np
import pytest

import optipricer as op
from optipricer import _core, batch


@pytest.fixture(params=["avx2", "plain"], autouse=True, scope="module")
def instruction_set(request):
    """Run every test here on both code paths, as most machines would only ever use one."""
    on = _core._use_avx2(request.param == "avx2")
    if request.param == "avx2" and not on:
        pytest.skip("no AVX2 on this machine")
    yield
    _core._use_avx2(True)


@pytest.fixture(scope="module")
def market():
    rng = np.random.default_rng(0)
    n = 4000
    return {
        "S": rng.uniform(20, 300, n),
        "K": rng.uniform(20, 300, n),
        "r": rng.uniform(-0.05, 0.15, n),
        "T": 10 ** rng.uniform(-3, 1, n),
        "vol": 10 ** rng.uniform(-2, 0.5, n),
        "q": rng.uniform(0, 0.1, n),
    }


def rows(market):
    return [dict(zip(market, map(float, row))) for row in zip(*market.values())]


@pytest.mark.parametrize("option", ["call", "put"])
def test_price_and_implied_vol_match_scalar(market, option):
    scalar = np.array([op.price(**m, option=option) for m in rows(market)])
    np.testing.assert_allclose(batch.price(**market, option=option), scalar, rtol=1e-12, atol=1e-11)

    inputs = {k: v for k, v in market.items() if k != "vol"}
    ivs = batch.implied_vol(scalar, **inputs, option=option)
    for iv, price, m in zip(ivs, scalar, rows(inputs)):
        try:
            op.implied_vol(price, **m, option=option)
        except ValueError:
            assert np.isnan(iv)
        else:
            assert op.price(**m, vol=iv, option=option) == pytest.approx(price, rel=1e-9, abs=1e-10)


def test_greeks_match_scalar(market):
    got = batch.greeks(**market)
    scalar = [op.greeks(**m) for m in rows(market)]
    assert tuple(got) == tuple(scalar[0]) == batch.GREEK_NAMES
    for name, values in got.items():
        np.testing.assert_allclose(values, [g[name] for g in scalar], rtol=1e-9, atol=1e-10, err_msg=name)


def test_broadcasting_shapes():
    S, K = np.linspace(80, 120, 5), np.linspace(90, 110, 3)
    grid = batch.price(S[:, None], K, 0.05, 0.5, 0.2)
    assert grid.shape == (5, 3)
    assert grid[4, 1] == pytest.approx(op.price(120, 100, 0.05, 0.5, 0.2))
    assert batch.greeks(S[:, None], K, 0.05, 0.5, 0.2)["gamma"].shape == (5, 3)
    # Transposed (non-contiguous) and integer inputs
    np.testing.assert_allclose(batch.price(np.arange(80, 92).reshape(3, 4).T, 100, 0.05, 1, 0.2)[1, 2],
                               op.price(89, 100, 0.05, 1, 0.2))
    assert batch.price(np.array([]), 100, 0.05, 1, 0.2).shape == (0,)
    assert batch.price(100, 100, 0.05, 1, 0.2).shape == ()
    with pytest.raises(ValueError, match="broadcast"):
        batch.price(np.ones(3), np.ones(4), 0.05, 1, 0.2)


def test_option_array():
    got = batch.price(100, 105, 0.05, 1, 0.2, option=["call", "put", "call"])
    call, put = op.price(100, 105, 0.05, 1, 0.2), op.price(100, 105, 0.05, 1, 0.2, option="put")
    np.testing.assert_allclose(got, [call, put, call])
    with pytest.raises(ValueError, match="Invalid option type"):
        batch.price(100, 105, 0.05, 1, 0.2, option=["call", "straddle"])


def test_large_input_matches_small():
    """Threads split large inputs; the results must not depend on it."""
    S = np.linspace(50, 150, 200_001)
    big = batch.price(S, 100, 0.05, 0.5, 0.2)
    np.testing.assert_allclose(big[::1000], batch.price(S[::1000], 100, 0.05, 0.5, 0.2), rtol=1e-12, atol=1e-13)


def test_invalid_elements_are_nan():
    S = [100, -1, np.nan, np.inf, 100, 100]
    vol = [0.2, 0.2, 0.2, 0.2, -0.1, 51]
    assert np.isfinite(batch.price(S, 100, 0.05, 1, vol)).tolist() == [True] + [False] * 5
    assert np.isfinite(batch.greeks(S, 100, 0.05, 1, vol)["vega"]).tolist() == [True] + [False] * 5
    # below intrinsic, zero, above the bound, missing
    assert np.isnan(batch.implied_vol([1, 0, 200, np.nan], 150, 100, 0.05, 1)).all()


def test_expired_and_worthless_limits():
    np.testing.assert_allclose(batch.price([90, 100, 110], 100, 0.05, 0, 0.2), [0, 0, 10])
    np.testing.assert_allclose(batch.price([90, 110], 100, 0.05, 0, 0.2, option="put"), [10, 0])
    assert batch.price(0, 100, 0.05, 1, 0.2, option="put") == pytest.approx(100 * np.exp(-0.05))
    assert batch.price(0, 100, 0.05, 1, 0.2) == 0


def test_every_length_matches_scalar():
    """Partial vectors at the end of a block, and nothing written past the end."""
    spots = np.linspace(80, 120, 135)
    prices = np.array([op.price(s, 100, 0.05, 0.5, 0.2) for s in spots])
    deltas = np.array([op.greeks(s, 100, 0.05, 0.5, 0.2)["call_delta"] for s in spots])
    for n in [*range(1, 10), 127, 128, 129, 135]:
        np.testing.assert_allclose(batch.price(spots[:n], 100, 0.05, 0.5, 0.2), prices[:n], rtol=1e-12)
        np.testing.assert_allclose(batch.greeks(spots[:n], 100, 0.05, 0.5, 0.2)["call_delta"], deltas[:n], rtol=1e-12)
        np.testing.assert_allclose(batch.implied_vol(prices[:n], spots[:n], 100, 0.05, 0.5), 0.2, rtol=1e-9)
