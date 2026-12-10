"""Scorecard da Fase 2: ``python -m src.backtest.scorecard`` gera ``reports/scorecard.md``.

Dois scorecards (revisão do Claude, 07/12/2026):
- (a) período inteiro com telemetria de Porto Mauá (2018-12 em diante, até o holdout), métodos sem
  chuva futura e o legado com "chuva perfeita (teto)" (ERA5 observado usado como previsão);
- (b) 2024-02-06 em diante, com a chuva prevista real do Previous Runs (ECMWF IFS 0,25).
  Só o (b) decide se a chuva prevista ajuda.
O holdout (12 meses mais recentes) não entra; só a prova de sanidade da persistência olha para
set/2026 e out-nov/2026, sem ajustar nada. O ensemble arquivado (desde 12/2026) não entra.
Só horas observadas são pontuadas, como alvo e como entrada.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from src.backtest import config, data, emissions, folds as fl, methods as mt, metrics, sanity, uncertainty
from src.models import extreme as ext, ladder as ld
from src.report import md_table

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "reports" / "scorecard.md"
FIG_DIR = ROOT / "reports" / "figuras"
EVENTS_CSV = ROOT / "data" / "processed" / "eventos_porto_maua.csv"
MAY = "cheia_2024_05"
ALL_Q = config.ALL_Q
CRPS_TAUS = np.array([round((k - 0.5) / 20, 3) for k in range(1, 21)])
KEY_LEADS = (12, 24, 48, 72)
SCORECARD_A = [mt.PERSISTENCE, mt.TREND, mt.FOZ, mt.LEGACY, mt.LEGACY_PERFECT, ld.M1, ld.M2, ld.M1_TETO]
SCORECARD_B = [mt.PERSISTENCE, mt.TREND, mt.FOZ, mt.LEGACY, mt.LEGACY_FORECAST, mt.LEGACY_PERFECT, ld.M1, ld.M2, ld.M1_ECMWF,
               ld.M1_TETO]
M1_RULE = "M1 + regra de cheia"
LADDER = [mt.PERSISTENCE, mt.TREND, mt.FOZ, ld.M1, ld.M2, M1_RULE]
RESERVES = [mt.PERSISTENCE, mt.FOZ, ld.M1, ld.M1_NO_AU, ld.M1_NO_ITA, ld.M1_NO_ONS]
# Critérios fixados antes de olhar os resultados (revisão do Claude, 07/12/2026):
# um degrau entra se vencer a propagação da Foz no MAE da faixa 600-1000 no agregado e em pelo menos
# MIN_FOLD_WINS folds regulares; o M2 só entra se tiver MAE ao menos M2_MARGIN abaixo do M1 em pelo menos
# M2_FOLD_SHARE dos folds regulares, na maioria das antecedências >= 12 h.
# Só contam folds com pelo menos MIN_FOLD_PAIRS pares na faixa (ano_2019 tem 4, ano_2021 tem 0 até 36 h):
# com 5 folds válidos, o critério passa de 4 de 7 para 4 de 5, mais duro que o fixado.
MIN_FOLD_WINS = 4
MIN_FOLD_PAIRS = 30
M2_MARGIN = 0.05
M2_FOLD_SHARE = 0.7
# A chuva prevista é mais uma fonte que pode cair ao vivo: pede a mesma folga do M2 sobre o M1.
RAIN_MARGIN = M2_MARGIN
DECISION_LEADS = (6, 12, 24, 48, 72)
ISO_LEADS = (24, 48)


@dataclass
class Context:
    base: pd.DataFrame
    folds: list
    labels: np.ndarray
    y: np.ndarray
    point: dict
    models: dict = field(default_factory=dict)
    iso_table: pd.DataFrame | None = None
    q: dict = field(default_factory=dict)
    p: dict = field(default_factory=dict)
    clim: dict = field(default_factory=dict)
    rule_table: pd.DataFrame | None = None
    rule: dict = field(default_factory=dict)


def first_observation() -> pd.Timestamp:
    pm = data.ana_observed("74720000")
    return pm.dropna().index[0].ceil("D")


def build_context() -> Context:
    first = first_observation()
    folds = fl.build_folds(first)
    base = emissions.build(first, config.HOLDOUT_START)
    labels = fl.assign(base.index, folds).to_numpy()
    y = emissions.targets(base)
    point = mt.all_forecasts(base, folds)
    models = ld.load_or_run(base, folds, mt.foz_dq(base))
    for name, arrs in models.items():
        point[name] = arrs["point"]
    ctx = Context(base, folds, labels, y, point, models)
    ctx.iso_table, decisions = isotonic_decisions(ctx)
    for name, use in decisions.items():
        if use:
            models[name]["pa"], models[name]["pb"] = models[name]["pa_iso"], models[name]["pb_iso"]
    ctx.rule_table, ctx.rule = extreme_rule(ctx)
    return fit_uncertainty(ctx)


def foz_now(index: pd.DatetimeIndex) -> np.ndarray:
    """Defluência da Foz publicada na emissão (tabela de features)."""
    from src.features import table

    return table.load()["foz_q"].reindex(index).to_numpy(float)


def rule_triggers(ctx: Context, foz_q: np.ndarray) -> np.ndarray:
    """Gatilho da regra de cheia em cada emissão pontuada, com os limiares do treino do próprio fold."""
    h0 = ctx.base.h0.to_numpy(float)
    on = np.zeros(len(h0), bool)
    for f in ctx.folds:
        test = ctx.labels == f.name
        if test.any():
            thr = ext.thresholds(foz_q, h0, fl.train_mask(ctx.base.index, ctx.folds, f.name))
            on[test] = ext.active(foz_q[test], h0[test], thr)
    return on


def extreme_rule(ctx: Context) -> tuple[pd.DataFrame, dict]:
    """Regra de cheia (``src/models/extreme.py``): veredito por antecedência e o método ``M1_RULE`` com ela onde entra."""
    m1, foz = ctx.models[ld.M1], ctx.point[mt.FOZ]
    on = rule_triggers(ctx, foz_now(ctx.base.index))
    variants = {mode: ext.apply(m1, foz, on, list(config.LEADS), mode) for mode in ext.MODES}
    start = ctx.base.index[0]
    every, regular = rows_mask(ctx, start, include_may=True), rows_mask(ctx, start)
    lo, hi = config.DECISION_BAND
    h0 = ctx.base.h0.to_numpy()
    rows, adopt = [], {}
    for j, L in enumerate(config.LEADS):
        y = ctx.y[:, j]
        ok = every & np.isfinite(y) & np.isfinite(m1["point"][:, j]) & np.isfinite(foz[:, j])
        trig = ok & on
        inside = lambda v: (v >= lo) & (v <= hi)  # noqa: E731
        band = regular & ok & (inside(y) | inside(h0) | inside(m1["point"][:, j]))
        mae = lambda p, m: float(np.mean(np.abs(p[m, j] - y[m]))) if m.any() else np.nan  # noqa: E731
        base_trig = mae(m1["point"], trig)
        r = {"antecedência": f"{L} h", "emissões com gatilho": int(trig.sum()), "MAE M1 no gatilho": _fmt(base_trig),
             "MAE Foz no gatilho": _fmt(mae(foz, trig))}
        folds_ok = [f for f in sorted(set(ctx.labels[trig])) if (trig & (ctx.labels == f)).sum() >= ext.MIN_PAIRS]
        passed = []
        for mode, v in variants.items():
            gain = 1 - mae(v["point"], trig) / base_trig if trig.any() else np.nan
            wins = sum(mae(v["point"], trig & (ctx.labels == f)) < mae(m1["point"], trig & (ctx.labels == f)) for f in folds_ok)
            loss = mae(v["point"], band) / mae(m1["point"], band) - 1
            if gain >= ext.MIN_GAIN and wins > len(folds_ok) / 2 and loss <= ext.MAX_LOSS:
                passed.append(mode)
            r[f"{mode}: MAE no gatilho"] = _fmt(mae(v["point"], trig))
            r[f"{mode}: folds com ganho"] = f"{wins}/{len(folds_ok)}"
            r[f"{mode}: MAE na faixa"] = f"{loss:+.1%}"
        adopt[L] = "mistura" if "mistura" in passed else (passed[0] if passed else None)
        r["entra"] = adopt[L] or "não"
        rows.append(r)
    arrs = m1
    for L, mode in adopt.items():
        if mode:
            arrs = ext.apply(arrs, foz, on, [L], mode)
    ctx.models[M1_RULE] = arrs
    ctx.point[M1_RULE] = arrs["point"]
    return pd.DataFrame(rows), {L: m for L, m in adopt.items() if m}


def isotonic_decisions(ctx: Context) -> tuple[pd.DataFrame, dict]:
    """Isotônica só onde o Brier de P(H >= 800) melhora em 24 e 48 h no agregado e na maioria dos folds com evento.

    Agregado sem a cheia de mai/2024. O M1 com chuva prevista é julgado no período (b), os outros no (a).
    """
    rows, use = [], {}
    for name, arrs in ctx.models.items():
        start = config.FORECAST_RAIN_START if name == ld.M1_ECMWF else ctx.base.index[0]
        key_c, key_i = ("pb", "pb_iso") if name == ld.M1_ECMWF else ("pa", "pa_iso")
        since = np.asarray(ctx.base.index >= start) & pd.notna(ctx.labels) & (ctx.labels != MAY)
        ok_all = True
        for L in ISO_LEADS:
            j = config.LEADS.index(L)
            m = since & np.isfinite(ctx.y[:, j]) & np.isfinite(arrs[key_c][:, j, 0])
            o = (ctx.y[:, j] >= config.SHUTDOWN_CM).astype(float)
            b_c, b_i = metrics.brier(arrs[key_c][m, j, 0], o[m]), metrics.brier(arrs[key_i][m, j, 0], o[m])
            wins = total = 0
            for f in set(ctx.labels[m]):
                mf = m & (ctx.labels == f)
                if o[mf].sum() == 0:
                    continue
                total += 1
                wins += metrics.brier(arrs[key_i][mf, j, 0], o[mf]) < metrics.brier(arrs[key_c][mf, j, 0], o[mf])
            better = b_i < b_c and wins > total / 2
            ok_all &= better
            rows.append({"método": name, "antecedência": f"{L} h", "Brier conformal": _fmt(b_c, 4), "Brier isotônica": _fmt(b_i, 4),
                         "folds com evento em que a isotônica ganha": f"{wins}/{total}"})
        use[name] = bool(ok_all)
    table = pd.DataFrame(rows)
    table["adotada"] = table["método"].map(lambda n: "sim" if use[n] else "não")
    return table, use


def fit_uncertainty(ctx: Context, train_start: pd.Timestamp | None = None) -> Context:
    """Faixas e probabilidades por fold; com ``train_start``, todos os métodos aprendem só com as mesmas emissões a partir dele.

    Os modelos da Fase 4 trazem as próprias faixas (conformal com os pares aninhados, ``src/models/ladder.py``);
    no scorecard (b) a calibração deles também usa só emissões de ``train_start`` em diante.
    """
    base, folds, labels, y, point = ctx.base, ctx.folds, ctx.labels, ctx.y, ctx.point
    ctx = replace(ctx, q={}, p={}, clim={})
    gid = uncertainty.groups(base.h0.to_numpy(), base.tendencia.to_numpy())
    since = np.ones(len(base), bool) if train_start is None else np.asarray(base.index >= train_start)
    train_masks = {f.name: fl.train_mask(base.index, folds, f.name) & since for f in folds}
    variant = "a" if train_start is None else "b"
    for name, fc in point.items():
        if name in ctx.models:
            ctx.q[name] = ctx.models[name][f"q{variant}"].astype("float32")
            ctx.p[name] = ctx.models[name][f"p{variant}"].astype("float32")
            continue
        q = np.full((len(base), len(config.LEADS), len(ALL_Q)), np.nan, dtype="float32")
        p = np.full((len(base), len(config.LEADS), len(config.THRESHOLDS)), np.nan, dtype="float32")
        for f in folds:
            test = labels == f.name
            if not test.any():
                continue
            qf, pf = uncertainty.fit_apply(fc, y, gid, train_masks[f.name], test, ALL_Q)
            q[test], p[test] = qf[test], pf[test]
        ctx.q[name], ctx.p[name] = q, p
    for f in folds:
        tr = train_masks[f.name]
        ctx.clim[f.name] = np.array([[np.nanmean(ctx.y[tr, j] >= thr) for thr in config.THRESHOLDS] for j in range(len(config.LEADS))])
    return ctx


def qi(tau: float) -> int:
    return ALL_Q.index(tau)


def rows_mask(ctx: Context, start: pd.Timestamp, include_may: bool = False, only_may: bool = False) -> np.ndarray:
    ok = pd.notna(ctx.labels) & np.asarray(ctx.base.index >= start)
    is_may = ctx.labels == MAY
    if only_may:
        return ok & is_may
    return ok & (~is_may if not include_may else True)


def common(ctx: Context, rows: np.ndarray, names: list[str], j: int) -> np.ndarray:
    m = rows & np.isfinite(ctx.y[:, j])
    for n in names:
        m &= np.isfinite(ctx.point[n][:, j]) & np.isfinite(ctx.q[n][:, j, qi(0.5)])
    return m


def band_mask(ctx: Context, names: list[str], j: int) -> np.ndarray:
    lo, hi = config.DECISION_BAND
    inside = lambda v: (v >= lo) & (v <= hi)  # noqa: E731
    m = inside(ctx.y[:, j]) | inside(ctx.base.h0.to_numpy())
    for n in names:
        m |= inside(ctx.point[n][:, j])
    return m


def known_mask(ctx: Context, n: str, j: int) -> np.ndarray:
    """Faixa conhecida na emissão: cota publicada ou mediana do próprio método em 600-1000 cm (critério da cobertura, 08/12/2026)."""
    lo, hi = config.DECISION_BAND
    h0, med = ctx.base.h0.to_numpy(), ctx.q[n][:, j, qi(0.5)]
    return ((h0 >= lo) & (h0 <= hi)) | ((med >= lo) & (med <= hi))


def _fmt(v, nd=0):
    return "" if v is None or (isinstance(v, float) and not np.isfinite(v)) else round(float(v), nd)


def det_table(ctx, rows, names, extra=None, stat="MAE"):
    out = []
    for n in names:
        r = {"método": n}
        for j, L in enumerate(config.LEADS):
            m = common(ctx, rows, names, j)
            if extra is not None:
                m &= extra(j)
            r[f"{L} h"] = _fmt(metrics.deterministic(ctx.point[n][m, j], ctx.y[m, j])[stat])
        out.append(r)
    n_row = {"método": "n (pares)"}
    for j, L in enumerate(config.LEADS):
        m = common(ctx, rows, names, j)
        if extra is not None:
            m &= extra(j)
        n_row[f"{L} h"] = int(m.sum())
    out.append(n_row)
    return pd.DataFrame(out)


def beats_persistence(table: pd.DataFrame) -> pd.DataFrame:
    pers = table[table["método"] == mt.PERSISTENCE].iloc[0]
    rows = []
    for _, r in table.iterrows():
        if r["método"] in (mt.PERSISTENCE, "n (pares)"):
            continue
        cells = {"método": r["método"]}
        for c in table.columns[1:]:
            a, b = r[c], pers[c]
            cells[c] = "" if a == "" or b == "" else ("vence" if a < b else "não vence")
        rows.append(cells)
    return pd.DataFrame(rows)


def prob_table(ctx, rows, names, extra=None):
    out = []
    for n in names:
        r = {"método": n}
        for j, L in enumerate(config.LEADS):
            m = common(ctx, rows, names, j)
            if extra is not None:
                m &= extra(j)
            qq = ctx.q[n][m, j][:, [qi(t) for t in CRPS_TAUS]]
            r[f"CRPS {L} h"] = _fmt(np.mean(metrics.crps_from_quantiles(qq, ctx.y[m, j], CRPS_TAUS)) if m.any() else np.nan)
        out.append(r)
    return pd.DataFrame(out)


def coverage_table(ctx, rows, names, extra=None, known=False):
    out = []
    for n in names:
        r = {"método": n}
        for j, L in enumerate(config.LEADS):
            m = common(ctx, rows, names, j)
            if extra is not None:
                m &= extra(j)
            if known:
                m &= known_mask(ctx, n, j)
            q = ctx.q[n][m, j]
            c80 = metrics.coverage(q[:, qi(0.10)], q[:, qi(0.90)], ctx.y[m, j])
            c90 = metrics.coverage(q[:, qi(0.05)], q[:, qi(0.95)], ctx.y[m, j])
            r[f"{L} h"] = f"{100 * c80:.0f} / {100 * c90:.0f}" if np.isfinite(c80) else ""
        out.append(r)
    return pd.DataFrame(out)


def pinball_table(ctx, rows, names, lead=24):
    j = config.LEADS.index(lead)
    m = common(ctx, rows, names, j)
    out = []
    for n in names:
        r = {"método": n}
        for t in config.QUANTILES:
            r[f"q{t:.2f}"] = _fmt(np.mean(metrics.pinball(ctx.q[n][m, j, qi(t)], ctx.y[m, j], t)), 1)
        out.append(r)
    return pd.DataFrame(out)


def brier_table(ctx, rows, names, thr_idx, extra=None):
    thr = config.THRESHOLDS[thr_idx]
    out = []
    for n in names:
        for L in KEY_LEADS:
            j = config.LEADS.index(L)
            m = common(ctx, rows, names, j)
            if extra is not None:
                m &= extra(j)
            o = (ctx.y[m, j] >= thr).astype(float)
            p = ctx.p[n][m, j, thr_idx].astype(float)
            clim = np.array([ctx.clim[lab][j, thr_idx] for lab in ctx.labels[m]])
            pers = (ctx.base.h0.to_numpy()[m] >= thr).astype(float)
            bs = metrics.brier(p, o)
            cont = metrics.contingency(p, o)
            out.append({"método": n, "antecedência": f"{L} h", "eventos obs.": int(o.sum()), "Brier": _fmt(bs, 4),
                        "BSS x climatologia": _fmt(metrics.skill(bs, metrics.brier(clim, o)), 2),
                        "BSS x persistência": _fmt(metrics.skill(bs, metrics.brier(pers, o)), 2),
                        "POD": _fmt(cont["POD"], 2), "FAR": _fmt(cont["FAR"], 2)})
    return pd.DataFrame(out)


def reliability_tables(ctx, rows, names, tag, thr_idx=0):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    FIG_DIR.mkdir(parents=True, exist_ok=True)
    thr = config.THRESHOLDS[thr_idx]
    texts, figs = [], []
    for L in (24, 48):
        j = config.LEADS.index(L)
        m = common(ctx, rows, names, j)
        fig, ax = plt.subplots(figsize=(5, 5))
        ax.plot([0, 1], [0, 1], "k--", lw=1, label="diagonal")
        for n in names:
            o = (ctx.y[m, j] >= thr).astype(float)
            rel = metrics.reliability(ctx.p[n][m, j, thr_idx].astype(float), o)
            ok = rel.n >= 10
            ax.plot(rel["prob. média"][ok], rel["freq. observada"][ok], "o-", label=n)
            if n in (mt.PERSISTENCE, mt.FOZ, mt.LEGACY, mt.LEGACY_FORECAST, ld.M1, ld.M2, ld.M1_ECMWF):
                t = rel.copy()
                t["prob. média"] = t["prob. média"].round(3)
                t["freq. observada"] = t["freq. observada"].round(3)
                texts.append(f"**{n}, {L} h, P(H >= {thr:.0f}):**\n\n" + md_table(t))
        ax.set_xlabel(f"P(H >= {thr:.0f} cm) prevista")
        ax.set_ylabel("frequência observada")
        ax.set_title(f"Confiabilidade {L} h, scorecard {tag} (bins com n >= 10)")
        ax.legend(fontsize=7)
        path = FIG_DIR / f"confiabilidade_{tag}_{int(thr)}_{L}h.png"
        fig.tight_layout()
        fig.savefig(path, dpi=110)
        plt.close(fig)
        figs.append(path)
    return texts, figs


def cost_table(ctx, rows, names):
    out = []
    for L in (24, 48):
        j = config.LEADS.index(L)
        m = common(ctx, rows, names, j) & band_mask(ctx, names, j)
        o = (ctx.y[m, j] >= config.SHUTDOWN_CM).astype(float)
        for n in names:
            for cut in (0.3, 0.5, 0.7):
                c = metrics.decision_cost(ctx.p[n][m, j, 0].astype(float), o, cut, config.COST_MISSED_TRIP, config.COST_NEEDLESS_DELAY)
                out.append({"antecedência": f"{L} h", "método": n, "corte P(>=800)": cut, **c})
    return pd.DataFrame(out)


def load_events(thr: float) -> pd.DataFrame:
    ev = pd.read_csv(EVENTS_CSV, parse_dates=["inicio_utc", "fim_utc", "hora_pico_utc"])
    return ev[ev.limiar_cm == thr].reset_index(drop=True)


def event_fold(ctx, t: pd.Timestamp) -> str | None:
    for f in ctx.folds:
        for a, b in f.pieces:
            if a <= t < b:
                return f.name
    return None


def peak_table(ctx, names, start, thr=800.0):
    ev = load_events(thr)
    rows = []
    idx = ctx.base.index
    for e in ev.itertuples():
        fold = event_fold(ctx, e.hora_pico_utc)
        if fold is None or e.hora_pico_utc < start:
            continue
        rec = {"evento (pico UTC)": f"{e.hora_pico_utc:%Y-%m-%d %H}h", "fold": fold, "pico obs (cm)": e.pico_cm}
        for L in (24, 48):
            j = config.LEADS.index(L)
            valid = idx + pd.Timedelta(hours=L)
            win = (valid >= e.inicio_utc - pd.Timedelta(hours=24)) & (valid <= e.fim_utc + pd.Timedelta(hours=24))
            for n in names:
                fc = ctx.point[n][:, j]
                m = win & np.isfinite(fc)
                if not m.any():
                    continue
                k = np.flatnonzero(m)[np.argmax(fc[m])]
                rec[f"{n} {L} h: altura (cm)"] = round(float(fc[k]))
                rec[f"{n} {L} h: hora"] = f"{valid[k]:%Y-%m-%d %H}h"
                rec[f"{n} {L} h: erro pico"] = round(float(fc[k] - e.pico_cm))
                rec[f"{n} {L} h: atraso (h)"] = round(float((valid[k] - e.hora_pico_utc) / pd.Timedelta(hours=1)))
        rows.append(rec)
    return pd.DataFrame(rows)


def peak_summary(table: pd.DataFrame, names) -> pd.DataFrame:
    out = []
    for n in names:
        r = {"método": n}
        for L in (24, 48):
            col_e, col_t = f"{n} {L} h: erro pico", f"{n} {L} h: atraso (h)"
            if col_e in table:
                r[f"|erro pico| médio {L} h (cm)"] = _fmt(table[col_e].abs().mean())
                r[f"erro pico médio {L} h (cm)"] = _fmt(table[col_e].mean())
                r[f"atraso médio {L} h (h)"] = _fmt(table[col_t].mean(), 1)
        out.append(r)
    return pd.DataFrame(out)


def warning_table(ctx, names, start, thr_idx=0):
    thr = config.THRESHOLDS[thr_idx]
    ev = load_events(thr)
    idx = ctx.base.index
    hours = ((idx - idx[0]) / pd.Timedelta(hours=1)).to_numpy()
    out = []
    for e in ev.itertuples():
        fold = event_fold(ctx, e.inicio_utc)
        if fold is None or e.inicio_utc < start:
            continue
        rec = {"cruzamento (UTC)": f"{e.inicio_utc:%Y-%m-%d %H}h", "fold": fold}
        limit = (e.inicio_utc + pd.Timedelta(hours=12) - idx[0]) / pd.Timedelta(hours=1)
        valid_ok = (hours[:, None] + np.asarray(config.LEADS)[None, :]) <= limit
        for n in names:
            p = ctx.p[n][:, :, thr_idx]
            has = np.isfinite(p).any(axis=1)
            warn = np.where(has, ((p >= 0.5) & valid_ok).any(axis=1), np.nan)
            rec[n] = metrics.warning_lead(idx, warn, e.inicio_utc)
        out.append(rec)
    return pd.DataFrame(out)


def fold_table(ctx, names):
    ev800, ev720 = load_events(800.0), load_events(720.0)
    lost = missed_peak_days()
    rows = []
    j24 = config.LEADS.index(24)
    for f in ctx.folds:
        in_fold = lambda ts: any(a <= ts < b for a, b in f.pieces)  # noqa: E731
        m = ctx.labels == f.name
        r = {"fold": f.name, "período": " + ".join(f"{a:%Y-%m-%d}..{b:%Y-%m-%d}" for a, b in f.pieces),
             "emissões pontuáveis": int(m.sum()),
             "eventos >= 800 (telemetria)": int(sum(in_fold(t) for t in ev800.hora_pico_utc)),
             "eventos >= 720 (telemetria)": int(sum(in_fold(t) for t in ev720.hora_pico_utc)),
             "eventos >= 800 só na cota diária": int(sum(in_fold(pd.Timestamp(d).tz_localize("UTC")) for d in lost))}
        mm = common(ctx, m, names, j24)
        for n in names:
            r[f"MAE 24 h {n}"] = _fmt(metrics.deterministic(ctx.point[n][mm, j24], ctx.y[mm, j24])["MAE"])
        rows.append(r)
    return pd.DataFrame(rows)


def hidroweb_events() -> pd.DataFrame:
    """Dias com cota diária HidroWeb >= 800 (consistida até 2023-12, bruta depois) e o que a telemetria viu."""
    from src.ingest.ana_hidroserie import daily

    d = daily("74720000", "1").sort_values("NivelConsistencia").drop_duplicates("data", keep="last").set_index("data").valor
    pm = data.ana_observed("74720000")
    local = pm.copy()
    local.index = local.index.tz_convert(None) - pd.Timedelta(hours=3)
    g = local.groupby(local.index.normalize())
    tele_max, tele_n = g.max(), g.count()
    hi = d[d >= 800]
    out = pd.DataFrame({"dia": hi.index, "cota diária (cm)": hi.to_numpy()})
    out["horas com telemetria"] = out.dia.map(tele_n).fillna(0).astype(int)
    out["máx. telemetria (cm)"] = out.dia.map(tele_max)
    out["perdido"] = out["máx. telemetria (cm)"].fillna(0) < 800
    return out


def _missed_groups():
    d = hidroweb_events()
    lost = d[d.perdido].copy()
    lost["grupo"] = (lost.dia.diff() > pd.Timedelta(days=1)).cumsum()
    return lost.groupby("grupo")


def missed_peak_days() -> list:
    """Dia do pico de cada evento >= 800 cm que só a cota diária registrou."""
    return [g.loc[g["cota diária (cm)"].idxmax(), "dia"] for _, g in _missed_groups()]


def missed_peaks_table() -> pd.DataFrame:
    rows = []
    for _, g in _missed_groups():
        k = g["cota diária (cm)"].idxmax()
        rows.append({"dias": f"{g.dia.min():%Y-%m-%d}..{g.dia.max():%Y-%m-%d}", "dias >= 800": len(g),
                     "pico diário (cm)": g.loc[k, "cota diária (cm)"], "horas com telemetria no dia do pico": g.loc[k, "horas com telemetria"],
                     "máx. telemetria no dia do pico (cm)": _fmt(g.loc[k, "máx. telemetria (cm)"])})
    return pd.DataFrame(rows)


def scorecard_section(ctx, tag, title, start, names, intro):
    rows = rows_mask(ctx, start)
    band = lambda j: band_mask(ctx, names, j)  # noqa: E731
    dh = ctx.y - ctx.base.h0.to_numpy()[:, None]
    rising = lambda j: dh[:, j] > 5  # noqa: E731
    falling = lambda j: dh[:, j] < -5  # noqa: E731
    lines = [f"## Scorecard {tag}: {title}", "", *intro, ""]
    t_all = det_table(ctx, rows, names)
    t_band = det_table(ctx, rows, names, band)
    lines += ["### MAE (cm), todo o período (sem a cheia de mai/2024)", "", md_table(t_all), "",
              "### MAE (cm), faixa de decisão (obs, cota na emissão ou previsão de algum método entre 600 e 1000 cm)", "",
              md_table(t_band), "", "**Contra a persistência, na faixa de decisão:**", "", md_table(beats_persistence(t_band)), "",
              "### Viés (previsão − obs, cm), faixa de decisão", "", md_table(det_table(ctx, rows, names, band, "viés")), "",
              "### RMSE (cm), faixa de decisão", "", md_table(det_table(ctx, rows, names, band, "RMSE")), "",
              "### MAE (cm) em subida (obs sobe > 5 cm entre a emissão e o alvo)", "", md_table(det_table(ctx, rows, names, rising)), "",
              "### MAE (cm) em descida (obs desce > 5 cm)", "", md_table(det_table(ctx, rows, names, falling)), "",
              "### CRPS (cm), faixa de decisão", "",
              "Faixa empírica: previsão + quantis do erro medido nos outros folds (grupo: faixa da cota x tendência de 6 h).", "",
              md_table(prob_table(ctx, rows, names, band)), "",
              "### Cobertura P10-P90 / P5-P95 (%), faixa conhecida na emissão (critério de aceite; alvo 75-85 / 85-95)", "",
              "Emissões com a cota publicada ou a mediana do próprio método em 600-1000 cm (decisão do usuário, 08/12/2026).", "",
              md_table(coverage_table(ctx, rows, names, known=True)), "",
              "Ao lado, na faixa de decisão do scorecard, que inclui as emissões que só a cota observada pôs na faixa:", "",
              md_table(coverage_table(ctx, rows, names, band)), "",
              "### Pinball por quantil em 24 h (cm), todo o período", "", md_table(pinball_table(ctx, rows, names)), ""]
    for k, thr in enumerate(config.THRESHOLDS):
        lines += [f"### Decisão P(H >= {thr:.0f} cm), todo o período", "",
                  "BSS x persistência: a referência é 1 se a cota publicada na emissão já está acima do limiar, 0 se não.",
                  "POD/FAR com aviso quando P >= 0,5.", "", md_table(brier_table(ctx, rows, names, k)), ""]
    texts, figs = reliability_tables(ctx, rows, names, tag)
    lines += ["### Diagramas de confiabilidade, P(H >= 800 cm)", ""]
    lines += [f"![{p.stem}](figuras/{p.name})" for p in figs] + [""]
    lines += [t + "\n" for t in texts]
    w800 = warning_table(ctx, names, start, 0)
    lines += ["### Antecedência do primeiro aviso de cruzamento de 800 cm (h)", "",
              "Aviso: P(H >= 800) >= 0,5 para alguma antecedência com hora válida até 12 h depois do cruzamento;",
              "conta a sequência de avisos que chega ao cruzamento (0 = sem aviso antes do cruzamento).", "",
              md_table(w800) if not w800.empty else "(sem eventos)", ""]
    if not w800.empty:
        mean = {"cruzamento (UTC)": "média", "fold": ""} | {n: _fmt(w800[n].mean(), 1) for n in names}
        lines += [md_table(pd.DataFrame([mean])), ""]
    pk = peak_table(ctx, names, start)
    lines += ["### Pico por evento >= 800 cm (previsão pontual, maior valor previsto com hora válida no evento ± 24 h)", "",
              "A persistência acerta o valor do pico por construção (repete a cota), mas com atraso igual à antecedência mais a idade da leitura.", "",
              md_table(peak_summary(pk, names)) if not pk.empty else "(sem eventos)", ""]
    if not pk.empty:
        cols = ["evento (pico UTC)", "fold", "pico obs (cm)"] + [f"{n} 24 h: erro pico" for n in names if f"{n} 24 h: erro pico" in pk]
        per_event = pk[cols].rename(columns={f"{n} 24 h: erro pico": n for n in names})
        lines += ["Erro do pico em 24 h, evento a evento (cm):", "", md_table(per_event), ""]
    lines += ["### Custo da decisão (faixa de decisão, limiar 800 cm)", "",
              f"Pesos: viagem perdida = {config.COST_MISSED_TRIP:g}, adiada à toa = {config.COST_NEEDLESS_DELAY:g} "
              "(`src/backtest/config.py`).", "", md_table(cost_table(ctx, rows, names)), ""]
    may_rows = rows_mask(ctx, start, only_may=True)
    if may_rows.any():
        lines += ["### Cheia de mai/2024 (fold próprio, relatado à parte): MAE (cm)", "", md_table(det_table(ctx, may_rows, names)), ""]
    return lines, pk


def regular_folds(ctx, start) -> list[str]:
    since = np.asarray(ctx.base.index >= start)
    return [f.name for f in ctx.folds if f.name != MAY and ((ctx.labels == f.name) & since).any()]


def fold_values(ctx, names, j, fn, start, band=True, per_method=None) -> tuple[dict, dict]:
    """Valor de ``fn(método, máscara, j)`` por fold regular, no agregado (sem mai/2024) e na cheia de mai/2024.

    ``per_method(método, j)`` restringe as linhas de cada método; o n devolvido é então o do primeiro método.
    """
    base_rows = rows_mask(ctx, start)
    groups = [(f, base_rows & (ctx.labels == f)) for f in regular_folds(ctx, start)]
    groups += [("agregado", base_rows), ("cheia mai/2024", rows_mask(ctx, start, only_may=True))]
    res, n_rows = {n: {} for n in names}, {}
    for g, rows in groups:
        m = common(ctx, rows, names, j)
        if band:
            m &= band_mask(ctx, names, j)
        for k, n in enumerate(names):
            mm = m if per_method is None else m & per_method(n, j)
            if k == 0:
                n_rows[g] = int(mm.sum())
            res[n][g] = fn(n, mm, j) if mm.any() else np.nan
    return res, n_rows


def _mae(ctx):
    return lambda n, m, j: metrics.deterministic(ctx.point[n][m, j], ctx.y[m, j])["MAE"]


def _side(ctx):
    thr = config.SHUTDOWN_CM
    return lambda n, m, j: 100.0 * float(np.mean((ctx.point[n][m, j] >= thr) == (ctx.y[m, j] >= thr)))


def _brier(ctx):
    return lambda n, m, j: metrics.brier(ctx.p[n][m, j, 0].astype(float), (ctx.y[m, j] >= config.SHUTDOWN_CM).astype(float))


def _coverage(ctx, raw=False):
    """Cobertura P10-P90; ``raw`` usa os quantis do modelo antes do conformal."""
    def fn(n, m, j):
        if raw:
            if n not in ctx.models:
                return np.nan
            q = ctx.models[n]["qraw"][m, j]
            lo, hi = q[:, ld.QUANTILES.index(0.10)], q[:, ld.QUANTILES.index(0.90)]
        else:
            lo, hi = ctx.q[n][m, j, qi(0.10)], ctx.q[n][m, j, qi(0.90)]
        return 100.0 * metrics.coverage(lo, hi, ctx.y[m, j])
    return fn


def usable(n_rows: dict) -> list[str]:
    return [g for g, k in n_rows.items() if g not in ("agregado", "cheia mai/2024") and k >= MIN_FOLD_PAIRS]


def fold_table_of(res, n_rows, names, worst="max", nd=0, unit="") -> pd.DataFrame:
    """Uma coluna por fold; o pior fold só entre os que têm pelo menos ``MIN_FOLD_PAIRS`` pares."""
    out = []
    folds_ = usable(n_rows)
    for n in names:
        r = {"método": n}
        for g in n_rows:
            r[g] = _fmt(res[n][g], nd)
        vals = {f: res[n][f] for f in folds_ if np.isfinite(res[n][f])}
        if vals:
            f = (max if worst == "max" else min)(vals, key=vals.get)
            r["pior fold"] = f"{f} ({vals[f]:.{nd}f}{unit})"
        out.append(r)
    out.append({"método": "n (pares)", **{g: n_rows[g] for g in n_rows}, "pior fold": ""})
    return pd.DataFrame(out)


def ladder_verdict(ctx, start) -> tuple[pd.DataFrame, dict]:
    rows, enter = [], {ld.M1: [], ld.M2: [], "M2>M1": []}
    for j, L in enumerate(config.LEADS):
        res, n_rows = fold_values(ctx, LADDER, j, _mae(ctx), start)
        folds_ = usable(n_rows)
        foz = res[mt.FOZ]
        r = {"antecedência": f"{L} h", f"MAE {mt.FOZ}": _fmt(foz["agregado"])}
        for n in (ld.M1, ld.M2):
            wins = sum(res[n][f] < foz[f] for f in folds_)
            ok = res[n]["agregado"] < foz["agregado"] and wins >= min(MIN_FOLD_WINS, len(folds_))
            enter[n].append(ok)
            r[f"MAE {n}"] = _fmt(res[n]["agregado"])
            r[f"{n} vence a Foz (folds)"] = f"{'sim' if ok else 'não'} ({wins}/{len(folds_)})"
        gains = sum((res[ld.M1][f] - res[ld.M2][f]) / res[ld.M1][f] >= M2_MARGIN for f in folds_)
        if L >= 12:
            enter["M2>M1"].append(gains >= int(np.ceil(M2_FOLD_SHARE * len(folds_))))
        r[f"folds com M2 >= {M2_MARGIN:.0%} melhor que M1"] = f"{gains}/{len(folds_)}"
        rows.append(r)
    return pd.DataFrame(rows), enter


def rain_verdict(ctx_b) -> tuple[pd.DataFrame, list[int]]:
    """Chuva prevista no M1, período (b): entra na antecedência em que fica RAIN_MARGIN abaixo do M1 no agregado e em todos os folds válidos."""
    names = [mt.FOZ, ld.M1, ld.M1_ECMWF, ld.M1_TETO]
    rows, gain_leads = [], []
    for j, L in enumerate(config.LEADS):
        res, n_rows = fold_values(ctx_b, names, j, _mae(ctx_b), config.FORECAST_RAIN_START)
        folds_ = usable(n_rows)
        gain = {f: 1 - res[ld.M1_ECMWF][f] / res[ld.M1][f] for f in folds_ + ["agregado"]}
        wins = sum(gain[f] >= RAIN_MARGIN for f in folds_)
        ok = bool(folds_) and gain["agregado"] >= RAIN_MARGIN and wins == len(folds_)
        if ok:
            gain_leads.append(L)
        rows.append({"antecedência": f"{L} h", **{n: _fmt(res[n]["agregado"]) for n in names},
                     "ganho da chuva prevista no agregado": f"{gain['agregado']:+.1%}",
                     f"folds com ganho >= {RAIN_MARGIN:.0%}": f"{wins}/{len(folds_)}",
                     "entra": "sim" if ok else "não", "n (pares)": n_rows["agregado"]})
    return pd.DataFrame(rows), gain_leads


def coverage_split(ctx, names, start) -> pd.DataFrame:
    """Cobertura P10-P90 na faixa do scorecard e na faixa conhecida na emissão (cota publicada ou mediana do método em 600-1000)."""
    rows = rows_mask(ctx, start)
    out = []
    for n in names:
        for tag in ("faixa conhecida na emissão", "faixa do scorecard", "n só pela observação"):
            r = {"método": n, "recorte": tag}
            for j, L in enumerate(config.LEADS):
                m = common(ctx, rows, [n], j)
                band = m & band_mask(ctx, names, j)
                known = m & known_mask(ctx, n, j)
                if tag == "n só pela observação":
                    r[f"{L} h"] = int((band & ~known).sum())
                    continue
                sel = band if tag == "faixa do scorecard" else known
                r[f"{L} h"] = _fmt(100 * metrics.coverage(ctx.q[n][sel, j, qi(0.10)], ctx.q[n][sel, j, qi(0.90)], ctx.y[sel, j]))
            out.append(r)
    return pd.DataFrame(out)


SURPRISE_BELOW_CM = 600.0
SURPRISE_LEADS = (24, 36, 48, 60, 72)


def surprise_masks(ctx, names, start) -> dict[int, np.ndarray]:
    """Emissões com cota publicada abaixo de 600 cm em que o rio estava >= 800 cm L horas depois (inclui mai/2024)."""
    rows = rows_mask(ctx, start, include_may=True)
    low = ctx.base.h0.to_numpy() < SURPRISE_BELOW_CM
    return {j: common(ctx, rows, names, j) & low & (ctx.y[:, j] >= config.SHUTDOWN_CM) for j in range(len(config.LEADS))}


def _event_of(times: pd.DatetimeIndex, ev: pd.DataFrame) -> np.ndarray:
    """Índice do evento >= 800 cm que contém cada hora (-1 se nenhum)."""
    ev = ev.sort_values("inicio_utc")
    i = pd.DatetimeIndex(ev.inicio_utc).searchsorted(times, side="right") - 1
    ic = np.clip(i, 0, None)
    ok = (i >= 0) & np.asarray(times <= pd.DatetimeIndex(ev.fim_utc)[ic])
    return np.where(ok, ev.index.to_numpy()[ic], -1)


def surprise_tables(ctx, names, start, focus) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Quantas subidas inesperadas houve e que P(H >= 800) cada método deu: por antecedência e, para ``focus``, por evento."""
    k = config.THRESHOLDS.index(config.SHUTDOWN_CM)
    ev = load_events(config.SHUTDOWN_CM)
    masks = surprise_masks(ctx, names, start)
    per_lead, per_event = [], {}
    for L in SURPRISE_LEADS:
        j = config.LEADS.index(L)
        m = masks[j]
        ids = _event_of(ctx.base.index[m] + pd.Timedelta(hours=L), ev)
        r = {"antecedência": f"{L} h", "emissões": int(m.sum()), "eventos": len(set(ids) - {-1})}
        for n in names:
            p = ctx.p[n][m, j, k].astype(float)
            r[f"{n}: P mediana"] = _fmt(np.median(p), 2) if len(p) else ""
            r[f"{n}: P >= 0,5"] = f"{np.mean(p >= 0.5):.0%}" if len(p) else ""
        per_lead.append(r)
        p = ctx.p[focus][m, j, k].astype(float)
        for e in set(ids) - {-1}:
            sel = ids == e
            per_event.setdefault(e, {})[f"{L} h"] = f"{int(sel.sum())}: {np.median(p[sel]):.2f} / {p[sel].max():.2f}"
    rows = []
    for e in sorted(per_event, key=lambda e: ev.loc[e, "hora_pico_utc"]):
        pk = ev.loc[e, "hora_pico_utc"]
        rows.append({"evento (pico UTC)": f"{pk:%Y-%m-%d %H}h", "fold": event_fold(ctx, pk), "pico obs (cm)": ev.loc[e, "pico_cm"],
                     **{f"{L} h": per_event[e].get(f"{L} h", "") for L in SURPRISE_LEADS}})
    return pd.DataFrame(per_lead), pd.DataFrame(rows)


