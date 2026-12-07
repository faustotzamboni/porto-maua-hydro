"""Fase 3: cada feature só usa o que estava publicado na emissão.

Teste de vazamento: monta a tabela com fontes sintéticas, troca por ruído tudo o que cada fonte
ainda não tinha publicado no instante T e exige que nenhuma feature (fora ``teto_`` e ``alvo_``)
mude em emissões até T.
"""

import numpy as np
import pandas as pd
import pytest

from src.backtest import config
from src.features import table
from src.qc import gauges

UTC = "UTC"
ZONES = ["acima_foz", "chapeco", "guarita"]
GAUGE_ZONES = ["chapeco", "guarita"]
START = pd.Timestamp("2024-03-01", tz=UTC)
END = pd.Timestamp("2024-03-20", tz=UTC)
T = pd.Timestamp("2024-03-15 10:00", tz=UTC)
LEADS = (1, 6, 24, 72)
# Atrasos de publicação fixados aqui, e não lidos do código: baixar um atraso no código tem de quebrar o teste.
ANA_H, ONS_H, ERA5_H, NWP_LATENCY_H = 2, 2, 144, 12


def _walk(rng, index, scale, level):
    return pd.Series(level + np.cumsum(rng.normal(0, scale, len(index))), index=index)


def make_sources(seed: int = 0) -> table.Sources:
    rng = np.random.default_rng(seed)
    idx = pd.date_range(START - pd.Timedelta(days=12), END + pd.Timedelta(days=4), freq="1h", tz=UTC)
    ana = {k: _walk(rng, idx, 3, 500).where(rng.random(len(idx)) > 0.05) for k in table.STATIONS}
    ons = {k: pd.DataFrame({"q": _walk(rng, idx, 50, 3000).clip(lower=100), "afl": _walk(rng, idx, 50, 3000).clip(lower=100)})
           for k in table.PLANTS}
    gauge = pd.DataFrame(rng.gamma(0.3, 2, (len(idx), len(GAUGE_ZONES))), index=idx, columns=GAUGE_ZONES)
    soil = pd.DataFrame(rng.random((len(idx), 2 * len(ZONES))), index=idx,
                        columns=[f"{k}_{z}" for k in table.SOIL_LAYERS for z in ZONES])
    prev = {m: {n: pd.DataFrame(rng.gamma(0.3, 2, (len(idx), len(ZONES))), index=idx, columns=ZONES) for n in range(6)}
            for m in table.FORECAST_MODELS}
    era5 = pd.DataFrame(rng.gamma(0.3, 2, (len(idx), len(ZONES))), index=idx, columns=ZONES)
    area = pd.Series([50000.0, 8000.0, 2000.0], index=ZONES)
    return table.Sources(ana, ons, gauge, soil, prev, era5, area)


def _noise_after(obj, cutoff, rng):
    if isinstance(obj, pd.Series):
        out = obj.copy()
        m = out.index > cutoff
        out[m] = rng.normal(0, 1000, m.sum())
        return out
    out = obj.copy()
    m = out.index > cutoff
    out.loc[m] = rng.gamma(2, 20, (m.sum(), out.shape[1]))
    return out


def perturb_unpublished(src: table.Sources, t: pd.Timestamp, seed: int = 1) -> table.Sources:
    rng = np.random.default_rng(seed)
    hour = pd.Timedelta(hours=1)
    ana_cut = t - ANA_H * hour
    ons_cut = t - ONS_H * hour
    prev = {}
    for m, days in src.prev.items():
        prev[m] = {}
        for n, frame in days.items():
            # previous_dayN da hora válida v é publicado em v − 24N + latência
            cut = t + (24 * n - NWP_LATENCY_H) * hour
            prev[m][n] = _noise_after(frame, cut, rng)
    return table.Sources(
        ana={k: _noise_after(s, ana_cut, rng) for k, s in src.ana.items()},
        ons={k: _noise_after(f, ons_cut, rng) for k, f in src.ons.items()},
        gauge_rain=_noise_after(src.gauge_rain, ana_cut, rng),
        soil=_noise_after(src.soil, t - ERA5_H * hour, rng),
        prev=prev,
        era5=_noise_after(src.era5, t, rng),
        zone_area=src.zone_area,
    )


@pytest.fixture(scope="module")
def tables():
    src = make_sources()
    a = table.build(src, START, END, LEADS)
    b = table.build(perturb_unpublished(src, T), START, END, LEADS)
    return a, b


