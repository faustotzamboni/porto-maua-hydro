"""Séries para o backtest, com controle do que estava disponível em cada emissão.

O alvo é a cota de Porto Mauá só nas horas observadas (``origem`` = ``obs`` ou ``obs_vizinho``), com o QC
completo. Horas interpoladas ficam fora: o valor delas depende da leitura seguinte, que ainda não existia.
As entradas (``ana_input``) usam o QC de ``config.FEATURE_QC``.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from src.backtest import config

ROOT = Path(__file__).resolve().parents[2]
SERIES_DIR = ROOT / "data" / "processed" / "series"
OBSERVED = ("obs", "obs_vizinho")


def hourly_grid(start: pd.Timestamp, end: pd.Timestamp) -> pd.DatetimeIndex:
    return pd.date_range(start, end, freq="1h", tz="UTC")


@lru_cache(maxsize=None)
def ana_observed(code: str, qc: str = "completo") -> pd.Series:
    """Cota horária limpa só nas horas observadas, numa grade horária completa. ``qc``: "completo" ou "causal"."""
    tag = "_causal" if qc == "causal" else ""
    df = pd.read_parquet(SERIES_DIR / f"ana_{code}_horario{tag}.parquet", columns=["time_utc", "nivel_cm", "origem"])
    s = df.set_index("time_utc").nivel_cm.where(df.set_index("time_utc").origem.isin(OBSERVED))
    return s.asfreq("1h")


def ana_input(code: str) -> pd.Series:
    """Cota que entra como variável (e como cota publicada na emissão), no QC de ``config.FEATURE_QC``."""
    return ana_observed(code, config.FEATURE_QC)


@lru_cache(maxsize=None)
def ons_observed(reservoir: str, column: str = "defluente_m3s") -> pd.Series:
    df = pd.read_parquet(SERIES_DIR / f"ons_{reservoir}_horario.parquet")
    s = df.set_index("time_utc")[column]
    if column == "defluente_m3s":
        s = s.where(df.set_index("time_utc").origem == "obs")
    return s.asfreq("1h")


def target(index: pd.DatetimeIndex) -> pd.Series:
    return ana_observed("74720000").reindex(index)


def last_available(series: pd.Series, index: pd.DatetimeIndex, delay_h: int, max_age_h: int | None = None) -> pd.DataFrame:
    """Para cada emissão t: último valor observado com hora <= t - atraso, e a hora dele.

    ``max_age_h``: se a leitura for mais velha que isso (contado de t), devolve NaN.
    """
    s = series.dropna()
    cutoff = index - pd.Timedelta(hours=delay_h)
    pos = s.index.searchsorted(cutoff, side="right") - 1
    ok = pos >= 0
    values = np.full(len(index), np.nan)
    times = np.full(len(index), np.datetime64("NaT", "ns"), dtype="datetime64[ns]")
    values[ok] = s.to_numpy()[pos[ok]]
    times[ok] = s.index.tz_convert(None).to_numpy()[pos[ok]]
    out = pd.DataFrame({"valor": values, "hora": pd.to_datetime(times).tz_localize("UTC")}, index=index)
    if max_age_h is not None:
        stale = (index - out.hora) > pd.Timedelta(hours=max_age_h)
        out.loc[stale, "valor"] = np.nan
    return out


def value_at(series: pd.Series, times: pd.DatetimeIndex | pd.Series) -> np.ndarray:
    """Valor observado exatamente na hora pedida (NaN se faltante)."""
    return series.reindex(pd.DatetimeIndex(times)).to_numpy()
