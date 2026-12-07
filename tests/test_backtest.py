import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.backtest import config, data, folds as fl, metrics, uncertainty
from src.features import rain
from src.models import baselines

UTC = "UTC"


def _hourly(values, start="2024-05-01 00:00"):
    return pd.Series(values, index=pd.date_range(start, periods=len(values), freq="1h", tz=UTC), dtype=float)


def test_last_available_respects_delay_and_age():
    s = _hourly([100, 101, np.nan, np.nan, np.nan, 105, 106])
    t = s.index
    last = data.last_available(s, t, delay_h=2, max_age_h=3)
    assert last.valor.iloc[2] == 100 and last.hora.iloc[2] == t[0]
    assert last.valor.iloc[3] == 101
    assert np.isnan(last.valor.iloc[5])  # leitura mais nova publicada (t1) tem 4 h
    assert last.valor.iloc[6] == 101 or np.isnan(last.valor.iloc[6])
    assert (last.hora.dropna() <= t[last.hora.notna()] - pd.Timedelta(hours=2)).all()


def test_last_available_never_returns_future():
    s = _hourly(np.arange(50.0))
    t = s.index[10:20]
    last = data.last_available(s, t, delay_h=0)
    assert (last.hora <= t).all()
    assert (last.valor.to_numpy() == np.arange(10.0, 20.0)).all()


def test_folds_merge_initial_piece_and_isolate_may2024():
    first = pd.Timestamp("2018-12-22", tz=UTC)
    folds = fl.build_folds(first)
    names = [f.name for f in folds]
    assert names[0] == "ano_2019" and folds[0].start == first and folds[0].end == pd.Timestamp("2020-03-01", tz=UTC)
    assert "cheia_2024_05" in names and names[-1] == "ano_2025"
    assert folds[-1].end == config.HOLDOUT_START
    y24 = next(f for f in folds if f.name == "ano_2024")
    assert len(y24.pieces) == 2 and y24.pieces[0][1] == config.MAY2024[0]


def test_scored_emissions_keep_target_inside_fold_and_out_of_holdout():
    folds = fl.build_folds(pd.Timestamp("2018-12-22", tz=UTC))
    idx = pd.date_range(pd.Timestamp("2018-12-22", tz=UTC), config.HOLDOUT_START, freq="1h")
    labels = fl.assign(idx, folds)
    scored = idx[labels.notna().to_numpy()]
    assert (scored + pd.Timedelta(hours=config.MAX_LEAD) < config.HOLDOUT_START).all()
    edge = pd.Timestamp("2020-03-01", tz=UTC)
    assert pd.isna(labels[edge - pd.Timedelta(hours=10)])
    assert labels[edge] == "ano_2020"


def test_train_mask_embargo_around_test_fold():
    folds = fl.build_folds(pd.Timestamp("2018-12-22", tz=UTC))
    idx = pd.date_range(pd.Timestamp("2018-12-22", tz=UTC), config.HOLDOUT_START, freq="1h")
    train = fl.train_mask(idx, folds, "cheia_2024_05")
    a, b = config.MAY2024
    t = idx[train]
    gap = pd.Timedelta(hours=config.EMBARGO_H)
    span = pd.Timedelta(hours=config.MAX_LEAD)
    assert not ((t + span >= a - gap) & (t < b + gap)).any()
    assert train.sum() > 0


def test_damped_sum_matches_audit_loop():
    for k in (1, 6, 25, 75):
        loop = sum(math.exp(-h / 12.0 * math.log(2)) for h in range(1, k + 1))
        assert baselines.damped_sum(np.array([k]))[0] == pytest.approx(loop)


def test_damped_trend_counts_age_of_reading():
    fc = baselines.damped_trend(np.array([500.0]), np.array([440.0]), np.array([2]), (1,))
    assert fc[0, 0] == pytest.approx(500 + 10 * baselines.damped_sum(np.array([3]))[0])


