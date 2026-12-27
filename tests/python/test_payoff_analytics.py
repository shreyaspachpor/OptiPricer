"""Tests for strategies.payoff_analytics and the upgraded viz.plot_payoff."""
import math

import pytest

import optipricer
from optipricer.strategies import (
    BullCallSpread,
    IronCondor,
    LongCall,
    LongStraddle,
    ShortPut,
    payoff_analytics,
)

S, SIGMA, R, T = 100.0, 0.25, 0.05, 0.25


def test_long_call():
    c = LongCall(S, SIGMA, R, T, 100.0)
    a = payoff_analytics(c)
    prem = c.total_value()
    assert a["net_premium"] == pytest.approx(prem)
    assert a["breakevens"] == pytest.approx([100.0 + prem])
    assert a["max_profit"] == math.inf
    assert a["max_loss"] == pytest.approx(-prem)
    assert a["spot"] == 100.0
    assert c.analytics() == a  # attached as a method on C++ classes


def test_short_put_quantity():
    p = ShortPut(S, SIGMA, R, T, 95.0, quantity=3.0)
    a = payoff_analytics(p)
    prem = p.total_value()  # negative: credit received
    assert prem < 0
    # per-unit credit = -prem/3; breakeven = K - credit
    assert a["breakevens"] == pytest.approx([95.0 + prem / 3.0])
    assert a["max_profit"] == pytest.approx(-prem)
    assert a["max_loss"] == pytest.approx(-95.0 * 3.0 - prem)  # S_T=0: -3K + credit


def test_short_put_max_loss_at_zero():
    p = ShortPut(S, SIGMA, R, T, 95.0, quantity=3.0)
    a = payoff_analytics(p)
    assert a["max_loss"] == pytest.approx(p.payoff_at_expiration(0.0) - p.total_value())


def test_long_straddle_two_breakevens():
    st = LongStraddle(S, SIGMA, R, T, 100.0)
    a = payoff_analytics(st)
    prem = st.total_value()
    assert a["breakevens"] == pytest.approx([100.0 - prem, 100.0 + prem])
    assert a["max_profit"] == math.inf
    assert a["max_loss"] == pytest.approx(-prem)


def test_bull_call_spread():
    sp = BullCallSpread(S, SIGMA, R, T, 95.0, 110.0, quantity=2.0)
    a = payoff_analytics(sp)
    prem = sp.total_value()
    assert a["breakevens"] == pytest.approx([95.0 + prem / 2.0])
    assert a["max_profit"] == pytest.approx(2.0 * 15.0 - prem)
    assert a["max_loss"] == pytest.approx(-prem)
    assert sp.analytics() == a  # Python subclass gets the method too


def test_iron_condor_hand_computed():
    ic = IronCondor(21500.0, 0.16, 0.07, 30 / 365.0, 21100, 21300, 21700, 21900, q=0.012)
    a = payoff_analytics(ic)
    credit = -ic.total_value()
    assert credit > 0
    assert a["breakevens"] == pytest.approx([21300 - credit, 21700 + credit])
    assert a["max_profit"] == pytest.approx(credit)
    assert a["max_loss"] == pytest.approx(-(200.0 - credit))
    # exact kinks: P&L is zero at breakevens
    for be in a["breakevens"]:
        assert ic.payoff_at_expiration(be) - ic.total_value() == pytest.approx(0.0, abs=1e-9)


def test_pnl_matches_viz_definition():
    ic = IronCondor(100.0, 0.2, 0.05, 0.25, 80, 90, 110, 120, quantity=2.0)
    a = payoff_analytics(ic)
    for s in (0.0, 85.0, 100.0, 125.0):
        pnl = ic.payoff_at_expiration(s) - ic.total_value()
        assert a["max_loss"] - 1e-9 <= pnl <= a["max_profit"] + 1e-9


def test_import_does_not_need_matplotlib():
    import subprocess
    import sys

    code = (
        "import sys; sys.modules['matplotlib']=None; import optipricer; "
        "from optipricer.strategies import payoff_analytics"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


def test_today_curve_zero_at_spot():
    pytest.importorskip("matplotlib")
    from optipricer import viz

    ic = IronCondor(100.0, 0.2, 0.05, 0.25, 80, 90, 110, 120)
    # value today minus premium paid is exactly 0 at the current spot
    assert viz._strategy_value_at(ic, 100.0, ic.get_time_to_maturity()) - ic.total_value() == pytest.approx(
        0.0, abs=1e-9
    )
    # and matches the library model for every leg at other prices
    lc = LongCall(100.0, 0.2, 0.05, 0.25, 105.0)
    m = optipricer.models.BlackScholesModel(105.0, 0.2, 0.05, 0.2, 97.0, 0.0)
    assert viz._strategy_value_at(lc, 97.0, 0.2) == pytest.approx(m.call_price(), abs=1e-9)
    # expired legs use intrinsic value
    assert viz._strategy_value_at(lc, 110.0, 0.0) == pytest.approx(5.0)


def _lines(ax):
    return {ln.get_label(): ln for ln in ax.get_lines()}


def test_plot_payoff_iron_condor():
    pytest.importorskip("matplotlib")
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ic = IronCondor(21500.0, 0.16, 0.07, 30 / 365.0, 21100, 21300, 21700, 21900, q=0.012)
    fig = optipricer.viz.plot_payoff(ic, days_forward=[15])
    ax = fig.axes[0]
    a = payoff_analytics(ic)

    xlo, xhi = ax.get_xlim()
    assert xlo < 21100 and xhi > 21900
    assert (xhi - xlo) < 0.25 * 21500

    vlines = [ln.get_xdata()[0] for ln in ax.get_lines() if len(ln.get_xdata()) == 2
              and ln.get_xdata()[0] == ln.get_xdata()[1]]
    for be in a["breakevens"]:
        assert any(v == pytest.approx(be) for v in vlines)
    assert any(v == pytest.approx(21500.0) for v in vlines)

    labels = [ln.get_label() for ln in ax.get_lines()]
    assert "Today (T+0)" in labels and "T+15 days" in labels
    texts = [t.get_text() for t in ax.texts]
    assert any(t.startswith("Max profit") for t in texts)
    assert any(t.startswith("Max loss") for t in texts)
    plt.close(fig)


def test_plot_payoff_unlimited_and_custom_range():
    pytest.importorskip("matplotlib")
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig = optipricer.viz.plot_payoff(LongCall(S, SIGMA, R, T, 100.0))
    assert any("Unlimited" in t.get_text() for t in fig.axes[0].texts)
    plt.close(fig)
    fig = optipricer.viz.plot_payoff(LongCall(S, SIGMA, R, T, 100.0), underlying_range=range(80, 121))
    assert fig.axes[0].get_xlim() == (80.0, 120.0)
    plt.close(fig)


def test_other_pybind11_modules_keep_their_exceptions():
    """Importing optipricer must not change how matplotlib's C++ errors are reported."""
    pytest.importorskip("matplotlib")
    import subprocess
    import sys

    code = (
        "import optipricer, matplotlib.pyplot; from matplotlib import ft2font; "
        "assert not hasattr(ft2font, 'no_such_name')"
    )
    subprocess.run([sys.executable, "-c", code], check=True)
