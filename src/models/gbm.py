"""M2: LightGBM com perda quantílica, um modelo por antecedência e quantil (Fase 4, degrau 2).

Restrição monotônica +1 nas features em que a física manda: mais subida a montante, mais
defluência ou mais chuva → mais subida em Porto Mauá. O LightGBM 4.x recusa
``monotone_constraints`` com ``objective="quantile"`` (o reajuste das folhas quebraria a
monotonia), por isso a perda pinball entra como objetivo próprio: gradiente da pinball,
hessiana constante (o peso), alvo dividido pelo desvio-padrão do treino e partida no quantil
incondicional. Faltantes ficam como NaN, sem imputação.

A grade tem as duas famílias: monotônica (objetivo próprio, 7 folhas) e a quantílica nativa sem
restrição (31 folhas). O ``ladder`` escolhe por fold só no conjunto de calibração.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

GRID = (
    {"monotone": True, "num_leaves": 7, "min_data_in_leaf": 300, "learning_rate": 0.1, "num_iterations": 400},
    {"monotone": False, "num_leaves": 31, "min_data_in_leaf": 100, "learning_rate": 0.05, "num_iterations": 300},
)
BASE_PARAMS = {
    "feature_fraction": 0.8,
    "bagging_fraction": 0.8,
    "bagging_freq": 1,
    "lambda_l2": 1.0,
    "max_bin": 63,
    "verbosity": -1,
    "num_threads": 1,
    "seed": 7,
}


@dataclass
class GBMQuantile:
    boosters: list
    starts: np.ndarray
    scale: float
    quantiles: tuple[float, ...]

    def predict(self, X: np.ndarray) -> np.ndarray:
        X = np.asarray(X, float)
        return np.stack([(s + b.predict(X)) * self.scale for b, s in zip(self.boosters, self.starts)], axis=1)


def _pinball_objective(tau: float, w: np.ndarray):
    def fobj(pred, ds):
        y = ds.get_label()
        grad = np.where(y < pred, 1.0 - tau, -tau) * w
        return grad, w.copy()

    return fobj


def fit(X: np.ndarray, y: np.ndarray, quantiles: tuple[float, ...], weight: np.ndarray | None, monotone: list[int],
        config: dict) -> GBMQuantile:
    import lightgbm as lgb

    y = np.asarray(y, float)
    w = np.ones(len(y)) if weight is None else np.asarray(weight, float)
    X = np.asarray(X, float)
    cfg = {k: v for k, v in config.items() if k != "monotone"}
    boosters, starts = [], []
    if not config["monotone"]:
        for tau in quantiles:
            params = BASE_PARAMS | cfg | {"objective": "quantile", "alpha": tau}
            boosters.append(lgb.train(params, lgb.Dataset(X, label=y, weight=w)))
            starts.append(0.0)
        return GBMQuantile(boosters, np.asarray(starts), 1.0, tuple(quantiles))
    scale = float(np.std(y)) or 1.0
    ys = y / scale
    for tau in quantiles:
        start = float(np.quantile(ys, tau))
        params = BASE_PARAMS | cfg | {"objective": _pinball_objective(tau, w), "monotone_constraints": monotone}
        ds = lgb.Dataset(X, label=ys, init_score=np.full(len(ys), start))
        boosters.append(lgb.train(params, ds))
        starts.append(start)
    return GBMQuantile(boosters, np.asarray(starts), scale, tuple(quantiles))
