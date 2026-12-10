"""Tabela de features (Fase 3), uma linha por emissão horária t, só com o que estava publicado em t.

Disponibilidade por fonte (``src/backtest/config.py`` e ``ERA5_DELAY_H``):
- ANA (cotas e pluviômetros) e ONS: 2 h. Porto Mauá vale até 3 h de idade; as outras estações e
  usinas, até ``MAX_AGE_H``.
- ERA5-Land (umidade do solo): 6 dias, o atraso do arquivo do Open-Meteo (``lag_days`` do coletor).
- Chuva prevista (Previous Runs ECMWF IFS 0,25 e GFS): para a hora válida t + h, só o
  ``previous_dayN`` com N = ⌈(h + 12 h)/24⌉ (``src/features/rain.honest_day``). Existe desde 2024.
- Colunas ``teto_``: chuva ERA5 observada entre t e t + L. Não é previsão: é o teto ("chuva perfeita").
- Colunas ``alvo_``: o que se quer prever (cota observada em t + L e a variação desde a cota publicada).

Saída: ``data/processed/features/base.parquet`` (colunas que não dependem da antecedência) e
``lead_<LL>.parquet`` (uma por antecedência). Rodar com ``python -m src.features.table``.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from src.backtest import config, data
from src.features import rain
from src.models import legacy_runner

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "data" / "processed" / "features" / f"tabela{config.CACHE_TAG}"
ZONES_CSV = ROOT / "data" / "processed" / "basins" / "zones.csv"
START = pd.Timestamp("2018-12-01", tz="UTC")

STATIONS = {"pm": "74720000", "au": "74500000", "ita": "74329000", "irai": "74100000", "chapeco": "73960000"}
# Atraso mediano até Porto Mauá por faixa da cota de Porto Mauá (reports/atrasos_por_vazao.md; >= 700 cm usa 700-900).
LAG_BY_STAGE = {
    "au": ((300.0, 15), (500.0, 12), (700.0, 10), (np.inf, 9)),
    "ita": ((300.0, 25), (500.0, 19), (700.0, 15), (np.inf, 15)),
    "irai": ((300.0, 35), (500.0, 30), (700.0, 23), (np.inf, 21)),
}
CHANGES_H = (1, 3, 6, 12, 24)
PLANTS = {"foz": "RIUHFC", "ita_uhe": "RIITÁ", "qqx": "RIUQQX", "mo": "RIUHMO"}
MAX_AGE_H = 6
RAIN_ACC_H = (6, 24, 72, 168)
RAIN_MIN_COVER = 0.8
API_DECAY_PER_DAY = 0.9
ERA5_DELAY_H = 144
SOIL_LAYERS = {"um0_7": "soil_moisture_0_to_7cm", "um7_28": "soil_moisture_7_to_28cm"}
FORECAST_MODELS = {"ecmwf": "prev_ecmwf_ifs025", "gfs": "prev_gfs_seamless"}
MUSK_HISTORY_H = legacy_runner.H
MUSK_MAX_AGE_H = 24


@dataclass
class Sources:
    ana: dict[str, pd.Series]
    ons: dict[str, pd.DataFrame]
    gauge_rain: pd.DataFrame
    soil: pd.DataFrame
    prev: dict[str, dict[int, pd.DataFrame]]
    era5: pd.DataFrame
    zone_area: pd.Series


def load_sources(missing_gauges_ok: bool = False) -> Sources:
    """``missing_gauges_ok`` deixa a chuva dos pluviômetros vazia se o parquet não existe.

    Só a previsão ao vivo usa isso, quando a coleta dos postos estourou o tempo.
    O backtest continua exigindo o arquivo.
    """
    from src.qc import gauges

    ana = {k: data.ana_input(code) for k, code in STATIONS.items()}
    ons = {k: pd.DataFrame({"q": data.ons_observed(r), "afl": data.ons_observed(r, "afluente_m3s")}) for k, r in PLANTS.items()}
    zone_path = gauges.outputs(config.FEATURE_QC == "causal")[1]
    if (not zone_path.exists()) and missing_gauges_ok:
        gauge = pd.DataFrame(index=pd.DatetimeIndex([], tz="UTC"))
    else:
        gz = gauges.load_zones(causal=config.FEATURE_QC == "causal")
        gauge = gz[[c for c in gz.columns if not str(c).startswith("n_")]]
    soil = pd.concat({f"{k}_{z}": s for k, col in SOIL_LAYERS.items() for z, s in rain.zone_rain("era5_land", col).items()}, axis=1)
    prev = {m: rain.load_prev(p) for m, p in FORECAST_MODELS.items()}
    area = pd.read_csv(ZONES_CSV).set_index("zona").area_km2
    return Sources(ana, ons, gauge, soil, prev, rain.zone_rain("era5", "precipitation"), area)


def known(series: pd.Series, index: pd.DatetimeIndex, delay_h: int, max_age_h: int) -> pd.Series:
    return data.last_available(series, index, delay_h, max_age_h).valor


def lagged(frame: pd.DataFrame | pd.Series, index: pd.DatetimeIndex, delay_h: int):
    """Valor da hora t − atraso (sem preencher)."""
    return frame.reindex(index - pd.Timedelta(hours=delay_h)).set_axis(index)


def by_stage(stage: np.ndarray, table: tuple) -> np.ndarray:
    lag = np.full(len(stage), table[1][1], dtype=int)
    lo = -np.inf
    for hi, h in table:
        lag[(stage >= lo) & (stage < hi)] = h
        lo = hi
    return lag


def weighted_mean(frame: pd.DataFrame, area: pd.Series) -> pd.Series:
    w = area.reindex(frame.columns).to_numpy(float)
    v = frame.to_numpy(float)
    ok = np.isfinite(v)
    den = (ok * w).sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return pd.Series(np.where(den > 0, np.nansum(v * w, axis=1) / den, np.nan), index=frame.index)


def build_base(src: Sources, index: pd.DatetimeIndex) -> pd.DataFrame:
    """``index``: grade horária contínua em UTC."""
    ana_d, ons_d = config.DELAY_H["ana"], config.DELAY_H["ons"]
    f: dict[str, pd.Series] = {}
    stage = {}
    for k in STATIONS:
        age = config.MAX_AGE_H if k == "pm" else MAX_AGE_H
        last = data.last_available(src.ana[k], index, ana_d, age)
        x = last.valor
        stage[k] = x
        f[f"{k}_h"] = x
        f[f"{k}_idade_h"] = ((index - last.hora) / pd.Timedelta(hours=1)).where(x.notna())
        for h in CHANGES_H:
            f[f"{k}_d{h}"] = x - x.shift(h)
    f["pm_acel3"] = (stage["pm"] - stage["pm"].shift(3)) - (stage["pm"].shift(3) - stage["pm"].shift(6))
    pm_now = stage["pm"].to_numpy()
    pm_band = np.where(np.isfinite(pm_now), pm_now, 400.0)
    for k, table in LAG_BY_STAGE.items():
        lag = by_stage(pm_band, table)
        x = stage[k]
        past = np.full(len(index), np.nan)
        for h in np.unique(lag):
            sel = lag == h
            past[sel] = x.shift(int(h)).to_numpy()[sel]
        f[f"{k}_d_atraso"] = x - past
    for k in PLANTS:
        q = known(src.ons[k].q, index, ons_d, MAX_AGE_H)
        f[f"{k}_q"] = q
        f[f"{k}_dq6"] = q - q.shift(6)
        f[f"{k}_dq24"] = q - q.shift(24)
    afl = known(src.ons["foz"].afl, index, ons_d, MAX_AGE_H)
    f["foz_afl"] = afl
    f["foz_afl_dq6"] = afl - afl.shift(6)
    f["cascata_sup_q"] = f["ita_uhe_q"] + f["mo_q"]
    f["entrada_regulada_q"] = f["foz_q"] + f["qqx_q"]

    r = lagged(src.gauge_rain, index, ana_d)
    acc = {}
    for k in RAIN_ACC_H:
        s = r.rolling(k, min_periods=int(np.ceil(k * RAIN_MIN_COVER))).mean() * k
        acc[k] = s
        for z in r.columns:
            f[f"chuva_{z}_{k}h"] = s[z]
        f[f"chuva_inc_{k}h"] = weighted_mean(s, src.zone_area)
    decay = API_DECAY_PER_DAY ** (1 / 24)
    api = r.fillna(0.0).ewm(alpha=1 - decay, adjust=False).mean() / (1 - decay)
    for z in r.columns:
        f[f"api_{z}"] = api[z]
    f["api_inc"] = weighted_mean(api, src.zone_area)

    soil = lagged(src.soil, index, ERA5_DELAY_H)
    for c in soil.columns:
        f[c] = soil[c]
    for k in SOIL_LAYERS:
        cols = [c for c in soil.columns if c.startswith(f"{k}_") and not c.endswith("acima_foz")]
        f[f"{k}_inc"] = weighted_mean(soil[cols].set_axis([c[len(k) + 1:] for c in cols], axis=1), src.zone_area)

    doy = index.dayofyear.to_numpy() - 1 + index.hour.to_numpy() / 24
    f["sazon_sen"] = pd.Series(np.sin(2 * np.pi * doy / 365.25), index=index)
    f["sazon_cos"] = pd.Series(np.cos(2 * np.pi * doy / 365.25), index=index)
    return pd.DataFrame(f, index=index).astype("float32")


def known_foz_routing(foz: pd.Series, index: pd.DatetimeIndex, leads: tuple[int, ...] = config.LEADS,
                      delay_h: int = config.DELAY_H["ons"]) -> tuple[np.ndarray, np.ndarray]:
    """Vazão da Foz propagada até Porto Mauá pelo Muskingum-Cunge do legado (parâmetros congelados).

    Entra a defluência publicada até t − atraso e, depois dela, a última vazão constante. Devolve
    a vazão propagada em t (n,) e a variação entre t e t + L (n, L), em m³/s.
    """
    from legacy.models.hydrology_physics import route_muskingum

    hour = pd.Timedelta(hours=1)
    vals = foz.to_numpy(float) if len(foz) else np.array([], dtype=float)
    if len(vals) == 0 or not np.isfinite(vals).any():
        return np.full(len(index), np.nan), np.full((len(index), len(leads)), np.nan)
    base = foz.index[0]
    obs_pos = np.flatnonzero(np.isfinite(vals))
    ff = foz.ffill().to_numpy(float)
    lead_arr = np.asarray(leads)
    q0 = np.full(len(index), np.nan)
    dq = np.full((len(index), len(leads)), np.nan)
    for i, t in enumerate(index):
        cutoff = int((t - pd.Timedelta(hours=delay_h) - base) / hour)
        if cutoff < 0:
            continue
        k = obs_pos.searchsorted(min(cutoff, len(vals) - 1), side="right") - 1
        if k < 0:
            continue
        last = obs_pos[k]
        p_t = int((t - base) / hour)
        if p_t - last > MUSK_MAX_AGE_H or last - MUSK_HISTORY_H + 1 < 0:
            continue
        hist = ff[last - MUSK_HISTORY_H + 1:last + 1]
        if np.isnan(hist).any():
            continue
        steps_after = p_t + lead_arr[-1] - last
        s1, s2 = legacy_runner._schemes(list(hist))
        routed = np.asarray(route_muskingum(route_muskingum(list(hist) + [hist[-1]] * steps_after, s1), s2))
        at_t = MUSK_HISTORY_H - 1 + (p_t - last)
        q0[i] = routed[at_t]
        dq[i] = routed[at_t + lead_arr] - routed[at_t]
    return q0, dq


def forecast_accumulations(prev: dict[int, pd.DataFrame], index: pd.DatetimeIndex, leads: tuple[int, ...]) -> dict[str, np.ndarray]:
    """Chuva prevista acumulada em (t, t + L] por zona, só com o previous_dayN publicado. {zona: (n, L)}."""
    offsets = np.arange(1, max(leads) + 1)
    out = {}
    for zone in prev[0].columns:
        m = rain.forecast_rain_matrix(prev, zone, index, offsets)
        cum = np.cumsum(m, axis=1)
        out[zone] = cum[:, np.asarray(leads) - 1]
    return out


def perfect_accumulations(era5: pd.DataFrame, index: pd.DatetimeIndex, leads: tuple[int, ...]) -> dict[str, np.ndarray]:
    out = {}
    grid = era5.reindex(pd.date_range(index[0], index[-1] + pd.Timedelta(hours=max(leads)), freq="1h"))
    for zone in era5.columns:
        cum = np.concatenate([[0.0], np.cumsum(grid[zone].to_numpy(float))])
        valid = np.concatenate([[0], np.cumsum(np.isfinite(grid[zone].to_numpy()))])
        start = np.arange(len(index))
        cols = []
        for L in leads:
            s = cum[start + L + 1] - cum[start + 1]
            n = valid[start + L + 1] - valid[start + 1]
            cols.append(np.where(n == L, s, np.nan))
        out[zone] = np.stack(cols, axis=1)
    return out


def build_leads(src: Sources, index: pd.DatetimeIndex, base: pd.DataFrame, leads: tuple[int, ...] = config.LEADS) -> dict[int, pd.DataFrame]:
    q0, dq = known_foz_routing(src.ons["foz"].q, index, leads)
    base["foz_musk_q"] = q0.astype("float32")
    fc = {m: forecast_accumulations(p, index, leads) for m, p in src.prev.items()}
    teto = perfect_accumulations(src.era5, index, leads)
    pm = src.ana["pm"]
    out = {}
    for j, L in enumerate(leads):
        f = {"foz_musk_dq": dq[:, j]}
        for m, zones in fc.items():
            frame = pd.DataFrame({z: v[:, j] for z, v in zones.items()}, index=index)
            for z in frame.columns:
                f[f"chuva_prev_{m}_{z}"] = frame[z].to_numpy()
            f[f"chuva_prev_{m}_inc"] = weighted_mean(frame.drop(columns="acima_foz", errors="ignore"), src.zone_area).to_numpy()
        frame = pd.DataFrame({z: v[:, j] for z, v in teto.items()}, index=index)
        for z in frame.columns:
            f[f"teto_chuva_era5_{z}"] = frame[z].to_numpy()
        f["teto_chuva_era5_inc"] = weighted_mean(frame.drop(columns="acima_foz", errors="ignore"), src.zone_area).to_numpy()
        y = pm.reindex(index + pd.Timedelta(hours=L)).to_numpy()
        f["alvo_h"] = y
        f["alvo_dh"] = y - base["pm_h"].to_numpy()
        out[L] = pd.DataFrame(f, index=index).astype("float32")
    return out


def build(src: Sources | None = None, start: pd.Timestamp = START, end: pd.Timestamp = config.DATA_END,
          leads: tuple[int, ...] = config.LEADS) -> tuple[pd.DataFrame, dict[int, pd.DataFrame]]:
    src = src or load_sources()
    index = data.hourly_grid(start, end)
    base = build_base(src, index)
    per_lead = build_leads(src, index, base, leads)
    return base, per_lead


def write(base: pd.DataFrame, per_lead: dict[int, pd.DataFrame]) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    base.rename_axis("time_utc").to_parquet(OUT_DIR / "base.parquet", compression="zstd")
    for L, df in per_lead.items():
        df.rename_axis("time_utc").to_parquet(OUT_DIR / f"lead_{L:02d}.parquet", compression="zstd")


def load(lead: int | None = None) -> pd.DataFrame:
    base = pd.read_parquet(OUT_DIR / "base.parquet")
    if lead is None:
        return base
    return base.join(pd.read_parquet(OUT_DIR / f"lead_{lead:02d}.parquet"))


def main() -> int:
    argparse.ArgumentParser(description=__doc__).parse_args()
    base, per_lead = build()
    write(base, per_lead)
    print(f"base: {base.shape}, por antecedência: {next(iter(per_lead.values())).shape[1]} colunas x {len(per_lead)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