def peak_fold_summary(pk: pd.DataFrame, names, L) -> pd.DataFrame:
    out = []
    groups = [(f, pk[pk.fold == f]) for f in pk.fold.unique() if f != MAY] + [("agregado", pk[pk.fold != MAY]),
                                                                             ("cheia mai/2024", pk[pk.fold == MAY])]
    for n in names:
        ce, ct = f"{n} {L} h: erro pico", f"{n} {L} h: atraso (h)"
        if ce not in pk:
            continue
        r = {"método": n}
        for g, sub in groups:
            r[g] = f"{sub[ce].abs().mean():.0f} cm / {sub[ct].abs().mean():.0f} h" if len(sub) and sub[ce].notna().any() else ""
        reg = pk[pk.fold != MAY]
        k = reg[ce].abs().idxmax()
        r["pior evento"] = f"{reg.loc[k, 'evento (pico UTC)']}: {reg.loc[k, ce]:+.0f} cm, {reg.loc[k, ct]:+.0f} h"
        out.append(r)
    return pd.DataFrame(out)


def fase4_section(ctx, ctx_b, start) -> list[str]:
    folds_ = regular_folds(ctx, start)
    verdict, enter = ladder_verdict(ctx, start)
    m1_all = all(enter[ld.M1])
    m2_leads = sum(enter["M2>M1"])
    j24, j48 = config.LEADS.index(24), config.LEADS.index(48)
    brier = {n: [fold_values(ctx, LADDER, j, _brier(ctx), start, band=False)[0][n]["agregado"] for j in (j24, j48)] for n in LADDER}
    m2_brier_ok = all(b2 <= b1 for b1, b2 in zip(brier[ld.M1], brier[ld.M2]))
    m2_in = m2_leads >= 4 and m2_brier_ok and all(enter[ld.M2])
    chosen = ld.M2 if m2_in else (ld.M1 if m1_all else None)
    lost_m1 = [f"{L} h" for L, ok in zip(config.LEADS, enter[ld.M1]) if not ok]
    lines = [
        "## Fase 4: escada de modelos",
        "",
        "Gerado a partir de `data/processed/backtest/fase4/` (`python -m src.models.ladder`, treino fora da amostra por fold).",
        "Tudo nesta seção é o scorecard (a): sem chuva futura, faixa de decisão 600-1000 cm, agregado sem a cheia de mai/2024,",
        f"que aparece na última coluna. Folds regulares: {', '.join(folds_)}. O holdout não foi aberto.",
        "",
        "**Critérios, fixados antes dos resultados (revisão do Claude):**",
        f"- só contam folds com pelo menos {MIN_FOLD_PAIRS} pares na faixa (ano_2019 tem 4 e ano_2021 tem 0 até 36 h); o pior fold",
        "  também sai só deles;",
        f"- um degrau entra se o MAE na faixa for menor que o da propagação da Foz no agregado e em pelo menos {MIN_FOLD_WINS} folds",
        "  válidos, em cada antecedência (com 5 folds válidos, 4 de 5: mais duro que os 4 de 7 fixados antes de contar os pares);",
        f"- o M2 (LightGBM) só entra se, além disso, tiver MAE ao menos {M2_MARGIN:.0%} abaixo do M1 em {M2_FOLD_SHARE:.0%} dos folds válidos",
        "  (4 de 5), na maioria das antecedências >= 12 h (4 de 7), sem piorar o Brier de P(H >= 800) em 24 e 48 h;",
        "- com ~21 eventos, empate fica com o mais simples.",
        "",
        "### Veredito por antecedência (MAE na faixa, cm)",
        "",
        md_table(verdict),
        "",
        f"- **M1 contra a Foz:** {'vence em todas as antecedências' if m1_all else 'não vence em ' + ', '.join(lost_m1)}.",
        f"- **M2 contra o M1:** ganho de pelo menos {M2_MARGIN:.0%} em {M2_FOLD_SHARE:.0%} dos folds em {m2_leads} de 7 antecedências >= 12 h; "
        f"Brier 24/48 h M1 {brier[ld.M1][0]:.4f}/{brier[ld.M1][1]:.4f}, M2 {brier[ld.M2][0]:.4f}/{brier[ld.M2][1]:.4f}. "
        f"{'Entra.' if m2_in else 'Não entra: fica o M1, que é mais simples.' if m1_all else 'Não entra.'}",
        f"- **Modelo escolhido:** {chosen or 'nenhum degrau vence a Foz em todas as antecedências'}.",
        "",
    ]
    if ctx.rule_table is not None:
        adopted = ", ".join(f"{L} h ({m})" for L, m in ctx.rule.items()) or "nenhuma antecedência"
        lines += ["### Regra de cheia acima do que o treino cobre bem (`src/models/extreme.py`)", "",
                  f"Gatilho: defluência da Foz publicada ou cota publicada acima do P{ext.TRIGGER_Q * 100:.0f} das emissões de treino do fold.",
                  f"'mistura': a previsão do M1 anda {ext.WEIGHT:.0%} do caminho até a propagação da Foz; 'teto': o mesmo, só quando o M1",
                  f"está acima da Foz. Entra na antecedência em que o MAE nas emissões com gatilho (todos os folds, com mai/2024) cai pelo",
                  f"menos {ext.MIN_GAIN:.0%}, com ganho na maioria dos folds com >= {ext.MIN_PAIRS} emissões com gatilho, e o MAE na faixa dos",
                  f"folds regulares não piora mais que {ext.MAX_LOSS:.0%}. Critério fixado antes dos resultados.", "",
                  md_table(ctx.rule_table), "", f"- **'{M1_RULE}':** o M1 com a regra em {adopted}.", ""]
    for L in DECISION_LEADS:
        j = config.LEADS.index(L)
        res, n_rows = fold_values(ctx, LADDER, j, _mae(ctx), start)
        lines += [f"### MAE na faixa por fold, {L} h (cm)", "", md_table(fold_table_of(res, n_rows, LADDER)), ""]
    for L in (24, 48):
        j = config.LEADS.index(L)
        res, n_rows = fold_values(ctx, LADDER, j, _side(ctx), start)
        lines += [f"### Acerto do lado de 800 cm por fold, {L} h (%, previsão central, faixa de decisão)", "",
                  md_table(fold_table_of(res, n_rows, LADDER, worst="min")), ""]
        res, n_rows = fold_values(ctx, LADDER, j, _brier(ctx), start, band=False)
        lines += [f"### Brier de P(H >= 800) por fold, {L} h (todas as emissões do fold)", "",
                  md_table(fold_table_of(res, n_rows, LADDER, nd=4)), ""]
    pk = peak_table(ctx, LADDER, start)
    if not pk.empty:
        for L in (24, 48):
            lines += [f"### Erro do pico por fold, {L} h (|altura| / |hora| médios por evento >= 800 cm)", "",
                      "Pico previsto = maior previsão central com hora válida no evento ± 24 h; atraso positivo = pico previsto depois do observado.",
                      "", md_table(peak_fold_summary(pk, LADDER, L)), ""]
        cols = ["evento (pico UTC)", "fold", "pico obs (cm)"]
        per_event = pk[cols].copy()
        for n in LADDER:
            per_event[n] = [f"{e:+.0f} cm, {t:+.0f} h" if np.isfinite(e) else "" for e, t in
                            zip(pk.get(f"{n} 24 h: erro pico", np.nan), pk.get(f"{n} 24 h: atraso (h)", np.nan))]
        for n in LADDER:
            per_event[f"{n} altura"] = pk.get(f"{n} 24 h: altura (cm)")
            per_event[f"{n} hora"] = pk.get(f"{n} 24 h: hora")
        lines += [
            "Pico em 24 h, evento a evento. Altura e hora são o maior valor da previsão central na janela do evento ± 24 h, "
            "e a hora válida dessa previsão. O erro é altura prevista − pico observado; o atraso é positivo quando o pico previsto chega depois.",
            "", md_table(per_event), "",
        ]
    known = lambda n, j: known_mask(ctx, n, j)  # noqa: E731
    cov_rows = []
    for n in (ld.M1, ld.M2):
        for kind, fn in (("antes do conformal", _coverage(ctx, raw=True)), ("depois do conformal", _coverage(ctx))):
            r = {"método": n, "quantis": kind}
            for j, L in enumerate(config.LEADS):
                res, _ = fold_values(ctx, LADDER, j, fn, start, band=False, per_method=known)
                r[f"{L} h"] = _fmt(res[n]["agregado"])
            cov_rows.append(r)
    lines += ["### Cobertura P10-P90 na faixa conhecida na emissão, antes e depois do conformal (%, alvo 75-85)", "",
              "Critério de aceite (decisão do usuário, 08/12/2026): emissões com a cota publicada ou a mediana do próprio método em",
              "600-1000 cm. Conformal por quantil, antecedência e grupo (faixa de max(cota, P95 previsto) x tendência de 6 h),",
              "calibrado nas previsões dos pares aninhados (nenhuma linha do fold testado).", "", md_table(pd.DataFrame(cov_rows)), "",
              "**Ao lado, a faixa do scorecard.** Ela inclui as emissões em que só a cota observada caiu em 600-1000 cm. Esse recorte",
              "é escolhido pelo resultado: são as subidas que nada na emissão anunciava (tabela seguinte), e nenhuma previsão",
              "calibrada as cobre a 80%.", "",
              md_table(coverage_split(ctx, [mt.FOZ, ld.M1, ld.M2], start)), "",
              "Mesmo recorte no scorecard (b), com a chuva prevista:", "",
              md_table(coverage_split(ctx_b, [ld.M1, ld.M1_ECMWF], config.FORECAST_RAIN_START)), ""]
    for L in (24, 48):
        j = config.LEADS.index(L)
        names = [ld.M1, ld.M2, mt.FOZ]
        res, n_rows = fold_values(ctx, names, j, _coverage(ctx), start, band=False, per_method=known)
        lines += [f"Cobertura P10-P90 por fold na faixa conhecida na emissão, {L} h (%; n do M1):", "",
                  md_table(fold_table_of(res, n_rows, names, worst="min")), ""]
    sur_lead, sur_event = surprise_tables(ctx, [mt.FOZ, ld.M1, ld.M2], start, ld.M1)
    sur_lead_b, _ = surprise_tables(ctx_b, [ld.M1, ld.M1_ECMWF], config.FORECAST_RAIN_START, ld.M1_ECMWF)
    lines += ["### Subidas inesperadas: cota abaixo de 600 cm na emissão e rio >= 800 cm depois", "",
              f"Emissões com a cota publicada abaixo de {SURPRISE_BELOW_CM:.0f} cm em que o rio estava em 800 cm ou mais L horas depois,",
              "e a P(H >= 800) que cada método deu nelas. Inclui a cheia de mai/2024. 'Eventos' conta os eventos >= 800 cm distintos.", "",
              md_table(sur_lead), "",
              f"Por evento, {ld.M1}: emissões: P mediana / P máxima.", "",
              md_table(sur_event) if not sur_event.empty else "(nenhuma)", "",
              "Scorecard (b), com a chuva prevista (2024-02 até o holdout):", "", md_table(sur_lead_b), ""]
    rows = rows_mask(ctx, start)
    res_tab = det_table(ctx, rows, RESERVES, lambda j: band_mask(ctx, RESERVES, j))
    lines += ["### Modelos de reserva (tarefa 5): MAE na faixa (cm), agregado", "",
              "Cada reserva roda em todas as emissões como se a fonte tivesse caído. O M1 já usa as reservas sem Alto Uruguai e",
              "sem Itapiranga quando a leitura falta no histórico.", "", md_table(res_tab), ""]
    cov_res = coverage_table(ctx, rows, RESERVES, lambda j: band_mask(ctx, RESERVES, j))
    lines += ["Cobertura P10-P90 / P5-P95 das reservas (%):", "", md_table(cov_res), ""]
    if ctx.iso_table is not None:
        lines += ["### Calibração isotônica de P(H >= 800) (candidata)", "",
                  "Ajustada nas previsões dos pares aninhados já com o conformal; adotada só se o Brier melhorar em 24 e 48 h no agregado",
                  f"e na maioria dos folds com evento. '{ld.M1_ECMWF}' é julgado no período (b).", "", md_table(ctx.iso_table), ""]
    rain_names = [mt.FOZ, ld.M1, ld.M1_ECMWF, ld.M1_TETO]
    b_start = config.FORECAST_RAIN_START
    rain_tab, rain_leads = rain_verdict(ctx_b)
    lines += ["### Chuva no M1, scorecard (b) (2024-02 até o holdout): MAE na faixa (cm), agregado", "",
              f"'{ld.M1_TETO}' usa o ERA5 observado como se fosse previsão: é o teto, não é previsão. A chuva prevista entra numa",
              f"antecedência se tiver MAE ao menos {RAIN_MARGIN:.0%} abaixo do M1 no agregado e em todos os folds válidos do período (b):",
              "é mais uma fonte que pode cair ao vivo, e empate fica com o mais simples (mesma folga pedida ao M2).", "",
              md_table(rain_tab), "",
              f"- **Chuva prevista ECMWF no M1:** entra em {', '.join(f'{L} h' for L in rain_leads) or 'nenhuma antecedência'}."
              + (" Nas outras fica o M1 sem chuva, que é também a reserva quando a previsão ECMWF não chega." if rain_leads else ""), ""]
    for L in (24, 48, 72):
        j = config.LEADS.index(L)
        res, n_rows = fold_values(ctx_b, rain_names, j, _mae(ctx_b), b_start)
        lines += [f"Chuva no M1 por fold, {L} h (cm):", "", md_table(fold_table_of(res, n_rows, rain_names)), ""]
    cfg = ld.m2_configs()
    if not cfg.empty:
        share = cfg.groupby("antecedência").config.apply(lambda s: f"{(s == 0).sum()}/{len(s)}")
        lines += ["### Configuração do M2 escolhida nos pares aninhados", "",
                  "Folds em que a escolha foi a monotônica (7 folhas); no resto, a quantílica nativa sem restrição (31 folhas).", "",
                  md_table(pd.DataFrame({"antecedência": [f"{L} h" for L in share.index], "monotônica": share.to_numpy()})), ""]
    lines += ["### Degraus não executados", "",
              "- **Ensemble meteorológico (degrau 3):** o ensemble ECMWF só é arquivado desde 12/2026 e não existe no histórico. Sem",
              "  backtest, não entra (princípio 1). O scorecard (b) mede a previsão determinística ECMWF como substituta.",
              "- **LSTM e redes (degrau 6):** só se o M2 estagnar e houver dados. Com ~21 eventos, não há dados para isso.", ""]
    return lines


