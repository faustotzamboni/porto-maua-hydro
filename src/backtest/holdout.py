"""Holdout final da Fase 4: ``python -m src.backtest.holdout`` abre os 12 meses mais recentes uma única vez.

O modelo congelado (pré-registro em ``docs/STATUS.md``) é treinado em todas as emissões dos folds que terminam
pelo menos 72 h + carência de 72 h antes da janela de teste e prevê a janela inteira:
- produto: M1 até 36 h (calibração conformal com todo o treino) e M1 + chuva prevista ECMWF em ``RAIN_LEADS``
  (calibração só com emissões de 2024-02 em diante, onde existe a chuva prevista), mais a regra de cheia
  (``src/models/extreme.py``) nas antecedências em que ela entrou nos folds;
- conformal: as previsões fora da amostra das emissões de treino (deixa-um-fold-de-fora) calibram o modelo final;
- baselines: persistência, tendência amortecida, propagação da Foz (β do treino) e o legado em produção, com a faixa
  empírica do erro no treino.

``--ensaio`` roda o mesmo código numa janela de ensaio (os 12 meses antes do holdout, treino só antes dela, alvo
cortado no início do holdout) e grava ``reports/holdout_ensaio.md``. Serve para conferir o código sem olhar o holdout.
O holdout de verdade grava ``reports/holdout.md`` e se recusa a rodar se esse arquivo já existir.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import Parallel, delayed

from src.backtest import config, data, emissions, folds as fl, methods as mt, metrics, scorecard as sc, uncertainty
from src.models import baselines, calibration, extreme as ext, ladder as ld, legacy_runner
from src.report import md_table

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "reports" / "holdout.md"
REPORT_ENSAIO = ROOT / "reports" / "holdout_ensaio.md"
FIG_DIR = ROOT / "reports" / "figuras"
QUANTILES = config.QUANTILES
ALL_Q = config.ALL_Q
CRPS_TAUS = sc.CRPS_TAUS

PRODUCT = "M1 congelado (produto)"
# Decisões da Fase 4 nos folds (scorecard com QC causal), congeladas antes de abrir o holdout.
RAIN_LEADS = (48, 60, 72)
NAMES = [mt.PERSISTENCE, mt.TREND, mt.FOZ, mt.LEGACY, PRODUCT]
BASELINES = (mt.PERSISTENCE, mt.TREND)
WINDOWS = {"set/2026": config.SANITY_WINDOWS["set/2026"][:2], "out-nov/2026": config.SANITY_WINDOWS["out-nov/2026"][:2]}
RELIABILITY_MAX_GAP = 0.10
COVERAGE_RANGE = (75.0, 85.0)


def setup(test_start: pd.Timestamp, test_end: pd.Timestamp):
    first = sc.first_observation()
    folds = fl.build_folds(first)
    base = emissions.build(first, test_end)
    for L in config.LEADS:
        late = base.index + pd.Timedelta(hours=L) >= test_end
        base.loc[late, f"y_{L}"] = np.nan
    labels = fl.assign(base.index, folds).to_numpy()
    cutoff = test_start - pd.Timedelta(hours=config.MAX_LEAD + config.EMBARGO_H)
    train = pd.notna(labels) & np.asarray(base.index < cutoff)
    test = np.asarray((base.index >= test_start) & (base.index < test_end))
    return base, folds, labels, train, test


def linear_predictions(base, folds, labels, train, test, dq, log=print):
    """Por método linear e antecedência: previsão do modelo final nas linhas de teste e fora da amostra no treino (ΔH)."""
    from itertools import product

    n = len(base)
    h0 = base.h0.to_numpy(float)
    names = [f.name for f in folds if (train & (labels == f.name)).any()]
    tm = {k: fl.train_mask(base.index, folds, k) & train for k in names}
    out = {m: {"test": np.full((n, len(config.LEADS), len(QUANTILES)), np.nan),
               "oof": np.full((n, len(config.LEADS), len(QUANTILES)), np.nan)} for m in (ld.M1, ld.M1_ECMWF)}
    sets = {ld.M1: ld.SETS["base"], ld.M1_ECMWF: ld.SETS["ecmwf"]}
    for j, L in enumerate(config.LEADS):
        frame = ld.lead_frame(base, L, dq[:, j])
        y = base[f"y_{L}"].to_numpy(float) - h0
        w = ld.weights(h0, frame.pm_d6.to_numpy())
        avail = {k: np.isfinite(frame[c].to_numpy(float)) for k, c in ld.CASCADE.items()}
        usable = train & np.isfinite(y)
        jobs = []
        for (m, s), (ha, hi) in product(sets.items(), ld.PATTERNS):
            X = frame[s.columns(ha, hi)].to_numpy(float)
            pick = (avail["au"] == ha) & (avail["ita"] == hi)
            ok = (avail["au"] if ha else True) & (avail["ita"] if hi else True)
            ok = np.broadcast_to(ok, (n,))
            jobs.append(((m, "test", ha, hi), ("linear", X, y, w, usable & ok, np.flatnonzero(test & pick), None, None)))
            for k in names:
                jobs.append(((m, "oof", ha, hi), ("linear", X, y, w, usable & ok & tm[k], np.flatnonzero(train & pick & (labels == k)),
                                                  None, None)))
        jobs = [jb for jb in jobs if len(jb[1][5])]
        res = Parallel(n_jobs=-1, max_nbytes="1M")(delayed(ld._fit_predict)(*args) for _, args in jobs)
        for (key, args), pred in zip(jobs, res):
            out[key[0]][key[1]][args[5], j] = pred
        log(f"  {L:>2} h: {len(jobs)} ajustes lineares")
    return out


def conformal(h0, raw_test, raw_oof, y_abs, trend, cal_rows, test_rows):
    """Quantis em cota (n, 7): modelo final nas linhas de teste, deslocados pelo conformal das previsões fora da amostra."""
    top = len(QUANTILES) - 1
    q7 = np.full(raw_test.shape, np.nan)
    qc = calibration.sort_quantiles(h0[:, None] + raw_oof)
    cal = cal_rows & np.isfinite(qc).all(axis=1) & np.isfinite(y_abs)
    table = calibration.conformal_offsets(qc[cal], y_abs[cal], calibration.groups(h0[cal], qc[cal, top], trend[cal]), QUANTILES)
    rows = test_rows & np.isfinite(raw_test).all(axis=1)
    qt = calibration.sort_quantiles(h0[rows, None] + raw_test[rows])
    q7[rows] = calibration.apply_offsets(qt, calibration.groups(h0[rows], qt[:, top], trend[rows]), table)
    return q7


def product_forecast(base, train, test, lin, foz_point, foz_q):
    n, nl = len(base), len(config.LEADS)
    h0 = base.h0.to_numpy(float)
    trend = base.tendencia.map(ld.TREND_CODE).to_numpy(int)
    since_b = np.asarray(base.index >= config.FORECAST_RAIN_START)
    arrs = {"point": np.full((n, nl), np.nan), "q7a": np.full((n, nl, len(QUANTILES)), np.nan),
            "qa": np.full((n, nl, len(ALL_Q)), np.nan), "pa": np.full((n, nl, len(config.THRESHOLDS)), np.nan)}
    for j, L in enumerate(config.LEADS):
        m, cal = (ld.M1_ECMWF, train & since_b) if L in RAIN_LEADS else (ld.M1, train)
        y_abs = base[f"y_{L}"].to_numpy(float)
        q7 = conformal(h0, lin[m]["test"][:, j], lin[m]["oof"][:, j], y_abs, trend, cal, test)
        arrs["q7a"][:, j] = q7
        arrs["point"][:, j] = q7[:, QUANTILES.index(0.5)]
        arrs["qa"][:, j] = calibration.dense_quantiles(q7, QUANTILES, ALL_Q)
        for t, thr in enumerate(config.THRESHOLDS):
            arrs["pa"][:, j, t] = calibration.exceedance(q7, QUANTILES, thr)
    thr = ext.thresholds(foz_q, h0, train)
    on = ext.active(foz_q, h0, thr)
    for L, mode in ext.ADOPTED.items():
        arrs = ext.apply(arrs, foz_point, on, [L], mode)
    return arrs, on, thr


def baseline_forecasts(base, train, test, dq):
    h0 = base.h0.to_numpy(float)
    y = emissions.targets(base)
    band = baselines.foz_band(h0)
    beta = baselines.fit_foz_beta(dq[train], (y - h0[:, None])[train], band[train])
    cache = mt.CACHE / f"legado_sem_chuva{config.CACHE_TAG}.parquet"
    if not cache.exists():
        raise SystemExit(f"falta {cache.relative_to(ROOT)}: rode antes `python -m src.backtest.scorecard` (legado nas emissões de treino)")
    legacy = pd.read_parquet(cache).reindex(base.index).to_numpy(float, copy=True)
    legacy[~train] = np.nan
    rows = base[test]
    legacy[test] = legacy_runner.run(rows, data.ons_observed("RIUHFC"), data.ana_input("74329000"), config.LEADS,
                                     config.DELAY_H["ons"], config.DELAY_H["ana"], None)
    return {
        mt.PERSISTENCE: baselines.persistence(h0, config.LEADS),
        mt.TREND: baselines.damped_trend(h0, base.h_prev6.to_numpy(), base.age_h.to_numpy(), config.LEADS),
        mt.FOZ: baselines.foz_propagation(h0, dq, band, beta),
        mt.LEGACY: legacy,
    }


class Result:
    """Previsões pontuais, quantis densos e P(H >= limiar) de cada método nas linhas de teste."""

    def __init__(self, base, test, y, point, q, p, clim, on):
        self.base, self.test, self.y, self.point, self.q, self.p, self.clim, self.on = base, test, y, point, q, p, clim, on
        self.h0 = base.h0.to_numpy(float)


def run_window(test_start, test_end, log=print) -> Result:
    base, folds, labels, train, test = setup(test_start, test_end)
    log(f"emissões: treino {int(train.sum())}, teste {int(test.sum())} ({test_start:%Y-%m-%d} a {test_end:%Y-%m-%d})")
    y = emissions.targets(base)
    dq = mt.foz_dq(base)
    point = baseline_forecasts(base, train, test, dq)
    log("baselines prontos; treinando o M1 congelado")
    lin = linear_predictions(base, folds, labels, train, test, dq, log)
    prod, on, thr = product_forecast(base, train, test, lin, point[mt.FOZ], sc.foz_now(base.index))
    log(f"regra de cheia: limiares Foz {thr[0]:.0f} m³/s e cota {thr[1]:.0f} cm; gatilho em {int((on & test).sum())} emissões de teste")
    point[PRODUCT] = prod["point"]
    gid = uncertainty.groups(base.h0.to_numpy(), base.tendencia.to_numpy())
    q, p = {PRODUCT: prod["qa"]}, {PRODUCT: prod["pa"]}
    for n in NAMES:
        if n != PRODUCT:
            q[n], p[n] = uncertainty.fit_apply(point[n], y, gid, train, test, ALL_Q)
    clim = np.array([[np.nanmean(y[train, j] >= thr_) for thr_ in config.THRESHOLDS] for j in range(len(config.LEADS))])
    j24 = config.LEADS.index(24)
    for n in NAMES:
        point[n] = np.where(test[:, None], point[n], np.nan)
        log(f"  {n}: {int(np.isfinite(point[n][test, j24]).sum())} previsões e {int(np.isfinite(q[n][test, j24, 0]).sum())} faixas em 24 h")
    return Result(base, test, y, point, q, p, clim, on)


# ---------- métricas ----------

def qi(tau):
    return ALL_Q.index(tau)


def common(r: Result, rows, j):
    m = rows & r.test & np.isfinite(r.y[:, j])
    for n in NAMES:
        m &= np.isfinite(r.point[n][:, j]) & np.isfinite(r.q[n][:, j, qi(0.5)])
    return m


def band(r: Result, j):
    lo, hi = config.DECISION_BAND
    inside = lambda v: (v >= lo) & (v <= hi)  # noqa: E731
    m = inside(r.y[:, j]) | inside(r.h0)
    for n in NAMES:
        m |= inside(r.point[n][:, j])
    return m


def known(r: Result, n, j):
    lo, hi = config.DECISION_BAND
    med = r.q[n][:, j, qi(0.5)]
    return ((r.h0 >= lo) & (r.h0 <= hi)) | ((med >= lo) & (med <= hi))


def table(r: Result, rows, fn, nd=0, leads=config.LEADS):
    out = []
    for n in NAMES:
        rec = {"método": n}
        for L in leads:
            j = config.LEADS.index(L)
            m = common(r, rows(j), j)
            rec[f"{L} h"] = sc._fmt(fn(n, m, j), nd) if m.any() else ""
        out.append(rec)
    nrow = {"método": "n (pares)"}
    for L in leads:
        j = config.LEADS.index(L)
        nrow[f"{L} h"] = int(common(r, rows(j), j).sum())
    out.append(nrow)
    return pd.DataFrame(out)


def mae(r):
    return lambda n, m, j: metrics.deterministic(r.point[n][m, j], r.y[m, j])["MAE"]


def bias(r):
    return lambda n, m, j: metrics.deterministic(r.point[n][m, j], r.y[m, j])["viés"]


def crps(r):
    return lambda n, m, j: float(np.mean(metrics.crps_from_quantiles(r.q[n][m, j][:, [qi(t) for t in CRPS_TAUS]], r.y[m, j], CRPS_TAUS)))


def cov(r, lo=0.10, hi=0.90):
    return lambda n, m, j: 100 * metrics.coverage(r.q[n][m, j, qi(lo)], r.q[n][m, j, qi(hi)], r.y[m, j])


def known_cov_table(r, lo=0.10, hi=0.90):
    out = []
    for n in NAMES:
        rec = {"método": n}
        for j, L in enumerate(config.LEADS):
            m = common(r, np.ones(len(r.h0), bool), j) & known(r, n, j)
            rec[f"{L} h"] = sc._fmt(100 * metrics.coverage(r.q[n][m, j, qi(lo)], r.q[n][m, j, qi(hi)], r.y[m, j])) if m.any() else ""
        out.append(rec)
    nrow = {"método": f"n ({PRODUCT})"}
    for j, L in enumerate(config.LEADS):
        nrow[f"{L} h"] = int((common(r, np.ones(len(r.h0), bool), j) & known(r, PRODUCT, j)).sum())
    out.append(nrow)
    return pd.DataFrame(out)


def brier_rows(r, thr_idx=0, leads=(12, 24, 48, 72)):
    thr = config.THRESHOLDS[thr_idx]
    out = []
    every = np.ones(len(r.h0), bool)
    for n in NAMES:
        for L in leads:
            j = config.LEADS.index(L)
            m = common(r, every, j)
            o = (r.y[m, j] >= thr).astype(float)
            pr = r.p[n][m, j, thr_idx].astype(float)
            bs = metrics.brier(pr, o)
            cont = metrics.contingency(pr, o)
            out.append({"método": n, "antecedência": f"{L} h", "eventos obs.": int(o.sum()), "Brier": sc._fmt(bs, 4),
                        "BSS x climatologia": sc._fmt(metrics.skill(bs, metrics.brier(np.full(len(o), r.clim[j, thr_idx]), o)), 2),
                        "BSS x persistência": sc._fmt(metrics.skill(bs, metrics.brier((r.h0[m] >= thr).astype(float), o)), 2),
                        "POD": sc._fmt(cont["POD"], 2), "FAR": sc._fmt(cont["FAR"], 2)})
    return pd.DataFrame(out)


def reliability(r, tag, thr_idx=0):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    FIG_DIR.mkdir(parents=True, exist_ok=True)
    thr = config.THRESHOLDS[thr_idx]
    texts, figs, gaps = [], [], {}
    every = np.ones(len(r.h0), bool)
    for L in (24, 48):
        j = config.LEADS.index(L)
        m = common(r, every, j)
        o = (r.y[m, j] >= thr).astype(float)
        fig, ax = plt.subplots(figsize=(5, 5))
        ax.plot([0, 1], [0, 1], "k--", lw=1, label="diagonal")
        for n in NAMES:
            rel = metrics.reliability(r.p[n][m, j, thr_idx].astype(float), o)
            ok = rel.n >= 10
            ax.plot(rel["prob. média"][ok], rel["freq. observada"][ok], "o-", label=n)
            if n == PRODUCT:
                rr = rel[ok & (rel["faixa"] != "0.0-0.1")]
                gaps[L] = float((rr["freq. observada"] - rr["prob. média"]).abs().mean()) if len(rr) else np.nan
                t = rel.copy()
                t["prob. média"] = t["prob. média"].round(3)
                t["freq. observada"] = t["freq. observada"].round(3)
                texts.append(f"**{n}, {L} h, P(H >= {thr:.0f}):**\n\n" + md_table(t))
        ax.set_xlabel(f"P(H >= {thr:.0f} cm) prevista")
        ax.set_ylabel("frequência observada")
        ax.set_title(f"Confiabilidade {L} h, {tag} (bins com n >= 10)")
        ax.legend(fontsize=7)
        path = FIG_DIR / f"confiabilidade_{tag}_{int(thr)}_{L}h.png"
        fig.tight_layout()
        fig.savefig(path, dpi=110)
        plt.close(fig)
        figs.append(path)
    return texts, figs, gaps


def peaks(r, thr=800.0):
    ev = sc.load_events(thr)
    idx = r.base.index
    t0, t1 = idx[r.test].min(), idx[r.test].max()
    rows = []
    for e in ev.itertuples():
        if not (t0 <= e.hora_pico_utc <= t1 + pd.Timedelta(hours=config.MAX_LEAD)):
            continue
        rec = {"evento (pico UTC)": f"{e.hora_pico_utc:%Y-%m-%d %H}h", "pico obs (cm)": e.pico_cm}
        for L in (24, 48):
            j = config.LEADS.index(L)
            valid = idx + pd.Timedelta(hours=L)
            win = r.test & (valid >= e.inicio_utc - pd.Timedelta(hours=24)) & (valid <= e.fim_utc + pd.Timedelta(hours=24))
            for n in NAMES:
                fc = r.point[n][:, j]
                m = win & np.isfinite(fc)
                if not m.any():
                    rec[f"{n} {L} h"] = ""
                    continue
                k = np.flatnonzero(m)[np.argmax(fc[m])]
                rec[f"{n} {L} h"] = f"{fc[k] - e.pico_cm:+.0f} cm, {(valid[k] - e.hora_pico_utc) / pd.Timedelta(hours=1):+.0f} h"
        rows.append(rec)
    return pd.DataFrame(rows)


def surprises(r):
    k = config.THRESHOLDS.index(config.SHUTDOWN_CM)
    ev = sc.load_events(config.SHUTDOWN_CM)
    per_lead, per_event = [], {}
    for L in sc.SURPRISE_LEADS:
        j = config.LEADS.index(L)
        m = common(r, np.ones(len(r.h0), bool), j) & (r.h0 < sc.SURPRISE_BELOW_CM) & (r.y[:, j] >= config.SHUTDOWN_CM)
        ids = sc._event_of(r.base.index[m] + pd.Timedelta(hours=L), ev)
        p = r.p[PRODUCT][m, j, k].astype(float)
        per_lead.append({"antecedência": f"{L} h", "emissões": int(m.sum()), "eventos": len(set(ids) - {-1}),
                         "P mediana": sc._fmt(np.median(p), 2) if len(p) else "", "P >= 0,5": f"{np.mean(p >= 0.5):.0%}" if len(p) else ""})
        for e in set(ids) - {-1}:
            sel = ids == e
            per_event.setdefault(e, {})[f"{L} h"] = f"{int(sel.sum())}: {np.median(p[sel]):.2f} / {p[sel].max():.2f}"
    rows = [{"evento (pico UTC)": f"{ev.loc[e, 'hora_pico_utc']:%Y-%m-%d %H}h", "pico obs (cm)": ev.loc[e, "pico_cm"],
             **{f"{L} h": per_event[e].get(f"{L} h", "") for L in sc.SURPRISE_LEADS}}
            for e in sorted(per_event, key=lambda e: ev.loc[e, "hora_pico_utc"])]
    return pd.DataFrame(per_lead), pd.DataFrame(rows)


def window_rows(r, a_local, b_local):
    a = pd.Timestamp(a_local).tz_localize("UTC") + pd.Timedelta(hours=3)
    b = pd.Timestamp(b_local).tz_localize("UTC") + pd.Timedelta(hours=3)
    return np.asarray((r.base.index >= a) & (r.base.index <= b))


# ---------- aceite ----------

def acceptance(r, gaps) -> tuple[pd.DataFrame, dict]:
    rows, fails = [], {}
    t_mae = table(r, lambda j: band(r, j), mae(r))
    t_crps = table(r, lambda j: band(r, j), crps(r))
    t_cov = known_cov_table(r)
    for label, t, ref in (("MAE na faixa < persistência", t_mae, mt.PERSISTENCE), ("MAE na faixa < tendência amortecida", t_mae, mt.TREND),
                          ("CRPS na faixa < persistência", t_crps, mt.PERSISTENCE), ("CRPS na faixa < tendência amortecida", t_crps, mt.TREND),
                          ("MAE na faixa < propagação da Foz", t_mae, mt.FOZ)):
        prod, base_ = t[t["método"] == PRODUCT].iloc[0], t[t["método"] == ref].iloc[0]
        lost = [c for c in t.columns[1:] if prod[c] == "" or base_[c] == "" or not prod[c] < base_[c]]
        rows.append({"critério": label, "resultado": "passa" if not lost else "falha", "onde falha": ", ".join(lost)})
        fails[label] = lost
    prod = t_cov[t_cov["método"] == PRODUCT].iloc[0]
    lo, hi = COVERAGE_RANGE
    lost = [c for c in t_cov.columns[1:] if prod[c] == "" or not lo <= prod[c] <= hi]
    rows.append({"critério": f"cobertura P10-P90 em {lo:.0f}-{hi:.0f}% na faixa conhecida na emissão",
                 "resultado": "passa" if not lost else "falha", "onde falha": ", ".join(f"{c} ({prod[c]})" for c in lost)})
    fails["cobertura"] = lost
    b = brier_rows(r, 0, (24, 48))
    bp = b[b["método"] == PRODUCT]
    lost = [row["antecedência"] for _, row in bp.iterrows() if row["BSS x climatologia"] == "" or not row["BSS x climatologia"] > 0]
    rows.append({"critério": "BSS de P(H >= 800) x climatologia > 0 em 24 e 48 h", "resultado": "passa" if not lost else "falha",
                 "onde falha": ", ".join(lost)})
    fails["BSS"] = lost
    lost = [f"{L} h ({g:.2f})" for L, g in gaps.items() if not (np.isfinite(g) and g <= RELIABILITY_MAX_GAP)]
    rows.append({"critério": f"confiabilidade: |freq. observada − prob. média| médio nos bins com n >= 10, fora do 0,0-0,1, "
                             f"<= {RELIABILITY_MAX_GAP:.2f} em 24 e 48 h",
                 "resultado": "passa" if not lost else "falha",
                 "onde falha": ", ".join(lost) if lost else ", ".join(f"{L} h: {g:.2f}" for L, g in gaps.items())})
    fails["confiabilidade"] = lost
    return pd.DataFrame(rows), fails


def report(r: Result, tag: str, title: str) -> str:
    every = lambda j: np.ones(len(r.h0), bool)  # noqa: E731
    in_band = lambda j: band(r, j)  # noqa: E731
    texts, figs, gaps = reliability(r, tag)
    acc, _ = acceptance(r, gaps)
    t_band = table(r, in_band, mae(r))
    lines = [f"# {title}", "", f"Gerado em {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC por `python -m src.backtest.holdout"
             f"{' --ensaio' if tag == 'holdout_ensaio' else ''}`. Horas em UTC.", "",
             f"- Emissões de teste: {int(r.test.sum())}, de {r.base.index[r.test].min():%Y-%m-%d %H}h a {r.base.index[r.test].max():%Y-%m-%d %H}h.",
             f"- '{PRODUCT}': M1 até 36 h e M1 + chuva prevista ECMWF em {', '.join(f'{L} h' for L in RAIN_LEADS)}; regra de cheia em "
             f"{', '.join(f'{L} h ({m})' for L, m in ext.ADOPTED.items()) or 'nenhuma antecedência'}"
             f" (gatilho em {int((r.on & r.test).sum())} emissões de teste).",
             f"- Faixa de decisão: obs, cota publicada ou previsão de algum método entre {config.DECISION_BAND[0]:.0f} e {config.DECISION_BAND[1]:.0f} cm.",
             "- Faixas dos baselines: erro empírico no treino. Do produto: conformal com as previsões fora da amostra do treino.", "",
             "## Aceite (pré-registrado em docs/STATUS.md)", "", md_table(acc), "",
             "## MAE (cm), faixa de decisão", "", md_table(t_band), "",
             "## MAE (cm), todas as emissões", "", md_table(table(r, every, mae(r))), "",
             "## Viés (previsão − obs, cm), faixa de decisão", "", md_table(table(r, in_band, bias(r))), "",
             "## CRPS (cm), faixa de decisão", "", md_table(table(r, in_band, crps(r))), "",
             "## Cobertura P10-P90 (%), faixa conhecida na emissão (critério; alvo 75-85)", "", md_table(known_cov_table(r)), "",
             "Ao lado, na faixa de decisão (inclui as emissões que só a cota observada pôs na faixa):", "",
             md_table(table(r, in_band, cov(r))), "",
             "P5-P95 (%), faixa conhecida na emissão (alvo 85-95):", "", md_table(known_cov_table(r, 0.05, 0.95)), "",
             "## Decisão P(H >= 800 cm), todas as emissões", "",
             "Climatologia = frequência de H >= 800 no treino. POD/FAR com aviso quando P >= 0,5.", "", md_table(brier_rows(r, 0)), "",
             "## Decisão P(H >= 720 cm), todas as emissões", "", md_table(brier_rows(r, 1)), "",
             "## Diagramas de confiabilidade, P(H >= 800 cm)", ""]
    lines += [f"![{p.stem}](figuras/{p.name})" for p in figs] + [""] + [t + "\n" for t in texts]
    pk = peaks(r)
    lines += ["## Pico por evento >= 800 cm (erro de altura e de hora do maior valor previsto com hora válida no evento ± 24 h)", "",
              md_table(pk) if not pk.empty else "(nenhum evento)", ""]
    sl, se = surprises(r)
    lines += ["## Subidas inesperadas: cota abaixo de 600 cm na emissão e rio >= 800 cm depois", "",
              f"P(H >= 800) que o '{PRODUCT}' deu nessas emissões.", "", md_table(sl), "",
              "Por evento (emissões: P mediana / P máxima):", "", md_table(se) if not se.empty else "(nenhuma)", ""]
    for name, (a, b) in WINDOWS.items():
        w = window_rows(r, a, b)
        if not (w & r.test).any():
            continue
        lines += [f"## Janela {name} ({a} a {b}, hora local; emissões de hora em hora)", "",
                  "MAE (cm), todas as emissões da janela:", "", md_table(table(r, lambda j, w=w: w, mae(r))), "",
                  "MAE (cm), faixa de decisão na janela:", "", md_table(table(r, lambda j, w=w: w & band(r, j), mae(r))), "",
                  "Viés (cm), todas as emissões da janela:", "", md_table(table(r, lambda j, w=w: w, bias(r))), "",
                  "Cobertura P10-P90 (%), todas as emissões da janela:", "", md_table(table(r, lambda j, w=w: w, cov(r))), ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ensaio", action="store_true", help="janela de ensaio antes do holdout (não abre o holdout)")
    args = parser.parse_args()
    if args.ensaio:
        start, end = config.HOLDOUT_START - pd.DateOffset(months=12), config.HOLDOUT_START
        path, tag, title = REPORT_ENSAIO, "holdout_ensaio", "Ensaio do holdout (12 meses antes do holdout; não é o holdout)"
    else:
        if REPORT.exists():
            print(f"{REPORT.relative_to(ROOT)} já existe: o holdout só abre uma vez.")
            return 1
        start, end = config.HOLDOUT_START, config.DATA_END
        path, tag, title = REPORT, "holdout", "Holdout final da Fase 4 (aberto uma única vez)"
    r = run_window(start, end, log=lambda s: print(s, flush=True))
    text = report(r, tag, title)
    path.write_text(text, encoding="utf-8")
    print(f"gravado {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
