"""Calibração dos quantis (Fase 4, degrau 4).

1. Ordena os quantis de cada linha, para não haver cruzamento.
2. Conformal por quantil e por antecedência: cada quantil τ ≠ 0,5 recebe um deslocamento igual ao
   quantil τ do resíduo (obs − previsão) num conjunto de calibração que o modelo não viu, dentro
   do grupo da linha (Mondrian). A mediana fica como o modelo deu. O grupo usa o P95 cru, e não a
   mediana: assim, as horas em que o rio pode chegar à faixa de decisão calibram junto com ela.
3. Quantis densos e P(H >= limiar) pela interpolação linear em escala normal (z = Φ⁻¹(τ)) entre os
   quantis previstos; fora de P5-P95, extrapolação com a inclinação do segmento da ponta.
4. Isotônica (candidata): P(H >= limiar) remapeada pela frequência observada no conjunto de
   calibração. O scorecard só a adota se o Brier melhorar nos folds.
"""

from __future__ import annotations

import numpy as np
from scipy.special import ndtr, ndtri

MIN_GROUP_N = 200
STAGE_BANDS = (600.0, 1000.0)


def sort_quantiles(q: np.ndarray) -> np.ndarray:
    return np.sort(q, axis=-1)


def groups(h0: np.ndarray, upper_h: np.ndarray, trend: np.ndarray) -> np.ndarray:
    """Grupo conhecido na emissão: faixa de max(cota publicada, P95 previsto) x tendência de 6 h (0, 1, 2)."""
    level = np.fmax(np.asarray(h0, float), np.asarray(upper_h, float))
    return np.digitize(level, STAGE_BANDS) * 3 + np.asarray(trend, int)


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