def run() -> str:
    ctx = build_context()
    sanity_now = sanity.persistence_mae()
    sanity_delay = sanity.persistence_mae(delay_h=config.DELAY_H["ana"])
    now = datetime.now(timezone.utc)
    start_a = ctx.base.index[0]
    folds_t = fold_table(ctx, [mt.PERSISTENCE, mt.TREND, mt.FOZ, mt.LEGACY, ld.M1, ld.M2])
    ctx_b = fit_uncertainty(ctx, config.FORECAST_RAIN_START)
    lines = [
        "# Scorecard (Fase 2: o juiz; Fase 4: modelos)",
        "",
        f"Gerado em {now:%Y-%m-%d %H:%M} UTC por `python -m src.backtest.scorecard`. Horas em UTC.",
        "",
        "## Desenho",
        "",
        f"- Emissões de hora em hora de {start_a:%Y-%m-%d} até o holdout ({config.HOLDOUT_START:%Y-%m-%d}, intocado até o fim da Fase 4).",
        f"- Antecedências: {', '.join(str(L) for L in config.LEADS)} h.",
        f"- Disponibilidade: ANA com {config.DELAY_H['ana']} h e ONS com {config.DELAY_H['ons']} h de atraso de publicação "
        "(log ao vivo: 22-67 min e 37-97 min em 2 medições). A emissão só existe se a última leitura de Porto Mauá publicada tem até "
        f"{config.MAX_AGE_H} h (regra de 'dados atrasados' do produto).",
        "- Alvo: só horas observadas de Porto Mauá (horas interpoladas, travadas ou com oscilação ficam fora). A cota diária do HidroWeb serve só",
        "  para conferir picos que a telemetria perdeu.",
        f"- Folds: ano hidrológico começando em 1º de março, deixa-um-ano-de-fora, carência de {config.EMBARGO_H} h; a cheia de mai/2024 é um fold",
        "  próprio, fora das tabelas principais e relatada à parte. Tudo o que aprende (Foz, faixas, modelos) aprende só nos outros folds.",
        "- Métodos: persistência; tendência das últimas 6 h amortecida (meia-vida 12 h); propagação da Foz (ΔH = β·ΔQ da defluência defasada, β por",
        "  antecedência e faixa de cota); legado congelado (`legacy/`, sem chuva, como em produção); legado com chuva perfeita (teto: ERA5 observado);",
        "  legado com chuva prevista real (Previous Runs ECMWF IFS 0,25, só o previous_dayN já publicado na emissão, latência de 12 h).",
        f"- Fase 4 (`src/models/ladder.py`), alvo ΔH por antecedência: '{ld.M1}' (linear por quantis, em cascata conforme a leitura de",
        f"  Alto Uruguai e Itapiranga existe); '{ld.M2}' (quantílico, grade monotônica/nativa escolhida nos pares aninhados);",
        f"  '{ld.M1_ECMWF}' (M1 com a chuva prevista publicada); '{ld.M1_TETO}' (M1 com o ERA5 observado: teto, não é previsão).",
        "- Faixa P10-P90 e P(H >= limiar): nos baselines, erro empírico nos folds de treino (`src/backtest/uncertainty.py`); nos modelos da",
        "  Fase 4, quantis do próprio modelo com calibração conformal nos pares aninhados. Não há previsão",
        "  oficial do SGB para Porto Mauá (Fase 1), por isso esse baseline não aparece.",
        "- O ensemble arquivado ao vivo só existe desde 12/2026 e não entra no backtest.",
        "",
        "## Prova de sanidade (janelas da auditoria, emissão a cada 3 h, persistência em 12 h)",
        "",
        "Sem atraso de publicação, como na auditoria (alinhamento de tempo):",
        "",
        md_table(sanity_now),
        "",
        f"Com o atraso de {config.DELAY_H['ana']} h da ANA (o que o produto teria ao vivo):",
        "",
        md_table(sanity_delay),
        "",
        "set/2026 e out-nov/2026 estão no holdout; só a persistência, que não aprende nada, é calculada ali.",
        "",
        "## Folds e eventos",
        "",
        "Eventos contados pela hora do pico. 'Só na cota diária' = eventos (dias seguidos) com cota diária HidroWeb >= 800 cm em que",
        "nenhuma hora observada da telemetria chega a 800 cm.",
        "",
        md_table(folds_t),
        "",
        "### Picos >= 800 cm que a telemetria perdeu (cota diária HidroWeb)",
        "",
        md_table(missed_peaks_table()),
        "",
    ]
    lines += fase4_section(ctx, ctx_b, start_a)
    intro_a = ["Período inteiro com telemetria de Porto Mauá, sem chuva futura; o legado com chuva perfeita é o teto (ERA5 observado",
               "usado como previsão, não é previsão). Mesmas emissões para todos os métodos em cada antecedência."]
    sec_a, _ = scorecard_section(ctx, "a", "2018-12 até o holdout, sem chuva futura e com chuva perfeita (teto)", start_a, SCORECARD_A, intro_a)
    intro_b = [f"De {config.FORECAST_RAIN_START:%Y-%m-%d} (primeiro previous_day3 do ECMWF) até o holdout. A linha "
               f"'{mt.LEGACY_FORECAST}' usa a chuva que estava publicada na emissão. **Só este scorecard decide se a chuva prevista ajuda:**",
               f"compare '{mt.LEGACY_FORECAST}' com '{mt.LEGACY}', e '{ld.M1_ECMWF}' com '{ld.M1}'.",
               "Para a comparação ser justa, as faixas e probabilidades de todos os métodos deste scorecard aprendem só com emissões "
               f"de {config.FORECAST_RAIN_START:%Y-%m-%d} em diante (fora do fold testado), onde existe chuva prevista."]
    sec_b, _ = scorecard_section(ctx_b, "b", "2024-02 até o holdout, com a chuva prevista real", config.FORECAST_RAIN_START, SCORECARD_B, intro_b)
    lines += sec_a + sec_b
    text = "\n".join(lines)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(text, encoding="utf-8")
    return text


def main() -> int:
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args()
    run()
    print(f"gravado {REPORT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
