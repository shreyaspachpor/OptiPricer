"""
Portfolios whose legs each have their own strike, volatility, expiry and entry
price: skewed spreads, calendars, covered calls and hedged positions.
"""

import math
from dataclasses import dataclass
from typing import Optional

import numpy as np

from . import batch
from ._core import batch as _batch
from ._core import norm_cdf
from ._core.strategies import OptionsStrategy, OptionType, PositionType
from ._payoff import piecewise_linear_analytics

DAYS_PER_YEAR = 365.0
_KIND_CODES = {"put": 0, "call": 1, "underlying": 2}  # Kind in src/bindings/batch.cpp
_GREEK_NAMES = ("delta", "gamma", "vega", "theta", "rho", "vanna", "volga", "charm")


@dataclass(frozen=True)
class Leg:
    """
    One position. ``quantity`` is signed: positive is long, negative is short.

    kind is 'call', 'put' or 'underlying' (shares; no strike, T or
    vol). ``entry_price`` is the price per unit at which it was opened.
    """

    kind: str
    quantity: float
    entry_price: float
    strike: Optional[float] = None
    T: Optional[float] = None
    vol: Optional[float] = None

    def __post_init__(self):
        if self.kind not in _KIND_CODES:
            raise ValueError(f"kind must be one of {', '.join(_KIND_CODES)}, got: {self.kind!r}")
        if self.is_option and None in (self.strike, self.T, self.vol):
            raise ValueError(f"A {self.kind} leg needs strike, T and vol.")

    @property
    def is_option(self) -> bool:
        return self.kind != "underlying"


