"""Chuva média por zona da bacia, a partir da grade de 77 pontos (Open-Meteo, horas em UTC).

Peso de cada ponto = área do polígono HydroBASINS que o contém / número de pontos do polígono.
O valor horário em T é a chuva de (T − 1 h, T], como o Open-Meteo entrega.

Previous Runs: ``precipitation`` (dia 0) e ``precipitation_previous_dayN`` (valor previsto
pelo menos 24·N h antes da hora válida). Na emissão t, a hora válida t + h só pode usar
N >= (h + latência) / 24 (``honest_day``).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.backtest import config
from src.ingest import openmeteo

ROOT = Path(__file__).resolve().parents[2]
MEMBERSHIP_CSV = ROOT / "data" / "processed" / "basins" / "grid_membership.csv"
CACHE_DIR = ROOT / "data" / "processed" / "features"
PREV_COLUMNS = ("precipitation", *(f"precipitation_previous_day{n}" for n in range(1, 6)))
MAX_PREV_DAY = 5


def point_weights() -> pd.DataFrame:
    m = pd.read_csv(MEMBERSHIP_CSV)
    m["w"] = m.sub_area_km2 / m.groupby("hybas_id").point_id.transform("count")
    w = m.groupby(["zona", "point_id"]).w.sum().reset_index()
    w["w"] = w.w / w.groupby("zona").w.transform("sum")
    return w


def zone_means(long: pd.DataFrame, column: str, weights: pd.DataFrame) -> pd.DataFrame:
    """``long``: point_id, time, column. Devolve tempo x zona. Hora com algum ponto nulo na zona fica NaN."""
    wide = long.pivot_table(index="time", columns="point_id", values=column, aggfunc="first", dropna=False)
    wide = wide.apply(pd.to_numeric, errors="coerce").clip(lower=0)
    out = {}
    for zone, g in weights.groupby("zona"):
        cols = [p for p in g.point_id if p in wide.columns]
        ww = g.set_index("point_id").w.reindex(cols).to_numpy()
        vals = wide[cols].to_numpy()
        res = vals @ ww / ww.sum()
        res[np.isnan(vals).any(axis=1)] = np.nan
        out[zone] = res
    return pd.DataFrame(out, index=wide.index).sort_index()


def zone_rain(product: str, column: str, refresh: bool = False) -> pd.DataFrame:
    path = CACHE_DIR / f"chuva_zona_{product}_{column}.parquet"
    if path.exists() and not refresh:
        return pd.read_parquet(path)
    raw = openmeteo.load(product)
    df = zone_means(raw[["point_id", "time", column]], column, point_weights()).astype("float32")
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, compression="zstd")
    return df


def honest_day(hours_ahead: np.ndarray | int, latency_h: int = config.NWP_LATENCY_H) -> np.ndarray:
    """Menor N de previous_dayN garantidamente publicado na emissão para a hora válida t + h.

    h <= −latência: dia 0 (rodada com hora válida já passada há tempo suficiente).
    """
    h = np.asarray(hours_ahead, float)
    n = np.ceil((h + latency_h) / 24.0)
    return np.clip(n, 0, None).astype(int)


def forecast_rain_matrix(prev: dict[int, pd.DataFrame], zone: str, emissions: pd.DatetimeIndex, offsets: np.ndarray) -> np.ndarray:
    """Chuva da zona nas horas t + offsets (offsets em h, podem ser negativos), com o dia honesto de cada uma.

    Hora que pediria N > 5 recebe NaN.
    """
    out = np.full((len(emissions), len(offsets)), np.nan, dtype="float32")
    days = honest_day(offsets)
    for j, (off, n) in enumerate(zip(offsets, days)):
        if n > MAX_PREV_DAY:
            continue
        s = prev[n][zone]
        out[:, j] = s.reindex(emissions + pd.Timedelta(hours=int(off))).to_numpy()
    return out


def load_prev(product: str = "prev_ecmwf_ifs025") -> dict[int, pd.DataFrame]:
    return {n: zone_rain(product, col) for n, col in enumerate(PREV_COLUMNS)}


def updated_path(product: str) -> Path:
    return CACHE_DIR / f"atualizado_{product}.json"


def mark_updated(product: str, window: str, now: pd.Timestamp | None = None) -> None:
    """Hora em que o cache por zona recebeu a última resposta inteira. Vai junto no cache do Actions.

    O cache refeito do bruto (``zone_rain``) não grava esta hora: a idade dele fica desconhecida.
    """
    now = pd.Timestamp.now(tz="UTC") if now is None else pd.Timestamp(now)
    path = updated_path(product)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"baixado_em": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "janela": window}), encoding="utf-8")


def last_update(product: str) -> pd.Timestamp | None:
    path = updated_path(product)
    if not path.exists():
        return None
    try:
        return pd.Timestamp(json.loads(path.read_text(encoding="utf-8"))["baixado_em"])
    except (ValueError, KeyError, TypeError):
        return None
