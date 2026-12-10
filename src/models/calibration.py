"""Calibração dos quantis (Fase 4, degrau 4).

1. Ordena os quantis de cada linha, para não haver cruzamento.
2. Conformal por quantil e por antecedência: cada quantil τ ≠ 0,5 recebe um deslocamento igual ao
   quantil τ do resíduo (obs − previsão) num conjunto de calibração que o modelo não viu, dentro
   do grupo da linha (Mondrian). A mediana fica como o modelo deu. O grupo usa o P95 cru, e não a
   mediana: assim, as horas em que o rio pode chegar à faixa de decisão calibram junto com ela.
   O painel acrescenta a faixa conhecida (``faixa_conhecida_offsets``): um grupo por tendência
   quando a cota publicada ou a mediana crua está em 600–1000 cm. Fora dela, vale o grupo acima.
3. Quantis densos e P(H >= limiar) pela interpolação linear em escala normal (z = Φ⁻¹(τ)) entre os
   quantis previstos; fora de P5-P95, extrapolação com a inclinação do segmento da ponta.
4. Isotônica (candidata): P(H >= limiar) remapeada pela frequência observada no conjunto de
   calibração. O scorecard só a adota se o Brier melhorar nos folds.
"""

from __future__ import annotations

import numpy as np
from scipy.special import ndtr, ndtri

from src.backtest import config

MIN_GROUP_N = 200
STAGE_BANDS = (600.0, 1000.0)
# Acima dos grupos da faixa grossa (0–8). O painel grava os dois no mesmo dicionário.
KNOWN_OFFSET = 200


def sort_quantiles(q: np.ndarray) -> np.ndarray:
    return np.sort(q, axis=-1)


def groups(h0: np.ndarray, upper_h: np.ndarray, trend: np.ndarray) -> np.ndarray:
    """Grupo conhecido na emissão: faixa de max(cota publicada, P95 previsto) x tendência de 6 h (0, 1, 2)."""
    level = np.fmax(np.asarray(h0, float), np.asarray(upper_h, float))
    return np.digitize(level, STAGE_BANDS) * 3 + np.asarray(trend, int)


def known_group_ids(h0: np.ndarray, median: np.ndarray, trend: np.ndarray) -> np.ndarray:
    """Grupo da faixa 600–1000 (cota ou mediana crua), mais a tendência. Fora dela, −1."""
    lo, hi = config.DECISION_BAND
    h0 = np.asarray(h0, float)
    median = np.asarray(median, float)
    trend = np.asarray(trend, int)
    inside = ((h0 >= lo) & (h0 <= hi)) | ((median >= lo) & (median <= hi))
    return np.where(inside, KNOWN_OFFSET + trend, -1)


def faixa_conhecida_offsets(q_cal: np.ndarray, y_cal: np.ndarray, h0: np.ndarray, trend: np.ndarray,
                            taus: tuple[float, ...]) -> dict:
    """Deslocamentos da faixa grossa e, por cima, os da faixa conhecida na emissão."""
    q_cal = sort_quantiles(np.asarray(q_cal, float))
    med = list(taus).index(0.5)
    coarse = groups(h0, q_cal[:, -1], trend)
    known = known_group_ids(h0, q_cal[:, med], trend)
    table = conformal_offsets(q_cal, y_cal, coarse, taus)
    extra = conformal_offsets(q_cal, y_cal, known, taus)
    for g, shift in extra.items():
        if g is not None and int(g) >= KNOWN_OFFSET:
            table[int(g)] = np.asarray(shift, float)
    return table


def apply_faixa_conhecida(q: np.ndarray, h0: np.ndarray, trend: np.ndarray, table: dict) -> np.ndarray:
    """Aplica a faixa grossa e deixa o grupo da faixa conhecida substituir, quando existe."""
    q = sort_quantiles(np.asarray(q, float))
    if q.shape[-1] != len(config.QUANTILES):
        raise ValueError("a faixa conhecida usa os sete quantis do produto")
    h0 = np.asarray(h0, float)
    trend = np.asarray(trend, int)
    med = config.QUANTILES.index(0.5)
    coarse = groups(h0, q[:, -1], trend)
    known = known_group_ids(h0, q[:, med], trend)
    shifts = np.repeat(np.asarray(table[None], float)[None, :], len(q), axis=0)
    for g, shift in table.items():
        if g is not None and int(g) < KNOWN_OFFSET:
            shifts[coarse == int(g)] = np.asarray(shift, float)
    for g, shift in table.items():
        if g is not None and int(g) >= KNOWN_OFFSET:
            shifts[known == int(g)] = np.asarray(shift, float)
    return sort_quantiles(q + shifts)


