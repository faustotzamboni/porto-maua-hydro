"""EMOS normal, por antecedência, nos quantis do M1 já fora da amostra.

``python -m src.backtest.emos``

Critério pré-registrado antes de rodar (revisão do Claude, 10/12/2026). O holdout
não entra. A comparação é com a faixa_conhecida, na mesma conta de
``src.backtest.calibracao``.

Em cada fold e antecedência, a mediana m e a escala s = (P90 − P10) / (z90 − z10)
saem dos quantis crus do produto (M1 até 36 h, M1 + ECMWF em 48, 60 e 72 h).
O EMOS de Gneiting et al. (2005) ajusta, minimizando o CRPS da normal,

    média = a + b · m
    desvio = sqrt(c² + d² · s²)

só nas previsões aninhadas das outras folds. Os quantis novos são essa normal.

Aceite, as três juntas, agregado sem a cheia de mai/2024, faixa conhecida na emissão:
1. cobertura P10–P90 entre 77% e 83% nas 10 antecedências;
2. CRPS na faixa de decisão no máximo 2% acima do CRPS da faixa_conhecida, nas 10;
3. confiabilidade de P(H ≥ 800) em 24 h e em 48 h não maior que a da faixa_conhecida.
   A conta é a de ``calibracao.reliability_gap``. Nas outras antecedências ela é
   relatada e não decide.

Se passar, o EMOS substitui a faixa_conhecida. Se a correção do pico também passar,
a mediana publicada é a mediana crua mais essa correção, e o afastamento de cada
quantil do EMOS em relação à mediana do EMOS é mantido (``src.backtest.pico``).
"""

from __future__ import annotations

import json

import numpy as np
from scipy.optimize import minimize
from scipy.special import ndtr, ndtri
from scipy.stats import norm

from src.backtest import config, emissions, folds as fl, methods
from src.backtest.calibracao import (
    MAY, QUANTILES, RAIN_LEADS, calibrate, predictions, score,
)
from src.backtest.scorecard import first_observation
from src.models.ladder import TREND_CODE

Z_SPAN = float(ndtri(0.90) - ndtri(0.10))
COVERAGE_OK = (77.0, 83.0)
CRPS_SLACK = 0.02
REPORT_NAME = "emos.md"


def scale_of(q: np.ndarray) -> np.ndarray:
    i10, i90 = QUANTILES.index(0.10), QUANTILES.index(0.90)
    return np.maximum((q[:, i90] - q[:, i10]) / Z_SPAN, 1.0)


def crps_normal(mu: np.ndarray, sigma: np.ndarray, y: np.ndarray) -> np.ndarray:
    sigma = np.maximum(np.asarray(sigma, float), 1e-3)
    z = (np.asarray(y, float) - mu) / sigma
    return sigma * (z * (2.0 * ndtr(z) - 1.0) + 2.0 * norm.pdf(z) - 1.0 / np.sqrt(np.pi))


def fit_emos(median: np.ndarray, scale: np.ndarray, y: np.ndarray) -> np.ndarray | None:
    ok = np.isfinite(median) & np.isfinite(scale) & np.isfinite(y)
    if int(ok.sum()) < 50:
        return None
    m, s, target = median[ok], scale[ok], y[ok]

    def loss(theta):
        mu, sigma = location_scale(theta, m, s)
        return float(np.mean(crps_normal(mu, sigma, target)))

    res = minimize(loss, np.array([0.0, 1.0, 1.0, 1.0]), method="L-BFGS-B")
    if not np.isfinite(res.x).all():
        return None
    return res.x


