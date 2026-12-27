"""Static matplotlib charts."""

import numpy as np

from .. import batch
from ..strategies import OptionType, PositionType, payoff_analytics

def _fmt(x):
    """Compact number format for chart labels."""
    return f"{x:,.0f}" if abs(x) >= 1000 else f"{x:,.2f}"


def _pyplot():
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        raise ImportError(
            "matplotlib is required for static charts.\n"
            "Install it with: pip install optipricer[viz]\n"
            "The charts in optipricer.viz.interactive do not need it."
        ) from None
    return plt


def _strategy_value_at(strategy, S, T_rem):
    """
    Mark-to-market value of a strategy at underlying price(s) S with T_rem years
    left. Expired legs use intrinsic value; volatility, rate and dividend yield
    are the strategy's.
    """
    total = 0.0
    for pos in strategy.get_positions():
        total = total + (1.0 if pos.position_type == PositionType.LONG else -1.0) * pos.quantity * batch.price(
            S,
            pos.strike,
            strategy.get_risk_free_rate(),
            max(T_rem, 0.0),
            strategy.get_volatility(),
            strategy.get_dividend_yield(),
            "call" if pos.option_type == OptionType.CALL else "put",
        )
    return total


def _default_range(strategy, analytics, range_sigmas):
    """Range covering strikes, spot and finite breakevens, padded by
    range_sigmas * S * sigma * sqrt(T) (at least 25% of the covered span)."""
    strikes = [p.strike for p in strategy.get_positions()]
    spot = analytics["spot"]
    pts = strikes + [spot] + list(analytics["breakevens"])
    lo, hi = min(pts), max(pts)
    move = spot * strategy.get_volatility() * strategy.get_time_to_maturity() ** 0.5
    pad = max(range_sigmas * move, 0.25 * (hi - lo), 0.02 * spot)
    return np.linspace(max(0.0, lo - pad), hi + pad, 400)


