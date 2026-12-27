from ._payoff import piecewise_linear_analytics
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


class BearCallSpread(OptionsStrategy):
    """
    Bear Call Spread: Short Call at lower strike, Long Call at higher strike.
    A credit spread that profits if the underlying stays below the short strike.
    """

    def __init__(
        self,
        S: float,
        sigma: float,
        r: float,
        T: float,
        strike_short: float,
        strike_long: float,
        quantity: float = 1.0,
        q: float = 0.0,
    ):
        if strike_short >= strike_long:
            raise ValueError(
                f"Short strike ({strike_short}) must be less than long strike ({strike_long}) for a Bear Call Spread."
            )

        super().__init__(S, sigma, r, T, "Bear Call Spread", q)
        self.add_position(OptionType.CALL, PositionType.SHORT, quantity, strike_short)
        self.add_position(OptionType.CALL, PositionType.LONG, quantity, strike_long)


class BullPutSpread(OptionsStrategy):
    """
    Bull Put Spread: Short Put at higher strike, Long Put at lower strike.
    A credit spread that profits if the underlying stays above the short strike.
    """

    def __init__(
        self,
        S: float,
        sigma: float,
        r: float,
        T: float,
        strike_short: float,
        strike_long: float,
        quantity: float = 1.0,
        q: float = 0.0,
    ):
        if strike_short <= strike_long:
            raise ValueError(
                f"Short strike ({strike_short}) must be greater than long strike ({strike_long}) for a Bull Put Spread."
            )

        super().__init__(S, sigma, r, T, "Bull Put Spread", q)
        self.add_position(OptionType.PUT, PositionType.SHORT, quantity, strike_short)
        self.add_position(OptionType.PUT, PositionType.LONG, quantity, strike_long)


class IronButterfly(OptionsStrategy):
    """
    Iron Butterfly: Short Straddle at the body, Long Put and Long Call wings.
    Profits when the underlying pins near the body strike.
    """

    def __init__(
        self,
        S: float,
        sigma: float,
        r: float,
        T: float,
        put_strike_long: float,
        body_strike: float,
        call_strike_long: float,
        quantity: float = 1.0,
        q: float = 0.0,
    ):
        if not (put_strike_long < body_strike < call_strike_long):
            raise ValueError(
                f"Iron Butterfly strikes must satisfy put_strike_long ({put_strike_long}) < "
                f"body_strike ({body_strike}) < call_strike_long ({call_strike_long})."
            )

        super().__init__(S, sigma, r, T, "Iron Butterfly", q)
        self.add_position(OptionType.PUT, PositionType.LONG, quantity, put_strike_long)
        self.add_position(OptionType.PUT, PositionType.SHORT, quantity, body_strike)
        self.add_position(OptionType.CALL, PositionType.SHORT, quantity, body_strike)
        self.add_position(OptionType.CALL, PositionType.LONG, quantity, call_strike_long)


class LongCallButterfly(OptionsStrategy):
    """
    Long Call Butterfly: Long Call at each wing, two Short Calls at the body.
    A low-cost debit position that profits when the underlying pins at the body.
    """

    def __init__(
        self,
        S: float,
        sigma: float,
        r: float,
        T: float,
        lower_strike: float,
        body_strike: float,
        upper_strike: float,
        quantity: float = 1.0,
        q: float = 0.0,
    ):
        if not (lower_strike < body_strike < upper_strike):
            raise ValueError(
                f"Butterfly strikes must satisfy lower_strike ({lower_strike}) < "
                f"body_strike ({body_strike}) < upper_strike ({upper_strike})."
            )

        super().__init__(S, sigma, r, T, "Long Call Butterfly", q)
        self.add_position(OptionType.CALL, PositionType.LONG, quantity, lower_strike)
        self.add_position(OptionType.CALL, PositionType.SHORT, 2 * quantity, body_strike)
        self.add_position(OptionType.CALL, PositionType.LONG, quantity, upper_strike)


def payoff_analytics(strategy) -> dict:
    """
    Exact expiry payoff analytics of an options strategy.

    The expiry P&L, ``payoff_at_expiration(S_T) - total_value()``, is piecewise
    linear in S_T with kinks only at the strikes, so everything is computed
    from the kink values, not a sampling grid. The price cannot go below 0, so
    the downside is always bounded.

    Sign convention: ``net_premium`` is ``total_value()``; positive means a net
    debit paid, negative a net credit received. P&L is quoted relative to it.

    Returns a dict with keys:
        net_premium (float), breakevens (sorted list of floats, S_T > 0),
        max_profit (float; math.inf if unbounded), max_loss (float, <= 0 for a
        loss; -math.inf if unbounded) and spot (float).
    """
    positions = strategy.get_positions()
    if not positions:
        raise ValueError("Strategy has no positions to analyse.")

    premium = strategy.total_value()
    # Beyond the highest strike only the net long calls still move
    slope = sum(
        p.quantity if p.position_type == PositionType.LONG else -p.quantity
        for p in positions
        if p.option_type == OptionType.CALL
    )
    xs = [0.0] + sorted({p.strike for p in positions})
    ys = [strategy.payoff_at_expiration(x) - premium for x in xs]
    return {
        "net_premium": float(premium),
        **piecewise_linear_analytics(xs, ys, slope, premium),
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
    "BearCallSpread",
    "BullPutSpread",
    "IronCondor",
    "IronButterfly",
    "LongCallButterfly",
    "payoff_analytics",
]