def test_foz_delta_q_never_uses_unpublished_flow():
    idx = pd.date_range("2024-05-01", periods=200, freq="1h", tz=UTC)
    foz = pd.Series(np.arange(200.0) * 10, index=idx)
    t = pd.DatetimeIndex([idx[150]])
    last = pd.DatetimeIndex([idx[148]])
    dq = baselines.foz_delta_q(t, t - pd.Timedelta(hours=2), np.array([200.0]), foz, last, (1, 72))
    # atraso 37 h na faixa < 300 cm: início em t0 - 37 h; fim limitado à última hora publicada
    start = foz[idx[148 - 37]]
    assert dq[0, 0] == foz[idx[150 + 1 - 37]] - start
    assert dq[0, 1] == foz[idx[148]] - start


def test_crps_of_point_forecast_equals_absolute_error():
    taus = np.array([(k - 0.5) / 20 for k in range(1, 21)])
    q = np.full((3, 20), 500.0)
    y = np.array([480.0, 500.0, 530.0])
    assert metrics.crps_from_quantiles(q, y, taus) == pytest.approx([20.0, 0.0, 30.0])


def test_empirical_uncertainty_quantiles_and_exceedance():
    rng = np.random.default_rng(0)
    n = 4000
    point = np.full((n, 1), 790.0)
    y = point + rng.normal(0, 20, size=(n, 1))
    gid = np.zeros(n, dtype=int)
    train = np.arange(n) < 3000
    test = ~train
    q, p = uncertainty.fit_apply(point, y, gid, train, test, (0.1, 0.5, 0.9), (800.0,))
    assert np.isnan(q[:3000]).all()
    assert q[3500, 0, 1] == pytest.approx(790, abs=2)
    assert q[3500, 0, 2] - q[3500, 0, 0] == pytest.approx(2 * 1.2816 * 20, rel=0.1)
    assert p[3500, 0, 0] == pytest.approx(0.31, abs=0.04)


def test_honest_previous_day():
    assert rain.honest_day(np.array([-30, -12, -11, 0, 1, 12, 13, 36, 37, 72, 84, 108, 109])).tolist() == \
        [0, 0, 1, 1, 1, 1, 2, 2, 3, 4, 4, 5, 6]
    h = np.arange(-120, 109)
    n = rain.honest_day(h)
    # a rodada do previous_dayN tem início <= hora válida - 24N e chega com 12 h: publicada antes da emissão
    assert ((h - 24 * n + config.NWP_LATENCY_H) <= 0).all()


def test_legacy_numpy_convolution_matches_legacy():
    from legacy.models.hydrology_physics import convolve_hydrograph
    from src.models.legacy_runner import _convolve

    eff = [0.0, 1.2, 3.4, 0.0, 0.5] + [0.0] * 20
    uh = np.array([1.0, 3.0, 5.0, 2.0, 0.5])
    assert _convolve(eff, uh, 25) == pytest.approx(convolve_hydrograph(eff, list(uh), 25))


def test_warning_lead_counts_unbroken_run():
    t = pd.date_range("2024-05-01", periods=10, freq="1h", tz=UTC)
    warn = np.array([1, 0, 1, 1, 1, 1, 1, 1, 1, 1], dtype=float)
    crossing = t[-1] + pd.Timedelta(hours=1)
    assert metrics.warning_lead(t, warn, crossing) == 8.0
    assert metrics.warning_lead(t, np.zeros(10), crossing) == 0.0


SERIES = Path(__file__).resolve().parents[1] / "data" / "processed" / "series" / "ana_74720000_horario.parquet"


@pytest.mark.skipif(not SERIES.exists(), reason="série processada ausente (python -m src.qc.process)")
def test_sanity_persistence_matches_audit():
    from src.backtest import sanity

    table = sanity.persistence_mae()
    assert (table["diferença (cm)"].abs() <= 5).all()