def plot_payoff(
    strategy,
    underlying_range=None,
    title=None,
    days_forward=None,
    show_today=True,
    show_gross=False,
    show_breakevens=True,
    show_spot=True,
    show_annotations=True,
    range_sigmas=2.0,
    ax=None,
):
    """
    Plots the profit/loss profile of an options strategy: the exact expiry P&L
    (with profit/loss shading), optional before-expiry curves, breakevens,
    max profit / max loss, the current spot and the strikes.

    Parameters:
        strategy: An instance of optipricer.strategies.OptionsStrategy
        underlying_range (iterable, optional): Underlying prices to evaluate. By
            default the range covers all strikes, the spot and the breakevens,
            padded by ``range_sigmas * S * sigma * sqrt(T)``.
        title (str, optional): Custom title for the plot
        days_forward (list of int, optional): Extra P&L curves priced that many
            calendar days from now (T reduced by d/365; legs with no time left
            use intrinsic value), e.g. [7, 15].
        show_today (bool): Draw the "Today (T+0)" Black-Scholes curve.
        show_gross (bool): Draw the gross (before premium) expiry payoff.
        show_breakevens, show_spot, show_annotations (bool): Toggle breakeven
            markers, the spot marker, and the max profit / max loss labels.
        range_sigmas (float): Padding of the default range, in 1-sigma moves.
        ax (matplotlib Axes, optional): Draw on this axes instead of a new figure.

    Returns:
        matplotlib.figure.Figure
    """
    plt = _pyplot()

    positions = strategy.get_positions()
    if not positions:
        raise ValueError("Strategy has no positions to plot.")

    info = payoff_analytics(strategy)
    spot = info["spot"]
    strikes = sorted({pos.strike for pos in positions})
    T0 = strategy.get_time_to_maturity()

    if underlying_range is None:
        xs = _default_range(strategy, info, range_sigmas)
        # include the kinks exactly so the shading meets zero at breakevens
        extra = [k for k in strikes + info["breakevens"] + [spot] if xs[0] <= k <= xs[-1]]
        xs = np.unique(np.concatenate([xs, extra]))
    else:
        xs = np.array(underlying_range, dtype=float)

    entry_cost = info["net_premium"]
    payoffs = _strategy_value_at(strategy, xs, 0.0)
    net_profits = payoffs - entry_cost

    if ax is None:
        fig = plt.figure(figsize=(11, 6.5))
        ax = fig.add_subplot(111)
    else:
        fig = ax.figure

    if show_gross:
        ax.plot(xs, payoffs, "--", color="#7f7f7f", label="Payoff at Expiry (Gross)",
                alpha=0.7, linewidth=1.2)
    ax.plot(xs, net_profits, color="#1f77b4", label="Net Profit / Loss (Expiry)",
            linewidth=2.5, zorder=4)
    ax.axhline(0, color="#2c3e50", linestyle="-", linewidth=1.2, alpha=0.7)
    ax.fill_between(xs, net_profits, 0, where=(net_profits > 0),
                    facecolor="#2ecc71", alpha=0.2, label="Profit Zone")
    ax.fill_between(xs, net_profits, 0, where=(net_profits < 0),
                    facecolor="#e74c3c", alpha=0.2, label="Loss Zone")

    # Before-expiry curves (Black-Scholes repricing, same vol / rate / yield)
    curves = []
    if show_today:
        curves.append(("Today (T+0)", 0, "#8e44ad"))
    shades = ["#e67e22", "#16a085", "#c0392b", "#2c3e50"]
    for n, d in enumerate(days_forward or []):
        curves.append((f"T+{int(d)} days", d, shades[n % len(shades)]))
    all_y = [net_profits]
    for label, d, color in curves:
        T_rem = T0 - d / 365.0
        ys = _strategy_value_at(strategy, xs, T_rem) - entry_cost
        all_y.append(ys)
        ax.plot(xs, ys, color=color, linewidth=1.8, label=label, zorder=3,
                linestyle="-" if d == 0 else "-.")

    # y-limits from visible curves and finite max profit / loss
    ymin = min(float(np.min(y)) for y in all_y)
    ymax = max(float(np.max(y)) for y in all_y)
    if show_annotations:
        for v in (info["max_profit"], info["max_loss"]):
            if np.isfinite(v):
                ymin, ymax = min(ymin, v), max(ymax, v)
    ymin, ymax = min(ymin, 0.0), max(ymax, 0.0)
    margin = 0.14 * ((ymax - ymin) or 1.0)
    ax.set_ylim(ymin - margin, ymax + margin)
    ax.set_xlim(float(np.min(xs)), float(np.max(xs)))

    xlo, xhi = ax.get_xlim()
    ylo, yhi = ax.get_ylim()
    bbox = dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="none", alpha=0.85)

    if show_annotations:
        for key, name, color, va, dy in (
            ("max_profit", "Max profit", "#1e8449", "bottom", 4),
            ("max_loss", "Max loss", "#b03a2e", "top", -4),
        ):
            v = info[key]
            if np.isfinite(v):
                ax.axhline(v, color=color, linestyle="--", linewidth=1, alpha=0.8)
                ax.annotate(f"{name}: {_fmt(v)}", xy=(0.012, v), xycoords=("axes fraction", "data"),
                            xytext=(0, dy), textcoords="offset points", ha="left", va=va,
                            color=color, fontsize=9, fontweight="bold")
            else:
                top = key == "max_profit"
                ax.annotate(f"{name}: Unlimited",
                            xy=(0.988, 0.97 if top else 0.03), xycoords="axes fraction",
                            ha="right", va="top" if top else "bottom", color=color,
                            fontsize=9, fontweight="bold", bbox=bbox)

    if show_breakevens:
        for be in info["breakevens"]:
            if xlo <= be <= xhi:
                ax.axvline(be, color="#d35400", linestyle="--", linewidth=1.2, alpha=0.9)
                ax.plot([be], [0], "o", color="#d35400", markersize=6, zorder=5)
                ax.annotate(f"BE {_fmt(be)}", xy=(be, 0.0), xycoords=("data", "axes fraction"),
                            xytext=(0, -27), textcoords="offset points",
                            ha="center", va="top", annotation_clip=False,
                            color="#d35400", fontsize=9, fontweight="bold", bbox=bbox, zorder=6)

    if show_spot and xlo <= spot <= xhi:
        ax.axvline(spot, color="#2c3e50", linestyle="-", linewidth=1.2, alpha=0.6)
        ax.annotate(f"Spot {_fmt(spot)}", xy=(spot, 0.0), xycoords=("data", "axes fraction"),
                    xytext=(0, 5), textcoords="offset points", ha="center", va="bottom",
                    color="#2c3e50", fontsize=9, fontweight="bold", bbox=bbox, zorder=6)
        if show_today:
            ax.plot([spot], [_strategy_value_at(strategy, spot, T0) - entry_cost], "o",
                    color="#8e44ad", markersize=6, zorder=6)

    # Strike labels along the top, staggered over rows so close strikes never overlap
    row_end = []  # right edge (axes fraction) of the last label per row
    width = 0.075  # approx label width in axes fraction
    for k in strikes:
        if not (xlo <= k <= xhi):
            continue
        ax.axvline(k, color="#95a5a6", linestyle=":", alpha=0.6, linewidth=1)
        fx = (k - xlo) / (xhi - xlo)
        row = next((i for i, e in enumerate(row_end) if fx - width / 2 > e), len(row_end))
        if row == len(row_end):
            row_end.append(0.0)
        row_end[row] = fx + width / 2
        ax.annotate(f"{k:,.2f}".rstrip("0").rstrip("."), xy=(fx, 1.0), xycoords="axes fraction",
                    xytext=(0, 3 + 13 * row), textcoords="offset points",
                    ha="center", va="bottom", fontsize=8.5, color="#566573")
    ax.annotate("Strikes", xy=(0.0, 1.0), xycoords="axes fraction", xytext=(0, 3),
                textcoords="offset points", ha="right", va="bottom", fontsize=8.5,
                color="#95a5a6", style="italic")

    ax.set_title(title or f"Strategy Profile: {strategy.get_name()}", fontsize=14,
                 fontweight="bold", pad=18 + 13 * max(len(row_end) - 1, 0))
    ax.set_xlabel("Underlying Asset Price (S)", fontsize=11, labelpad=26 if show_breakevens else 10)
    ax.set_ylabel("Profit / Loss (\u20b9)", fontsize=11, labelpad=10)
    ax.grid(True, linestyle=":", alpha=0.6)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.22 if show_breakevens else -0.12), ncol=4, frameon=False, fontsize=9)

    fig.tight_layout()
    return fig


