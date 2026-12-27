"""
Interactive charts as self-contained HTML files.

The page draws on canvas and needs no network, server or Python package, so a
saved chart can be e-mailed and opened anywhere. In Jupyter, a chart shows
itself when it is the last expression of a cell.
"""

import base64
import html
import json
import math
import webbrowser
from importlib.resources import files
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from ..portfolio import DAYS_PER_YEAR, as_portfolio

MAX_SERIES = 8  # the palette has eight distinguishable colours


class InteractiveChart:
    """An HTML chart. Use ``save(path)``, ``show()``, or display it in Jupyter."""

    def __init__(self, kind, title, data, height):
        self.title = title
        self._kind = kind
        self._data = data
        self._height = height

    def to_html(self) -> str:
        """The complete HTML document."""
        assets = files(__package__) / "assets"

        def read(name):
            return (assets / name).read_text(encoding="utf-8")

        styles = read("vendor/daisyui.css") + read("style.css")
        scripts = "\n".join(read(f"{name}.js") for name in ("vendor/icons", "model", "plot", self._kind))
        # "<" is escaped so that no string in the data can close the script element
        data = json.dumps(self._data, allow_nan=False).replace("<", "\\u003c")
        return (
            '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"<title>{html.escape(self.title)}</title>\n<style>\n{styles}</style>\n</head>\n<body>\n"
            f'<main id="app"></main>\n<script id="data" type="application/json">{data}</script>\n'
            f"<script>\n{scripts}\n</script>\n</body>\n</html>\n"
        )

    def save(self, path) -> Path:
        """Write the chart to an HTML file and return its path."""
        path = Path(path)
        path.write_text(self.to_html(), encoding="utf-8")
        return path

    def show(self) -> Path:
        """Open the chart in the default browser, from a temporary file."""
        with NamedTemporaryFile("w", suffix=".html", prefix="optipricer-", delete=False, encoding="utf-8") as f:
            f.write(self.to_html())
        path = Path(f.name)
        webbrowser.open(path.as_uri())
        return path

    def _repr_html_(self) -> str:
        return (
            f'<iframe srcdoc="{html.escape(self.to_html())}" title="{html.escape(self.title)}" '
            f'style="width:100%;height:{self._height}px;border:0"></iframe>'
        )


def _finite(value):
    """JSON has no infinity or NaN: send null."""
    return float(value) if math.isfinite(value) else None


def explore(position, title=None, lot_size=1, currency="₹", range_sigmas=2.0) -> InteractiveChart:
    """
    Strategy explorer: P&L now and at expiry, Greeks across spot, and a
    spot-by-time P&L map, with live sliders for spot, date and volatility.

    Parameters:
        position: A ``Portfolio`` or any ``OptionsStrategy``
        title (str, optional): Defaults to the position's name
        lot_size (float): Multiplies every amount and Greek (default 1)
        currency (str): Prefix for amounts
        range_sigmas (float): Half-width of the initial price range, in
            standard deviations to the nearest expiry
    """
    if not (math.isfinite(lot_size) and lot_size > 0):
        raise ValueError(f"lot_size must be positive, got: {lot_size}")
    p = as_portfolio(position)
    info = p.analytics()
    try:
        pop = p.probability_of_profit()
    except ValueError:  # zero volatility: no distribution to integrate
        pop = None

    points = [p.S, *info["breakevens"], *(leg.strike for leg in p.options)]
    # A far breakeven should not flatten everything else
    points = [x for x in points if 0.5 * p.S <= x <= 1.5 * p.S] or [p.S]
    vol = max(leg.vol for leg in p.options)
    sd = p.S * vol * math.sqrt(p.horizon)
    pad = max(0.15 * (max(points) - min(points)), 0.01 * p.S)
    data = {
        "title": title or p.name,
        "currency": currency,
        "S": p.S,
        "r": p.r,
        "q": p.q,
        "horizonDays": p.horizon * DAYS_PER_YEAR,
        "mixedExpiries": len({leg.T for leg in p.options}) > 1,
        "range": [
            max(0.0, min(min(points) - pad, p.S - range_sigmas * sd)),
            max(max(points) + pad, p.S + range_sigmas * sd),
        ],
        "legs": [
            {
                "kind": leg.kind,
                "quantity": leg.quantity * lot_size,
                "entry": leg.entry_price,
                "strike": leg.strike,
                "T": leg.T,
                "vol": leg.vol,
            }
            for leg in p.legs
        ],
        "netPremium": info["net_premium"] * lot_size,
        "maxProfit": _finite(info["max_profit"] * lot_size),
        "maxLoss": _finite(info["max_loss"] * lot_size),
        "breakevens": info["breakevens"],
        "pop": pop,
    }
    return InteractiveChart("explore", data["title"], data, height=1900)


def surface(vol_surface, title="Implied volatility surface") -> InteractiveChart:
    """
    Rotatable 3D view of a ``VolatilitySurface``, with the smile of each expiry.
    Missing (NaN) quotes are left as holes.
    """
    data = {
        "title": title,
        "strikes": [float(k) for k in vol_surface.strikes],
        "days": [float(t) * DAYS_PER_YEAR for t in vol_surface.expiries],
        "iv": [[_finite(v) for v in row] for row in vol_surface.iv_matrix],
    }
    return InteractiveChart("surface", title, data, height=1300)


def _encode(values) -> str:
    return base64.b64encode(np.ascontiguousarray(values, dtype="<f4")).decode("ascii")


def lines(x, series, title="Chart", x_label="", y_label="") -> InteractiveChart:
    """
    Zoomable line chart that stays smooth with millions of points.

    Parameters:
        x: Increasing x values
        series: One array of y values, or a dict of name -> array (up to 8).
            NaN leaves a gap.
        title, x_label, y_label (str): Labels

    Values are stored in single precision (about 7 significant digits).
    """
    if not isinstance(series, dict):
        series = {y_label or "Value": series}
    if not 1 <= len(series) <= MAX_SERIES:
        raise ValueError(f"Expected 1 to {MAX_SERIES} series, got {len(series)}.")
    x = np.asarray(x, dtype=float)
    if x.ndim != 1 or x.size < 2:
        raise ValueError("x must be one-dimensional with at least 2 values.")
    steps = np.diff(x)
    if not (np.isfinite(x).all() and (steps > 0).all()):
        raise ValueError("x must be finite and strictly increasing.")

    encoded = []
    for name, y in series.items():
        y = np.asarray(y, dtype=float)
        if y.shape != x.shape:
            raise ValueError(f"Series {name!r} must have one value per x.")
        encoded.append({"name": str(name), "y": _encode(np.where(np.isfinite(y), y, np.nan))})

    step = (x[-1] - x[0]) / (x.size - 1)
    # Offsets from x[0] keep precision for large values such as timestamps
    uniform = np.allclose(steps, step, rtol=1e-6, atol=0)
    data = {
        "title": title,
        "xLabel": x_label,
        "yLabel": y_label,
        "n": int(x.size),
        "x0": float(x[0]),
        "dx": float(step),
        "xOffsets": None if uniform else _encode(x - x[0]),
        "series": encoded,
    }
    return InteractiveChart("lines", title, data, height=720)


__all__ = ["InteractiveChart", "explore", "surface", "lines"]
