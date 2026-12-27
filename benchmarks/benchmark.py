"""Time OptiPricer against pure Python. Run: python benchmarks/benchmark.py"""

import math
import time

import numpy as np

import optipricer as op

# --- Pure Python Implementation for Comparison ---

def py_norm_cdf(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))

def py_norm_pdf(x):
    return (1.0 / math.sqrt(2.0 * math.pi)) * math.exp(-0.5 * x * x)

def py_bs_price(S, K, r, T, vol, q=0.0, is_call=True):
    if T <= 0 or vol <= 0:
        discounted_s = S * math.exp(-q * T)
        discounted_k = K * math.exp(-r * T)
        if is_call:
            return max(discounted_s - discounted_k, 0.0)
        else:
            return max(discounted_k - discounted_s, 0.0)
            
    d1 = (math.log(S / K) + (r - q + 0.5 * vol * vol) * T) / (vol * math.sqrt(T))
    d2 = d1 - vol * math.sqrt(T)
    
    discount_factor = math.exp(-r * T)
    div_discount = math.exp(-q * T)
    
    if is_call:
        return S * div_discount * py_norm_cdf(d1) - K * discount_factor * py_norm_cdf(d2)
    else:
        return K * discount_factor * py_norm_cdf(-d2) - S * div_discount * py_norm_cdf(-d1)

def py_implied_vol(market_price, S, K, r, T, q=0.0, is_call=True, tol=1e-6, max_iter=100):
    discount_factor = math.exp(-r * T)
    div_discount = math.exp(-q * T)
    
    if is_call:
        min_price = max(S * div_discount - K * discount_factor, 0.0)
        max_price = S * div_discount
    else:
        min_price = max(K * discount_factor - S * div_discount, 0.0)
        max_price = K * discount_factor
        
    if market_price < min_price or market_price > max_price:
        raise ValueError("Price is outside bounds.")
        
    low = 1e-10
    high = 10.0
    sigma = 0.5
    
    for i in range(max_iter):
        price = py_bs_price(S, K, r, T, sigma, q, is_call)
        diff = price - market_price
        
        if abs(diff) < tol:
            return sigma
            
        d1_val = (math.log(S / K) + (r - q + 0.5 * sigma * sigma) * T) / (sigma * math.sqrt(T))
        vega = S * div_discount * py_norm_pdf(d1_val) * math.sqrt(T)
        
        sigma_new = -1.0
        if vega > 1e-8:
            sigma_new = sigma - diff / vega
            
        if sigma_new <= low or sigma_new >= high:
            if diff > 0:
                high = sigma
            else:
                low = sigma
            sigma = 0.5 * (low + high)
        else:
            if diff > 0:
                high = sigma
            else:
                low = sigma
            sigma = sigma_new
            
        if abs(high - low) < tol:
            return 0.5 * (low + high)
            
    return sigma

# --- Benchmarks ---

def best(func, calls=1, repeat=5):
    """Seconds per call: the fastest of several runs."""
    times = []
    for _ in range(repeat):
        t0 = time.perf_counter()
        for _ in range(calls):
            func()
        times.append(time.perf_counter() - t0)
    return min(times) / calls


def show(name, seconds, items=1, baseline=None):
    each = seconds / items
    speedup = f"{baseline / each:8.1f}x" if baseline else " " * 9
    print(f"{name:<44}{seconds * 1e6:>14,.2f} us{each * 1e9:>12,.1f} ns/item{speedup}")
    return each


def main():
    S, K, r, T, vol, q = 100.0, 95.0, 0.05, 0.5, 0.25, 0.02
    quote = 9.87
    n = 1_000_000
    spots = np.linspace(50, 150, n)
    quotes = op.batch.price(spots, 100, r, T, vol, q)
    condor = op.Portfolio.from_strategy(op.strategies.IronCondor(S, vol, r, T, 80, 90, 110, 120, q=q))
    axis = np.linspace(70, 130, 1000)

    print("Price")
    base = show("  pure Python", best(lambda: py_bs_price(S, K, r, T, vol, q), 20000))
    show("  optipricer.price", best(lambda: op.price(S, K, r, T, vol, q), 20000), 1, base)
    show("  batch.price, 1M spots", best(lambda: op.batch.price(spots, 100, r, T, vol, q)), n, base)

    print("Implied volatility")
    base = show("  pure Python", best(lambda: py_implied_vol(quote, S, K, r, T, q), 2000))
    show("  optipricer.implied_vol", best(lambda: op.implied_vol(quote, S, K, r, T, q), 5000), 1, base)
    show("  batch.implied_vol, 1M quotes", best(lambda: op.batch.implied_vol(quotes, spots, 100, r, T, q)), n, base)

    print("Greeks (all 12)")
    show("  optipricer.greeks", best(lambda: op.greeks(S, K, r, T, vol, q), 5000))
    show("  batch.greeks, 1M spots", best(lambda: op.batch.greeks(spots, 100, r, T, vol, q)), n)

    print("Four-leg portfolio")
    show("  Portfolio.value", best(condor.value, 2000))
    show("  Portfolio.pnl, 1000 x 1000 grid",
         best(lambda: condor.pnl(axis[:, None], 0, np.linspace(-0.05, 0.05, 1000)), repeat=3), n)

    print("American put (500 steps)")
    show("  american.price", best(lambda: op.american.price(S, K, r, T, vol, q, "put"), 100))

    if not op._core._use_avx2(True):
        print("No AVX2 on this machine")
        return
    print("AVX2 code against plain code, 1M items")
    for name, func in {
        "price": lambda: op.batch.price(spots, 100, r, T, vol, q),
        "implied_vol": lambda: op.batch.implied_vol(quotes, spots, 100, r, T, q),
        "greeks": lambda: op.batch.greeks(spots, 100, r, T, vol, q),
    }.items():
        op._core._use_avx2(False)
        base = show(f"  batch.{name}, plain", best(func), n)
        op._core._use_avx2(True)
        show(f"  batch.{name}, AVX2", best(func), n, base)


if __name__ == "__main__":
    main()