def plot_greek_sensitivity(
    greek_name: str,
    variable_name: str,
    variable_range,
    S: float,
    K: float,
    r: float,
    T: float,
    vol: float,
    q: float = 0.0,
    option_type: str = "call",
    title=None,
):
    """
    Plots the sensitivity of a Greek measure to changes in a specific model parameter.
    For example, Call Delta vs. Underlying Price, or Vega vs. Volatility.

    Parameters:
        greek_name (str): One of 'delta', 'gamma', 'vega', 'theta', 'rho', 'vanna', 'volga', 'charm'
        variable_name (str): One of 'underlying_price', 'volatility', 'time_to_maturity' (the variable on the X-axis)
        variable_range (iterable): Values of the variable to plot on the X-axis
        S, K, r, T, vol, q: Reference Black-Scholes parameters
        option_type (str): 'call' or 'put' (for Delta, Theta, Rho which depend on option type)
        title (str, optional): Custom title
    """
    plt = _pyplot()

    greek = greek_name.lower().strip()
    var = variable_name.lower().strip()
    opt = option_type.lower().strip()

    if var not in ("underlying_price", "volatility", "time_to_maturity"):
        raise ValueError(
            f"Unknown variable_name: {variable_name!r}. Must be one of "
            "'underlying_price', 'volatility', 'time_to_maturity'."
        )
    if opt not in ("call", "put"):
        raise ValueError(f"Invalid option_type: {option_type!r}. Must be 'call' or 'put'.")
    if greek not in ("delta", "gamma", "vega", "theta", "rho", "vanna", "volga", "charm"):
        raise ValueError(f"Unknown Greek: {greek_name}")

    x_vals = np.array(variable_range, dtype=float)
    inputs = {"underlying_price": S, "volatility": vol, "time_to_maturity": T, var: x_vals}
    values = batch.greeks(
        inputs["underlying_price"], K, r, inputs["time_to_maturity"], inputs["volatility"], q
    )
    y_vals = values[greek if greek in values else f"{opt}_{greek}"]
    if np.isnan(y_vals).any():
        raise ValueError("Invalid model inputs: some points could not be computed.")

    plt.figure(figsize=(10, 6))
    plt.plot(
        x_vals,
        y_vals,
        color="#9b59b6",
        linewidth=2.5,
        label=f"{opt.capitalize()} {greek.capitalize()}",
    )
    plt.title(
        title
        or f"Greek Analysis: {greek.capitalize()} vs {var.replace('_', ' ').title()}",
        fontsize=14,
        fontweight="bold",
        pad=15,
    )
    plt.xlabel(var.replace("_", " ").capitalize(), fontsize=11, labelpad=10)
    plt.ylabel(f"Greek Value ({greek.capitalize()})", fontsize=11, labelpad=10)
    plt.grid(True, linestyle=":", alpha=0.6)
    plt.legend(frameon=True, facecolor="white", edgecolor="none")

    plt.tight_layout()
    return plt.gcf()


def plot_surface(surface, title=None):
    """Plot a VolatilitySurface as a 3D mesh. Returns the matplotlib Figure."""
    plt = _pyplot()
    strikes_arr = np.array(surface.strikes)
    expiries_arr = np.array(surface.expiries)
    S, E = np.meshgrid(strikes_arr, expiries_arr)
    IV = np.array(surface.iv_matrix) * 100  # Convert to percentage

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


def plot_smile(surface, expiry_index=0, title=None):
    """Plot one expiry of a VolatilitySurface. Returns the matplotlib Figure."""
    plt = _pyplot()
    strikes, ivs = surface.smile(expiry_index)
    days = surface.expiries[expiry_index] * 365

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


__all__ = ["plot_payoff", "plot_greek_sensitivity", "plot_surface", "plot_smile"]
