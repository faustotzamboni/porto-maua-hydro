"""O rio em duas etapas: chuva → vazão da Foz do Chapecó → Porto Mauá (reports/atraso_criterio.md, 3ª rodada).

Os tempos de viagem não vêm de tabela: cada hidrograma é uma soma não negativa de degraus triangulares,
ajustada só no treino. Na emissão t entram: medidas até t − 2 h, e ECMWF ``previous_dayN`` honesto depois.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.linalg import cholesky, solve_triangular
from scipy.optimize import nnls

from src.backtest import config
from src.features import onda, rain

UP = ("barra_grande", "campos_novos", "machadinho", "ita", "foz_local")
DOWN = tuple(z for z in onda.TP_H if z != "acima_foz")
# Pontos de barragem (lat, lon) que dividem a área acima da Foz.
DAM_POINTS = {"campos_novos": (-27.605, -51.325), "barra_grande": (-27.775, -51.19), "machadinho": (-27.525, -51.785),
              "ita": (-27.277, -52.383)}
K_UP = np.array([0, 6, 12, 18, 24, 36, 48, 72, 120, 192])
K_DOWN = np.array([0, 6, 12, 18, 24, 30, 36, 48, 60, 72, 96, 120])
K_FOZ = np.array([0, 6, 12, 18, 24, 30, 36, 42, 48, 60, 72])
BACK = int(K_UP[-1])
AHEAD = config.MAX_LEAD
KNOWN = config.DELAY_H["ana"]
WINDOW = 24
TAU = np.arange(0, AHEAD + 1, 3)
OFF = np.arange(-BACK, AHEAD + 1)


def hats(knots: np.ndarray) -> np.ndarray:
    k = np.arange(knots[-1] + 1)
    return np.stack([np.interp(k, knots, row) for row in np.eye(len(knots))])


def split_above_foz() -> dict[int, str]:
    """{hybas_id: sub-bacia} dos polígonos acima da Foz, cortados nas barragens."""
    from src.ingest import hydrobasins as hb

    basins = hb.upstream_of(hb.load(hb.LEVEL), hb.OUTLET_PORTO_MAUA)
    zone, _ = hb.zone_of_each(basins)
    up = [b for b in basins if zone[b.hybas_id] == "acima_foz"]
    out: dict[int, str] = {}
    for name, (lat, lon) in DAM_POINTS.items():
        outlet = hb.containing(up, lon, lat)[0].hybas_id
        for b in hb.upstream_of(basins, outlet):
            out.setdefault(b.hybas_id, name)
    return {b.hybas_id: out.get(b.hybas_id, "foz_local") for b in up}


def up_weights(sub: dict[int, str]) -> pd.DataFrame:
    m = pd.read_csv(rain.MEMBERSHIP_CSV)
    m = m[m.zona == "acima_foz"].copy()
    m["w"] = m.sub_area_km2 / m.groupby("hybas_id").point_id.transform("count")
    m["zona"] = m.hybas_id.map(sub)
    return m.groupby(["zona", "point_id"]).w.sum().reset_index()


def toeplitz(h: np.ndarray, target: int) -> np.ndarray:
    """Colunas que levam as horas ``OFF`` à base ``h`` na hora ``target``: peso h[target − o]."""
    k = target - OFF
    ok = (k >= 0) & (k < h.shape[1])
    out = np.zeros((len(OFF), h.shape[0]), "float32")
    out[ok] = h[:, k[ok]].T
    return out


def emission_rain(pos: np.ndarray, gauge: np.ndarray, prev: dict[int, np.ndarray]) -> np.ndarray:
    """Chuva em t − 24 … t + 72 (emissões × horas), só com o que a emissão t conhece."""
    out = np.full((len(pos), WINDOW + AHEAD + 1), np.nan, "float32")
    for j, off in enumerate(range(-WINDOW, AHEAD + 1)):
        n = int(rain.honest_day(off))
        value = prev[n][pos + off] if n in prev else np.full(len(pos), np.nan)
        if off <= -KNOWN:
            seen = gauge[pos + off]
            value = np.where(np.isfinite(seen), seen, value)
        out[:, j] = value
    return out


def emission_flow(pos: np.ndarray, known_eff: np.ndarray, known_wet: np.ndarray, window: np.ndarray, cap: float) -> np.ndarray:
    """Chuva que escorre nas horas ``OFF`` de cada emissão: o passado comum e, desde t − 24, a janela da emissão."""
    out = np.empty((len(pos), len(OFF)), "float32")
    past = OFF < -WINDOW
    out[:, past] = known_eff[pos[:, None] + OFF[past][None, :]]
    w = known_wet[pos - WINDOW - 1].astype(float)
    r = np.nan_to_num(window)
    for j in range(window.shape[1]):
        out[:, past.sum() + j] = r[:, j] * onda.runoff_share(w, cap)
        w = w * onda.DECAY_H + r[:, j]
    return out


class Kernels:
    """Ajuste não negativo por soma de blocos: tirar um fold é subtrair a parte dele."""

    def __init__(self, x: np.ndarray, y: np.ndarray, weight: np.ndarray, labels: np.ndarray, keep: np.ndarray):
        self.parts = {}
        for name in pd.unique(labels[keep]):
            m = keep & (labels == name)
            xw = x[m] * weight[m, None]
            self.parts[name] = (xw.T @ xw, xw.T @ (y[m] * weight[m]))

    def fit(self, without: set) -> np.ndarray:
        use = [v for k, v in self.parts.items() if k not in without]
        g = np.sum([u[0] for u in use], axis=0)
        c = np.sum([u[1] for u in use], axis=0)
        scale = np.sqrt(np.maximum(np.diag(g), 1e-9))
        gs = g / scale[:, None] / scale[None, :] + 1e-4 * np.eye(len(g))
        r = cholesky(gs)
        return nnls(r, solve_triangular(r, c / scale, trans="T"), maxiter=20000)[0] / scale


def least_squares(x: np.ndarray, y: np.ndarray, w: np.ndarray, rows: np.ndarray) -> np.ndarray:
    xw = x[rows] * w[rows, None]
    return np.linalg.lstsq(xw, y[rows] * w[rows], rcond=None)[0]


def by_regime(physics: np.ndarray, low_river: np.ndarray, h0: np.ndarray) -> np.ndarray:
    """Física com o rio alto, o outro modelo com o rio baixo. Peso de 0 (500 cm) a 1 (700 cm), regra fixa."""
    share = np.clip((np.fmax(h0, physics) - 500.0) / 200.0, 0.0, 1.0)
    return share * physics + (1.0 - share) * low_river
