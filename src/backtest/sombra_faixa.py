"""Faixa provável e P(H ≥ 800) da sombra em 48, 60 e 72 h, contra o produto atual.

Critério em ``reports/atraso_criterio.md``, escrito antes de rodar. Só os folds desde 2024-02-06;
o holdout não entra e o painel não muda. ``python -m src.backtest.sombra_faixa``.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import Parallel, delayed

from src.backtest import calibracao, config, emissions, fase4b, folds as fl, methods, metrics
from src.backtest.scorecard import CRPS_TAUS, first_observation
from src.features import rain
from src.models import calibration, ladder, linear_quantile

ROOT = Path(__file__).resolve().parents[2]
NUMBERS = ROOT / "reports" / "sombra_faixa_numeros.json"
LEADS = (48, 60, 72)
Q = config.QUANTILES
MED = Q.index(0.5)
BLOCK_D = 90
KIND = "faixa_conhecida"
N_JOBS = 12


def fit_predict(x, y, w, train, rows):
    fill = np.nan_to_num(np.nanmedian(x[train], axis=0))
    model = linear_quantile.fit(np.where(np.isnan(x[train]), fill, x[train]), y[train], Q, w[train])
    return model.predict(np.where(np.isnan(x[rows]), fill, x[rows]))


def blocks_of(index: pd.DatetimeIndex) -> np.ndarray:
    return np.asarray((index - config.FORECAST_RAIN_START) // pd.Timedelta(days=BLOCK_D), int)


def away_from(index: pd.DatetimeIndex, rows: np.ndarray, hours: int = config.EMBARGO_H + config.MAX_LEAD) -> np.ndarray:
    """Emissões cuja janela [t, t + 72 h] fica a pelo menos 72 h do trecho ``rows``."""
    t = index.asi8
    gap = pd.Timedelta(hours=hours).value if index.unit == "ns" else int(pd.Timedelta(hours=hours) / pd.Timedelta(1, index.unit))
    marks = np.sort(t[rows])
    pos = np.searchsorted(marks, t)
    before = np.where(pos > 0, t - marks[np.clip(pos - 1, 0, None)], np.iinfo(np.int64).max)
    after = np.where(pos < len(marks), marks[np.clip(pos, None, len(marks) - 1)] - t, np.iinfo(np.int64).max)
    return np.minimum(before, after) > gap


def scores(q7: np.ndarray, y: np.ndarray, known: np.ndarray, band: np.ndarray, ok: np.ndarray) -> dict:
    dense = calibration.dense_quantiles(q7[band], Q, config.ALL_Q)[:, [config.ALL_Q.index(t) for t in CRPS_TAUS]]
    p800 = calibration.exceedance(q7[ok], Q, config.SHUTDOWN_CM)
    hit = (y[ok] >= config.SHUTDOWN_CM).astype(float)
    lo, hi = Q.index(0.10), Q.index(0.90)
    return {
        "crps": float(np.mean(metrics.crps_from_quantiles(dense, y[band], CRPS_TAUS))),
        "cobertura": 100 * float(metrics.coverage(q7[known, lo], q7[known, hi], y[known])),
        "largura_cm": float(np.mean(q7[known, hi] - q7[known, lo])),
        "mae": float(np.mean(np.abs(q7[band, MED] - y[band]))),
        "brier": float(np.mean((p800 - hit) ** 2)),
        "confiabilidade": calibracao.reliability_gap(p800, hit),
    }


def main() -> int:
    log = lambda m: print(m, flush=True)
    first = first_observation()
    folds = fl.build_folds(first)
    base = emissions.build(first, config.HOLDOUT_START)
    labels = fl.assign(base.index, folds).to_numpy()
    since = np.asarray(base.index >= config.FORECAST_RAIN_START)
    names = [f.name for f in folds if ((labels == f.name) & since).any()]
    h0 = base.h0.to_numpy(float)
    trend = base.tendencia.map(ladder.TREND_CODE).to_numpy(int)
    w = ladder.weights(h0, (base.h0 - base.h_prev6).to_numpy(float))
    dq = methods.foz_dq(base)
    prev, wet, block = rain.load_prev(), fase4b.wetness(base.index), blocks_of(base.index)
    tm = {k: fl.train_mask(base.index, folds, k) & since for k in names}
    tasks, keys, ys = [], [], {}
    for lead in LEADS:
        frame = ladder.lead_frame(base, lead, dq[:, config.LEADS.index(lead)])
        x = fase4b.feature_matrix(frame, fase4b.forecast_generated(base.index, prev, wet, lead))[0]
        y = ys[lead] = base[f"y_{lead}"].to_numpy(float)
        for k in names:
            train = tm[k] & np.isfinite(y)
            test = np.flatnonzero((labels == k) & since)
            keys.append((lead, k, None, test))
            tasks.append(delayed(fit_predict)(x, y - h0, w, np.flatnonzero(train), test))
            for b in np.unique(block[train]):
                rows = np.flatnonzero(train & (block == b))
                inner = train & away_from(base.index, rows)
                if inner.sum() < 1000:
                    continue
                keys.append((lead, k, int(b), rows))
                tasks.append(delayed(fit_predict)(x, y - h0, w, np.flatnonzero(inner), rows))
    log(f"{len(tasks)} ajustes de 7 quantis, folds {names}")
    done = Parallel(n_jobs=N_JOBS, max_nbytes="1M")(tasks)
    res = {}
    for lead in LEADS:
        n, y = len(base), ys[lead]
        outer = np.full((n, len(Q)), np.nan)
        nested = {k: np.full((n, len(Q)), np.nan) for k in names}
        for (L, k, b, rows), pred in zip(keys, done):
            if L == lead:
                (outer if b is None else nested[k])[rows] = pred
        new = calibracao.calibrate(KIND, h0, outer, nested, y, trend, labels, names, since)
        with np.load(calibracao.lead_path(lead)) as z:
            assert np.array_equal(z["index"], base.index.asi8)
            old = calibracao.calibrate(KIND, h0, z["outer"].astype(float), dict(zip(z["names"], z["nested"].astype(float))),
                                       y, trend, labels, list(z["names"]), since)
        ok = since & pd.notna(labels) & (labels != fase4b.MAY) & np.isfinite(y) & np.isfinite(new).all(1) & np.isfinite(old).all(1)
        inside = lambda v: (v >= config.DECISION_BAND[0]) & (v <= config.DECISION_BAND[1])
        either = inside(h0) | inside(old[:, MED]) | inside(new[:, MED])
        band = ok & (either | inside(y))
        res[str(lead)] = {
            "n": {"todas": int(ok.sum()), "faixa": int(band.sum()), "acima_800": int((ok & (y >= 800)).sum())},
            "produto_atual": scores(old, y, ok & (inside(h0) | inside(old[:, MED])), band, ok),
            "sombra": scores(new, y, ok & (inside(h0) | inside(new[:, MED])), band, ok),
        }
        a, s = res[str(lead)]["produto_atual"], res[str(lead)]["sombra"]
        s["passa"] = {"crps": s["crps"] <= 0.95 * a["crps"], "cobertura": 75.0 <= s["cobertura"] <= 85.0, "brier": s["brier"] <= a["brier"]}
        log(f"\n{lead} h {res[str(lead)]['n']}")
        for t, v in (("produto atual", a), ("sombra", s)):
            log(f"  {t:14s} CRPS {v['crps']:.1f}  MAE {v['mae']:.0f}  cobertura {v['cobertura']:.1f}%  largura {v['largura_cm']:.0f} cm  "
                f"Brier {v['brier']:.5f}  confiabilidade {v['confiabilidade']:.3f}")
        log(f"  {s['passa']}")
    res["pronta"] = all(all(res[str(L)]["sombra"]["passa"].values()) for L in LEADS)
    log(f"\npronta para o painel: {res['pronta']}")
    NUMBERS.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
