import numpy as np
import pandas as pd
import pytest
from scipy.special import ndtri

from src.backtest import config, folds as fl
from src.models import calibration, gbm, ladder, linear_quantile

TAUS = config.QUANTILES


def test_linear_quantile_recovers_conditional_quantiles():
    rng = np.random.default_rng(1)
    x = rng.uniform(-3, 3, size=(6000, 1))
    y = 5 + 2 * x[:, 0] + rng.normal(0, 4, size=6000)
    m = linear_quantile.fit(x, y, TAUS)
    pred = m.predict(np.array([[0.0], [1.0]]))
    expected = 5 + 4 * ndtri(np.asarray(TAUS))
    assert pred[0] == pytest.approx(expected, abs=0.6)
    assert pred[1] - pred[0] == pytest.approx(np.full(len(TAUS), 2.0), abs=0.3)


def test_conformal_offsets_restore_coverage_of_narrow_quantiles():
    rng = np.random.default_rng(2)
    n = 8000
    mu = rng.uniform(300, 900, size=n)
    y = mu + rng.normal(0, 30, size=n)
    narrow = mu[:, None] + 10 * ndtri(np.asarray(TAUS))[None, :]  # espalhamento 3x menor que o real
    g = np.zeros(n, int)
    cal, test = slice(0, 4000), slice(4000, None)
    table = calibration.conformal_offsets(narrow[cal], y[cal], g[cal], TAUS)
    q = calibration.apply_offsets(narrow[test], g[test], table)
    lo, hi = q[:, TAUS.index(0.10)], q[:, TAUS.index(0.90)]
    cov = np.mean((y[test] >= lo) & (y[test] <= hi))
    raw = np.mean((y[test] >= narrow[test, 1]) & (y[test] <= narrow[test, 5]))
    assert raw < 0.4 and 0.76 <= cov <= 0.84
    assert np.array_equal(q[:, TAUS.index(0.5)], narrow[test, TAUS.index(0.5)])


def test_conformal_uses_group_when_large_enough():
    rng = np.random.default_rng(3)
    y = np.concatenate([rng.normal(0, 5, 3000), rng.normal(0, 50, 3000)])
    g = np.repeat([0, 1], 3000)
    q = np.zeros((6000, len(TAUS)))
    table = calibration.conformal_offsets(q, y, g, TAUS)
    k90 = TAUS.index(0.90)
    assert table[0][k90] == pytest.approx(5 * 1.2816, rel=0.15)
    assert table[1][k90] == pytest.approx(50 * 1.2816, rel=0.15)


def test_known_band_offsets_match_the_fold_layers_and_keep_the_median():
    from src.backtest.calibracao import apply_layers, fit_layers, group_layers

    rng = np.random.default_rng(4)
    n = 2500
    h0 = rng.uniform(200, 1200, size=n)
    trend = rng.integers(0, 3, size=n)
    q = calibration.sort_quantiles(h0[:, None] + rng.normal(0, 20, size=(n, len(TAUS))))
    y = h0 + rng.normal(0, 30, size=n)
    table = calibration.faixa_conhecida_offsets(q[:2000], y[:2000], h0[:2000], trend[:2000], TAUS)
    got = calibration.apply_faixa_conhecida(q[2000:], h0[2000:], trend[2000:], table)
    tables = fit_layers(q[:2000], y[:2000], group_layers("faixa_conhecida", h0[:2000], q[:2000], trend[:2000]))
    expected = apply_layers(q[2000:], group_layers("faixa_conhecida", h0[2000:], q[2000:], trend[2000:]), tables)
    assert got == pytest.approx(expected)
    assert got[:, TAUS.index(0.5)] == pytest.approx(q[2000:, TAUS.index(0.5)])


def test_dense_quantiles_and_exceedance_match_normal():
    q = (790 + 20 * ndtri(np.asarray(TAUS)))[None, :]
    dense = calibration.dense_quantiles(q, TAUS, (0.025, 0.3, 0.975))
    assert dense[0] == pytest.approx(790 + 20 * ndtri(np.array([0.025, 0.3, 0.975])), abs=0.5)
    assert calibration.exceedance(q, TAUS, 800.0)[0] == pytest.approx(0.3085, abs=0.01)
    assert calibration.exceedance(q, TAUS, 900.0)[0] < 1e-3
    assert calibration.exceedance(q, TAUS, 600.0)[0] > 0.999
    p = [calibration.exceedance(q, TAUS, t)[0] for t in np.linspace(700, 880, 40)]
    assert np.all(np.diff(p) <= 1e-12)


