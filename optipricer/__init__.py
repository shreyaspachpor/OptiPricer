"""
OptiPricer: A high-performance options pricing and analysis library.
Optimized for European-style stock and index options.
"""

from importlib import import_module as _import_module
from importlib.metadata import PackageNotFoundError, version as _pkg_version

try:
    __version__ = _pkg_version("optipricer")
except PackageNotFoundError:  # running from a source checkout without install
    __version__ = "0+unknown"

from . import american, batch, models, nse, strategies
from .api import greeks, implied_vol, price
from .chain import OptionChain
from .market import MarketChain
from .portfolio import Leg, Portfolio
from .surface import VolatilitySurface


# viz is loaded on first access, to keep `import optipricer` light.
def __getattr__(name):
    if name == "viz":
        return _import_module(".viz", __name__)
    raise AttributeError(f"module 'optipricer' has no attribute {name!r}")


__all__ = [
    "__version__",
    "price",
    "greeks",
    "implied_vol",
    "american",
    "batch",
    "models",
    "nse",
    "strategies",
    "viz",
    "Leg",
    "MarketChain",
    "OptionChain",
    "Portfolio",
    "VolatilitySurface",
]
