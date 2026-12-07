"""Faixa de incerteza empírica para qualquer previsão pontual.

Quantis = previsão + quantis do erro (obs − previsão) medido nas emissões de treino do fold,
por antecedência e por grupo conhecido na emissão: faixa da cota (< 600, 600-1000, >= 1000 cm)
x tendência das últimas 6 h (sobe, estável, desce). Grupo com menos de ``MIN_N`` erros usa
todos os erros da antecedência. P(H >= limiar) sai da mesma distribuição de erros.
"""

from __future__ import annotations

import numpy as np

from src.backtest import config

MIN_N = 200
STAGE_BANDS = (600.0, 1000.0)
TREND_CODES = {"desce": 0, "estavel": 1, "sobe": 2}


def groups(h0: np.ndarray, trend: np.ndarray) -> np.ndarray:
    band = np.digitize(np.asarray(h0, float), STAGE_BANDS)
    code = np.vectorize(TREND_CODES.get)(np.asarray(trend))
    return band * 3 + code


def fit_apply(point: np.ndarray, y: np.ndarray, gid: np.ndarray, train: np.ndarray, test: np.ndarray,
              quantiles: tuple[float, ...], thresholds: tuple[float, ...] = config.THRESHOLDS,
              min_n: int = MIN_N) -> tuple[np.ndarray, np.ndarray]:
    """Devolve quantis (n, L, Q) e P(H >= limiar) (n, L, T), preenchidos só nas linhas ``test``."""
    n, n_leads = point.shape
    q_out = np.full((n, n_leads, len(quantiles)), np.nan, dtype="float32")
    p_out = np.full((n, n_leads, len(thresholds)), np.nan, dtype="float32")
    qs = np.asarray(quantiles)
    for j in range(n_leads):
        res = y[:, j] - point[:, j]
        usable = train & np.isfinite(res)
        if usable.sum() < min_n:
            continue
        pooled = np.sort(res[usable])
        target_rows = test & np.isfinite(point[:, j])
        for g in np.unique(gid[target_rows]):
            rows = target_rows & (gid == g)
            sel = usable & (gid == g)
            r = np.sort(res[sel]) if sel.sum() >= min_n else pooled
            q_out[rows, j, :] = point[rows, j, None] + np.quantile(r, qs)[None, :]
            for k, thr in enumerate(thresholds):
                p_out[rows, j, k] = 1.0 - np.searchsorted(r, thr - point[rows, j], side="left") / len(r)
    return q_out, p_out