def location_scale(theta: np.ndarray, median: np.ndarray, scale: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    a, b, c, d = (float(v) for v in theta)
    mu = a + b * median
    sigma = np.sqrt(c * c + (d * scale) ** 2)
    return mu, np.maximum(sigma, 1e-3)


def quantiles_of(theta: np.ndarray, q: np.ndarray) -> np.ndarray:
    mu, sigma = location_scale(theta, q[:, QUANTILES.index(0.5)], scale_of(q))
    z = ndtri(np.asarray(QUANTILES, float))
    return mu[:, None] + sigma[:, None] * z


def corrected(h0, outer, nested, y, labels, names, cal_ok) -> tuple[np.ndarray, dict]:
    """Sete quantis do EMOS em cada linha de fold, e o coeficiente ajustado no fold."""
    out = np.full(outer.shape, np.nan)
    kept = {}
    for name in names:
        test = (labels == name) & np.isfinite(outer).all(axis=1)
        raw_cal = h0[:, None] + nested[name]
        cal = cal_ok & has_fold(labels) & (labels != name) & np.isfinite(raw_cal).all(axis=1) & np.isfinite(y)
        theta = fit_emos(raw_cal[cal, QUANTILES.index(0.5)], scale_of(raw_cal[cal]), y[cal])
        if theta is None or not test.any():
            continue
        out[test] = quantiles_of(theta, h0[test, None] + outer[test])
        kept[name] = theta
    return out, kept


def has_fold(labels: np.ndarray) -> np.ndarray:
    """True quando a emissão tem fold. None e NaN ficam de fora."""
    return np.fromiter((item is not None and item == item for item in labels), dtype=bool, count=len(labels))


def passes(emos: dict, known: dict) -> bool:
    """Cobertura, CRPS e confiabilidade. Confiabilidade ausente em 24 ou 48 h não passa."""
    for lead, row in emos.items():
        cov = row["cobertura"]
        if not np.isfinite(cov) or not COVERAGE_OK[0] <= cov <= COVERAGE_OK[1]:
            return False
        ref = known[lead]["crps_faixa"]
        if not np.isfinite(ref) or row["crps_faixa"] > (1.0 + CRPS_SLACK) * ref:
            return False
        if lead in ("24", "48"):
            got, base = row["confiabilidade"], known[lead]["confiabilidade"]
            if not np.isfinite(got) or not np.isfinite(base) or got > base:
                return False
    return True


def run(n_jobs: int = -1, log=print) -> dict:
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    first = first_observation()
    folds = fl.build_folds(first)
    base = emissions.build(first, config.HOLDOUT_START)
    if base.index.max() >= config.HOLDOUT_START:
        raise RuntimeError("emissão do holdout entrou no experimento")
    labels = fl.assign(base.index, folds).to_numpy()
    names = [f.name for f in folds if (labels == f.name).any()]
    h0 = base.h0.to_numpy(float)
    log(f"emissões {len(base)} até {base.index.max():%Y-%m-%d %H} UTC")
    preds = predictions(base, folds, methods.foz_dq(base), n_jobs, log)
    emos, known, thetas = {}, {}, {}
    for lead in config.LEADS:
        y = base[f"y_{lead}"].to_numpy(float)
        cal_ok = np.asarray(base.index >= config.FORECAST_RAIN_START) if lead in RAIN_LEADS else np.ones(len(base), bool)
        rows = has_fold(labels) & (labels != MAY) & cal_ok
        block = preds[lead]
        trend = base.tendencia.map(TREND_CODE).to_numpy(int)
        q_known = calibrate("faixa_conhecida", h0, block["outer"], block["nested"], y, trend, labels, names, cal_ok)
        q_emos, fitted = corrected(h0, block["outer"], block["nested"], y, labels, names, cal_ok)
        known[str(lead)] = score(q_known, y, h0, rows, labels)
        emos[str(lead)] = score(q_emos, y, h0, rows, labels)
        # Coeficiente de produção: um EMOS em todas as linhas fora da amostra.
        raw = h0[:, None] + block["outer"]
        seen = rows & np.isfinite(raw).all(axis=1) & np.isfinite(y)
        theta = fit_emos(raw[seen, QUANTILES.index(0.5)], scale_of(raw[seen]), y[seen])
        if theta is not None:
            thetas[str(lead)] = [round(float(v), 6) for v in theta]
        log(f"  {lead:>2} h cobertura {known[str(lead)]['cobertura']} → {emos[str(lead)]['cobertura']}")
    ok = passes(emos, known)
    payload = {
        "comando": "python -m src.backtest.emos",
        "criterio": "cobertura 77-83 nas 10 antecedências, CRPS no máximo 2% pior e confiabilidade em 24 e 48 h não pior",
        "faixa_conhecida": known,
        "emos": emos,
        "passa": ok,
        "coeficientes": thetas,
    }
    (root / "reports" / "emos_numeros.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (root / "reports" / REPORT_NAME).write_text(render(payload), encoding="utf-8")
    log(f"EMOS passa={ok}")
    return payload


def render(payload: dict) -> str:
    leads = [str(L) for L in config.LEADS]
    head = "| | " + " | ".join(f"{L} h" for L in leads) + " |"
    sep = "|---|" + "---:|" * len(leads)

    def row(title, side, field, nd):
        cells = []
        for lead in leads:
            value = payload[side][lead][field]
            cells.append("—" if value is None or not np.isfinite(value) else f"{value:.{nd}f}")
        return f"| {title} | " + " | ".join(cells) + " |"

    lines = [
        "# EMOS contra a faixa_conhecida",
        "",
        f"Comando: `{payload['comando']}`. Holdout não aberto. Critério, escrito antes de rodar: {payload['criterio']}.",
        "",
        f"{'Passa.' if payload['passa'] else 'Não passa.'}",
        "",
        "## Cobertura P10–P90 (%), faixa conhecida na emissão",
        "",
        head, sep,
        row("faixa_conhecida", "faixa_conhecida", "cobertura", 1),
        row("EMOS", "emos", "cobertura", 1),
        "",
        "## CRPS (cm), faixa de decisão",
        "",
        head, sep,
        row("faixa_conhecida", "faixa_conhecida", "crps_faixa", 2),
        row("EMOS", "emos", "crps_faixa", 2),
        "",
        "## Confiabilidade de P(H ≥ 800)",
        "",
        head, sep,
        row("faixa_conhecida", "faixa_conhecida", "confiabilidade", 3),
        row("EMOS", "emos", "confiabilidade", 3),
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    run(log=lambda msg: print(msg, flush=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
