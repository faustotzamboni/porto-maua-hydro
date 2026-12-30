"""Treina o M1 de produção com todos os dados até a última hora e grava o artefato.

``python -m src.product.train``

O procedimento é o do holdout (``src.backtest.holdout.linear_predictions`` e ``conformal``):
um modelo linear por antecedência e por padrão de Alto Uruguai/Itapiranga, conformal pelas
previsões deixa-um-fold-de-fora, chuva ECMWF só em 48, 60 e 72 h e, nesse caso, calibração
só desde 2024-02-06. A regra de cheia não entra (``ADOPTED`` vazio). A fronteira do holdout
é empurrada para depois da última hora, para o ano que estava guardado passar a treinar.

Se a série de Porto Mauá passa da tabela de features, a tabela é refeita com
``src.features.table.build`` (sem mudar esse módulo) e a chuva prevista por zona é relida
do bruto. O desempenho publicado continua o do holdout.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from joblib import Parallel, delayed

from src.backtest import config, emissions, folds as fl, methods as mt, scorecard as sc
from src.features import rain, table
from src.models import calibration, ladder as ld
from src.product import model as pm
from src.qc import gauges

QUANTILES = config.QUANTILES


def _end_of(path) -> pd.Timestamp:
    return pd.read_parquet(path, columns=["pm_h"]).index.max()


def rebuild_features(log=print) -> pd.Timestamp:
    """Relê a chuva prevista ECMWF do bruto e refaz a tabela até a última cota de Porto Mauá."""
    from src.backtest import data

    data.ana_observed.cache_clear()
    data.ons_observed.cache_clear()
    for col in rain.PREV_COLUMNS:
        rain.zone_rain("prev_ecmwf_ifs025", col, refresh=True)
        log(f"  zona ECMWF atualizada: {col}")
    end = data.ana_input("74720000").dropna().index.max()
    log(f"reconstruindo a tabela de features até {end:%Y-%m-%d %H:%M} UTC")
    base, per_lead = table.build(end=end)
    table.write(base, per_lead)
    return end


def prepare(log=print):
    first = sc.first_observation()
    last = _end_of(table.OUT_DIR / "base.parquet")
    end = last + pd.Timedelta(hours=1)
    folds = pm.production_folds(first, end)
    base = emissions.build(first, end)
    labels = fl.assign(base.index, folds).to_numpy()
    names = [f.name for f in folds if (labels == f.name).any()]
    tm = {k: fl.train_mask(base.index, folds, k) for k in names}
    log(f"features até {last:%Y-%m-%d %H:%M} UTC; emissões {len(base)}; rotuladas {int(pd.notna(labels).sum())}; folds {len(names)}")
    return base, labels, names, tm, last


def _station_ok(avail: dict[str, np.ndarray], has_au: bool, has_ita: bool) -> np.ndarray:
    ok = (avail["au"] if has_au else True) & (avail["ita"] if has_ita else True)
    return np.broadcast_to(np.asarray(ok), (len(avail["au"]),)).copy()


def _dump_oof(family: str, lead: int, base, oof, h0, y_abs, trend) -> None:
    """Previsões deixa-um-fold-de-fora, para a isotônica sem refazer o ajuste. Não entra no git."""
    path = pm.ROOT / "data" / "processed" / "backtest" / "produto_oof"
    path.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        path / f"{family}_{int(lead):02d}.npz",
        index=base.index.asi8, oof=np.asarray(oof, np.float32),
        h0=np.asarray(h0, np.float32), y_abs=np.asarray(y_abs, np.float32), trend=np.asarray(trend, np.int16),
    )


def fit_family(base, frame, y, w, h0, y_abs, trend, labels, names, tm, family: str, lead: int, n_jobs: int, log=print):
    spec = ld.SETS[{"ecmwf": "ecmwf", "sem_ons": "sem_ons"}.get(family, "base")]
    n = len(base)
    avail = {k: np.isfinite(frame[c].to_numpy(float)) for k, c in ld.CASCADE.items()}
    labeled = pd.notna(labels)
    usable = labeled & np.isfinite(y)
    since = np.asarray(base.index >= config.FORECAST_RAIN_START)
    oof = np.full((n, len(QUANTILES)), np.nan)
    fitted: dict[tuple[str, int, str], pm.Fitted] = {}
    jobs = []
    for (has_au, has_ita), pattern in ld.PATTERNS.items():
        cols = spec.columns(has_au, has_ita)
        X = frame[cols].to_numpy(float)
        pick = (avail["au"] == has_au) & (avail["ita"] == has_ita)
        ok = _station_ok(avail, has_au, has_ita)
        train_idx = np.flatnonzero(usable & ok)
        if len(train_idx) < len(cols) + 5:
            log(f"  {family} {lead:>2} h {pattern}: {len(train_idx)} linhas, sem modelo")
            continue
        jobs.append(("final", pattern, cols, X, train_idx, train_idx[:0], True))
        for fold in names:
            rows = np.flatnonzero(labeled & pick & (labels == fold))
            tr = np.flatnonzero(usable & ok & tm[fold])
            if len(rows) == 0 or len(tr) < len(cols) + 5:
                continue
            jobs.append(("oof", pattern, cols, X, tr, rows, False))
        log(f"  {family} {lead:>2} h {pattern}: treino {len(train_idx)}")
    if ("final", "au_ita") not in {(j[0], j[1]) for j in jobs}:
        raise SystemExit(f"sem modelo completo (Alto Uruguai e Itapiranga) em {family} {lead} h")
    log(f"  {family} {lead:>2} h: {len(jobs)} ajustes")
    out = Parallel(n_jobs=n_jobs, max_nbytes="1M")(
        delayed(pm.fit_job)(X, y, w, tr, rows, keep) for _kind, _pat, _cols, X, tr, rows, keep in jobs
    )
    for job, result in zip(jobs, out):
        kind, pattern, cols, _X, _tr, rows, _keep = job
        if kind == "final":
            fitted[(family, lead, pattern)] = pm.Fitted(
                family, lead, pattern, tuple(cols), result["mean"], result["scale"], result["coef"], result["fill"],
            )
        else:
            oof[rows] = result["pred"]
    cal = np.isfinite(oof).all(axis=1) & np.isfinite(y_abs)
    if family == "ecmwf":
        cal &= since
    if int(cal.sum()) < calibration.MIN_GROUP_N:
        raise SystemExit(f"calibração com {int(cal.sum())} linhas em {family} {lead} h")
    qc = calibration.sort_quantiles(h0[cal, None] + oof[cal])
    table_off = calibration.faixa_conhecida_offsets(qc, y_abs[cal], h0[cal], trend[cal], QUANTILES)
    _dump_oof(family, lead, base, oof, h0, y_abs, trend)
    med = QUANTILES.index(0.5)
    band = (h0 >= config.DECISION_BAND[0]) & (h0 <= config.DECISION_BAND[1]) & cal
    sanity = None
    if band.any():
        err = np.abs(h0[band] + oof[band, med] - y_abs[band])
        sanity = {"n": int(band.sum()), "mae_cm": round(float(err.mean()), 1)}
    return fitted, table_off, {"n_cal": int(cal.sum()), "oof_faixa": sanity}


def run(n_jobs: int = -1, rebuild: bool = False, log=print) -> pm.Bundle:
    table_last = _end_of(table.OUT_DIR / "base.parquet") if (table.OUT_DIR / "base.parquet").exists() else None
    from src.backtest import data

    series_last = data.ana_input("74720000").dropna().index.max()
    if rebuild or table_last is None or series_last > table_last:
        why = "pedido" if rebuild else f"série {series_last:%Y-%m-%d %H:%M} > tabela {table_last}"
        log(f"refazendo features ({why})")
        rebuild_features(log)
    base, labels, names, tm, last = prepare(log)
    dq = mt.foz_dq(base)
    h0 = base.h0.to_numpy(float)
    trend = base.tendencia.map(ld.TREND_CODE).to_numpy(int)
    fitted: dict = {}
    conformal: dict = {}
    detail = {}
    for j, lead in enumerate(config.LEADS):
        frame = ld.lead_frame(base, lead, dq[:, j])
        if not np.allclose(frame.pm_h.to_numpy(float), h0, equal_nan=True):
            raise SystemExit("pm_h da tabela difere da cota publicada; a tabela não é a deste QC")
        y = base[f"y_{lead}"].to_numpy(float) - h0
        w = ld.weights(h0, frame.pm_d6.to_numpy())
        families = ("base", "ecmwf") if lead in pm.RAIN_LEADS else ("base",)
        for family in families:
            part, offsets, info = fit_family(
                base, frame, y, w, h0, base[f"y_{lead}"].to_numpy(float), trend, labels, names, tm, family, lead, n_jobs, log,
            )
            fitted.update(part)
            conformal[(family, lead)] = offsets
            detail[f"{family}_{lead}"] = info
            log(f"  {family} {lead:>2} h calibrado em {info['n_cal']} linhas; OOF na faixa {info['oof_faixa']}")
    zones = gauges.load_zones(causal=config.FEATURE_QC == "causal")
    meta = {
        "procedimento": "M1 congelado, retreinado com todos os dados até a última hora",
        "comando": "python -m src.product.train",
        "gerado_em_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
        "treino_ultima_hora_utc": last.strftime("%Y-%m-%d %H:%M"),
        "n_emissoes": int(len(base)),
        "n_rotuladas": int(pd.notna(labels).sum()),
        "folds": names,
        "qc_features": config.FEATURE_QC,
        "chuva_observada_ate_utc": pd.Timestamp(zones.index.max()).strftime("%Y-%m-%d %H:%M"),
        "desempenho_publicado": pm.PUBLISHED,
        "limitacoes": list(pm.LIMITACOES),
        "nota": (
            "O desempenho publicado é o do holdout, com a calibração anterior. "
            "As faixas deste artefato são a faixa_conhecida, adotada pela revisão de 10/12/2026; a prova final é ao vivo. "
            "O MAE fora da amostra abaixo é só sanidade do ajuste, não o número do produto."
        ),
        "sanidade_oof": detail,
        "sem_regra_de_cheia": True,
        "sem_isotonica": True,
        "calibracao_faixas": "faixa_conhecida",
        "prova_faixas": "ao vivo",
    }
    bundle = pm.Bundle(fitted, conformal, meta)
    pm.save(bundle)
    log(f"gravado {pm.NPZ_PATH.relative_to(pm.ROOT)} e {pm.JSON_PATH.relative_to(pm.ROOT)}")
    return bundle


def run_ons_reserve(n_jobs: int = -1, log=print) -> pm.Bundle:
    """Acrescenta o M1 sem usinas (reserva da Fase 4) ao artefato já gravado. Não refaz o M1."""
    bundle = pm.load()
    base, labels, names, tm, last = prepare(log)
    dq = mt.foz_dq(base)
    h0 = base.h0.to_numpy(float)
    trend = base.tendencia.map(ld.TREND_CODE).to_numpy(int)
    for j, lead in enumerate(config.LEADS):
        frame = ld.lead_frame(base, lead, dq[:, j])
        y = base[f"y_{lead}"].to_numpy(float) - h0
        part, offsets, info = fit_family(
            base, frame, y, ld.weights(h0, frame.pm_d6.to_numpy()), h0, base[f"y_{lead}"].to_numpy(float),
            trend, labels, names, tm, "sem_ons", lead, n_jobs, log,
        )
        bundle.fitted.update(part)
        bundle.conformal[("sem_ons", lead)] = offsets
        log(f"  sem_ons {lead:>2} h OOF na faixa {info['oof_faixa']}")
    bundle.meta["reserva_ons"] = (
        "M1 sem as colunas das usinas, o mesmo procedimento da Fase 4, treinado até " + last.strftime("%Y-%m-%d %H:%M") + " UTC"
    )
    pm.save(bundle)
    log(f"reserva sem ONS gravada em {pm.NPZ_PATH.relative_to(pm.ROOT)}")
    return bundle


def run_water(n_jobs: int = -1, log=print) -> pm.Bundle:
    """Acrescenta a família ``agua`` (48, 60 e 72 h) ao artefato já gravado. Não refaz o M1.

    Mesmas colunas e mesmo ajuste de ``src.backtest.sombra_faixa``: treino desde 2024-02-06 e faixa calibrada
    com blocos de 90 dias, cada um previsto por um modelo que não o viu. Um modelo só: régua que falta vira a mediana.
    """
    from src.backtest import fase4b, sombra_faixa

    bundle = pm.load()
    base, labels, _names, _tm, last = prepare(log)
    dq = mt.foz_dq(base)
    h0 = base.h0.to_numpy(float)
    trend = base.tendencia.map(ld.TREND_CODE).to_numpy(int)
    since = np.asarray(base.index >= config.FORECAST_RAIN_START)
    prev, wet, block = rain.load_prev(), fase4b.wetness(base.index), sombra_faixa.blocks_of(base.index)
    for lead in pm.RAIN_LEADS:
        frame = ld.lead_frame(base, lead, dq[:, config.LEADS.index(lead)])
        x, columns = fase4b.feature_matrix(frame, fase4b.forecast_generated(base.index, prev, wet, lead))
        y_abs = base[f"y_{lead}"].to_numpy(float)
        y = y_abs - h0
        w = ld.weights(h0, frame.pm_d6.to_numpy())
        usable = pd.notna(labels) & since & np.isfinite(y)
        jobs = [(np.flatnonzero(usable), np.array([], int), True)]
        for b in np.unique(block[usable]):
            rows = np.flatnonzero(usable & (block == b))
            inner = np.flatnonzero(usable & sombra_faixa.away_from(base.index, rows))
            if len(inner) >= 1000:
                jobs.append((inner, rows, False))
        out = Parallel(n_jobs=n_jobs, max_nbytes="1M")(delayed(pm.fit_job)(x, y, w, tr, rows, keep) for tr, rows, keep in jobs)
        oof = np.full((len(base), len(QUANTILES)), np.nan)
        for (_tr, rows, keep), result in zip(jobs, out):
            if not keep:
                oof[rows] = result["pred"]
        cal = np.isfinite(oof).all(axis=1) & np.isfinite(y_abs)
        qc = calibration.sort_quantiles(h0[cal, None] + oof[cal])
        for pattern in ld.PATTERNS.values():
            bundle.fitted[(pm.WATER, lead, pattern)] = pm.Fitted(
                pm.WATER, lead, pattern, tuple(columns), out[0]["mean"], out[0]["scale"], out[0]["coef"], out[0]["fill"])
        bundle.conformal[(pm.WATER, lead)] = calibration.faixa_conhecida_offsets(qc, y_abs[cal], h0[cal], trend[cal], QUANTILES)
        log(f"  agua {lead} h: treino {int(usable.sum())}, {len(jobs) - 1} blocos, calibrado em {int(cal.sum())}")
    bundle.meta["modelo_48_72"] = (
        "Água gerada (chuva prevista ECMWF × umidade do solo, por sub-bacia), treinado de 2024-02-06 até "
        + last.strftime("%Y-%m-%d %H:%M") + " UTC. python -m src.product.train --agua"
    )
    bundle.meta["desempenho_48_72"] = pm.LONG_RANGE
    pm.save(bundle)
    log(f"família agua gravada em {pm.NPZ_PATH.relative_to(pm.ROOT)}")
    return bundle


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reconstruir", action="store_true", help="refaz a tabela de features mesmo que a série não tenha avançado")
    parser.add_argument("--reserva-ons", action="store_true", help="só acrescenta o M1 sem usinas ao artefato existente")
    parser.add_argument("--agua", action="store_true", help="só acrescenta o modelo de 48 a 72 h ao artefato existente")
    parser.add_argument("--n-jobs", type=int, default=-1)
    args = parser.parse_args()
    if args.reserva_ons:
        run_ons_reserve(n_jobs=args.n_jobs)
    elif args.agua:
        run_water(n_jobs=args.n_jobs)
    else:
        run(n_jobs=args.n_jobs, rebuild=args.reconstruir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