def test_exceedance_handles_flat_quantiles():
    q = np.full((1, len(TAUS)), 500.0)
    assert calibration.exceedance(q, TAUS, 800.0)[0] == pytest.approx(0.0, abs=1e-9)
    assert calibration.exceedance(q, TAUS, 400.0)[0] == pytest.approx(1.0, abs=1e-9)


def _toy_problem():
    first = pd.Timestamp("2018-12-22", tz="UTC")
    folds = fl.build_folds(first)
    idx = pd.date_range(first, config.HOLDOUT_START + pd.Timedelta(days=30), freq="6h")
    labels = fl.assign(idx, folds).to_numpy()
    names = [f.name for f in folds]
    tm = {k: fl.train_mask(idx, folds, k) for k in names}
    n = len(idx)
    prob = ladder.Problem(24, 0, pd.DataFrame(index=idx), np.zeros(n), np.zeros(n), np.ones(n), labels, names, tm)
    return idx, folds, prob


def test_jobs_never_train_on_scored_fold_pair_or_holdout():
    idx, folds, prob = _toy_problem()
    X = np.zeros((len(idx), 1))
    jobs = ladder.jobs_for(prob, "linear", X, np.ones(len(idx), bool))
    assert len(jobs) == len(prob.names) + len(prob.names) * (len(prob.names) - 1) // 2
    span = pd.Timedelta(hours=config.MAX_LEAD + config.EMBARGO_H)
    for key, args in jobs:
        train, rows = args[4], args[5]
        scored = set(prob.labels[rows])
        assert scored == ({key[1]} if key[0] == "ext" else {key[1], key[2]})
        t = idx[train]
        assert (t + pd.Timedelta(hours=config.MAX_LEAD) < config.HOLDOUT_START).all()
        for name in scored:
            fold = next(f for f in folds if f.name == name)
            for a, b in fold.pieces:
                assert not ((t + span >= a) & (t < b + pd.Timedelta(hours=config.EMBARGO_H))).any()


def test_assemble_calibration_rows_come_only_from_other_folds():
    idx, folds, prob = _toy_problem()
    rng = np.random.default_rng(4)
    results = {}
    for key, args in ladder.jobs_for(prob, "linear", np.zeros((len(idx), 1)), np.ones(len(idx), bool)):
        rows = args[5]
        results[key] = (rows, rng.normal(size=(len(rows), len(TAUS))))
    outer, nested = ladder.assemble(prob, results, np.ones(len(idx), bool))
    for k in prob.names:
        has = np.isfinite(nested[k]).all(axis=1)
        assert has.any() and not (prob.labels[has] == k).any()
        assert np.isfinite(outer[prob.labels == k]).all()
    assert np.isnan(outer[pd.isna(prob.labels)]).all()


def test_calibrate_end_to_end_on_toy_folds():
    idx, folds, prob = _toy_problem()
    n = len(idx)
    rng = np.random.default_rng(6)
    prob.h0[:] = rng.uniform(200, 900, n)
    prob.y[:] = rng.normal(0, 40, n)
    narrow = 15 * ndtri(np.asarray(TAUS))[None, :] + np.zeros((n, 1))
    outer = np.where(pd.notna(prob.labels)[:, None], narrow, np.nan)
    nested = {k: np.where((pd.notna(prob.labels) & (prob.labels != k))[:, None], narrow, np.nan) for k in prob.names}
    trend = rng.integers(0, 3, n)
    y_abs = prob.h0 + prob.y
    dense, p, p_iso, q7 = ladder.calibrate(prob, outer, nested, trend, y_abs, np.ones(n, bool))
    scored = pd.notna(prob.labels)
    cov = np.mean((y_abs[scored] >= q7[scored, 1]) & (y_abs[scored] <= q7[scored, 5]))
    assert 0.74 <= cov <= 0.86
    assert np.isnan(q7[~scored]).all() and np.isfinite(dense[scored]).all()
    assert np.all((p[scored] >= 0) & (p[scored] <= 1)) and np.all((p_iso[scored] >= 0) & (p_iso[scored] <= 1))
    assert np.all(np.diff(dense[scored], axis=1) >= -1e-9)


