import numpy as np

from src.backtest import config
from src.models import extreme as ext


def _arrs(point):
    n, nl = len(point), len(config.LEADS)
    spread = np.array([-60, -40, -20, 0, 20, 40, 60], float)
    pt = np.repeat(np.asarray(point, float)[:, None], nl, axis=1)
    q7 = pt[:, :, None] + spread[None, None, :]
    return {"point": pt.copy(), "q7a": q7, "pa": np.zeros((n, nl, len(config.THRESHOLDS)))}


def test_trigger_uses_training_percentile_of_foz_or_stage():
    rng = np.random.default_rng(0)
    foz, h0 = rng.uniform(0, 1000, 1000), rng.uniform(0, 500, 1000)
    train = np.arange(1000) < 800
    thr = ext.thresholds(foz, h0, train)
    assert np.isclose(thr[0], np.quantile(foz[train], 0.99)) and np.isclose(thr[1], np.quantile(h0[train], 0.99))
    on = ext.active(np.array([thr[0] + 1, 0.0, np.nan]), np.array([0.0, thr[1] + 1, 0.0]), thr)
    assert on.tolist() == [True, True, False]


def test_mix_moves_halfway_and_cap_only_lowers():
    arrs = _arrs([900.0, 700.0, 500.0])
    foz = np.repeat(np.array([[700.0], [900.0], [np.nan]]), len(config.LEADS), axis=1)
    on = np.array([True, True, True])
    j = config.LEADS.index(24)
    mix = ext.apply(arrs, foz, on, [24], "mistura")
    cap = ext.apply(arrs, foz, on, [24], "teto")
    assert mix["point"][:, j].tolist() == [800.0, 800.0, 500.0]
    assert cap["point"][:, j].tolist() == [800.0, 700.0, 500.0]
    assert np.allclose(mix["q7a"][0, j], arrs["q7a"][0, j] - 100)
    other = config.LEADS.index(12)
    assert np.array_equal(mix["point"][:, other], arrs["point"][:, other])
    assert arrs["point"][0, j] == 900.0
    k = config.THRESHOLDS.index(800.0)
    assert np.isclose(mix["pa"][0, j, k], 0.5) and cap["pa"][1, j, k] < 0.05


def test_rule_off_where_not_triggered():
    arrs = _arrs([900.0])
    foz = np.full((1, len(config.LEADS)), 100.0)
    out = ext.apply(arrs, foz, np.array([False]), list(config.LEADS), "mistura")
    assert np.array_equal(out["point"], arrs["point"]) and np.array_equal(out["q7a"], arrs["q7a"])
