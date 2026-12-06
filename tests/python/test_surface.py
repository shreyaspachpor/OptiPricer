import math

import pytest

from optipricer.surface import VolatilitySurface

NAN = float("nan")


def test_total_variance_midpoint():
    s = VolatilitySurface([100.0], [0.25, 1.0], [[0.2], [0.3]])
    w0, w1 = 0.04 * 0.25, 0.09 * 1.0
    expected = math.sqrt((w0 + (w1 - w0) * (0.5 - 0.25) / 0.75) / 0.5)
    assert s.get_iv(100.0, 0.5) == pytest.approx(expected)
    assert expected != pytest.approx(0.2 + (0.1 / 3))  # not linear-in-vol


def test_nodes_exact_and_flat_extrapolation():
    s = VolatilitySurface([90.0, 100.0], [0.25, 1.0], [[0.2, 0.22], [0.3, 0.31]])
    assert s.get_iv(100.0, 0.25) == pytest.approx(0.22)
    assert s.get_iv(90.0, 1.0) == pytest.approx(0.3)
    assert s.get_iv(100.0, 0.01) == pytest.approx(0.22)
    assert s.get_iv(100.0, 5.0) == pytest.approx(0.31)
    assert s.get_iv(50.0, 0.25) == pytest.approx(0.2)


def test_nonpositive_expiry_raises():
    s = VolatilitySurface([100.0], [0.25], [[0.2]])
    for t in (0.0, -0.1):
        with pytest.raises(ValueError):
            s.get_iv(100.0, t)


def test_nan_holes_filled_from_chain_data():
    s = VolatilitySurface.from_chain_data([
        {"expiry": 0.25, "strikes": [90.0, 100.0, 110.0], "ivs": [0.2, 0.3, 0.2]},
        {"expiry": 0.5, "strikes": [90.0, 110.0], "ivs": [0.2, 0.2]},
    ])
    assert any(math.isnan(v) for v in s.iv_matrix[1])
    assert s.get_iv(100.0, 0.5) == pytest.approx(0.2)
    v = s.get_iv(100.0, 0.4)
    assert not math.isnan(v) and 0.2 < v < 0.3


def test_empty_slice_dropped_and_all_nan_raises():
    s = VolatilitySurface([100.0], [0.25, 0.5, 1.0], [[0.2], [NAN], [0.3]])
    w = 0.04 * 0.25 + (0.09 - 0.04 * 0.25) * (0.5 - 0.25) / 0.75
    assert s.get_iv(100.0, 0.5) == pytest.approx(math.sqrt(w / 0.5))
    with pytest.raises(ValueError):
        VolatilitySurface([100.0], [0.25], [[NAN]])
    with pytest.raises(ValueError):
        VolatilitySurface.from_chain_data([{"expiry": 0.25, "strikes": [100.0], "ivs": [NAN]}])
