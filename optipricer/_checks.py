"""Messages for the most common input mistakes. Only runs once something looks wrong."""

import sys
import warnings


def warn_percent(name: str, value: float) -> None:
    """Warn that a rate or volatility looks like a percentage. Also called from C++."""
    level, frame = 2, sys._getframe(1)
    while frame.f_back and frame.f_globals.get("__name__", "").split(".")[0] == "optipricer":
        level, frame = level + 1, frame.f_back  # point at the user's line, not ours
    warnings.warn(
        f"{name}={value:g} means {value * 100:,.0f}%. If you meant {value:g}%, pass {value / 100:g}.",
        UserWarning,
        stacklevel=level,
    )


def number_error(function: str, hint: str, **arguments):
    """A readable TypeError for the first argument that is not a single number, or None."""
    for name, value in arguments.items():
        if isinstance(value, (str, bytes)) or value is None:
            return TypeError(f"{function}: {name} must be a number, got {value!r}")
        if hasattr(value, "__len__") and getattr(value, "ndim", 1) > 0:
            return TypeError(f"{function} takes single numbers, but {name} is a {type(value).__name__}. {hint}")
        if not (hasattr(value, "__float__") or hasattr(value, "__index__")):
            return TypeError(f"{function}: {name} must be a number, got {value!r}")
    return None
