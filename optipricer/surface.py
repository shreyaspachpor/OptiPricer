"""
Volatility Surface module for OptiPricer.

Models implied volatility across strikes and expiries, enabling
interpolation and 3D visualization of the vol surface/smile.
"""

import numpy as np

from ._checks import warn_percent
from ._core.batch import surface_iv as _surface_iv


class VolatilitySurface:
    """
    Stores and interpolates implied volatility data across a grid of
    strikes and expiries (time to maturity).

    The surface can be constructed from raw IV data (e.g., from NSE option
    chain snapshots) and interpolates linearly in IV across strikes and
    linearly in total variance (sigma^2 * T) across expiries.

    Parameters:
        strikes (list[float]): Sorted list of strike prices
        expiries (list[float]): Sorted list of expiry times (in years)
        iv_matrix (list[list[float]]): 2D matrix of IVs, where
            iv_matrix[i][j] is the IV for expiries[i] and strikes[j].
            Shape: (len(expiries), len(strikes))
    """

    def __init__(self, strikes: list, expiries: list, iv_matrix: list):
        strikes, expiries = list(strikes), list(expiries)
        if not strikes or not expiries:
            raise ValueError("strikes and expiries must be non-empty.")
        if len(iv_matrix) != len(expiries):
            raise ValueError(
                f"iv_matrix has {len(iv_matrix)} rows but expected {len(expiries)} (one per expiry)."
            )
        for i, row in enumerate(iv_matrix):
            if len(row) != len(strikes):
                raise ValueError(
                    f"iv_matrix row {i} has {len(row)} columns but expected {len(strikes)} (one per strike)."
                )

        # float() also turns NumPy scalars into plain numbers; None is a missing quote
        strikes, expiries = [float(k) for k in strikes], [float(t) for t in expiries]
        iv_matrix = [[float("nan") if v is None else float(v) for v in row] for row in iv_matrix]
        for name, axis in (("strikes", strikes), ("expiries", expiries)):
            if not all(0 < x < float("inf") for x in axis) or len(set(axis)) != len(axis):
                raise ValueError(f"{name} must be positive, finite and unique, got: {axis}")
        ivs = [v for row in iv_matrix for v in row if v == v]
        if any(not 0 <= v < float("inf") for v in ivs):
            raise ValueError("Implied volatilities must be non-negative and finite (NaN if missing).")
        if ivs and max(ivs) > 5:
            warn_percent("iv", max(ivs))

        # Get sort indices to reorder the matrix
        strike_indices = sorted(range(len(strikes)), key=lambda k: strikes[k])
        expiry_indices = sorted(range(len(expiries)), key=lambda k: expiries[k])

        self.strikes = [strikes[i] for i in strike_indices]
        self.expiries = [expiries[i] for i in expiry_indices]
        
        # Re-sort matrix rows and columns
        self.iv_matrix = [
            [iv_matrix[r][c] for c in strike_indices]
            for r in expiry_indices
        ]
        if not any(v == v for row in self.iv_matrix for v in row):
            raise ValueError("iv_matrix contains no valid (non-NaN) values.")
        # Array copy for the C++ interpolation; build a new surface to change quotes
        self._grid = tuple(np.array(a, dtype=float) for a in (self.strikes, self.expiries, self.iv_matrix))

    @classmethod
    def from_chain_data(cls, chain_data: list) -> "VolatilitySurface":
        """
        Construct a VolatilitySurface from a list of chain snapshots.

        Parameters:
            chain_data (list[dict]): Each dict must have:
                - 'expiry' (float): Time to maturity in years
                - 'strikes' (list[float]): Strike prices
                - 'ivs' (list[float]): Implied volatilities matching strikes

        Returns:
            VolatilitySurface: Constructed surface object
        """
        if not chain_data:
            raise ValueError("chain_data must not be empty.")

        # Collect all unique strikes across all expiries
        all_strikes = set()
        for entry in chain_data:
            all_strikes.update(entry["strikes"])
        strikes = sorted(all_strikes)

        # Sort by expiry
        chain_data_sorted = sorted(chain_data, key=lambda x: x["expiry"])
        expiries = [entry["expiry"] for entry in chain_data_sorted]

        # Build the IV matrix, using NaN for missing data
        iv_matrix = []
        for entry in chain_data_sorted:
            iv_dict = dict(zip(entry["strikes"], entry["ivs"]))
            row = [iv_dict.get(k, float("nan")) for k in strikes]
            iv_matrix.append(row)

        return cls(strikes, expiries, iv_matrix)

    def get_iv(self, strike, expiry):
        """
        Get interpolated implied volatility for a given strike and expiry.

        Strike axis: linear in IV within each expiry slice, flat beyond the
        slice's first/last valid strike. Time axis: linear in total implied
        variance w = sigma^2 * T, sigma(T) = sqrt(w(T) / T). Outside the first
        / last expiry the vol is held flat (nearest expiry's vol).
        Missing (NaN) points are skipped per slice; slices with no valid points
        are ignored.

        Parameters:
            strike: Strike price(s) to query
            expiry: Time(s) to expiry in years (must be > 0); broadcasts with strike

        Returns:
            float for scalar arguments, otherwise numpy.ndarray

        Raises:
            ValueError: if expiry <= 0 or the surface has no valid IVs.
        """
        if not np.all(np.asarray(expiry) > 0):
            raise ValueError(f"expiry must be positive, got {expiry}.")
        iv = _surface_iv(*self._grid, strike, expiry)
        return iv if iv.ndim else float(iv)

    def smile(self, expiry_index: int = 0) -> tuple:
        """
        Extract a volatility smile (IV vs strike) for a specific expiry.

        Parameters:
            expiry_index (int): Index into the expiries list (default 0 = nearest expiry)

        Returns:
            tuple: (strikes, ivs) — two lists of equal length
        """
        if expiry_index < 0 or expiry_index >= len(self.expiries):
            raise IndexError(
                f"expiry_index {expiry_index} out of range [0, {len(self.expiries) - 1}]"
            )
        return list(self.strikes), list(self.iv_matrix[expiry_index])

    def term_structure(self, strike: float) -> tuple:
        """
        Extract the term structure (IV vs expiry) at the quoted strike nearest to ``strike``.

        Parameters:
            strike (float): The strike price to query

        Returns:
            tuple: (expiries, ivs) — two lists of equal length
        """
        si = self._find_nearest(self.strikes, strike)
        ivs = [self.iv_matrix[ei][si] for ei in range(len(self.expiries))]
        return list(self.expiries), ivs

    def calendar_arbitrage(self, tolerance: float = 1e-10) -> list:
        """
        Find calendar-arbitrage violations in the quoted grid.

        Total variance sigma^2 * T should not fall as expiry grows. This checks
        neighbouring valid quotes at the same strike, which is exact when the
        carry (r - q) is zero and a close approximation for short expiries.

        Returns:
            list[dict]: one entry per violation with 'strike', 'near_expiry',
            'far_expiry' and 'variance_drop' (> 0). Empty when the grid is clean.
        """
        violations = []
        for j, strike in enumerate(self.strikes):
            quotes = [
                (t, row[j] ** 2 * t)
                for t, row in zip(self.expiries, self.iv_matrix)
                if row[j] == row[j]
            ]
            for (t0, w0), (t1, w1) in zip(quotes, quotes[1:]):
                if w0 - w1 > tolerance:
                    violations.append(
                        {
                            "strike": strike,
                            "near_expiry": t0,
                            "far_expiry": t1,
                            "variance_drop": w0 - w1,
                        }
                    )
        return violations

    def plot(self, title: str = None):
        """Plot the surface as a static 3D mesh (matplotlib). See viz.interactive.surface."""
        from .viz.static import plot_surface

        return plot_surface(self, title=title)

    def plot_smile(self, expiry_index: int = 0, title: str = None):
        """Plot a static 2D volatility smile for one expiry (matplotlib)."""
        from .viz.static import plot_smile

        return plot_smile(self, expiry_index=expiry_index, title=title)

    @staticmethod
    def _find_nearest(sorted_list: list, value: float) -> int:
        """Find the index of the nearest element."""
        return min(range(len(sorted_list)), key=lambda i: abs(sorted_list[i] - value))

    def __repr__(self) -> str:
        return (
            f"VolatilitySurface(strikes=[{self.strikes[0]}...{self.strikes[-1]}], "
            f"expiries=[{self.expiries[0]:.4f}...{self.expiries[-1]:.4f}], "
            f"shape=({len(self.expiries)}, {len(self.strikes)}))"
        )


__all__ = ["VolatilitySurface"]
