import numpy as np
import pandas as pd
import pytest

from src.backtest import atraso
from src.features import onda

HOUR = pd.Timedelta(hours=1)


def _world(seed=0):
    rng = np.random.default_rng(seed)
    grid = pd.date_range("2024-06-01", periods=24 * 120, freq="h", tz="UTC")
    zones = list(onda.TP_H)
    rainy = lambda: pd.DataFrame(rng.gamma(0.2, 2.0, (len(grid), len(zones))), index=grid, columns=zones)
    prev = {n: rainy() for n in range(6)}
    gauge = rainy().drop(columns="acima_foz")
    soil = pd.DataFrame(0.35, index=grid, columns=zones)
    area = pd.Series(1000.0, index=zones)
    return grid, prev, gauge, soil, area


def _build(when, prev, gauge, soil, area, kind, lead=72):
    index = pd.DatetimeIndex([when])
    water = onda.Water(index, gauge, prev, soil, area, 150.0)
    return onda.grouped(water.arrivals((0, lead), kind, np.array([False])), lead)


def test_triangle_keeps_the_water_and_peaks_at_the_zone_lag():
    for tp in onda.TP_H.values():
        u = onda.triangle(tp)
        assert u.sum() == pytest.approx(1.0) and int(np.argmax(u)) == tp and (u >= 0).all()


@pytest.mark.parametrize("kind", ["solo", "balde"])
def test_only_what_was_published_at_the_emission_enters(kind):
    grid, prev, gauge, soil, area = _world()
    when = grid[24 * 90]
    before = _build(when, prev, gauge, soil, area, kind)
    noisy_gauge = gauge.copy()
    noisy_gauge.loc[noisy_gauge.index > when - onda.GAUGE_DELAY_H * HOUR] = 99.0
    noisy_soil = soil.copy()
    noisy_soil.loc[noisy_soil.index > when - 144 * HOUR] = 9.0
    noisy_prev = {}
    for n, frame in prev.items():
        f = frame.copy()
        # previous_dayN na hora v foi publicado até v − 24N + 12 h: depois disso não existia em ``when``.
        f.loc[f.index - pd.Timedelta(hours=24 * n - 12) > when] = 99.0
        noisy_prev[n] = f
    after = _build(when, noisy_prev, noisy_gauge, noisy_soil, area, kind)
    pd.testing.assert_frame_equal(before, after)


def test_the_wave_goes_down_after_it_passes():
    grid, prev, gauge, soil, area = _world()
    for f in (*prev.values(), gauge):
        f.loc[:] = 0.0
    when = grid[24 * 90]
    gauge.loc[when - 40 * HOUR:when - 30 * HOUR, "guarita"] = 15.0
    out = _build(when, prev, gauge, soil, area, "solo").iloc[0]
    assert out["onda_meio_agora"] > 0
    assert out["onda_meio_futura"] < 0.2 * out["onda_meio_agora"]


def test_bucket_capacity_closes_the_water_balance():
    rng = np.random.default_rng(1)
    grid = pd.date_range("2018-06-01", "2023-12-31 23:00", freq="h", tz="UTC")
    era5 = pd.DataFrame(rng.gamma(0.05, 4.0, (len(grid), 2)), index=grid, columns=["guarita", "turvo"])
    area = pd.Series({"guarita": 2000.0, "turvo": 1000.0})
    cap = onda.capacity_from_balance(era5, area)
    r = era5.to_numpy()
    w = onda.bucket(r)
    before = np.vstack([np.zeros((1, 2)), w[:-1]])
    keep = grid >= pd.Timestamp("2019-01-01", tz="UTC")
    share = (r[keep] * onda.runoff_share(before[keep], cap) * area.to_numpy()).sum() / (r[keep] * area.to_numpy()).sum()
    assert share == pytest.approx(onda.RUNOFF_TARGET, abs=1e-3)


def test_lag_is_the_shift_between_the_curves():
    t = pd.date_range("2024-06-01", periods=400, freq="h", tz="UTC")
    obs = pd.Series(300 + 600 * np.exp(-((np.arange(400) - 150) / 25.0) ** 2), index=t)
    late = pd.Series(300 + 500 * np.exp(-((np.arange(400) - 181) / 25.0) ** 2), index=t)
    assert atraso.lag_hours(late.iloc[90:300], obs) == 31
    assert atraso.lag_hours(obs.iloc[90:300], obs) == 0


def test_calibration_blocks_keep_their_distance():
    from src.backtest import sombra_faixa

    index = pd.date_range("2024-02-06", periods=24 * 200, freq="h", tz="UTC")
    rows = np.arange(24 * 90, 24 * 100)
    far = sombra_faixa.away_from(index, rows)
    # O alvo de um lado (72 h) mais a carência (72 h) separa os dois trechos.
    assert not far[rows].any()
    assert not far[rows[0] - 144] and far[rows[0] - 145]
    assert not far[rows[-1] + 144] and far[rows[-1] + 145]


def test_a_version_needs_every_check_to_pass():
    def block(**change):
        ref = {"faixa": 100.0, "atraso_h": 40.0, "descida": 100.0, "baixo": 30.0, "alarme_falso_h": 10}
        good = {"faixa": 80.0, "atraso_h": 20.0, "descida": 60.0, "baixo": 30.0, "alarme_falso_h": 5, **change}
        return {"versoes": {atraso.REF: ref, atraso.SHADOW: {**ref, "faixa": 90.0}, atraso.SOIL: good}}

    assert atraso.verdict({"48": block(), "72": block()}, (atraso.SOIL,))["escolhida"] == atraso.SOIL
    for change in ({"faixa": 91.0}, {"atraso_h": 35.0}, {"descida": 95.0}, {"baixo": 32.0}, {"alarme_falso_h": 11}):
        assert atraso.verdict({"48": block(), "72": block(**change)}, (atraso.SOIL,))["escolhida"] is None
