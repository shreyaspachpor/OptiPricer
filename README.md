# OptiPricer

[![PyPI](https://img.shields.io/pypi/v/optipricer.svg)](https://pypi.org/project/optipricer/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![CI/CD](https://github.com/shreyaspachpor/OptiPricer/actions/workflows/ci.yml/badge.svg)](https://github.com/shreyaspachpor/OptiPricer/actions)

A high-performance options pricing, Greeks sensitivity, and strategy analysis library. OptiPricer combines the sheer speed of a C++ core with a clean, pythonic wrapper to deliver quick calculations and publication-quality charts. It is optimized for European-style stock and index options (such as those traded on the National Stock Exchange of India, NSE).

---

## Features

- **High-Performance C++ Core**: One set of C++ kernels behind every API. Array inputs run through SIMD code (AVX2 on x86-64 Linux, macOS and Windows, chosen at run time) on several threads, with the GIL released.
- **Array API**: `optipricer.batch` prices, differentiates and inverts millions of options per call, with NumPy broadcasting.
- **Portfolios**: Legs with their own volatility, expiry and entry price (skewed spreads, calendars, covered calls), with scenario grids and probability of profit.
- **Market Chain Analytics**: Implied forward, smile, expected move, put-call ratio and max pain from quoted premiums.
- **American Options**: Fast binomial pricing with early exercise.
- **Interactive Charts**: Self-contained HTML files with live sliders. No server, network or extra packages needed.
- **Pythonic Facade API**: Simple, clean one-liners for pricing, Greeks, and implied volatilities.
- **Continuous Dividend Yield Support** ($q$): Integrated across all model layers (crucial for pricing index options like NIFTY).
- **Implied Volatility (IV) Solver**: Fast, robust safeguarded Newton-Raphson with bisection bracketing on [1e-6, 50]; raises `ValueError` for prices outside no-arbitrage bounds and `RuntimeError` if it fails to converge.
- **First & Second-Order Greeks**: Full suite including Delta, Gamma, Vega, Theta, Rho, **Vanna**, **Volga**, and **Charm**.
- **Advanced Options Strategies**: Straddles, Strangles, debit and credit Spreads, Butterflies, Iron Butterflies and Iron Condors with full portfolio-level Greeks.
- **Option Chain Builder**: Generate broker-terminal-style option chains with prices, Greeks, and IVs across strikes.
- **Volatility Surface**: Build, interpolate, and visualize implied volatility surfaces across strikes and expiries.
- **NSE Helpers**: Round prices to the exchange tick size and compute contract values per lot.
- **Static Charts (matplotlib)**: Payoff profiles, Greek sensitivity curves, volatility smiles, and 3D vol surface plots.

---

## Installation

### Prerequisites
- Python 3.10 or higher
- Prebuilt wheels are published for Windows, Linux (x86_64) and macOS (Intel and Apple Silicon), so no compiler is needed on those platforms. Elsewhere pip builds from source and needs a C++14 compiler.

### Standard Install
```bash
pip install optipricer
```

### Install with Optional Dependencies
```bash
pip install optipricer[viz]    # Matplotlib, for static charts only
pip install optipricer[data]   # Pandas for DataFrames
pip install optipricer[all]    # Everything
```

---

## Quick Start

### 1. High-Level Facade API (One-Liners)

For rapid pricing and basic tasks, you can calculate option values directly:

```python
import optipricer

# Calculate Black-Scholes-Merton option price (with 3% continuous dividend yield)
call_price = optipricer.price(S=100.0, K=105.0, r=0.05, T=0.25, vol=0.25, q=0.03, option='call')
print(f"Call Option Price: INR {call_price:.2f}")

# Calculate all Greeks at once (returns a dictionary)
g = optipricer.greeks(S=100.0, K=105.0, r=0.05, T=0.25, vol=0.25, q=0.03)
print(f"Call Delta: {g['call_delta']:.4f} | Gamma: {g['gamma']:.4f} | Vega: {g['vega']:.4f}")
print(f"Vanna: {g['vanna']:.4f} | Volga: {g['volga']:.4f} | Charm: {g['call_charm']:.6f}")

# Calculate Implied Volatility given a market premium
iv = optipricer.implied_vol(market_price=3.20, S=100.0, K=105.0, r=0.05, T=0.25, q=0.03, option='call')
print(f"Solved Implied Volatility: {iv * 100:.2f}%")
```

Rates and volatilities are decimals (25% is `0.25`) and times are in years (30 days is `30/365`). A volatility above 5 or a rate above 1 triggers a warning, as it is probably a percentage. Strategies take `S, sigma, r, T, ...` while `price` takes `S, K, r, T, vol`, so keyword arguments are the safest choice.

---

### 2. Advanced Object-Oriented C++ API

For caching inputs, reusing setups, and performance-critical loops:

```python
from optipricer.models import BlackScholesModel, GreeksCalculator

# Instantiate the C++ model object (saves input verification overhead in tight loops)
model = BlackScholesModel(
    strike_price=105.0,
    volatility=0.25,
    risk_free_rate=0.05,
    time_to_maturity=0.25,
    underlying_price=100.0,
    dividend_yield=0.03
)

print(model)
# Output: BlackScholesModel(strike_price=105, volatility=0.25, risk_free_rate=0.05, time_to_maturity=0.25, underlying_price=100, dividend_yield=0.03)

# Calculate prices
print(f"Call Price: INR {model.call_price():.2f}")

# Calculate Greeks (including second-order)
greeks = GreeksCalculator(model)
print(f"Call Theta (per day decay): {greeks.call_theta():.4f}")
print(f"Vanna (dDelta/dVol): {greeks.vanna():.4f}")
print(f"Volga (dVega/dVol): {greeks.volga():.4f}")
print(f"Charm (delta decay/day): {greeks.call_charm():.6f}")
```

---

### 3. Option Trading Strategies

Model multi-leg options portfolios. Compute strategy net premiums, **complete portfolio-level Greeks**, and expiration payoffs:

```python
from optipricer.strategies import IronCondor

# Set up an Iron Condor strategy for NIFTY Index Options
ic = IronCondor(
    S=21500.0,
    sigma=0.16,      # Implied Volatility
    r=0.07,          # 7% Risk-Free Rate
    T=30 / 365.0,    # 30 days to expiration
    put_strike_long=21100,
    put_strike_short=21300,
    call_strike_short=21700,
    call_strike_long=21900,
    q=0.012          # NIFTY Dividend Yield
)

# Strategy value (negative represents net credit received)
print(f"Strategy Premium Value: INR {ic.total_value():.2f}")

# Full portfolio-level Greeks
print(f"Portfolio Delta: {ic.total_delta():.4f}")
print(f"Portfolio Gamma: {ic.total_gamma():.6f}")
print(f"Portfolio Vega:  {ic.total_vega():.4f}")
print(f"Portfolio Theta: {ic.total_theta():.4f}")
print(f"Portfolio Rho:   {ic.total_rho():.4f}")
```

Exact expiry analytics (breakevens, max profit/loss) are computed from the strikes, not a sampling grid:

```python
from optipricer.strategies import payoff_analytics

info = payoff_analytics(ic)   # also available as ic.analytics()
print(info["breakevens"])     # [21148.44..., 21851.55...]
print(info["max_profit"], info["max_loss"])   # 151.55..., -48.44...  (math.inf if unbounded)
print(info["net_premium"])    # total_value(): positive = debit, negative = credit
```

---

### 4. Option Chain Builder

Generate a broker-terminal-style option chain across multiple strikes:

```python
from optipricer.chain import OptionChain, generate_nifty_strikes

# Generate NIFTY-style strikes centered around spot
strikes = generate_nifty_strikes(spot=21500.0, step=100.0, count=11)

# Build the chain
chain = OptionChain(S=21500.0, r=0.07, T=30/365.0, strikes=strikes, vol=0.16, q=0.012)
data = chain.build()

# Print a summary
for row in data:
    print(f"K={row['strike']:>8.0f}  Call={row['call_price']:>8.2f}  Put={row['put_price']:>8.2f}  "
          f"Δc={row['call_delta']:>+.4f}  Δp={row['put_delta']:>+.4f}  Γ={row['gamma']:.6f}")

# Convert to pandas DataFrame (requires pip install pandas)
# df = chain.to_dataframe()
```

---

### 5. Volatility Surface

Build and interpolate implied volatility across strikes and expiries:

```python
from optipricer.surface import VolatilitySurface

# Construct from market data (e.g., two expiry slices)
chain_data = [
    {'expiry': 7/365,  'strikes': [21200, 21300, 21400, 21500, 21600, 21700, 21800],
     'ivs': [0.18, 0.17, 0.16, 0.155, 0.16, 0.17, 0.18]},
    {'expiry': 30/365, 'strikes': [21200, 21300, 21400, 21500, 21600, 21700, 21800],
     'ivs': [0.17, 0.165, 0.155, 0.15, 0.155, 0.165, 0.17]},
]
surface = VolatilitySurface.from_chain_data(chain_data)

# Interpolate IV at any (strike, expiry) point: linear in IV across strikes,
# linear in total variance (sigma^2*T) across expiries; NaN holes are skipped
iv = surface.get_iv(strike=21450, expiry=15/365)
print(f"Interpolated IV: {iv * 100:.2f}%")

# Extract a volatility smile for the nearest expiry
strikes, ivs = surface.smile(expiry_index=0)
```

---

### 6. NSE Helpers

```python
from optipricer import nse
from optipricer.strategies import LongCall

# Round a theoretical price to the NSE tick size (default 0.05)
print(nse.round_to_tick(100.023))   # 100.0

# Contract value of a strategy per lot. lot_size is required: NSE revises
# lot sizes periodically, so check the current value on nseindia.com.
position = LongCall(underlying_price=21500.0, volatility=0.16, risk_free_rate=0.07,
                    time_to_maturity=30/365.0, strike=21500.0, dividend_yield=0.012)
print(f"Contract value: INR {nse.contract_value(position, lot_size=75):,.2f}")
```

---

### 7. Arrays

Pass arrays to `optipricer.batch` instead of looping in Python. Inputs broadcast like NumPy; elements that cannot be computed (a missing or arbitrageable quote) come back as NaN instead of raising.

```python
import numpy as np
from optipricer import batch

spots = np.linspace(90, 110, 1_000_000)
prices = batch.price(spots, 100, r=0.05, T=0.25, vol=0.2)
gamma = batch.greeks(spots, 100, r=0.05, T=0.25, vol=0.2)["gamma"]
vols = batch.implied_vol(prices, spots, 100, r=0.05, T=0.25)

# A spot x volatility grid
grid = batch.price(np.linspace(90, 110, 50)[:, None], 100, 0.05, 0.25, np.linspace(0.1, 0.4, 30))
```

---

### 8. Portfolios

`strategies` assume one volatility and one expiry. `Portfolio` gives each leg its own. Quantities are signed: negative is short.

```python
from optipricer import Portfolio

calendar = (
    Portfolio(S=100, r=0.05, name="Calendar spread")
    .add_call(100, T=30/365, vol=0.22, quantity=-1)
    .add_call(100, T=90/365, vol=0.20, quantity=1)      # entry_price=... to use your fill
)

calendar.pnl(spot=[95, 100, 105], days_forward=10, vol_shift=0.01)
calendar.greeks()                                       # net delta, gamma, vega, theta, ...
calendar.analytics()                                    # breakevens, max profit / loss at the nearest expiry
calendar.probability_of_profit()                        # risk-neutral
calendar.scenarios(spot_moves=[-0.05, 0, 0.05], vol_shifts=[-0.02, 0, 0.05])  # P&L grid

Portfolio.from_strategy(ic)                             # convert an existing strategy
```

---

### 9. Market Chain Analytics

Volatilities are solved against the forward implied by put-call parity, so no spot or dividend estimate is needed.

```python
from optipricer import MarketChain

chain = MarketChain(T=30/365, r=0.07, strikes=strikes, call_prices=calls, put_prices=puts,
                    call_oi=call_oi, put_oi=put_oi)     # open interest is optional
chain.forward, chain.atm_vol(), chain.expected_move()
chain.max_pain(), chain.pcr()
surface = VolatilitySurface.from_chain_data([chain.smile()])   # one entry per expiry
surface.calendar_arbitrage()                                   # quotes whose total variance falls with expiry
```

---

### 10. American Options

```python
from optipricer import american

american.price(S=100, K=110, r=0.05, T=1.0, vol=0.2, option="put")
american.early_exercise_premium(S=100, K=110, r=0.05, T=1.0, vol=0.2, option="put")
```

---

## Interactive Charts

Each chart is one HTML file you can open, e-mail or embed. In Jupyter it displays itself.

```python
from optipricer import viz

viz.explore(calendar).show()                     # opens the browser
viz.explore(ic, lot_size=75).save("condor.html") # accepts strategies and portfolios
viz.surface(surface).show()                      # rotatable 3D surface and smiles
viz.lines(x, {"Bid": bid, "Ask": ask}).show()    # zoomable; built for millions of points
```

`explore` shows P&L now and at expiry, Greeks across spot, a spot-by-date P&L map and a scenario table. Sliders for spot, date and volatility reprice the position in the browser. Pages follow the system's light or dark mode, with a button to switch.

The design uses [daisyUI](https://daisyui.com) (MIT) and [Lucide](https://lucide.dev) icons (ISC), bundled into each file. `tools/vendor_ui.py` refreshes them.

---

## Static Charts

Matplotlib charts for reports and papers (`pip install optipricer[viz]`):

```python
import optipricer.viz
import matplotlib.pyplot as plt

# 1. Strategy P&L chart: expiry profile with profit/loss zones, breakevens, max
#    profit/loss, spot, strikes along the top, plus Black-Scholes "Today (T+0)"
#    and any `days_forward` curves. The x-range auto-fits the strikes and spot.
fig = optipricer.viz.plot_payoff(ic, days_forward=[15])
fig.savefig("nifty_iron_condor_payoff.png", dpi=150)
plt.close(fig)
# Options: underlying_range=..., title=..., show_today=False, show_gross=True,
#          show_breakevens=False, show_spot=False, show_annotations=False, range_sigmas=2.0

# 2. Plot Greek sensitivity (e.g. Call Delta vs. Underlying Asset Price)
optipricer.viz.plot_greek_sensitivity(
    greek_name='delta',
    variable_name='underlying_price',
    variable_range=range(80, 130),
    S=100.0, K=105.0, r=0.05, T=0.25, vol=0.25, q=0.03,
    option_type='call'
)
plt.savefig("call_delta_vs_spot.png")
plt.close()

# 3. Plot 3D volatility surface
surface.plot()
plt.savefig("vol_surface.png")
plt.close()

# 4. Plot 2D volatility smile
surface.plot_smile(expiry_index=0)
plt.savefig("vol_smile.png")
plt.close()
```

---

## Greeks Reference

OptiPricer computes both first-order and second-order sensitivity measures:

| Greek | Symbol | Description | Available On |
| :--- | :--- | :--- | :--- |
| **Delta** | Δ | Price sensitivity to underlying | Call/Put, Strategy |
| **Gamma** | Γ | Delta sensitivity to underlying | Shared, Strategy |
| **Vega** | ν | Price change per 1 percentage-point (0.01) change in volatility | Shared, Strategy |
| **Theta** | Θ | Time decay per calendar day (annual theta / 365) | Call/Put, Strategy |
| **Rho** | ρ | Price change per 1 percentage-point (0.01) change in the risk-free rate | Call/Put, Strategy |
| **Vanna** | ∂Δ/∂σ | Delta sensitivity to volatility | Shared, Strategy |
| **Volga** | ∂²V/∂σ² | Vega convexity (Vomma) | Shared, Strategy |
| **Charm** | ∂Δ/∂t | Delta decay over time (per day) | Call/Put, Strategy |

---

## Performance Benchmarks

Run the benchmark suite on your machine:

```bash
python benchmarks/benchmark.py
```

Example results (v0.4.0, Python 3.13, 4-core Linux cloud VM with AVX2):

| Operation | Pure Python | OptiPricer | Speedup |
| :--- | :--- | :--- | :--- |
| **Price**, one call | 457 ns | 391 ns | 1.2x |
| **Price**, array of 1M | | 5.1 ns each | **~90x** |
| **Implied volatility**, one call | 3,007 ns | 1,285 ns | 2.3x |
| **Implied volatility**, array of 1M | | 19 ns each | **~155x** |
| **All 12 Greeks**, array of 1M | | 9 ns each | |
| **Four-leg P&L grid**, 1000 x 1000 | | 31 ms in total | |
| **American option**, 500 steps | | 113 µs | |

A single call is dominated by the cost of crossing from Python to C++. To get the speed of the C++ core, pass arrays to `optipricer.batch` or `Portfolio` rather than looping.

---

## Project Structure

```
OptiPricer/
├── include/optipricer/      # C++ header-only library
│   ├── kernel.hpp            # Black-Scholes formulas and IV solver (the reference)
│   ├── simd.hpp              # Block (SIMD) versions of the kernels
│   ├── american.hpp          # Binomial tree for American options
│   ├── models.hpp, greeks.hpp, strategies.hpp   # Object API
│   └── validation.hpp, utils.hpp
├── src/bindings/             # Pybind11 bindings, one file per submodule
├── optipricer/               # Python package
│   ├── api.py                # price, greeks, implied_vol
│   ├── batch.py              # The same for arrays
│   ├── portfolio.py          # Multi-expiry, multi-volatility portfolios
│   ├── strategies.py         # Named strategies and payoff analytics
│   ├── market.py             # Analytics on quoted chains
│   ├── chain.py, surface.py, american.py, nse.py, models.py
│   ├── viz/                  # interactive.py (HTML), static.py (matplotlib), assets/ (JS, CSS)
│   └── _core.pyi             # Type stubs for the C++ module
├── tests/python/             # Pytest test suite
├── benchmarks/               # Performance benchmarks
├── examples/                 # Usage examples and notebooks
└── .github/workflows/        # CI (tests) and release (wheels + PyPI) pipelines
```

---

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
