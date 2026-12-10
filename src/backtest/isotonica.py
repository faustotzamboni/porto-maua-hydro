"""Recalibração isotônica de P(H ≥ 800), por prazo, só nos folds. O holdout não entra.

``python -m src.backtest.isotonica``

A base é a faixa_conhecida adotada no painel: os mesmos quantis de
``src.backtest.calibracao``. Em cada fold, a isotônica daquele prazo é ajustada nas
linhas de calibração dos pares aninhados (as mesmas da conformal) e aplicada à
P(H ≥ 800) das linhas do fold. Uma função por antecedência. A mediana e os quantis
não mudam. P(H ≥ 720) não entra.

Aceite, pré-registrado antes de rodar. Agregado sem a cheia de mai/2024. Em 48, 60 e
72 h, só emissões desde 2024-02-06, como no produto:
1. confiabilidade em 24 h até 0,10. A conta é a de ``calibracao.reliability_gap``:
   média de |freq. observada − prob. média| nos bins com n ≥ 10, fora do 0,0–0,1;
2. Brier de P(H ≥ 800) em cada uma das 10 antecedências menor ou igual ao Brier da
   faixa_conhecida sem isotônica.

As duas juntas. Se passam, a isotônica entra no painel, só na chance de passar de
800 cm. Se uma falha, o painel fica só com a faixa_conhecida.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from src.backtest import config, emissions, folds as fl, methods, metrics
from src.backtest.calibracao import (
    MAY, QUANTILES, RAIN_LEADS, apply_layers, fit_layers, group_layers, predictions, reliability_gap,
)
from src.backtest.scorecard import first_observation
from src.models import calibration, ladder

REPORT_NAME = "isotonica.md"
NUMBERS_NAME = "isotonica_numeros.json"
RELIABILITY_MAX = 0.10


def passes(reliability_24: float, brier_iso: list[float], brier_base: list[float]) -> bool:
    """As duas condições do aceite. Empate no Brier passa; confiabilidade ausente não passa."""
    if not np.isfinite(reliability_24) or reliability_24 > RELIABILITY_MAX:
        return False
    return all(np.isfinite(i) and np.isfinite(b) and i <= b for i, b in zip(brier_iso, brier_base))


def fold_probabilities(h0, outer, nested, y_abs, trend, labels, names, cal_ok) -> tuple[np.ndarray, np.ndarray]:
    """P(H ≥ 800) da faixa_conhecida e a mesma P depois da isotônica do fold."""
    p = np.full(len(h0), np.nan)
    p_iso = np.full(len(h0), np.nan)
    for k in names:
        test = (labels == k) & np.isfinite(outer).all(axis=1)
        if not test.any():
            continue
        qc = calibration.sort_quantiles(h0[:, None] + nested[k])
        cal = cal_ok & np.isfinite(qc).all(axis=1) & np.isfinite(y_abs)
        if int(cal.sum()) < calibration.MIN_GROUP_N:
            continue
        layers = group_layers("faixa_conhecida", h0[cal], qc[cal], trend[cal])
        tables = fit_layers(qc[cal], y_abs[cal], layers)
        p_cal = calibration.exceedance(apply_layers(qc[cal], layers, tables), QUANTILES, config.SHUTDOWN_CM)
        iso = calibration.isotonic_map(p_cal, (y_abs[cal] >= config.SHUTDOWN_CM).astype(float))
        qt = calibration.sort_quantiles(h0[test, None] + outer[test])
        qt = apply_layers(qt, group_layers("faixa_conhecida", h0[test], qt, trend[test]), tables)
        p[test] = calibration.exceedance(qt, QUANTILES, config.SHUTDOWN_CM)
        p_iso[test] = iso(p[test])
    return p, p_iso


def _score(p: np.ndarray, p_iso: np.ndarray, y: np.ndarray, rows: np.ndarray) -> dict:
    ok = rows & np.isfinite(y) & np.isfinite(p) & np.isfinite(p_iso)
    observed = (y[ok] >= config.SHUTDOWN_CM).astype(float)
    return {
        "n": int(ok.sum()),
        "eventos": int(observed.sum()) if ok.any() else 0,
        "brier": metrics.brier(p[ok], observed),
        "brier_iso": metrics.brier(p_iso[ok], observed),
        "confiabilidade": reliability_gap(p[ok], observed),
        "confiabilidade_iso": reliability_gap(p_iso[ok], observed),
    }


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
    trend = base.tendencia.map(ladder.TREND_CODE).to_numpy(int)
    since = np.asarray(base.index >= config.FORECAST_RAIN_START)
    log(f"emissões {len(base)} até {base.index.max():%Y-%m-%d %H} UTC; folds {names}")
    preds = predictions(base, folds, methods.foz_dq(base), n_jobs, log)
    results = {}
    for L in config.LEADS:
        y = base[f"y_{L}"].to_numpy(float)
        cal_ok = since if L in RAIN_LEADS else np.ones(len(base), bool)
        rows = pd.notna(labels) & (labels != MAY) & cal_ok
        p, p_iso = fold_probabilities(h0, preds[L]["outer"], preds[L]["nested"], y, trend, labels, names, cal_ok)
        results[str(L)] = _score(p, p_iso, y, rows)
        log(
            f"  {L:>2} h Brier {results[str(L)]['brier']:.4f} → {results[str(L)]['brier_iso']:.4f}"
            f"  confiab. {results[str(L)]['confiabilidade_iso']:.3f}"
        )
    brier_iso = [results[str(L)]["brier_iso"] for L in config.LEADS]
    brier_base = [results[str(L)]["brier"] for L in config.LEADS]
    adopted = passes(results["24"]["confiabilidade_iso"], brier_iso, brier_base)
    payload = {
        "comando": "python -m src.backtest.isotonica",
        "emissoes_ate_utc": f"{base.index.max():%Y-%m-%d %H:%M}",
        "folds": names,
        "criterio": "confiabilidade em 24 h até 0,10 e Brier não pior em cada prazo",
        "resultados": results,
        "passa": adopted,
    }
    (root / "reports" / NUMBERS_NAME).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (root / "reports" / REPORT_NAME).write_text(render(payload), encoding="utf-8")
    log(f"gravado reports/{REPORT_NAME}; passa: {adopted}")
    return payload


def _f(value, nd: int) -> str:
    return "—" if value is None or not np.isfinite(value) else f"{value:.{nd}f}"


def render(payload: dict) -> str:
    res = payload["resultados"]
    leads = [str(L) for L in config.LEADS]
    head = "| | " + " | ".join(f"{L} h" for L in leads) + " |"
    sep = "|---|" + "---:|" * len(leads)

    def row(label: str, field: str, nd: int) -> str:
        return f"| {label} | " + " | ".join(_f(res[L][field], nd) for L in leads) + " |"

    return "\n".join([
        "# Isotônica de P(H ≥ 800) nos folds",
        "",
        f"Comando: `{payload['comando']}`. Emissões com fold até {payload['emissoes_ate_utc']} UTC; o holdout não entra. "
        "Critério na docstring de `src/backtest/isotonica.py`, commitado antes desta rodada.",
        "",
        "Base: P(H ≥ 800) da faixa_conhecida. Candidata: isotônica por prazo, ajustada nos pares aninhados do fold.",
        "",
        head, sep,
        row("Brier faixa_conhecida", "brier", 4),
        row("Brier isotônica", "brier_iso", 4),
        row("confiabilidade", "confiabilidade", 3),
        row("confiabilidade isotônica", "confiabilidade_iso", 3),
        row("eventos", "eventos", 0),
        "",
        f"Aceite: {payload['criterio']}. Resultado: {'passa' if payload['passa'] else 'não passa'}.",
        "",
    ])


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--n-jobs", type=int, default=-1)
    args = parser.parse_args()
    run(args.n_jobs, log=lambda msg: print(msg, flush=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