class Portfolio:
    """
    A set of option and underlying legs on one asset.

    Parameters:
        S (float): Current underlying price
        r (float): Annualized risk-free rate
        q (float): Continuous dividend yield (default 0.0)
        name (str): Used in chart titles

    Add legs with ``add_call``, ``add_put`` and ``add_underlying``; each returns
    the portfolio, so calls can be chained. Example, a calendar spread:

        Portfolio(S=100, r=0.05)
            .add_call(100, T=30/365, vol=0.22, quantity=-1)
            .add_call(100, T=90/365, vol=0.20, quantity=1)
    """

    def __init__(self, S: float, r: float, q: float = 0.0, name: str = "Portfolio"):
        if not (math.isfinite(S) and S > 0):
            raise ValueError(f"Underlying price must be positive, got: {S}")
        if not math.isfinite(r):
            raise ValueError(f"Risk-free rate must be finite, got: {r}")
        if not 0 <= q <= 10:
            raise ValueError(f"Dividend yield must be between 0 and 10, got: {q}")
        self.S = float(S)
        self.r = float(r)
        self.q = float(q)
        self.name = name
        self.legs = []

    @classmethod
    def from_strategy(cls, strategy) -> "Portfolio":
        """Convert an ``OptionsStrategy``, entered at its model value."""
        p = cls(
            strategy.get_underlying_price(),
            strategy.get_risk_free_rate(),
            strategy.get_dividend_yield(),
            strategy.get_name(),
        )
        T, vol = strategy.get_time_to_maturity(), strategy.get_volatility()
        for pos in strategy.get_positions():
            add = p.add_call if pos.option_type == OptionType.CALL else p.add_put
            sign = 1 if pos.position_type == PositionType.LONG else -1
            add(pos.strike, T, vol, quantity=sign * pos.quantity)
        return p

    # --- Building ---------------------------------------------------------

    def _add_option(self, kind, strike, T, vol, quantity, entry_price):
        _check_quantity(quantity)
        model_price = float(batch.price(self.S, strike, self.r, T, vol, self.q, kind))
        if not (math.isfinite(model_price) and T > 0):
            raise ValueError(f"Invalid {kind} leg: strike={strike}, T={T}, vol={vol}")
        entry = _check_entry(model_price if entry_price is None else entry_price)
        self.legs.append(Leg(kind, float(quantity), entry, float(strike), float(T), float(vol)))
        return self

    def add_call(self, strike, T, vol, quantity=1.0, entry_price=None) -> "Portfolio":
        """Add calls. ``entry_price`` defaults to the model price now."""
        return self._add_option("call", strike, T, vol, quantity, entry_price)

    def add_put(self, strike, T, vol, quantity=1.0, entry_price=None) -> "Portfolio":
        """Add puts. ``entry_price`` defaults to the model price now."""
        return self._add_option("put", strike, T, vol, quantity, entry_price)

    def add_underlying(self, quantity=1.0, entry_price=None) -> "Portfolio":
        """Add shares of the underlying. ``entry_price`` defaults to spot."""
        _check_quantity(quantity)
        entry = _check_entry(self.S if entry_price is None else entry_price)
        self.legs.append(Leg("underlying", float(quantity), entry))
        return self

    # --- Valuation --------------------------------------------------------

    @property
    def options(self) -> list:
        return [leg for leg in self.legs if leg.is_option]

    @property
    def entry_cost(self) -> float:
        """Net amount paid to open: positive is a debit, negative a credit."""
        return math.fsum(leg.quantity * leg.entry_price for leg in self.legs)

    @property
    def horizon(self) -> float:
        """Years until the nearest option expiry, the furthest date that can be valued."""
        if not self.options:
            raise ValueError("Portfolio has no option legs.")
        return min(leg.T for leg in self.options)

    def _inputs(self, spot, days_forward, vol_shift):
        """Arguments of the C++ portfolio kernels."""
        if not self.legs:
            raise ValueError("Portfolio has no legs.")
        table = np.array([
            (_KIND_CODES[leg.kind], leg.quantity, leg.strike or 0.0, leg.T or 0.0, leg.vol or 0.0)
            for leg in self.legs
        ])
        elapsed = np.asarray(days_forward, dtype=float) / DAYS_PER_YEAR
        if not (elapsed >= 0).all():
            raise ValueError("days_forward must be non-negative.")
        # Past the first expiry the result would depend on the settlement price
        if self.options and (elapsed > self.horizon * (1 + 1e-9)).any():
            raise ValueError(
                f"days_forward is past the nearest expiry ({self.horizon * DAYS_PER_YEAR:g} days)."
            )
        return table, self.r, self.q, self.S if spot is None else spot, elapsed, vol_shift

    def value(self, spot=None, days_forward=0.0, vol_shift=0.0):
        """
        Mark-to-market value. All arguments broadcast, so grids are one call.

        Parameters:
            spot: Underlying price(s) (default: current spot)
            days_forward: Calendar days from now, up to the nearest expiry
            vol_shift: Added to every leg's vol, in vol units (0.01 = 1 point);
                a leg's shifted vol is floored at 0

        Returns:
            float for scalar arguments, otherwise numpy.ndarray
        """
        total = _batch.portfolio_value(*self._inputs(spot, days_forward, vol_shift))
        return total if total.ndim else float(total)

    def pnl(self, spot=None, days_forward=0.0, vol_shift=0.0):
        """Profit or loss against the entry prices; arguments as in ``value``."""
        return self.value(spot, days_forward, vol_shift) - self.entry_cost

    def greeks(self, spot=None, days_forward=0.0, vol_shift=0.0) -> dict:
        """
        Net delta, gamma, vega, theta, rho, vanna, volga and charm, in the units
        of ``optipricer.greeks``; arguments as in ``value``.
        """
        rows = _batch.portfolio_greeks(*self._inputs(spot, days_forward, vol_shift))
        if rows.ndim == 1:
            rows = rows.tolist()
        return dict(zip(_GREEK_NAMES, rows))

    def scenarios(self, spot_moves, vol_shifts=(0.0,), days_forward=0.0) -> np.ndarray:
        """
        Stress-test grid of P&L.

        Parameters:
            spot_moves: Relative moves of the underlying, e.g. [-0.05, 0, 0.05]
            vol_shifts: Volatility shifts, e.g. [-0.02, 0, 0.05]
            days_forward (float): Calendar days from now

        Returns:
            numpy.ndarray: P&L with shape (len(vol_shifts), len(spot_moves))
        """
        spots = self.S * (1.0 + np.atleast_1d(np.asarray(spot_moves, dtype=float)))
        shifts = np.atleast_1d(np.asarray(vol_shifts, dtype=float))
        return self.pnl(spots[None, :], days_forward, shifts[:, None])

    # --- Analytics --------------------------------------------------------

    def analytics(self) -> dict:
        """
        P&L profile at the nearest expiry.

        Exact when all options share one expiry. Otherwise the later legs are
        still curved at that date, so breakevens are refined numerically and max
        profit / loss are the extremes over 0 to a 6-sigma up-move (unlimited
        when the net call and underlying quantity leaves an open-ended tail).

        Returns:
            dict: the keys of ``strategies.payoff_analytics``, with
            ``net_premium`` being ``entry_cost``.
        """
        horizon_days = self.horizon * DAYS_PER_YEAR
        strikes = sorted({leg.strike for leg in self.options})
        slope = math.fsum(leg.quantity for leg in self.legs if leg.kind != "put")

        if len({leg.T for leg in self.options}) == 1:
            xs = [0.0] + strikes
            ys = self.pnl(np.array(xs), horizon_days).tolist()
        else:
            sd = max(leg.vol * math.sqrt(leg.T) for leg in self.options)
            top = max(strikes[-1], self.S) * math.exp(min(6 * sd, 3.0))
            xs = np.union1d(np.linspace(0.0, top, 4001), strikes)
            xs = self._insert_roots(xs, horizon_days)
            ys = self.pnl(xs, horizon_days)
            # The peak and trough usually fall between grid points: look closer around them
            near = [np.linspace(xs[max(i - 1, 0)], xs[min(i + 1, xs.size - 1)], 2001) for i in (ys.argmax(), ys.argmin())]
            xs = np.union1d(xs, np.concatenate(near))
            ys = self.pnl(xs, horizon_days).tolist()
            xs = xs.tolist()

        result = piecewise_linear_analytics(xs, ys, slope, self.entry_cost)
        return {"net_premium": self.entry_cost, **result, "spot": self.S}

    def _insert_roots(self, xs, days):
        """Add the P&L zeros between grid points, found by bisection on all of them at once."""
        ys = self.pnl(xs, days)
        i = np.nonzero(ys[:-1] * ys[1:] < 0)[0]
        if not i.size:
            return xs
        lo, hi, sign = xs[i], xs[i + 1], np.sign(ys[i])
        for _ in range(60):
            mid = 0.5 * (lo + hi)
            same = np.sign(self.pnl(mid, days)) == sign
            lo, hi = np.where(same, mid, lo), np.where(same, hi, mid)
        return np.union1d(xs, 0.5 * (lo + hi))

    def probability_of_profit(self, vol: float = None) -> float:
        """
        Risk-neutral probability that the P&L is positive at the nearest expiry.

        The underlying is lognormal with drift r - q. ``vol`` defaults to the
        volatility of the nearest-expiry leg whose strike is closest to spot.
        """
        T = self.horizon
        if vol is None:
            front = [leg for leg in self.options if leg.T == T]
            vol = min(front, key=lambda leg: abs(leg.strike - self.S)).vol
        sd = vol * math.sqrt(T)
        if not (math.isfinite(sd) and sd > 0):
            raise ValueError(f"vol must be positive, got: {vol}")
        mean = math.log(self.S) + (self.r - self.q - 0.5 * vol * vol) * T

        # P&L keeps one sign between consecutive breakevens and strikes
        strikes = [leg.strike for leg in self.options]
        edges = [0.0] + sorted(set(self.analytics()["breakevens"] + strikes))
        mids = [0.5 * (a + b) for a, b in zip(edges, edges[1:])] + [2.0 * edges[-1]]
        cdf = [0.0] + [norm_cdf((math.log(x) - mean) / sd) for x in edges[1:]] + [1.0]
        wins = self.pnl(np.array(mids), T * DAYS_PER_YEAR) > 1e-9 * max(1.0, abs(self.entry_cost))
        return math.fsum(b - a for a, b, win in zip(cdf, cdf[1:], wins) if win)

    def __repr__(self) -> str:
        return f"Portfolio(name={self.name!r}, S={self.S:g}, legs={len(self.legs)}, entry_cost={self.entry_cost:.4f})"


def _check_quantity(quantity):
    if not math.isfinite(quantity) or quantity == 0:
        raise ValueError(f"quantity must be finite and non-zero, got: {quantity}")


def _check_entry(entry_price):
    if not (math.isfinite(entry_price) and entry_price >= 0):
        raise ValueError(f"entry_price must be finite and non-negative, got: {entry_price}")
    return float(entry_price)


def as_portfolio(position) -> Portfolio:
    """Accept either a Portfolio or an OptionsStrategy."""
    if isinstance(position, Portfolio):
        return position
    if isinstance(position, OptionsStrategy):
        return Portfolio.from_strategy(position)
    raise TypeError(f"Expected a Portfolio or OptionsStrategy, got {type(position).__name__}")


__all__ = ["Leg", "Portfolio"]
