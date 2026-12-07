"""Métricas do scorecard. Todas recebem arrays alinhados e ignoram NaN."""

from __future__ import annotations

import numpy as np
import pandas as pd


def deterministic(fc: np.ndarray, y: np.ndarray) -> dict:
    ok = np.isfinite(fc) & np.isfinite(y)
    e = fc[ok] - y[ok]
    if not len(e):
        return {"n": 0, "MAE": np.nan, "viés": np.nan, "RMSE": np.nan}
    return {"n": int(ok.sum()), "MAE": float(np.mean(np.abs(e))), "viés": float(np.mean(e)), "RMSE": float(np.sqrt(np.mean(e**2)))}


def pinball(q: np.ndarray, y: np.ndarray, tau: float) -> np.ndarray:
    d = y - q
    return np.maximum(tau * d, (tau - 1) * d)


def crps_from_quantiles(q: np.ndarray, y: np.ndarray, taus: np.ndarray) -> np.ndarray:
    """CRPS ≈ 2 · média das perdas pinball em quantis igualmente espaçados (regra do ponto médio).

    Com todos os quantis iguais (previsão pontual) dá |previsão − obs|.
    """
    losses = np.stack([pinball(q[..., k], y, t) for k, t in enumerate(taus)], axis=-1)
    return 2.0 * losses.mean(axis=-1)


def coverage(lo: np.ndarray, hi: np.ndarray, y: np.ndarray) -> float:
    ok = np.isfinite(lo) & np.isfinite(hi) & np.isfinite(y)
    return float(np.mean((y[ok] >= lo[ok]) & (y[ok] <= hi[ok]))) if ok.any() else np.nan


def brier(p: np.ndarray, o: np.ndarray) -> float:
    ok = np.isfinite(p) & np.isfinite(o)
    return float(np.mean((p[ok] - o[ok]) ** 2)) if ok.any() else np.nan


def skill(score: float, reference: float) -> float:
    return 1.0 - score / reference if reference and np.isfinite(reference) and reference > 0 else np.nan


def reliability(p: np.ndarray, o: np.ndarray, bins: int = 10) -> pd.DataFrame:
    ok = np.isfinite(p) & np.isfinite(o)
    p, o = p[ok], o[ok]
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(p, edges[1:-1]), 0, bins - 1)
    rows = []
    for b in range(bins):
        m = idx == b
        rows.append({"faixa": f"{edges[b]:.1f}-{edges[b + 1]:.1f}", "n": int(m.sum()),
                     "prob. média": float(p[m].mean()) if m.any() else np.nan, "freq. observada": float(o[m].mean()) if m.any() else np.nan})
    return pd.DataFrame(rows)


def contingency(p: np.ndarray, o: np.ndarray, cut: float = 0.5) -> dict:
    ok = np.isfinite(p) & np.isfinite(o)
    f, obs = p[ok] >= cut, o[ok] >= 0.5
    hits, misses, false = int((f & obs).sum()), int((~f & obs).sum()), int((f & ~obs).sum())
    return {"acertos": hits, "perdidos": misses, "falsos": false,
            "POD": hits / (hits + misses) if hits + misses else np.nan,
            "FAR": false / (hits + false) if hits + false else np.nan}


def decision_cost(p: np.ndarray, o: np.ndarray, cut: float, cost_missed: float, cost_needless: float) -> dict:
    """Viagem perdida: previsão 'opera' (p < corte) e o rio passou do limiar. Adiada à toa: o contrário."""
    ok = np.isfinite(p) & np.isfinite(o)
    stop, high = p[ok] >= cut, o[ok] >= 0.5
    missed, needless = int((~stop & high).sum()), int((stop & ~high).sum())
    return {"viagens perdidas": missed, "adiadas à toa": needless, "custo": cost_missed * missed + cost_needless * needless}


def warning_lead(times: pd.DatetimeIndex, warn: np.ndarray, crossing: pd.Timestamp, window_h: int = 72, max_skip_h: int = 3) -> float:
    """Antecedência (h) do primeiro aviso da sequência de avisos que chega até o cruzamento.

    ``warn``: aviso em cada emissão (True/False/NaN). Sem aviso na última emissão antes do cruzamento: 0.
    """
    sel = (times < crossing) & (times >= crossing - pd.Timedelta(hours=window_h))
    t, w = times[sel], np.asarray(warn)[sel]
    known = ~pd.isna(w)
    t, w = t[known], w[known].astype(bool)
    if not len(t) or not w[-1] or (crossing - t[-1]) > pd.Timedelta(hours=max_skip_h + 1):
        return 0.0
    first = len(w) - 1
    while first > 0 and w[first - 1] and (t[first] - t[first - 1]) <= pd.Timedelta(hours=max_skip_h):
        first -= 1
    return float((crossing - t[first]) / pd.Timedelta(hours=1))