def isotonic_map(p_cal: np.ndarray, o_cal: np.ndarray):
    """Função monotônica P prevista -> frequência observada, ajustada no conjunto de calibração."""
    from sklearn.isotonic import IsotonicRegression

    ok = np.isfinite(p_cal) & np.isfinite(o_cal)
    iso = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip").fit(p_cal[ok], o_cal[ok])
    return lambda p: np.where(np.isfinite(p), iso.predict(np.nan_to_num(p)), np.nan)


def conformal_offsets(q_cal: np.ndarray, y_cal: np.ndarray, g_cal: np.ndarray, taus: tuple[float, ...],
                      min_n: int = MIN_GROUP_N) -> dict:
    """Deslocamento por grupo e quantil: {grupo: (K,)} e o geral em ``None``."""
    ok = np.isfinite(y_cal) & np.isfinite(q_cal).all(axis=1)
    res = y_cal[ok, None] - q_cal[ok]
    g = g_cal[ok]

    def shift(r):
        out = np.zeros(len(taus))
        for k, tau in enumerate(taus):
            if tau == 0.5 or not len(r):
                continue
            out[k] = np.quantile(r[:, k], tau, method="higher" if tau > 0.5 else "lower")
        return out

    table = {None: shift(res)}
    for gg in np.unique(g):
        sel = g == gg
        if sel.sum() >= min_n:
            table[int(gg)] = shift(res[sel])
    return table


def apply_offsets(q: np.ndarray, g: np.ndarray, table: dict) -> np.ndarray:
    shifts = np.repeat(table[None][None, :], len(q), axis=0)
    for gg, s in table.items():
        if gg is not None:
            shifts[g == gg] = s
    return sort_quantiles(q + shifts)


def _segments(q: np.ndarray, taus: tuple[float, ...]):
    z = ndtri(np.asarray(taus, float))
    return z, np.asarray(q, float)


def dense_quantiles(q: np.ndarray, taus: tuple[float, ...], targets: tuple[float, ...]) -> np.ndarray:
    """Quantis em ``targets`` a partir dos quantis ordenados ``q`` (n, K) em ``taus``."""
    z, q = _segments(q, taus)
    out = np.empty(q.shape[:-1] + (len(targets),))
    for m, t in enumerate(targets):
        zt = float(ndtri(t))
        k = int(np.clip(np.searchsorted(z, zt) - 1, 0, len(z) - 2))
        frac = (zt - z[k]) / (z[k + 1] - z[k])
        out[..., m] = q[..., k] + frac * (q[..., k + 1] - q[..., k])
    return out


def exceedance(q: np.ndarray, taus: tuple[float, ...], thr: float, min_slope: float = 1e-6) -> np.ndarray:
    """P(H >= thr) pela inversa da interpolação em z dos quantis ordenados ``q`` (n, K)."""
    z, q = _segments(q, taus)
    n, K = q.shape
    zq = np.full(n, np.nan)
    below = thr <= q[:, 0]
    above = thr >= q[:, -1]
    s0 = np.maximum((q[:, 1] - q[:, 0]) / (z[1] - z[0]), min_slope)
    s1 = np.maximum((q[:, -1] - q[:, -2]) / (z[-1] - z[-2]), min_slope)
    zq[below] = z[0] - (q[below, 0] - thr) / s0[below]
    zq[above] = z[-1] + (thr - q[above, -1]) / s1[above]
    for k in range(K - 1):
        sel = ~below & ~above & (q[:, k] <= thr) & (thr < q[:, k + 1]) & np.isnan(zq)
        span = q[sel, k + 1] - q[sel, k]
        zq[sel] = z[k] + (thr - q[sel, k]) / span * (z[k + 1] - z[k])
    out = 1.0 - ndtr(zq)
    out[~np.isfinite(q).all(axis=1)] = np.nan
    return out
