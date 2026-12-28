"""
Option Chain builder for OptiPricer.

Generates a complete options chain (prices, Greeks, IVs) for a set of strikes,
similar to what a broker terminal displays.
"""

import math

from . import batch
from .models import BlackScholesModel


class OptionChain:
    """
    Generates a full option chain for a given underlying, similar to
    what is displayed on a broker terminal or NSE website.

    Each row contains call/put prices, all first and second-order Greeks,
    and can optionally solve implied volatilities from market data.

    Parameters:
        S (float): Current underlying price
        r (float): Risk-free rate (annualized)
        T (float): Time to expiry in years
        q (float): Continuous dividend yield (default 0.0)
        strikes (list[float]): List of strike prices to include
        vol (float, optional): Flat volatility to use for all strikes (if not using per-strike IVs)
        iv_map (dict, optional): Mapping of strike -> implied volatility (overrides flat vol)
    """

    def __init__(
        self,
        S: float,
        r: float,
        T: float,
        strikes: list,
        vol: float = 0.20,
        q: float = 0.0,
        iv_map: dict = None,
    ):
        strikes = [float(k) for k in strikes]
        if not strikes:
            raise ValueError("strikes list must not be empty.")

        self.S = S
        self.r = r
        self.T = T
        self.q = q
        self.strikes = sorted(strikes)
        self.vol = vol
        self.iv_map = iv_map or {}
        self._chain = None  # Lazily computed

    def build(self) -> list:
        """
        Build the full option chain.

        Returns:
            list[dict]: A list of dictionaries, one per strike, each containing
                        prices and Greeks for both call and put.
        """
        vols = [float(self.iv_map.get(k, self.vol)) for k in self.strikes]
        # The array kernels report bad inputs as NaN; the model raises instead
        for strike, vol in zip(self.strikes, vols):
            BlackScholesModel(strike, vol, self.r, self.T, self.S, self.q)

        market = (self.S, self.strikes, self.r, self.T, vols, self.q)
        columns = {
            "strike": self.strikes,
            "iv": vols,
            "call_price": batch.price(*market, option="call").tolist(),
            "put_price": batch.price(*market, option="put").tolist(),
            **{name: v.tolist() for name, v in batch.greeks(*market).items()},
        }
        self._chain = [dict(zip(columns, row)) for row in zip(*columns.values())]
        return self._chain

    def to_dict(self) -> list:
        """
        Return the chain as a list of dicts (no external dependencies).

        Returns:
            list[dict]: The full option chain data.
        """
        if self._chain is None:
            self.build()
        return self._chain

    def to_dataframe(self):
        """
        Return the chain as a pandas DataFrame.

        Returns:
            pandas.DataFrame: Option chain with strikes as rows and metrics as columns.

        Raises:
            ImportError: If pandas is not installed.
        """
        try:
            import pandas as pd
        except ImportError:
            raise ImportError(
                "pandas is required for to_dataframe().\n"
                "Install it with: pip install pandas"
            )

        if self._chain is None:
            self.build()
        return pd.DataFrame(self._chain).set_index("strike")

    def atm_strike(self) -> float:
        """
        Find the at-the-money (ATM) strike — the one closest to current spot.

        Returns:
            float: The ATM strike price.
        """
        return min(self.strikes, key=lambda k: abs(k - self.S))

    def summary(self) -> dict:
        """
        Return a summary of the chain: ATM strike, ATM prices, IV and delta.

        Returns:
            dict: Summary statistics of the chain.
        """
        if self._chain is None:
            self.build()

        atm = self.atm_strike()
        atm_row = next(r for r in self._chain if r["strike"] == atm)

        return {
            "underlying": self.S,
            "atm_strike": atm,
            "atm_call_price": atm_row["call_price"],
            "atm_put_price": atm_row["put_price"],
            "atm_iv": atm_row["iv"],
            "atm_call_delta": atm_row["call_delta"],
            "atm_gamma": atm_row["gamma"],
            "num_strikes": len(self.strikes),
            "min_strike": self.strikes[0],
            "max_strike": self.strikes[-1],
        }

    def __repr__(self) -> str:
        return (
            f"OptionChain(S={self.S}, T={self.T:.4f}, "
            f"strikes=[{self.strikes[0]}...{self.strikes[-1]}], "
            f"n={len(self.strikes)})"
        )


def generate_nifty_strikes(spot: float, step: float = 50.0, count: int = 21) -> list:
    """
    Generate NIFTY-style strike prices centered around the spot price.

    Parameters:
        spot (float): Current NIFTY spot price
        step (float): Strike interval (default 50 for NIFTY)
        count (int): Total number of strikes (default 21 for ±10 strikes)

    Returns:
        list[float]: Sorted list of strike prices
    """
    if not (math.isfinite(spot) and spot > 0 and math.isfinite(step) and step > 0):
        raise ValueError(f"spot and step must be positive, got: {spot}, {step}")
    if count < 1:
        raise ValueError(f"count must be at least 1, got: {count}")
    atm = round(spot / step) * step
    half = count // 2
    return [atm + (i - half) * step for i in range(count)]


__all__ = ["OptionChain", "generate_nifty_strikes"]
