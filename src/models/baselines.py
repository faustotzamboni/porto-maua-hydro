"""Baselines do backtest (PLANO_MESTRE, Fase 2).

Todas as funções recebem o que estava disponível na emissão t:
``h0`` = última cota de Porto Mauá publicada e ``age_h`` = t − hora dessa leitura.
A previsão para t + L vale para o horizonte ``L + age_h`` a partir da leitura.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

TREND_WINDOW_H = 6
TREND_HALF_LIFE_H = 12.0
# Atraso Foz do Chapecó (ONS) -> Porto Mauá por faixa de cota (reports/atrasos_por_vazao.md, Fase 1).
FOZ_LAG_BY_STAGE = ((300.0, 37), (500.0, 32), (700.0, 26), (900.0, 26), (np.inf, 22))
FOZ_BETA_BANDS = (300.0, 600.0)


def persistence(h0: np.ndarray, leads: tuple[int, ...]) -> np.ndarray:
    return np.repeat(np.asarray(h0, float)[:, None], len(leads), axis=1)


def damped_sum(k: np.ndarray, half_life: float = TREND_HALF_LIFE_H) -> np.ndarray:
    """Σ_{h=1..k} 2^(-h/meia-vida), o mesmo laço de scripts/audit_2026_12/hindcast.py em forma fechada."""
    r = 2.0 ** (-1.0 / half_life)
    k = np.asarray(k, float)
    return r * (1.0 - r**k) / (1.0 - r)


def damped_trend(h0: np.ndarray, h_prev: np.ndarray, age_h: np.ndarray, leads: tuple[int, ...]) -> np.ndarray:
    """Tendência das últimas 6 h, amortecida. ``h_prev`` = cota 6 h antes da leitura ``h0`` (NaN vira persistência)."""
    h0 = np.asarray(h0, float)
    rate = np.nan_to_num((h0 - np.asarray(h_prev, float)) / TREND_WINDOW_H)
    k = np.asarray(age_h, float)[:, None] + np.asarray(leads, float)[None, :]
    return h0[:, None] + rate[:, None] * damped_sum(k)


def foz_lag(h0: np.ndarray) -> np.ndarray:
    h0 = np.asarray(h0, float)
    out = np.full(len(h0), FOZ_LAG_BY_STAGE[-1][1], dtype=int)
    for upper, lag in reversed(FOZ_LAG_BY_STAGE):
        out[h0 < upper] = lag
    return out


def foz_band(h0: np.ndarray) -> np.ndarray:
    return np.digitize(np.asarray(h0, float), FOZ_BETA_BANDS)


def foz_delta_q(t: pd.DatetimeIndex, t0: pd.DatetimeIndex, h0: np.ndarray, foz: pd.Series, foz_last_time: pd.DatetimeIndex,
                leads: tuple[int, ...]) -> np.ndarray:
    """Variação da defluência da Foz que corresponde à variação da cota entre t0 e t + L.

    ΔQ = Q(min(t + L − atraso, última hora publicada)) − Q(t0 − atraso). Depois da última hora
    publicada, a defluência fica como está (nada do futuro entra).
    """
    lag = pd.to_timedelta(foz_lag(h0), unit="h")
    start = foz.reindex(pd.DatetimeIndex(t0 - lag)).to_numpy()
    out = np.full((len(t), len(leads)), np.nan)
    for j, L in enumerate(leads):
        end_time = pd.DatetimeIndex(t + pd.Timedelta(hours=L) - lag)
        end_time = end_time.where(end_time <= foz_last_time, foz_last_time)
        out[:, j] = foz.reindex(end_time).to_numpy() - start
    return out


def fit_foz_beta(dq: np.ndarray, dh: np.ndarray, band: np.ndarray, n_bands: int = len(FOZ_BETA_BANDS) + 1) -> np.ndarray:
    """β por antecedência e faixa, mínimos quadrados pela origem: ΔH ≈ β ΔQ (cm por m³/s)."""
    beta = np.zeros((n_bands, dq.shape[1]))
    for b in range(n_bands):
        rows = band == b
        for j in range(dq.shape[1]):
            x, y = dq[rows, j], dh[rows, j]
            ok = np.isfinite(x) & np.isfinite(y)
            den = float(np.sum(x[ok] ** 2))
            beta[b, j] = float(np.sum(x[ok] * y[ok]) / den) if den > 0 and ok.sum() >= 30 else 0.0
    return beta


def foz_propagation(h0: np.ndarray, dq: np.ndarray, band: np.ndarray, beta: np.ndarray) -> np.ndarray:
    return np.asarray(h0, float)[:, None] + np.nan_to_num(dq) * beta[band]