def _columns(a):
    base, per_lead = a
    cols = [("base", c) for c in base.columns]
    for L, df in per_lead.items():
        cols += [(L, c) for c in df.columns]
    return cols


def _get(tabs, where, col):
    base, per_lead = tabs
    return (base if where == "base" else per_lead[where])[col]


def test_no_feature_uses_unpublished_data(tables):
    a, b = tables
    leaks, empty = [], []
    for where, col in _columns(a):
        if col.startswith(("teto_", "alvo_")):
            continue
        x = _get(a, where, col)[:T].to_numpy()
        y = _get(b, where, col)[:T].to_numpy()
        if not np.isfinite(x).any():
            empty.append((where, col))
        if not np.allclose(x, y, equal_nan=True):
            leaks.append((where, col))
    assert not leaks, f"features que olham o futuro: {leaks}"
    assert not empty, f"features sem valor no teste (o teste não as cobre): {empty}"


def test_perfect_rain_and_target_do_see_the_future(tables):
    a, b = tables
    for L in LEADS:
        for col in ("teto_chuva_era5_chapeco", "alvo_h"):
            x = _get(a, L, col)[:T].to_numpy()
            y = _get(b, L, col)[:T].to_numpy()
            assert not np.allclose(x, y, equal_nan=True), (L, col)


def test_features_change_when_published_data_changes():
    src = make_sources()
    base, _ = table.build(src, START, END, LEADS)
    src.ana["pm"] = src.ana["pm"] + 10.0
    base2, _ = table.build(src, START, END, LEADS)
    assert (base2.pm_h - base.pm_h).dropna().round(3).eq(10.0).all()
    assert np.allclose(base2.pm_d6, base.pm_d6, equal_nan=True)


def test_lag_by_stage_bands():
    lag = table.by_stage(np.array([100.0, 300.0, 499.0, 650.0, 1200.0]), table.LAG_BY_STAGE["ita"])
    assert lag.tolist() == [25, 19, 19, 15, 15]


def test_known_foz_routing_is_flat_for_constant_release():
    idx = pd.date_range("2024-01-01", periods=400, freq="1h", tz=UTC)
    foz = pd.Series(4000.0, index=idx)
    q0, dq = table.known_foz_routing(foz, idx[200:210], (1, 24, 72))
    assert np.allclose(q0, 4000.0, rtol=1e-6)
    assert np.allclose(dq, 0.0, atol=1e-6)


def test_known_foz_routing_sees_a_published_rise_later_downstream():
    idx = pd.date_range("2024-01-01", periods=400, freq="1h", tz=UTC)
    foz = pd.Series(3000.0, index=idx)
    foz[idx[195]:] = 9000.0
    q0, dq = table.known_foz_routing(foz, idx[200:201], (1, 24, 72))
    assert dq[0, 0] >= 0 and dq[0, 2] > dq[0, 0]
    assert q0[0] < 9000.0


def test_gauge_stuck_counter_is_flagged():
    v = np.array([0.0, 0.2, 0.2, 0.2, 969.8, 969.8, 969.8, 0.0, 6.0, 6.0])
    assert gauges.stuck_mask(v).tolist() == [False, False, False, False, True, True, True, False, False, False]


def test_gauge_hour_buckets_are_utc_and_end_labelled():
    raw = pd.DataFrame({"data_hora": ["2024-03-01 10:15:00", "2024-03-01 10:30:00", "2024-03-01 11:00:00", "2024-03-01 11:15:00"],
                        "chuva": [1.0, 2.0, 0.5, 70.0]})
    h = gauges.station_hourly(raw)
    assert h.index.tz is not None
    assert h.loc[pd.Timestamp("2024-03-01 14:00", tz=UTC), "chuva_mm"] == pytest.approx(3.5)
    assert h.loc[pd.Timestamp("2024-03-01 15:00", tz=UTC), "flag"] == "excesso"


def test_gauge_isolated_spike_needs_dry_neighbors():
    values = np.array([[30.0, 0.0, 0.0, 0.5], [30.0, 10.0, 0.0, 0.0], [30.0, 0.0, np.nan, np.nan]])
    near = [np.array([1, 2, 3]), np.array([0]), np.array([0]), np.array([0])]
    iso = gauges.spatial_qc(values, near)
    assert iso[:, 0].tolist() == [True, False, False]
