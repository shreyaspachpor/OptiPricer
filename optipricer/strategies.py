import math

from ._core.strategies import (
    OptionType,
    PositionType,
    Position,
    OptionsStrategy,
    LongCall,
    ShortCall,
    LongPut,
    ShortPut,
    LongStraddle,
    ShortStraddle,
    LongStrangle,
    ShortStrangle,
)


class BullCallSpread(OptionsStrategy):
    """
    Bull Call Spread: Long Call at lower strike, Short Call at higher strike.
    Profits from moderate increases in the underlying asset's price.
    """

    def __init__(
        self,
        S: float,
        sigma: float,
        r: float,
        T: float,
        strike_long: float,
        strike_short: float,
        quantity: float = 1.0,
        q: float = 0.0,
    ):
        if strike_long >= strike_short:
            raise ValueError(
                f"Long strike ({strike_long}) must be less than short strike ({strike_short}) for a Bull Call Spread."
            )

        super().__init__(S, sigma, r, T, "Bull Call Spread", q)
        self.add_position(OptionType.CALL, PositionType.LONG, quantity, strike_long)
        self.add_position(OptionType.CALL, PositionType.SHORT, quantity, strike_short)


class BearPutSpread(OptionsStrategy):
    """
    Bear Put Spread: Long Put at higher strike, Short Put at lower strike.
    Profits from moderate decreases in the underlying asset's price.
    """

    def __init__(
        self,
        S: float,
        sigma: float,
        r: float,
        T: float,
        strike_long: float,
        strike_short: float,
        quantity: float = 1.0,
        q: float = 0.0,
    ):
        if strike_long <= strike_short:
            raise ValueError(
                f"Long strike ({strike_long}) must be greater than short strike ({strike_short}) for a Bear Put Spread."
            )

        super().__init__(S, sigma, r, T, "Bear Put Spread", q)
        self.add_position(OptionType.PUT, PositionType.LONG, quantity, strike_long)
        self.add_position(OptionType.PUT, PositionType.SHORT, quantity, strike_short)


class IronCondor(OptionsStrategy):
    """
    Iron Condor: Long Put (K1), Short Put (K2), Short Call (K3), Long Call (K4).
    Where K1 < K2 < K3 < K4.
    Profits when the underlying stays range-bound between K2 and K3.
    """

    def __init__(
        self,
        S: float,
        sigma: float,
        r: float,
        T: float,
        put_strike_long: float,
        put_strike_short: float,
        call_strike_short: float,
        call_strike_long: float,
        quantity: float = 1.0,
        q: float = 0.0,
    ):
        if not (
            put_strike_long < put_strike_short < call_strike_short < call_strike_long
        ):
            raise ValueError(
                f"Iron Condor strikes must satisfy put_strike_long ({put_strike_long}) < "
                f"put_strike_short ({put_strike_short}) < call_strike_short ({call_strike_short}) < "
                f"call_strike_long ({call_strike_long})."
            )

        super().__init__(S, sigma, r, T, "Iron Condor", q)
        self.add_position(OptionType.PUT, PositionType.LONG, quantity, put_strike_long)
        self.add_position(
            OptionType.PUT, PositionType.SHORT, quantity, put_strike_short
        )
        self.add_position(
            OptionType.CALL, PositionType.SHORT, quantity, call_strike_short
        )
        self.add_position(
            OptionType.CALL, PositionType.LONG, quantity, call_strike_long
        )

def payoff_analytics(strategy) -> dict:
    """
    Exact expiry payoff analytics of an options strategy.

    The expiry P&L, ``payoff_at_expiration(S_T) - total_value()``, is piecewise
    linear in S_T with kinks only at the strikes, so everything is computed
    from the kink values (S_T = 0 and each strike) and the slope beyond the
    highest strike -- no sampling grid. The price cannot go below 0, so the
    downside is always bounded.

    Sign convention: ``net_premium`` is ``total_value()``; positive means a net
    debit paid, negative a net credit received. P&L is quoted relative to it.

    Returns a dict with keys:
        net_premium (float), breakevens (sorted list of floats, S_T > 0),
        max_profit (float; math.inf if unbounded), max_loss (float, <= 0 for a
        loss; -math.inf if unbounded) and spot (float).
    """
    positions = list(strategy.get_positions())
    if not positions:
        raise ValueError("Strategy has no positions to analyse.")

    premium = strategy.total_value()
    strikes = sorted({p.strike for p in positions})
    xs = [0.0] + strikes

    def pnl(s):
        return strategy.payoff_at_expiration(s) - premium

    ys = [pnl(x) for x in xs]

    # Slope of the payoff beyond the highest strike: net long calls.
    slope = 0.0
    for p in positions:
        if p.option_type == OptionType.CALL:
            sign = 1.0 if p.position_type == PositionType.LONG else -1.0
            slope += sign * p.quantity
    scale = max(1.0, max(abs(y) for y in ys), abs(premium))
    eps = 1e-9 * scale
    unbounded_up = slope > 1e-12
    unbounded_down = slope < -1e-12

    max_profit = math.inf if unbounded_up else max(ys)
    max_loss = -math.inf if unbounded_down else min(ys)

    roots = []
    for i in range(len(xs) - 1):
        x0, x1, y0, y1 = xs[i], xs[i + 1], ys[i], ys[i + 1]
        if abs(y0) <= eps and abs(y1) <= eps:
            continue  # flat at zero: not a crossing
        if abs(y1) <= eps:
            continue  # reported as the kink root of the next segment/ray
        if abs(y0) <= eps:
            if x0 > 0:
                roots.append(x0)
            continue
        if y0 * y1 < 0:
            roots.append(x0 + (x1 - x0) * (-y0) / (y1 - y0))
    last_x, last_y = xs[-1], ys[-1]
    if abs(last_y) <= eps:
        if abs(slope) > 1e-12 or abs(ys[-2]) > eps:
            roots.append(last_x)
    elif slope != 0.0:
        r = last_x - last_y / slope
        if r > last_x:
            roots.append(r)

    breakevens = []
    for r in sorted(roots):
        if not breakevens or abs(r - breakevens[-1]) > 1e-9 * max(1.0, abs(r)):
            breakevens.append(float(r))

    return {
        "net_premium": float(premium),
        "breakevens": breakevens,
        "max_profit": float(max_profit),
        "max_loss": float(max_loss),
        "spot": float(strategy.get_underlying_price()),
    }


# Available on every strategy, C++ or Python subclass: strategy.analytics()
OptionsStrategy.analytics = payoff_analytics


__all__ = [
    "OptionType",
    "PositionType",
    "Position",
    "OptionsStrategy",
    "LongCall",
    "ShortCall",
    "LongPut",
    "ShortPut",
    "LongStraddle",
    "ShortStraddle",
    "LongStrangle",
    "ShortStrangle",
    "BullCallSpread",
    "BearPutSpread",
    "IronCondor",
    "payoff_analytics",
]
