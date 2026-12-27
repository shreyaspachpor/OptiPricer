"""
Array versions of price, greeks and implied_vol.

Every argument may be a number or a NumPy-broadcastable array, and the work runs
in C++: SIMD code, on several threads for large inputs, without holding the GIL.

Elements with invalid inputs come back as NaN instead of raising, so one bad
quote does not discard a whole chain. T = 0 (expired: intrinsic value) and
S = 0 are accepted.
"""

import numpy as np

from ._core import batch as _batch
from .api import is_call as _is_call

GREEK_NAMES = (
    "call_delta",
    "put_delta",
    "gamma",
    "vega",
    "call_theta",
    "put_theta",
    "call_rho",
    "put_rho",
    "vanna",
    "volga",
    "call_charm",
    "put_charm",
)


def _call_flags(option):
    """'call' / 'put', or an array of them, as 1 / 0."""
    if isinstance(option, str):
        return float(_is_call(option))
    names = np.asarray(option)
    unique, inverse = np.unique(names, return_inverse=True)
    flags = np.array([_is_call(str(u)) for u in unique], dtype=float)
    return flags[inverse].reshape(names.shape)


def price(S, K, r, T, vol, q=0.0, option="call"):
    """
    Black-Scholes-Merton prices, elementwise over broadcast inputs.

    Parameters are those of ``optipricer.price``; ``option`` may also be an
    array of 'call' / 'put'.

    Returns:
        numpy.ndarray: prices, with the broadcast shape of the inputs
    """
    return _batch.price(S, K, r, T, vol, q, _call_flags(option))


def greeks(S, K, r, T, vol, q=0.0) -> dict:
    """
    All 12 Greeks, elementwise over broadcast inputs.

    Returns:
        dict[str, numpy.ndarray]: same keys and units as ``optipricer.greeks``
    """
    return {name: np.asarray(row) for name, row in zip(GREEK_NAMES, _batch.greeks(S, K, r, T, vol, q))}


def implied_vol(market_price, S, K, r, T, q=0.0, option="call"):
    """
    Implied volatilities, elementwise over broadcast inputs.

    Where ``optipricer.implied_vol`` would raise (price outside the no-arbitrage
    bounds, no time value, invalid input), the result is NaN.

    Returns:
        numpy.ndarray: implied volatilities, with the broadcast shape of the inputs
    """
    return _batch.implied_vol(market_price, S, K, r, T, q, _call_flags(option))


__all__ = ["price", "greeks", "implied_vol", "GREEK_NAMES"]
