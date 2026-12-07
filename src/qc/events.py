"""Eventos de cheia em Porto Mauá e completude dos sinais a montante em cada um.

Evento: horas seguidas com cota limpa >= limiar. Dois trechos acima do limiar separados por
até ``MERGE_GAP_H`` horas (abaixo do limiar ou sem dado) formam um evento só.

Completude: fração de horas com valor (``origem`` != ``faltante``) na janela
[início - 72 h, fim], que contém a subida. "Completo" exige pelo menos ``MIN_COVERAGE``
em Porto Mauá, em Itapiranga ou Alto Uruguai, e na defluência da Foz (ONS).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SERIES_DIR = ROOT / "data" / "processed" / "series"
MERGE_GAP_H = 24
PRE_WINDOW_H = 72
MIN_COVERAGE = 0.9
THRESHOLDS = (720, 800)


def load_hourly(name: str) -> pd.DataFrame:
    return pd.read_parquet(SERIES_DIR / f"{name}_horario.parquet")


def find_events(stage: pd.Series, threshold: float, merge_gap_h: int = MERGE_GAP_H) -> pd.DataFrame:
    """``stage`` indexado por hora UTC (grade regular). Devolve início, fim, pico e hora do pico."""
    above = (stage >= threshold).to_numpy()
    idx = stage.index
    runs = []
    start = None
    for i, flag in enumerate(above):
        if flag and start is None:
            start = i
        elif not flag and start is not None:
            runs.append([start, i - 1])
            start = None
    if start is not None:
        runs.append([start, len(above) - 1])
    merged: list[list[int]] = []
    for run in runs:
        if merged and run[0] - merged[-1][1] - 1 <= merge_gap_h:
            merged[-1][1] = run[1]
        else:
            merged.append(run)
    rows = []
    for a, b in merged:
        window = stage.iloc[a : b + 1]
        rows.append(
            {
                "inicio_utc": idx[a],
                "fim_utc": idx[b],
                "duracao_h": int(b - a + 1),
                "horas_acima": int((window >= threshold).sum()),
                "pico_cm": float(window.max()),
                "hora_pico_utc": window.idxmax(),
                "horas_sem_dado": int(window.isna().sum()),
            }
        )
    return pd.DataFrame(rows)


def coverage(series: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp, column: str) -> float:
    window = series[(series.time_utc >= start) & (series.time_utc <= end)]
    hours = int((end - start) / pd.Timedelta("1h")) + 1
    if hours <= 0:
        return np.nan
    return float(window[column].notna().sum()) / hours


def events_with_coverage(threshold: float) -> pd.DataFrame:
    pm = load_hourly("ana_74720000")
    stage = pm.set_index("time_utc").nivel_cm
    events = find_events(stage, threshold)
    if events.empty:
        return events
    upstream = {
        "cob_portomaua": (pm, "nivel_cm"),
        "cob_itapiranga": (load_hourly("ana_74329000"), "nivel_cm"),
        "cob_altouruguai": (load_hourly("ana_74500000"), "nivel_cm"),
        "cob_foz_ons": (load_hourly("ons_RIUHFC"), "defluente_m3s"),
    }
    for name, (df, column) in upstream.items():
        events[name] = [
            round(coverage(df, s - pd.Timedelta(hours=PRE_WINDOW_H), e, column), 3) for s, e in zip(events.inicio_utc, events.fim_utc)
        ]
    events["completo"] = (
        (events.cob_portomaua >= MIN_COVERAGE)
        & ((events.cob_itapiranga >= MIN_COVERAGE) | (events.cob_altouruguai >= MIN_COVERAGE))
        & (events.cob_foz_ons >= MIN_COVERAGE)
    )
    events.insert(0, "limiar_cm", threshold)
    return events


def daily_consistent_events(threshold: float) -> pd.DataFrame:
    """Conferência com a cota diária do HidroWeb (consistida até 2023-12, bruta depois)."""
    from src.ingest.ana_hidroserie import daily

    d = daily("74720000", "1")
    d = d.sort_values("NivelConsistencia").drop_duplicates("data", keep="last").set_index("data").valor
    d = d.asfreq("D")
    ev = find_events(d, threshold, merge_gap_h=1)
    if not ev.empty:
        ev = ev.rename(columns={"inicio_utc": "inicio", "fim_utc": "fim", "duracao_h": "duracao_d", "horas_acima": "dias_acima",
                                "hora_pico_utc": "dia_pico", "horas_sem_dado": "dias_sem_dado"})
    return ev
