"""American-style options (early exercise), such as US single-stock options."""

from ._checks import number_error
from ._core.models import american_price
from .api import is_call, price as _european_price


def price(
    S: float,
    K: float,
    r: float,
    T: float,
    vol: float,
    q: float = 0.0,
    option: str = "call",
    steps: int = 500,
) -> float:
    """
    American option price from a binomial tree with a Black-Scholes last step
    and Richardson extrapolation (BBSR).

    Parameters are those of ``optipricer.price``, plus:
        steps (int): Tree steps, 2 to 20000 (default 500). Raised automatically
            when the volatility is very low relative to r - q.

    Raises:
        ValueError: invalid inputs, or a volatility too small for the tree.
    """
    call = is_call(option)
    try:
        return american_price(S, K, r, T, vol, q, call, steps)
    except TypeError as error:
        raise number_error(
            "american.price", "Call it once per option.", S=S, K=K, r=r, T=T, vol=vol, q=q, steps=steps
        ) or error


def early_exercise_premium(
    S: float,
    K: float,
    r: float,
    T: float,
    vol: float,
    q: float = 0.0,
    option: str = "call",
    steps: int = 500,
) -> float:
    """How much the right to exercise early is worth: American minus European price."""
    return price(S, K, r, T, vol, q, option, steps) - _european_price(S, K, r, T, vol, q, option)


__all__ = ["price", "early_exercise_premium"]
