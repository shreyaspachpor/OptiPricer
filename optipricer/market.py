"""Analytics on a quoted option chain: forward, smile, expected move, PCR and max pain."""

import math

import numpy as np

from . import batch


class MarketChain:
    """
    Market quotes of one expiry.

    Parameters:
        T (float): Time to expiry in years
        r (float): Annualized risk-free rate
        strikes: Strike prices, any order
        call_prices, put_prices: Option premiums per strike; use NaN if not quoted
        call_oi, put_oi (optional): Open interest per strike, for max_pain and pcr

    Volatilities are solved against the forward implied by put-call parity, so
    no spot price or dividend estimate is needed.
    """

    def __init__(self, T, r, strikes, call_prices, put_prices, call_oi=None, put_oi=None):
        if not 0 < T <= 100:
            raise ValueError(f"T must be positive and at most 100 years, got: {T}")
        if not math.isfinite(r):
            raise ValueError(f"r must be finite, got: {r}")
        strikes = np.asarray(strikes, dtype=float)
        if strikes.ndim != 1 or strikes.size == 0:
            raise ValueError("strikes must be a non-empty one-dimensional sequence.")
        if not (np.isfinite(strikes) & (strikes > 0)).all() or np.unique(strikes).size != strikes.size:
            raise ValueError("strikes must be positive and unique.")

        order = np.argsort(strikes)

        def column(values, name):
            if values is None:
                return None
            values = np.array(values, dtype=float)
            values[np.isinf(values)] = np.nan  # not a quote
            if values.shape != strikes.shape:
                raise ValueError(f"{name} must have one value per strike.")
            return values[order]

        self.T = float(T)
        self.r = float(r)
        self.strikes = strikes[order]
        self.call_prices = column(call_prices, "call_prices")
        self.put_prices = column(put_prices, "put_prices")
        self.call_oi = column(call_oi, "call_oi")
        self.put_oi = column(put_oi, "put_oi")

    @property
    def forward(self) -> float:
        """
        Forward price implied by put-call parity, K + e^(rT) (C - P): the median
        over the five strikes where call and put prices are closest.
        """
        gap = self.call_prices - self.put_prices
        quoted = np.nonzero((self.call_prices > 0) & (self.put_prices > 0))[0]
        if quoted.size == 0:
            raise ValueError("No strike has both a call and a put price.")
        near = quoted[np.argsort(np.abs(gap[quoted]))[:5]]
        return float(np.median(self.strikes[near] + math.exp(self.r * self.T) * gap[near]))

    def implied_vols(self) -> np.ndarray:
        """
        One implied volatility per strike, from the out-of-the-money option
        (put below the forward, call at or above it). NaN where it has no valid quote.
        """
        F = self.forward
        use_call = self.strikes >= F
        quotes = np.where(use_call, self.call_prices, self.put_prices)
        # The discounted forward acts as a spot price that pays no dividend
        spot = F * math.exp(-self.r * self.T)
        return batch.implied_vol(
            quotes, spot, self.strikes, self.r, self.T, option=np.where(use_call, "call", "put")
        )

    def atm_vol(self) -> float:
        """Implied volatility at the forward, linear between the quoted strikes."""
        ivs = self.implied_vols()
        ok = np.isfinite(ivs)
        if not ok.any():
            raise ValueError("No implied volatility could be solved.")
        return float(np.interp(self.forward, self.strikes[ok], ivs[ok]))

    def expected_move(self) -> float:
        """One-standard-deviation move to expiry, in price units: F * vol * sqrt(T)."""
        return self.forward * self.atm_vol() * math.sqrt(self.T)

    def _open_interest(self):
        if self.call_oi is None or self.put_oi is None:
            raise ValueError("call_oi and put_oi are required.")
        return np.nan_to_num(self.call_oi), np.nan_to_num(self.put_oi)

    def pcr(self) -> float:
        """Put-call ratio of open interest (inf when there is no call open interest)."""
        calls, puts = (oi.sum() for oi in self._open_interest())
        return float(puts / calls) if calls else math.inf

    def max_pain(self) -> float:
        """The strike at which option holders would collect the least at expiry."""
        calls, puts = self._open_interest()
        settle = self.strikes[:, None]
        payout = np.maximum(settle - self.strikes, 0) @ calls + np.maximum(self.strikes - settle, 0) @ puts
        return float(self.strikes[np.argmin(payout)])

    def smile(self) -> dict:
        """This expiry in the format of ``VolatilitySurface.from_chain_data``."""
        return {"expiry": self.T, "strikes": self.strikes.tolist(), "ivs": self.implied_vols().tolist()}

    def __repr__(self) -> str:
        return (
            f"MarketChain(T={self.T:.4f}, strikes=[{self.strikes[0]:g}...{self.strikes[-1]:g}], "
            f"n={self.strikes.size})"
        )


__all__ = ["MarketChain"]
