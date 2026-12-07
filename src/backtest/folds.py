"""Folds por ano hidrológico (1º de março), deixa-um-ano-de-fora, com carência nas bordas.

- O pedaço inicial antes do primeiro 1º de março (2018-12-21..2019-02-28) entra no primeiro ano.
- A cheia de mai/2024 é um fold próprio (``cheia_2024_05``), tirado do ano 2024.
- Holdout: os 12 meses mais recentes (``config.HOLDOUT_START`` em diante), fora de qualquer fold.
- Uma emissão t só é pontuada no fold se [t, t + 72 h] cabe inteiro no fold (o alvo não pula a borda).
- No treino do fold k, ficam fora as emissões a menos de 72 h do fold k (antes ou depois).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from src.backtest import config


@dataclass(frozen=True)
class Fold:
    name: str
    start: pd.Timestamp
    end: pd.Timestamp  # exclusivo
    pieces: tuple[tuple[pd.Timestamp, pd.Timestamp], ...]


def build_folds(first: pd.Timestamp, holdout_start: pd.Timestamp = config.HOLDOUT_START,
                may2024: tuple[pd.Timestamp, pd.Timestamp] = config.MAY2024) -> list[Fold]:
    m = config.HYDRO_YEAR_START_MONTH
    first_edge = pd.Timestamp(year=first.year + (1 if first.month >= m else 0), month=m, day=1, tz="UTC")
    edges = []
    t = first_edge + pd.DateOffset(years=1)
    while t < holdout_start:
        edges.append(t)
        t = t + pd.DateOffset(years=1)
    bounds = [first, *edges, holdout_start]
    folds = []
    for a, b in zip(bounds[:-1], bounds[1:]):
        last_day = b - pd.Timedelta(days=1)
        name = f"ano_{last_day.year if last_day.month >= m else last_day.year - 1}"
        ma, mb = may2024
        if a <= ma and mb <= b:
            folds.append(Fold(name, a, b, ((a, ma), (mb, b))))
            folds.append(Fold("cheia_2024_05", ma, mb, ((ma, mb),)))
        else:
            folds.append(Fold(name, a, b, ((a, b),)))
    return folds


def assign(index: pd.DatetimeIndex, folds: list[Fold], horizon_h: int = config.MAX_LEAD) -> pd.Series:
    """Fold de pontuação de cada emissão (None se cai em borda, no holdout ou fora)."""
    out = np.full(len(index), None, dtype=object)
    span = pd.Timedelta(hours=horizon_h)
    for fold in folds:
        for a, b in fold.pieces:
            hit = (index >= a) & (index + span < b)
            out[hit] = fold.name
    return pd.Series(out, index=index)


def train_mask(index: pd.DatetimeIndex, folds: list[Fold], test: str, embargo_h: int = config.EMBARGO_H,
               horizon_h: int = config.MAX_LEAD) -> np.ndarray:
    """Emissões que podem treinar o fold ``test``: pontuáveis em outro fold e longe dele."""
    labels = assign(index, folds, horizon_h)
    mask = labels.notna().to_numpy() & (labels != test).to_numpy()
    gap = pd.Timedelta(hours=embargo_h)
    span = pd.Timedelta(hours=horizon_h)
    fold = next(f for f in folds if f.name == test)
    for a, b in fold.pieces:
        near = (index + span >= a - gap) & (index < b + gap)
        mask &= ~near
    return mask
