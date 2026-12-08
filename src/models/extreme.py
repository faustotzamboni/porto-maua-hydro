"""Regra para cheia acima do que o treino cobre bem (revisão do Claude da Fase 4, item 2).

Na cheia de mai/2024, o M1 passou 220 cm do pico em 24 h e a propagação da Foz, 15 cm. A Foz (20.240 m³/s) e a
cota (1.501 cm) ficaram abaixo do máximo do treino, mas no 1% mais alto: ali há poucas horas para a regressão.

Gatilho, conhecido na emissão: defluência da Foz publicada (``foz_q``) ou cota publicada acima do P99 das emissões
de treino do fold (no holdout, de todo o treino). Candidatas, fixadas antes de olhar os resultados:
- ``mistura``: a mediana e todos os quantis do M1 andam ``WEIGHT`` do caminho até a propagação da Foz;
- ``teto``: o mesmo, só quando o M1 está acima da Foz (corta a ultrapassagem e não mexe quando o M1 está abaixo).
A P(H >= limiar) sai dos quantis deslocados. Critério por antecedência (``verdict``): MAE nas emissões com gatilho
(todos os folds, com a cheia de mai/2024) ao menos ``MIN_GAIN`` menor que o do M1, ganho na maioria dos folds com
pelo menos ``MIN_PAIRS`` emissões com gatilho, e MAE na faixa 600-1000 dos folds regulares no máximo ``MAX_LOSS`` pior.
Se as duas passam, fica a ``mistura``, que é mais simples.
"""

from __future__ import annotations

import numpy as np

from src.backtest import config
from src.models import calibration

TRIGGER_Q = 0.99
WEIGHT = 0.5
MIN_GAIN = 0.05
MAX_LOSS = 0.01
MIN_PAIRS = 30
MODES = ("mistura", "teto")
# Antecedência -> candidata que entrou nos folds (scorecard com QC causal). Congelado antes de abrir o holdout.
ADOPTED: dict[int, str] = {}


def thresholds(foz_q: np.ndarray, h0: np.ndarray, train: np.ndarray) -> tuple[float, float]:
    return float(np.nanquantile(foz_q[train], TRIGGER_Q)), float(np.nanquantile(h0[train], TRIGGER_Q))


def active(foz_q: np.ndarray, h0: np.ndarray, thr: tuple[float, float]) -> np.ndarray:
    return (np.nan_to_num(foz_q, nan=-np.inf) > thr[0]) | (np.asarray(h0, float) > thr[1])


def shift(point: np.ndarray, foz: np.ndarray, mode: str) -> np.ndarray:
    """Deslocamento da previsão do M1 (cm) numa antecedência; 0 onde a Foz não tem previsão."""
    gap = np.nan_to_num(np.asarray(foz, float) - np.asarray(point, float))
    if mode == "teto":
        gap = np.minimum(gap, 0.0)
    return WEIGHT * gap


def apply(arrs: dict, foz_point: np.ndarray, on: np.ndarray, leads: list[int], mode: str) -> dict:
    """Cópia dos campos do método (``point``, ``q7a``/``q7b``, ``pa``/``pb``, ``qa``/``qb``) com a regra nas ``leads``."""
    out = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in arrs.items()}
    for L in leads:
        j = config.LEADS.index(L)
        d = np.where(on, shift(arrs["point"][:, j], foz_point[:, j], mode), 0.0)
        out["point"][:, j] = arrs["point"][:, j] + d
        for v in ("a", "b"):
            if f"q7{v}" not in arrs:
                continue
            q7 = arrs[f"q7{v}"][:, j] + d[:, None]
            out[f"q7{v}"][:, j] = q7
            if f"q{v}" in arrs:
                out[f"q{v}"][:, j] = calibration.dense_quantiles(q7, config.QUANTILES, config.ALL_Q)
            for t, thr in enumerate(config.THRESHOLDS):
                out[f"p{v}"][:, j, t] = calibration.exceedance(q7, config.QUANTILES, thr)
    return out
