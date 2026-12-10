"""Sombra com os membros do ECMWF já arquivados. Não há backtest.

Cada valor do parquet é a chuva do intervalo de 3 h que termina em ``valid_time``
(``temporal_resolution_seconds`` = 10800 no arquivo). A água gerada de cada membro
entra no mesmo modelo da sombra determinística. A linha guarda P10, P50 e P90 em
48, 72, 96 e 120 h. A conta tem de caber em 10 min; se passar de 8, a linha fica
sem número e com o motivo.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from src.backtest.fase4b import LAG_H
from src.features import rain

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / "data" / "archive" / "ensemble" / "ecmwf_ifs025"
LEADS = (48, 72, 96, 120)
STEP = pd.Timedelta(hours=3)
MIN_MEMBERS = 20
BUDGET_S = 8 * 60
MIN_COVER = 0.8


def window_rain(times: pd.DatetimeIndex, values: np.ndarray, start: pd.Timestamp, end: pd.Timestamp,
                step: pd.Timedelta = STEP) -> float:
    """Soma da chuva em (start, end], com cada valor cobrindo os ``step`` anteriores."""
    total = 0.0
    covered = pd.Timedelta(0)
    span = end - start
    if span <= pd.Timedelta(0):
        return float("nan")
    for moment, value in zip(times, values):
        if not np.isfinite(value):
            continue
        left = max(moment - step, start)
        right = min(pd.Timestamp(moment), end)
        if right <= left:
            continue
        total += float(value) * ((right - left) / step)
        covered += right - left
    if covered / span < MIN_COVER:
        return float("nan")
    return total


def member_stages(agua_by_member: dict[int, pd.DataFrame], h0: float, row: pd.Series, spec: dict) -> np.ndarray:
    from src.product.shadow import predict_delta

    out = []
    for agua in agua_by_member.values():
        if not np.isfinite(agua.to_numpy(dtype=float)).any():
            out.append(np.nan)
            continue
        out.append(float(h0) + predict_delta(spec, row, agua))
    return np.asarray(out, float)


def quantiles(stages: np.ndarray) -> dict | None:
    ok = stages[np.isfinite(stages)]
    if len(ok) < MIN_MEMBERS:
        return None
    p10, p50, p90 = np.percentile(ok, [10, 50, 90])
    return {"p10": round(float(p10), 1), "p50": round(float(p50), 1), "p90": round(float(p90), 1), "membros": int(len(ok))}


def _available(path: Path) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    meta = pq.read_schema(path).metadata or {}
    raw = meta.get(b"archive")
    if not raw:
        return None
    info = json.loads(raw)
    return pd.Timestamp(info["init_time_utc"]), pd.Timestamp(info["available_at_utc"])


def latest_run(when: pd.Timestamp, folder: Path = ARCHIVE) -> Path | None:
    """Rodada já disponível na emissão, a de inicialização mais recente."""
    when = pd.Timestamp(when)
    best = None
    for path in folder.glob("*/*/*.parquet"):
        times = _available(path)
        if times is None or times[1] > when:
            continue
        if best is None or times[0] > best[0]:
            best = (times[0], path)
    return None if best is None else best[1]


def _zone_frames(path: Path) -> dict[int, pd.DataFrame]:
    frame = pq.read_table(path).to_pandas()
    frame["point_id"] = frame["point_id"].astype(str)
    frame["time"] = pd.to_datetime(frame["valid_time"], utc=True)
    values = pd.to_numeric(frame["precipitation_mm"], errors="coerce").to_numpy(dtype="float64")
    frame["precipitation_mm"] = np.where(np.isfinite(values), np.maximum(values, 0.0), np.nan)
    weights = rain.point_weights()
    out = {}
    for member, part in frame.groupby("member", sort=True):
        out[int(member)] = rain.zone_means(part[["point_id", "time", "precipitation_mm"]], "precipitation_mm", weights)
    return out


def _agua(zones: pd.DataFrame, wet: pd.DataFrame, when: pd.Timestamp, lead: int) -> pd.DataFrame:
    cols = {}
    emission = pd.Timestamp(when)
    for zone, lag in LAG_H.items():
        if zone not in zones.columns or zone not in wet.columns:
            continue
        start = emission - pd.Timedelta(hours=lag)
        end = emission + pd.Timedelta(hours=lead - lag)
        times = zones.index
        values = zones[zone].to_numpy(float)
        rain_mm = window_rain(times, values, start, end)
        if not np.isfinite(rain_mm):
            cols[f"agua_{zone}"] = np.nan
            continue
        # Chuva depois da emissão usa a umidade já publicada, como a sombra determinística.
        wet_hour = emission if end > emission else end
        wetness = wet[zone].reindex([wet_hour]).iloc[0] if wet_hour in wet.index else np.nan
        if not np.isfinite(wetness):
            wetness = wet[zone].reindex([emission]).iloc[0]
        cols[f"agua_{zone}"] = rain_mm * wetness if np.isfinite(wetness) else np.nan
    return pd.DataFrame(cols, index=[emission])


def scenarios(when: pd.Timestamp, h0: float, rows: dict, spec: dict, folder: Path = ARCHIVE,
              started: float | None = None) -> dict:
    """P10, P50 e P90 por prazo. Sem arquivo, ou estourando o tempo, volta o motivo e sem número."""
    started = time.monotonic() if started is None else started
    empty = {str(lead): None for lead in LEADS}
    if not folder.exists():
        return {"motivo": "sem ensemble arquivado", "prazos": empty}
    path = latest_run(when, folder)
    if path is None:
        return {"motivo": "nenhuma rodada disponível na emissão", "prazos": empty}
    if time.monotonic() - started > BUDGET_S:
        return {"motivo": "ensemble passou de 8 min", "prazos": empty}
    init, available = _available(path)
    from src.backtest.fase4b import wetness

    wet = wetness(pd.DatetimeIndex([pd.Timestamp(when)]))
    by_member = _zone_frames(path)
    prazos = {}
    for lead in LEADS:
        if time.monotonic() - started > BUDGET_S:
            prazos[str(lead)] = None
            continue
        fitted = spec["modelos"]["ecmwf"].get(str(lead))
        row_lead = int(fitted.get("linha", lead)) if fitted else lead
        if fitted is None or row_lead not in rows:
            prazos[str(lead)] = None
            continue
        aguas = {member: _agua(zones, wet, when, lead) for member, zones in by_member.items()}
        summary = quantiles(member_stages(aguas, h0, rows[row_lead], fitted))
        prazos[str(lead)] = summary
    motivo = None if any(item is not None for item in prazos.values()) else "membros sem janela de chuva"
    return {
        "init": init.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "disponivel_em": available.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "arquivo": path.name,
        "motivo": motivo,
        "prazos": prazos,
    }