def test_event_of_maps_times_inside_events_only():
    from src.backtest.scorecard import _event_of

    t = lambda s: pd.Timestamp(s, tz="UTC")  # noqa: E731
    ev = pd.DataFrame({"inicio_utc": [t("2024-05-01"), t("2023-01-01")], "fim_utc": [t("2024-05-03"), t("2023-01-02")]})
    times = pd.DatetimeIndex([t("2022-12-31"), t("2023-01-01 12:00"), t("2023-06-01"), t("2024-05-03"), t("2024-05-04")])
    assert _event_of(times, ev).tolist() == [-1, 1, -1, 0, -1]


def test_lead_checkpoint_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(ladder, "CACHE", tmp_path)
    base = pd.DataFrame(index=pd.date_range("2024-01-01", periods=5, freq="1h", tz="UTC"))
    n = len(base)
    arrs = {k: np.full((n, len(TAUS)) if k.startswith("q") else (n, 2) if k.startswith("p") and k != "point" else (n,), 1.5)
            for k in ladder.FIELDS}
    ladder._save_lead(24, base, {m: arrs for m in ladder.SLUG}, [{"fold": "ano_2020", "antecedência": 24, "config": 0}])
    assert ladder._lead_done(24, base) and not ladder._lead_done(48, base)
    other = pd.DataFrame(index=base.index + pd.Timedelta(hours=1))
    assert not ladder._lead_done(24, other)
    assert not list(tmp_path.glob("*.tmp.npz"))
    assert len(ladder.m2_configs()) == 1


def test_isotonic_map_is_monotone_and_bounded():
    rng = np.random.default_rng(7)
    p = rng.uniform(0, 1, 5000)
    o = (rng.uniform(0, 1, 5000) < p**2).astype(float)
    f = calibration.isotonic_map(p, o)
    out = f(np.linspace(-0.1, 1.1, 50))
    assert np.all(np.diff(out) >= 0) and out.min() >= 0 and out.max() <= 1
    assert f(np.array([0.5]))[0] == pytest.approx(0.25, abs=0.06)


def test_feature_sets_have_no_target_and_label_rain():
    allowed_teto = set(ladder.TETO)
    for (ha, hi) in ladder.PATTERNS:
        for name, s in ladder.SETS.items():
            cols = s.columns(ha, hi)
            assert not any(c.startswith("alvo_") for c in cols)
            teto = {c for c in cols if c.startswith("teto_")}
            assert teto == (allowed_teto if name == "teto" else set())
            assert (not any(c.startswith("chuva_prev") for c in cols)) == (name != "ecmwf")
            assert ha or not any(c.startswith("au_") for c in cols)
            assert hi or not any(c.startswith("ita_") and not c.startswith("ita_uhe") for c in cols)
    assert not any(c.startswith(("alvo_", "teto_", "chuva_prev")) for c in ladder.M2_FEATURES)
    assert not any(c.startswith(("foz_", "ita_uhe", "qqx_")) for c in ladder.SETS["sem_ons"].columns(True, True))


def test_gbm_monotone_constraint_holds():
    rng = np.random.default_rng(5)
    n = 3000
    X = rng.normal(size=(n, 2))
    y = 10 * X[:, 0] + 5 * np.sin(3 * X[:, 1]) + rng.normal(0, 2, n)
    cfg = gbm.GRID[0] | {"num_iterations": 60}
    m = gbm.fit(X, y, (0.1, 0.5, 0.9), None, [1, 0], cfg)
    grid = np.column_stack([np.linspace(-3, 3, 50), np.zeros(50)])
    pred = m.predict(grid)
    assert np.all(np.diff(pred, axis=0) >= -1e-9)
    assert pred[-1, 1] - pred[0, 1] > 30
