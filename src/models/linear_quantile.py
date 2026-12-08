"""M1: regressão linear por quantis (Fase 4, degrau 1).

Perda pinball suavizada, ρ(r) = τ·r + δ·log(1 + e^(−r/δ)), com δ = 0,1 cm: convexa, com gradiente
contínuo, e a menos de δ·log 2 da pinball exata. A suavização equivale a somar ao resíduo um ruído
logístico de desvio π·δ/√3, que alarga as caudas; com δ = 1 cm o P5 já saía 0,6 cm largo demais.
Resolve com L-BFGS sobre as colunas padronizadas, com uma penalidade L2 pequena para as features
quase colineares (variações de 1 a 24 h).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit

SMOOTH_CM = 0.1
L2 = 1e-3


@dataclass
class LinearQuantile:
    mean: np.ndarray
    scale: np.ndarray
    coef: np.ndarray  # (n_features + 1, n_quantiles), intercepto na última linha
    quantiles: tuple[float, ...]

    def predict(self, X: np.ndarray) -> np.ndarray:
        Z = (np.asarray(X, float) - self.mean) / self.scale
        return Z @ self.coef[:-1] + self.coef[-1]


def _objective(beta, Z, y, w, tau, delta, l2):
    r = y - Z @ beta[:-1] - beta[-1]
    loss = tau * r + delta * np.logaddexp(0.0, -r / delta)
    g_r = tau - expit(-r / delta)
    wsum = w.sum()
    f = float(w @ loss) / wsum + 0.5 * l2 * float(beta[:-1] @ beta[:-1])
    gw = -(w * g_r) / wsum
    grad = np.empty_like(beta)
    grad[:-1] = Z.T @ gw + l2 * beta[:-1]
    grad[-1] = gw.sum()
    return f, grad


def fit(X: np.ndarray, y: np.ndarray, quantiles: tuple[float, ...], weight: np.ndarray | None = None,
        delta: float = SMOOTH_CM, l2: float = L2) -> LinearQuantile:
    X = np.asarray(X, float)
    y = np.asarray(y, float)
    w = np.ones(len(y)) if weight is None else np.asarray(weight, float)
    mean = X.mean(axis=0)
    scale = X.std(axis=0)
    scale[scale == 0] = 1.0
    Z = (X - mean) / scale
    coef = np.zeros((X.shape[1] + 1, len(quantiles)))
    for k, tau in enumerate(quantiles):
        start = np.zeros(X.shape[1] + 1)
        start[-1] = np.quantile(y, tau)
        res = minimize(_objective, start, args=(Z, y, w, tau, delta, l2), jac=True, method="L-BFGS-B",
                       options={"maxiter": 2000, "gtol": 1e-7})
        coef[:, k] = res.x
    return LinearQuantile(mean, scale, coef, tuple(quantiles))
