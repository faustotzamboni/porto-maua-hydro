"""Previsões pontuais de cada método sobre a tabela de emissões.

Rótulos de chuva (princípio 3 do AGENTS.md):
- ``legado`` não usa chuva;
- ``legado + chuva perfeita (teto)`` usa o ERA5 observado como se fosse previsão: não é previsão;
- ``legado + chuva prevista ECMWF`` usa o Previous Runs com o previous_dayN que já estava publicado.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from src.backtest import config, data, emissions, folds as fl
from src.features import rain
from src.models import baselines, legacy_runner

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data" / "processed" / "backtest"

PERSISTENCE = "persistência"
TREND = "tendência amortecida"
FOZ = "propagação da Foz"
LEGACY = "legado (produção, sem chuva)"
LEGACY_PERFECT = "legado + chuva perfeita (teto)"
LEGACY_FORECAST = "legado + chuva prevista ECMWF"
RAIN_ZONES = (legacy_runner.UPSTREAM_ZONE, *legacy_runner.TRIBUTARY_ZONES.values())


def foz_dq(base: pd.DataFrame, leads=config.LEADS) -> np.ndarray:
    foz = data.ons_observed("RIUHFC")
    last = data.last_available(foz, base.index, config.DELAY_H["ons"])
    return baselines.foz_delta_q(base.index, pd.DatetimeIndex(base.t0), base.h0.to_numpy(), foz, pd.DatetimeIndex(last.hora), leads)


def foz_forecasts(base: pd.DataFrame, folds: list[fl.Fold], leads=config.LEADS) -> tuple[np.ndarray, dict]:
    dq = foz_dq(base, leads)
    dh = emissions.targets(base, leads) - base.h0.to_numpy()[:, None]
    band = baselines.foz_band(base.h0.to_numpy())
    labels = fl.assign(base.index, folds).to_numpy()
    out = np.full(dq.shape, np.nan)
    betas = {}
    for fold in folds:
        test = labels == fold.name
        if not test.any():
            continue
        train = fl.train_mask(base.index, folds, fold.name)
        beta = baselines.fit_foz_beta(dq[train], dh[train], band[train])
        betas[fold.name] = beta
        out[test] = baselines.foz_propagation(base.h0.to_numpy()[test], dq[test], band[test], beta)
    return out, betas


def _era5_rain_fn():
    era5 = rain.zone_rain("era5", "precipitation")
    pos0 = era5.index[0]
    arr = {z: era5[z].to_numpy(float) for z in RAIN_ZONES}
    H = legacy_runner.H

    def fn(t, t0):
        p = int((t0 - pos0) / pd.Timedelta(hours=1))
        if p - 119 < 0 or p + H >= len(era5):
            return None
        fut = {z: arr[z][p + 1 : p + 1 + H] for z in RAIN_ZONES}
        ante = {z: arr[z][p - 119 : p + 1] for z in RAIN_ZONES}
        if any(np.isnan(v).any() for v in (*fut.values(), *ante.values())):
            return None
        return {"future": fut, "ante": ante}

    return fn


def _forecast_rain_fn():
    prev = rain.load_prev()
    pos0 = prev[0].index[0]
    arr = {n: {z: prev[n][z].to_numpy(float) for z in RAIN_ZONES} for n in prev}
    size = len(prev[0])
    H = legacy_runner.H

    def series(t, t0, offsets_from_t0):
        age = int((t - t0) / pd.Timedelta(hours=1))
        p0 = int((t0 - pos0) / pd.Timedelta(hours=1))
        days = rain.honest_day(offsets_from_t0 - age)
        k = p0 + offsets_from_t0
        if k.min() < 0 or k.max() >= size:
            return None
        # só horas > 108 h depois da emissão pedem N > 5; ficam com 0 e nenhuma antecedência pontuada depende delas
        out = {}
        for z in RAIN_ZONES:
            v = np.zeros(len(offsets_from_t0))
            for n in np.unique(days[days <= rain.MAX_PREV_DAY]):
                m = days == n
                v[m] = arr[n][z][k[m]]
            if np.isnan(v).any():
                return None
            out[z] = v
        return out

    fut_off = np.arange(1, H + 1)
    ante_off = np.arange(-119, 1)

    def fn(t, t0):
        fut = series(t, t0, fut_off)
        ante = series(t, t0, ante_off) if fut is not None else None
        if fut is None or ante is None:
            return None
        return {"future": fut, "ante": ante}

    return fn


def legacy_forecasts(base: pd.DataFrame, variant: str, leads=config.LEADS, refresh: bool = False) -> np.ndarray:
    tag = {LEGACY: "sem_chuva", LEGACY_PERFECT: "chuva_perfeita", LEGACY_FORECAST: "chuva_prevista"}[variant]
    path = CACHE / f"legado_{tag}{config.CACHE_TAG}.parquet"
    cols = [f"L{L}" for L in leads]
    if path.exists() and not refresh:
        cached = pd.read_parquet(path)
        if cached.index.equals(base.index) and list(cached.columns) == cols:
            return cached.to_numpy(float)
    rows = base
    if variant == LEGACY_FORECAST:
        rows = base[base.index >= config.FORECAST_RAIN_START + pd.Timedelta(days=6)]
    rain_fn = {LEGACY: None, LEGACY_PERFECT: _era5_rain_fn, LEGACY_FORECAST: _forecast_rain_fn}[variant]
    fc = legacy_runner.run(rows, data.ons_observed("RIUHFC"), data.ana_input("74329000"), leads, config.DELAY_H["ons"],
                           config.DELAY_H["ana"], rain_fn() if rain_fn else None)
    out = pd.DataFrame(np.nan, index=base.index, columns=cols)
    out.loc[rows.index] = fc
    CACHE.mkdir(parents=True, exist_ok=True)
    out.to_parquet(path, compression="zstd")
    return out.to_numpy(float)


def all_forecasts(base: pd.DataFrame, folds: list[fl.Fold], leads=config.LEADS) -> dict[str, np.ndarray]:
    h0 = base.h0.to_numpy()
    foz, _ = foz_forecasts(base, folds, leads)
    return {
        PERSISTENCE: baselines.persistence(h0, leads),
        TREND: baselines.damped_trend(h0, base.h_prev6.to_numpy(), base.age_h.to_numpy(), leads),
        FOZ: foz,
        LEGACY: legacy_forecasts(base, LEGACY, leads),
        LEGACY_PERFECT: legacy_forecasts(base, LEGACY_PERFECT, leads),
        LEGACY_FORECAST: legacy_forecasts(base, LEGACY_FORECAST, leads),
    }
