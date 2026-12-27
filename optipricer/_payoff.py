"""Analytics of piecewise-linear expiry P&L, shared by strategies and portfolios."""

import math


def piecewise_linear_analytics(xs, ys, slope, premium=0.0) -> dict:
    """
    Breakevens, max profit and max loss of a P&L that is linear between the
    points (xs, ys) and continues with ``slope`` beyond the last one.

    xs must be sorted and start at 0. ``premium`` only sets the rounding scale.
    """
    eps = 1e-9 * max(1.0, max(abs(y) for y in ys), abs(premium))
    flat = abs(slope) <= 1e-12

    roots = []
    for x0, x1, y0, y1 in zip(xs, xs[1:], ys, ys[1:]):
        if abs(y1) <= eps:
            continue  # flat at zero, or reported as the start of the next segment
        if abs(y0) <= eps:
            if x0 > 0:
                roots.append(x0)
        elif y0 * y1 < 0:
            roots.append(x0 + (x1 - x0) * (-y0) / (y1 - y0))

    last_x, last_y = xs[-1], ys[-1]
    if abs(last_y) <= eps:
        if last_x > 0 and (not flat or abs(ys[-2]) > eps):
            roots.append(last_x)
    elif not flat and last_y * slope < 0:
        roots.append(last_x - last_y / slope)

    breakevens = []
    for root in sorted(roots):
        if not breakevens or root - breakevens[-1] > 1e-9 * max(1.0, root):
            breakevens.append(float(root))

    return {
        "breakevens": breakevens,
        "max_profit": math.inf if slope > 1e-12 else float(max(ys)),
        "max_loss": -math.inf if slope < -1e-12 else float(min(ys)),
    }
