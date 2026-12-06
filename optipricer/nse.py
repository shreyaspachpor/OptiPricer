import math
import numbers
from decimal import ROUND_HALF_UP, Decimal


def round_to_tick(price: float, tick: float = 0.05) -> float:
    """
    Rounds a given price to the nearest tick size (halves round up).
    The default tick size is 0.05, which is standard for options traded on the NSE (India).

    Decimal arithmetic on the shortest repr of the inputs is used so that
    values such as ``round_to_tick(100.025, 0.05)`` are not mis-rounded by
    binary floating-point error.

    Parameters:
        price (float): The price to round (e.g. option price or underlying price)
        tick (float): The tick size constraint (default 0.05)

    Returns:
        float: Rounded price
    """
    if not math.isfinite(tick) or tick <= 0:
        raise ValueError("Tick size must be strictly positive and finite.")
    if not math.isfinite(price):
        raise ValueError("Price must be finite.")
    d_tick = Decimal(repr(float(tick)))
    steps = (Decimal(repr(float(price))) / d_tick).to_integral_value(rounding=ROUND_HALF_UP)
    return float(steps * d_tick)


def contract_value(strategy, lot_size: int) -> float:
    """
    Calculates the total monetary value of an options strategy based on the contract lot size.

    NSE revises lot sizes periodically by exchange circular, so there is
    deliberately no default: check the current lot size for your underlying on
    the NSE website and pass it explicitly.

    Parameters:
        strategy: An instance of optipricer.strategies.OptionsStrategy
        lot_size (int): The number of units per option contract (required, positive integer)

    Returns:
        float: Total monetary value of the strategy in Rupee (or the base currency)
    """
    if isinstance(lot_size, bool) or not isinstance(lot_size, numbers.Integral) or lot_size <= 0:
        raise ValueError("lot_size must be strictly positive (a positive integer).")
    return strategy.total_value() * int(lot_size)


__all__ = ["round_to_tick", "contract_value"]
