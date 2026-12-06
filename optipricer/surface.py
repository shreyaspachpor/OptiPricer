"""
Volatility Surface module for OptiPricer.

Models implied volatility across strikes and expiries, enabling
interpolation and 3D visualization of the vol surface/smile.
"""

import numpy as np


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

    def _slice_iv(self, ei: int, strike: float):
        """IV of expiry slice ei at strike: linear in vol across the slice's
        valid (non-NaN) strikes, flat beyond them. None if no valid points."""
        pts = [(k, v) for k, v in zip(self.strikes, self.iv_matrix[ei]) if v == v]
        if not pts:
            return None
        ks, vs = zip(*pts)
        return float(np.interp(strike, ks, vs))

    def get_iv(self, strike: float, expiry: float) -> float:
        """
        Get interpolated implied volatility for a given strike and expiry.

        Strike axis: linear in IV within each expiry slice, flat beyond the
        slice's first/last valid strike. Time axis: linear in total implied
        variance w = sigma^2 * T, sigma(T) = sqrt(w(T) / T). Outside the first
        / last expiry the vol is held flat (nearest expiry's vol).
        Missing (NaN) points are skipped per slice; slices with no valid points
        are ignored.

        Parameters:
            strike (float): Strike price to query
            expiry (float): Time to expiry in years (must be > 0)

        Returns:
            float: Interpolated implied volatility

        Raises:
            ValueError: if expiry <= 0 or the surface has no valid IVs.
        """
        if not expiry > 0:
            raise ValueError(f"expiry must be positive, got {expiry}.")

        slices = []
        for ei, t in enumerate(self.expiries):
            iv = self._slice_iv(ei, strike)
            if iv is not None:
                slices.append((t, iv))
        if not slices:
            raise ValueError("surface contains no valid implied volatilities.")

        if expiry <= slices[0][0]:
            return slices[0][1]
        if expiry >= slices[-1][0]:
            return slices[-1][1]

        for (t0, v0), (t1, v1) in zip(slices, slices[1:]):
            if t0 <= expiry <= t1:
                if t1 == t0:
                    return v0
                w0, w1 = v0 * v0 * t0, v1 * v1 * t1
                w = w0 + (w1 - w0) * (expiry - t0) / (t1 - t0)
                return float(np.sqrt(max(w, 0.0) / expiry))
        return slices[-1][1]  # unreachable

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
        Extract the term structure (IV vs expiry) for a specific strike.

        Parameters:
            strike (float): The strike price to query

        Returns:
            tuple: (expiries, ivs) — two lists of equal length
        """
        si = self._find_nearest(self.strikes, strike)
        ivs = [self.iv_matrix[ei][si] for ei in range(len(self.expiries))]
        return list(self.expiries), ivs

    def plot(self, title: str = None):
        """
        Plot the volatility surface as a 3D mesh.

        Returns:
            matplotlib.figure.Figure: The generated figure
        """
        try:
            import matplotlib.pyplot as plt
            from mpl_toolkits.mplot3d import Axes3D  # noqa: F401
            import numpy as np
        except ImportError:
            raise ImportError(
                "matplotlib and numpy are required for plotting.\n"
                "Install with: pip install matplotlib numpy"
            )

        strikes_arr = np.array(self.strikes)
        expiries_arr = np.array(self.expiries)
        S, E = np.meshgrid(strikes_arr, expiries_arr)
        IV = np.array(self.iv_matrix) * 100  # Convert to percentage

        fig = plt.figure(figsize=(12, 8))
        ax = fig.add_subplot(111, projection="3d")
        surf = ax.plot_surface(
            S,
            E * 365,
            IV,
            cmap="viridis",
            alpha=0.85,
            edgecolor="none",
            antialiased=True,
        )

        ax.set_xlabel("Strike Price (K)", fontsize=11, labelpad=12)
        ax.set_ylabel("Days to Expiry", fontsize=11, labelpad=12)
        ax.set_zlabel("Implied Volatility (%)", fontsize=11, labelpad=12)
        ax.set_title(
            title or "Implied Volatility Surface",
            fontsize=14,
            fontweight="bold",
            pad=20,
        )

        fig.colorbar(surf, ax=ax, shrink=0.5, aspect=10, label="IV (%)")
        plt.tight_layout()
        return fig

    def plot_smile(self, expiry_index: int = 0, title: str = None):
        """
        Plot a 2D volatility smile for a specific expiry.

        Returns:
            matplotlib.figure.Figure: The generated figure
        """
        try:
            import matplotlib.pyplot as plt
        except ImportError:
            raise ImportError(
                "matplotlib and numpy are required for plotting.\n"
                "Install with: pip install matplotlib numpy"
            )

        strikes, ivs = self.smile(expiry_index)
        days = self.expiries[expiry_index] * 365

        plt.figure(figsize=(10, 6))
        plt.plot(
            strikes,
            [iv * 100 for iv in ivs],
            "o-",
            color="#9b59b6",
            linewidth=2.5,
            markersize=6,
            label=f"{days:.0f}-day smile",
        )
        plt.title(
            title or f"Volatility Smile ({days:.0f} DTE)",
            fontsize=14,
            fontweight="bold",
            pad=15,
        )
        plt.xlabel("Strike Price (K)", fontsize=11, labelpad=10)
        plt.ylabel("Implied Volatility (%)", fontsize=11, labelpad=10)
        plt.grid(True, linestyle=":", alpha=0.6)
        plt.legend(frameon=True, facecolor="white", edgecolor="none")
        plt.tight_layout()
        return plt.gcf()

    @staticmethod
    def _find_bracket(sorted_list: list, value: float) -> int:
        """Find the index i such that sorted_list[i] <= value < sorted_list[i+1]."""
        if value <= sorted_list[0]:
            return 0
        if value >= sorted_list[-1]:
            return len(sorted_list) - 1
        for i in range(len(sorted_list) - 1):
            if sorted_list[i] <= value < sorted_list[i + 1]:
                return i
        return len(sorted_list) - 2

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
