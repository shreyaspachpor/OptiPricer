"""
Charts: ``interactive`` (self-contained HTML, no extra dependencies) and
``static`` (matplotlib, needs ``pip install optipricer[viz]``).
"""

from . import interactive, static
from .interactive import explore, lines, surface
from .static import _strategy_value_at, plot_greek_sensitivity, plot_payoff, plot_smile, plot_surface

__all__ = [
    "interactive",
    "static",
    "explore",
    "lines",
    "surface",
    "plot_payoff",
    "plot_greek_sensitivity",
    "plot_surface",
    "plot_smile",
]
