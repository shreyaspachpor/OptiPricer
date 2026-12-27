import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

import optipricer as op
from optipricer.strategies import IronCondor, LongCall
from optipricer.viz import interactive


def payload(chart):
    text = re.search(r'<script id="data" type="application/json">(.*?)</script>', chart.to_html(), re.S).group(1)
    return json.loads(text)


@pytest.fixture
def condor():
    return IronCondor(21500.0, 0.16, 0.07, 30 / 365, 21100, 21300, 21700, 21900, q=0.012)


def test_explore_data(condor, tmp_path):
    chart = interactive.explore(condor, lot_size=75)
    data, info = payload(chart), condor.analytics()
    assert data["maxProfit"] == pytest.approx(75 * info["max_profit"])
    assert data["breakevens"] == pytest.approx(info["breakevens"])
    assert [leg["quantity"] for leg in data["legs"]] == [75, -75, -75, 75]
    html = chart.save(tmp_path / "chart.html").read_text(encoding="utf-8")
    assert not re.search(r"""(src|href)=["']?https?:""", html)  # self-contained
    assert "daisyUI" in html and "Lucide" in html  # bundled, with their licences
    assert chart._repr_html_().startswith("<iframe")


def test_unlimited_profit_is_null():
    assert payload(interactive.explore(LongCall(100, 0.2, 0.05, 0.25, 100)))["maxProfit"] is None


def test_names_cannot_inject_markup():
    p = op.Portfolio(100, 0.05, name="</script><script>alert(1)</script>").add_call(100, 0.1, 0.2)
    html = interactive.explore(p).to_html()
    assert "<script>alert" not in html
    assert payload(interactive.explore(p))["title"] == p.name


def test_surface_data():
    s = op.VolatilitySurface([90, 100], [0.1, 0.2], [[0.2, float("nan")], [0.2, 0.21]])
    assert payload(interactive.surface(s))["iv"] == [[0.2, None], [0.2, 0.21]]


def test_lines_validation_and_encoding():
    import base64

    x = np.array([0.0, 1.0, 5.0])
    data = payload(interactive.lines(x, {"a": [1, np.inf, 3]}))
    y = np.frombuffer(base64.b64decode(data["series"][0]["y"]), "<f4")
    np.testing.assert_array_equal(y, [1, np.nan, 3])
    np.testing.assert_array_equal(np.frombuffer(base64.b64decode(data["xOffsets"]), "<f4"), x)
    assert payload(interactive.lines([0, 1, 2], [1, 2, 3]))["xOffsets"] is None
    for bad_x, bad_y in (([0, 0, 1], [1, 2, 3]), ([0, 1], [1, 2, 3]), ([0], [1])):
        with pytest.raises(ValueError):
            interactive.lines(bad_x, bad_y)
    with pytest.raises(ValueError, match="1 to 8"):
        interactive.lines([0, 1], {str(i): [0, 1] for i in range(9)})


def test_explore_rejects_other_types():
    with pytest.raises(TypeError):
        interactive.explore([1, 2])


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node.js")
def test_browser_model_matches_core():
    """The JavaScript pricing used by the sliders must agree with the C++ kernel."""
    cases = [
        (c, S, 100.0, 0.05, T, vol, 0.02)
        for c in (True, False) for S in (0.0, 60.0, 99.0, 180.0) for T in (0.0, 0.01, 1.0) for vol in (0.0, 0.1, 0.9)
    ]
    script = (
        "const M = require(process.argv[1]); const cases = JSON.parse(process.argv[2]);"
        "console.log(JSON.stringify(cases.map((c) => Array.from(M.option(...c, new Float64Array(5))))))"
    )
    model = Path(interactive.__file__).parent / "assets" / "model.js"
    out = subprocess.run(["node", "-e", script, str(model), json.dumps(cases)], capture_output=True, text=True, check=True)
    for (c, *market), got in zip(cases, json.loads(out.stdout)):
        side = "call" if c else "put"
        S, K, r, T, vol, q = market
        g = op.batch.greeks(S, K, r, T, vol, q)
        want = [op.batch.price(S, K, r, T, vol, q, side), g[f"{side}_delta"], g["gamma"], g["vega"], g[f"{side}_theta"]]
        np.testing.assert_allclose(got, want, rtol=1e-9, atol=1e-9, err_msg=str((c, market)))


def test_interactive_works_without_matplotlib():
    code = (
        "import sys; sys.modules['matplotlib'] = None; import optipricer as op;"
        "p = op.Portfolio(100, .05).add_call(100, .1, .2); assert op.viz.explore(p).to_html()"
    )
    subprocess.run([sys.executable, "-c", code], check=True)
