"""One-line scalar functions: price, greeks and implied_vol. See batch for arrays."""

from ._checks import number_error
from ._core.models import calculate_implied_volatility, european_greeks, european_price


def is_call(option: str) -> bool:
    """True for 'call', False for 'put'; ValueError for anything else."""
    if not isinstance(option, str):
        raise TypeError(f"option must be 'call' or 'put', got: {option!r}")
    opt = option.lower().strip()
    if opt not in ("call", "put"):
        raise ValueError(f"Invalid option type: '{option}'. Must be 'call' or 'put'.")
    return opt == "call"


def price(
    S: float,
    K: float,
    r: float,
    T: float,
    vol: float,
    q: float = 0.0,
    option: str = "call",
) -> float:
    """
    Calculate the Black-Scholes-Merton option price.

    Parameters:
        S (float): Current price of the underlying asset
        K (float): Strike price of the option
        r (float): Annualized risk-free interest rate (e.g. 0.05 for 5%)
        T (float): Time to maturity in years (e.g. 0.25 for 3 months)
        vol (float): Annualized volatility of the underlying asset (e.g. 0.20 for 20%)
        q (float): Annualized continuous dividend yield (default 0.0)
        option (str): Option type, either 'call' or 'put' (default 'call')

    Returns:
        float: Calculated option price
    """
    call = is_call(option)
    try:
        return european_price(S, K, r, T, vol, q, call)
    except TypeError as error:
        raise number_error("price", "Use optipricer.batch.price for arrays.", S=S, K=K, r=r, T=T, vol=vol, q=q) or error from None


def greeks(S: float, K: float, r: float, T: float, vol: float, q: float = 0.0) -> dict:
    """
    Calculate option sensitivity measures (Greeks) for both call and put options.
    Includes first-order Greeks (Delta, Gamma, Vega, Theta, Rho) and
    second-order Greeks (Vanna, Volga, Charm).

    Parameters:
        S (float): Current price of the underlying asset
        K (float): Strike price of the option
        r (float): Annualized risk-free interest rate
        T (float): Time to maturity in years
        vol (float): Annualized volatility
        q (float): Annualized continuous dividend yield (default 0.0)

    Returns:
        dict: A dictionary containing all computed Greeks:
              First-order: 'call_delta', 'put_delta', 'gamma', 'vega', 'call_theta', 'put_theta', 'call_rho', 'put_rho'
              Second-order: 'vanna', 'volga', 'call_charm', 'put_charm'
    """
    try:
        return european_greeks(S, K, r, T, vol, q)
    except TypeError as error:
        raise number_error("greeks", "Use optipricer.batch.greeks for arrays.", S=S, K=K, r=r, T=T, vol=vol, q=q) or error from None


def implied_vol(
    market_price: float,
    S: float,
    K: float,
    r: float,
    T: float,
    q: float = 0.0,
    option: str = "call",
    tol: float = 1e-6,
    max_iter: int = 100,
) -> float:
    """
    Calculate the implied volatility of an option given its market price.

    Parameters:
        market_price (float): Market price of the option
        S (float): Current price of the underlying asset
        K (float): Strike price of the option
        r (float): Annualized risk-free interest rate
        T (float): Time to maturity in years
        q (float): Annualized continuous dividend yield (default 0.0)
        option (str): Option type, either 'call' or 'put' (default 'call')
        tol (float): Volatility tolerance (default 1e-6; the solver tightens it to at most 1e-10)
        max_iter (int): Maximum number of iterations for solver (default 100)

    Returns:
        float: Solved implied volatility (e.g. 0.25 for 25%)

    Raises:
        ValueError: invalid inputs (non-finite rate, etc.), or a price outside
            the no-arbitrage bounds / at the bound (no unique implied vol).
        RuntimeError: the solver did not converge within max_iter iterations.
    """
    call = is_call(option)
    try:
        return calculate_implied_volatility(
            market_price,
            strike_price=K,
            risk_free_rate=r,
            time_to_maturity=T,
            underlying_price=S,
            dividend_yield=q,
            is_call=call,
            tol=tol,
            max_iter=max_iter,
        )
    except TypeError as error:
        raise number_error(
            "implied_vol", "Use optipricer.batch.implied_vol for arrays.",
            market_price=market_price, S=S, K=K, r=r, T=T, q=q,
        ) or error from None


__all__ = ["price", "greeks", "implied_vol"]
