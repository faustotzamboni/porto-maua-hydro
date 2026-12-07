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
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from src.backtest import config, data, emissions, folds as fl, methods as mt, metrics, sanity, uncertainty
from src.report import md_table

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "reports" / "scorecard.md"
FIG_DIR = ROOT / "reports" / "figuras"
EVENTS_CSV = ROOT / "data" / "processed" / "eventos_porto_maua.csv"
MAY = "cheia_2024_05"
ALL_Q = tuple(sorted(set(config.QUANTILES) | {round((k - 0.5) / 20, 3) for k in range(1, 21)}))
CRPS_TAUS = np.array([round((k - 0.5) / 20, 3) for k in range(1, 21)])
KEY_LEADS = (12, 24, 48, 72)
SCORECARD_A = [mt.PERSISTENCE, mt.TREND, mt.FOZ, mt.LEGACY, mt.LEGACY_PERFECT]
SCORECARD_B = [mt.PERSISTENCE, mt.TREND, mt.FOZ, mt.LEGACY, mt.LEGACY_FORECAST, mt.LEGACY_PERFECT]


@dataclass
class Context:
    base: pd.DataFrame
    folds: list
    labels: np.ndarray
    y: np.ndarray
    point: dict
    q: dict = field(default_factory=dict)
    p: dict = field(default_factory=dict)
    clim: dict = field(default_factory=dict)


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
    return fit_uncertainty(Context(base, folds, labels, y, point))


def fit_uncertainty(ctx: Context, train_start: pd.Timestamp | None = None) -> Context:
    """Faixas e probabilidades por fold; com ``train_start``, todos os métodos aprendem só com as mesmas emissões a partir dele."""
    base, folds, labels, y, point = ctx.base, ctx.folds, ctx.labels, ctx.y, ctx.point
    ctx = Context(base, folds, labels, y, point)
    gid = uncertainty.groups(base.h0.to_numpy(), base.tendencia.to_numpy())
    since = np.ones(len(base), bool) if train_start is None else np.asarray(base.index >= train_start)
    train_masks = {f.name: fl.train_mask(base.index, folds, f.name) & since for f in folds}
    for name, fc in point.items():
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


def coverage_table(ctx, rows, names, extra=None):
    out = []
    for n in names:
        r = {"método": n}
        for j, L in enumerate(config.LEADS):
            m = common(ctx, rows, names, j)
            if extra is not None:
                m &= extra(j)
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
            if n in (mt.PERSISTENCE, mt.LEGACY, mt.LEGACY_FORECAST):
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
              "### Cobertura P10-P90 / P5-P95 (%), faixa de decisão (alvo 75-85 / 85-95)", "", md_table(coverage_table(ctx, rows, names, band)), "",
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


def run() -> str:
    ctx = build_context()
    sanity_now = sanity.persistence_mae()
    sanity_delay = sanity.persistence_mae(delay_h=config.DELAY_H["ana"])
    now = datetime.now(timezone.utc)
    start_a = ctx.base.index[0]
    folds_t = fold_table(ctx, SCORECARD_A)
    lines = [
        "# Scorecard (Fase 2: o juiz)",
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
        "  próprio, fora das tabelas principais e relatada à parte. Só a propagação da Foz e as faixas de incerteza aprendem algo, e só nos outros folds.",
        "- Métodos: persistência; tendência das últimas 6 h amortecida (meia-vida 12 h); propagação da Foz (ΔH = β·ΔQ da defluência defasada, β por",
        "  antecedência e faixa de cota); legado congelado (`legacy/`, sem chuva, como em produção); legado com chuva perfeita (teto: ERA5 observado);",
        "  legado com chuva prevista real (Previous Runs ECMWF IFS 0,25, só o previous_dayN já publicado na emissão, latência de 12 h).",
        "- Faixa P10-P90 e P(H >= limiar): erro empírico de cada método nos folds de treino (`src/backtest/uncertainty.py`). Não há previsão",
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
    intro_a = ["Período inteiro com telemetria de Porto Mauá, sem chuva futura; o legado com chuva perfeita é o teto (ERA5 observado",
               "usado como previsão, não é previsão). Mesmas emissões para todos os métodos em cada antecedência."]
    sec_a, _ = scorecard_section(ctx, "a", "2018-12 até o holdout, sem chuva futura e com chuva perfeita (teto)", start_a, SCORECARD_A, intro_a)
    intro_b = [f"De {config.FORECAST_RAIN_START:%Y-%m-%d} (primeiro previous_day3 do ECMWF) até o holdout. A linha "
               f"'{mt.LEGACY_FORECAST}' usa a chuva que estava publicada na emissão. **Só este scorecard decide se a chuva prevista ajuda:**",
               f"compare '{mt.LEGACY_FORECAST}' com '{mt.LEGACY}'.",
               "Para a comparação ser justa, as faixas e probabilidades de todos os métodos deste scorecard aprendem só com emissões "
               f"de {config.FORECAST_RAIN_START:%Y-%m-%d} em diante (fora do fold testado), onde existe chuva prevista."]
    ctx_b = fit_uncertainty(ctx, config.FORECAST_RAIN_START)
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
