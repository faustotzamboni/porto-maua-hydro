import numpy as np
import pandas as pd

from src.features import onda, rio


def test_hats_sum_to_one_inside_the_knots():
    h = rio.hats(rio.K_UP)
    assert h.shape == (len(rio.K_UP), rio.K_UP[-1] + 1)
    assert np.allclose(h.sum(axis=0), 1.0)


def test_toeplitz_matches_the_convolution():
    rng = np.random.default_rng(0)
    h = rio.hats(rio.K_DOWN)
    x = rng.random(len(rio.OFF))
    target = 48
    expected = [sum(h[i, k] * x[np.flatnonzero(rio.OFF == target - k)[0]] for k in range(h.shape[1])) for i in range(len(h))]
    assert np.allclose(x @ rio.toeplitz(h, target), expected, atol=1e-5)


def test_nothing_after_the_emission_enters_except_the_published_forecast():
    n = 24 * 40
    gauge, prev = np.ones(n), {d: np.full(n, 10.0 + d, "float32") for d in range(6)}
    pos = np.array([24 * 20])
    before = rio.emission_rain(pos, gauge, prev)
    gauge2 = gauge.copy()
    gauge2[pos[0] - rio.KNOWN + 1:] = 999.0
    assert np.array_equal(before, rio.emission_rain(pos, gauge2, prev))
    off = np.arange(-rio.WINDOW, rio.AHEAD + 1)
    assert (before[0, off <= -rio.KNOWN] == 1.0).all()
    # 24 h à frente pede a rodada de 2 dias antes; 72 h, a de 4.
    assert before[0, off == 24][0] == 12.0 and before[0, off == 72][0] == 14.0


def test_emission_flow_agrees_with_the_continuous_series_when_the_forecast_is_right():
    rng = np.random.default_rng(1)
    r = rng.gamma(0.2, 5.0, 24 * 60)
    wet = onda.bucket(r)
    eff = r * onda.runoff_share(np.r_[0.0, wet[:-1]], 97.0)
    pos = np.array([24 * 30, 24 * 40])
    window = np.stack([r[p - rio.WINDOW:p + rio.AHEAD + 1] for p in pos])
    flow = rio.emission_flow(pos, eff, wet, window, 97.0)
    assert np.allclose(flow, np.stack([eff[p + rio.OFF[0]:p + rio.AHEAD + 1] for p in pos]), rtol=1e-3, atol=1e-3)


def test_kernels_recover_the_travel_time_and_ignore_the_held_out_block():
    rng = np.random.default_rng(2)
    n = 6000
    rain = rng.gamma(0.1, 5.0, n)
    h = rio.hats(rio.K_DOWN)
    truth = np.zeros(len(rio.K_DOWN))
    truth[list(rio.K_DOWN).index(30)] = 2.0
    x = np.column_stack([np.convolve(rain, row)[:n] for row in h])
    y = x @ truth
    labels = np.where(np.arange(n) < 3000, "a", "b").astype(object)
    y[labels == "b"] = 1e5 * rng.random(3000)
    k = rio.Kernels(x, y, np.ones(n), labels, np.arange(n) > 200)
    fitted = k.fit({"b"})
    assert rio.K_DOWN[int(np.argmax(fitted))] == 30
    assert np.allclose(fitted, truth, atol=0.02)
