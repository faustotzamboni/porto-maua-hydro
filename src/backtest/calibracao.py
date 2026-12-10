"""Calibração das faixas do produto, só nos folds. O holdout não entra.

``python -m src.backtest.calibracao``

No holdout, a P10–P90 cobriu 70–74% em 36–72 h, e a confiabilidade de P(H ≥ 800) em 24 h deu
0,13 (``reports/holdout.md``). Aqui o holdout não é lido: só emissões com fold, até 2025-12-07.

Produto nos folds, como em ``src/product/train.py``: M1 de 1 a 36 h, em todas as emissões com
fold, e M1 + ECMWF em 48, 60 e 72 h, nas emissões desde 2024-02-06, com a calibração só delas.
As previsões vêm do fold externo e dos pares aninhados (``src/models/ladder.py``). A calibração
do fold k usa só as previsões dos pares (j, k) nas linhas de j ≠ k: nenhuma linha de k, e o
modelo não viu j.

Candidatas, fixadas antes dos números. Todas são conformal por quantil e por antecedência:
- ``atual``: grupo = faixa de max(cota, P95 cru) com cortes em 600 e 1000 cm, × tendência de 6 h;
- ``faixa_cota``: o mesmo, com cortes em 300, 450, 600, 800 e 1000 cm. Grupo com menos de 200
  linhas usa o da atual e, se ainda faltar, o geral;
- ``faixa_conhecida``: grupo próprio para a faixa conhecida na emissão (cota ou mediana crua em
  600–1000 cm), × tendência. Fora dela, o grupo da atual.

Aceite, pré-registrado antes de rodar. Agregado sem a cheia de mai/2024, faixa conhecida na
emissão (cota publicada ou mediana em 600–1000 cm), as 10 antecedências:
1. cobertura P10–P90 entre 77% e 83%;
2. CRPS na faixa de decisão no máximo 2% acima do CRPS da atual;
3. confiabilidade de P(H ≥ 800) em 24 e 48 h (média de |freq. observada − prob. média| nos bins
   com n ≥ 10, fora do 0,0–0,1, como no holdout) no máximo 0,02 acima da atual.
Entre as que passam, fica a de menor desvio máximo da cobertura em relação a 80%. No empate,
fica a mais simples, na ordem acima. Se nenhuma passar, nada muda no painel.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.backtest import config, emissions, folds as fl, methods, metrics
from src.backtest.scorecard import CRPS_TAUS, first_observation
from src.models import calibration, ladder

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data" / "processed" / "backtest" / f"calibracao{config.CACHE_TAG}"
REPORT = ROOT / "reports" / "calibracao.md"
NUMBERS = ROOT / "reports" / "calibracao_numeros.json"
QUANTILES = config.QUANTILES
ALL_Q = config.ALL_Q
RAIN_LEADS = (48, 60, 72)
MAY = "cheia_2024_05"
CANDIDATES = ("atual", "faixa_cota", "faixa_conhecida")
FINE_BANDS = (300.0, 450.0, 600.0, 800.0, 1000.0)
COVERAGE_OK = (77.0, 83.0)
CRPS_SLACK = 0.02
RELIABILITY_SLACK = 0.02
FINE_OFFSET = 100
KNOWN_OFFSET = 200


def group_layers(kind: str, h0: np.ndarray, q: np.ndarray, trend: np.ndarray) -> list[np.ndarray]:
    """Camadas de grupo, da mais grossa à mais fina. O geral fica implícito antes da primeira."""
    top = q[:, -1]
    coarse = calibration.groups(h0, top, trend)
    if kind == "atual":
        return [coarse]
    if kind == "faixa_cota":
        level = np.fmax(np.asarray(h0, float), np.asarray(top, float))
        fine = FINE_OFFSET + np.digitize(level, FINE_BANDS) * 3 + np.asarray(trend, int)
        return [coarse, fine]
    if kind == "faixa_conhecida":
        lo, hi = config.DECISION_BAND
        med = q[:, QUANTILES.index(0.5)]
        inside = ((h0 >= lo) & (h0 <= hi)) | ((med >= lo) & (med <= hi))
        known = np.where(inside, KNOWN_OFFSET + np.asarray(trend, int), -1)
        return [coarse, known]
    raise ValueError(kind)


def fit_layers(q_cal: np.ndarray, y_cal: np.ndarray, layers: list[np.ndarray]) -> list[dict]:
    tables = []
    for layer in layers:
        table = calibration.conformal_offsets(q_cal, y_cal, layer, QUANTILES)
        tables.append({g: s for g, s in table.items() if g is None or g >= 0})
    return tables


def apply_layers(q: np.ndarray, layers: list[np.ndarray], tables: list[dict]) -> np.ndarray:
    shifts = np.repeat(tables[0][None][None, :], len(q), axis=0)
    for layer, table in zip(layers, tables):
        for g, s in table.items():
            if g is not None:
                shifts[layer == g] = s
    return calibration.sort_quantiles(q + shifts)


def lead_path(lead: int) -> Path:
    return CACHE / f"lead_{lead:02d}.npz"


def predictions(base: pd.DataFrame, folds, dq: np.ndarray, n_jobs: int = -1, log=print) -> dict:
    """ΔH fora da amostra do produto: externa (n, 7) e aninhada por fold (k, n, 7). Grava por antecedência."""
    CACHE.mkdir(parents=True, exist_ok=True)
    out = {}
    key = base.index.asi8
    for prob in ladder.problems(base, folds, dq):
        path = lead_path(prob.L)
        if path.exists():
            with np.load(path) as z:
                if np.array_equal(z["index"], key) and list(z["names"]) == prob.names:
                    out[prob.L] = {"outer": z["outer"].astype(float), "nested": dict(zip(prob.names, z["nested"].astype(float)))}
                    log(f"  {prob.L:>2} h: já no cache")
                    continue
        n = len(prob.y)
        spec = ladder.SETS["ecmwf" if prob.L in RAIN_LEADS else "base"]
        avail = {k: np.isfinite(prob.frame[c].to_numpy(float)) for k, c in ladder.CASCADE.items()}
        jobs = []
        for (ha, hi), pname in ladder.PATTERNS.items():
            X = prob.frame[spec.columns(ha, hi)].to_numpy(float)
            ok = np.broadcast_to((avail["au"] if ha else True) & (avail["ita"] if hi else True), (n,)).copy()
            jobs += [((pname,) + k, args) for k, args in ladder.jobs_for(prob, "linear", X, ok)]
        done = ladder.run_jobs(jobs, n_jobs)
        per_pattern: dict = {}
        for k, val in done.items():
            per_pattern.setdefault(k[0], {})[k[1:]] = val
        outer = np.full((n, len(QUANTILES)), np.nan)
        nested = {k: np.full((n, len(QUANTILES)), np.nan) for k in prob.names}
        for (pa, pi), pname in ladder.PATTERNS.items():
            pick = (avail["au"] == pa) & (avail["ita"] == pi)
            o, nd = ladder.assemble(prob, per_pattern[pname], pick)
            outer = np.where(np.isnan(outer), o, outer)
            for k in prob.names:
                nested[k] = np.where(np.isnan(nested[k]), nd[k], nested[k])
        np.savez_compressed(path, index=key, names=np.array(prob.names), outer=outer.astype("float32"),
                            nested=np.stack([nested[k] for k in prob.names]).astype("float32"))
        out[prob.L] = {"outer": outer, "nested": nested}
        log(f"  {prob.L:>2} h: {len(jobs)} ajustes, gravado")
    return out


def calibrate(kind: str, h0, outer, nested, y_abs, trend, labels, names, cal_ok) -> np.ndarray:
    """Sete quantis em cota em cada linha com fold, calibrados só com os pares aninhados."""
    q7 = np.full(outer.shape, np.nan)
    for k in names:
        test = (labels == k) & np.isfinite(outer).all(axis=1)
        if not test.any():
            continue
        qc = calibration.sort_quantiles(h0[:, None] + nested[k])
        cal = cal_ok & np.isfinite(qc).all(axis=1) & np.isfinite(y_abs)
        if cal.sum() < calibration.MIN_GROUP_N:
            continue
        tables = fit_layers(qc[cal], y_abs[cal], group_layers(kind, h0[cal], qc[cal], trend[cal]))
        qt = calibration.sort_quantiles(h0[test, None] + outer[test])
        q7[test] = apply_layers(qt, group_layers(kind, h0[test], qt, trend[test]), tables)
    return q7


def reliability_gap(p: np.ndarray, o: np.ndarray) -> float:
    rel = metrics.reliability(p, o)
    rr = rel[(rel.n >= 10) & (rel["faixa"] != "0.0-0.1")]
    return float((rr["freq. observada"] - rr["prob. média"]).abs().mean()) if len(rr) else float("nan")


def score(q7: np.ndarray, y: np.ndarray, h0: np.ndarray, rows: np.ndarray, labels: np.ndarray) -> dict:
    lo, hi = config.DECISION_BAND
    med = q7[:, QUANTILES.index(0.5)]
    ok = rows & np.isfinite(y) & np.isfinite(q7).all(axis=1)
    known = ok & (((h0 >= lo) & (h0 <= hi)) | ((med >= lo) & (med <= hi)))
    band = ok & (((h0 >= lo) & (h0 <= hi)) | ((med >= lo) & (med <= hi)) | ((y >= lo) & (y <= hi)))
    p10, p90 = q7[:, QUANTILES.index(0.10)], q7[:, QUANTILES.index(0.90)]
    p05, p95 = q7[:, QUANTILES.index(0.05)], q7[:, QUANTILES.index(0.95)]

    def cov(mask, a=p10, b=p90):
        return 100 * metrics.coverage(a[mask], b[mask], y[mask]) if mask.any() else float("nan")

    dense = calibration.dense_quantiles(q7[band], QUANTILES, ALL_Q)
    crps_q = dense[:, [ALL_Q.index(t) for t in CRPS_TAUS]]
    crps = float(np.mean(metrics.crps_from_quantiles(crps_q, y[band], CRPS_TAUS))) if band.any() else float("nan")
    p800 = calibration.exceedance(q7[ok], QUANTILES, config.SHUTDOWN_CM)
    by_fold = {}
    for k in sorted(set(labels[known]) - {None}):
        mk = known & (labels == k)
        by_fold[str(k)] = {"n": int(mk.sum()), "cobertura": round(cov(mk), 1)}
    return {
        "n_conhecida": int(known.sum()),
        "cobertura": round(cov(known), 1),
        "cobertura_p5_p95": round(cov(known, p05, p95), 1),
        "cobertura_faixa_scorecard": round(cov(band), 1),
        "n_faixa": int(band.sum()),
        "crps_faixa": round(crps, 2),
        "confiabilidade": reliability_gap(p800, (y[ok] >= config.SHUTDOWN_CM).astype(float)),
        "por_fold": by_fold,
    }


def decide(results: dict) -> dict:
    ref = results["atual"]
    verdict = {}
    for kind in CANDIDATES:
        res = results[kind]
        cov_bad = [L for L, r in res.items() if not COVERAGE_OK[0] <= r["cobertura"] <= COVERAGE_OK[1]]
        crps_bad = [L for L, r in res.items() if r["crps_faixa"] > (1 + CRPS_SLACK) * ref[L]["crps_faixa"]]
        rel_bad = [L for L in ("24", "48") if res[L]["confiabilidade"] > ref[L]["confiabilidade"] + RELIABILITY_SLACK]
        verdict[kind] = {
            "cobertura_fora": cov_bad,
            "crps_pior": crps_bad,
            "confiabilidade_pior": rel_bad,
            "passa": not (cov_bad or crps_bad or rel_bad),
            "desvio_max": max(abs(r["cobertura"] - 80.0) for r in res.values()),
        }
    passing = [k for k in CANDIDATES if verdict[k]["passa"]]
    chosen = min(passing, key=lambda k: (round(verdict[k]["desvio_max"], 1), CANDIDATES.index(k))) if passing else None
    return {"candidatas": verdict, "escolhida": chosen}


def sanity_against_ladder(base, q7_atual: dict[int, np.ndarray], labels) -> dict:
    """A candidata atual tem de refazer os quantis gravados pela escada (q7a do M1, q7b do M1 + ECMWF)."""
    out = {}
    for j, L in enumerate(config.LEADS):
        with np.load(ladder.lead_path(L)) as z:
            if not np.array_equal(z["index"], base.index.asi8):
                raise RuntimeError(f"cache da escada em {L} h não casa com as emissões")
            ref = z["m1_ecmwf__q7b" if L in RAIN_LEADS else "m1__q7a"].astype(float)
        ok = pd.notna(labels) & np.isfinite(ref).all(axis=1) & np.isfinite(q7_atual[L]).all(axis=1)
        out[str(L)] = round(float(np.max(np.abs(ref[ok] - q7_atual[L][ok]))), 3) if ok.any() else None
    return out


def run(n_jobs: int = -1, log=print) -> dict:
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
    results = {kind: {} for kind in CANDIDATES}
    q7_atual = {}
    for L in config.LEADS:
        y = base[f"y_{L}"].to_numpy(float)
        cal_ok = since if L in RAIN_LEADS else np.ones(len(base), bool)
        rows = pd.notna(labels) & (labels != MAY) & cal_ok
        for kind in CANDIDATES:
            q7 = calibrate(kind, h0, preds[L]["outer"], preds[L]["nested"], y, trend, labels, names, cal_ok)
            if kind == "atual":
                q7_atual[L] = q7
            results[kind][str(L)] = score(q7, y, h0, rows, labels)
            results[kind][str(L)]["cheia_2024_05"] = score(q7, y, h0, labels == MAY, labels)["cobertura"]
        log(f"  {L:>2} h cobertura " + "  ".join(f"{k} {results[k][str(L)]['cobertura']:.1f}" for k in CANDIDATES))
    sanity = sanity_against_ladder(base, q7_atual, labels)
    log(f"atual × escada, maior diferença por antecedência (cm): {sanity}")
    payload = {
        "comando": "python -m src.backtest.calibracao",
        "emissoes_ate_utc": f"{base.index.max():%Y-%m-%d %H:%M}",
        "folds": names,
        "sanidade_atual_x_escada_cm": sanity,
        "resultados": results,
        "decisao": decide(results),
    }
    NUMBERS.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    REPORT.write_text(render(payload), encoding="utf-8")
    log(f"gravado {REPORT.relative_to(ROOT)}; escolhida: {payload['decisao']['escolhida']}")
    return payload


def _f(value, nd=0) -> str:
    return "—" if value is None or not np.isfinite(value) else f"{value:.{nd}f}"


def render(payload: dict) -> str:
    res = payload["resultados"]
    dec = payload["decisao"]
    leads = [str(L) for L in config.LEADS]
    head = "| candidata | " + " | ".join(f"{L} h" for L in leads) + " |"
    sep = "|---|" + "---:|" * len(leads)

    def table(field: str, nd: int = 0) -> list[str]:
        rows = [head, sep]
        for kind in CANDIDATES:
            rows.append(f"| {kind} | " + " | ".join(_f(res[kind][L][field], nd) for L in leads) + " |")
        return rows

    lines = [
        "# Calibração das faixas nos folds",
        "",
        f"Comando: `{payload['comando']}`. Emissões com fold até {payload['emissoes_ate_utc']} UTC; o holdout não entra. "
        "Números em `reports/calibracao_numeros.json`. Critério e candidatas: docstring de `src/backtest/calibracao.py`.",
        "",
        "Produto: M1 de 1 a 36 h (todas as emissões com fold) e M1 + ECMWF de 48 a 72 h (desde 2024-02-06). "
        "Agregado sem a cheia de mai/2024.",
        "",
        "Sanidade: a candidata `atual` refaz os quantis gravados pela escada (`data/processed/backtest/fase4`). "
        "Maior diferença, em cm: " + ", ".join(f"{L} h {v}" for L, v in payload["sanidade_atual_x_escada_cm"].items()) + ".",
        "",
        "## Cobertura P10–P90 (%), faixa conhecida na emissão (alvo do aceite: 77–83)",
        "",
        *table("cobertura", 1),
        "",
        "n da faixa conhecida (atual): " + ", ".join(f"{L} h {res['atual'][L]['n_conhecida']}" for L in leads) + ".",
        "",
        "## P5–P95 (%), faixa conhecida na emissão",
        "",
        *table("cobertura_p5_p95", 1),
        "",
        "## Cobertura P10–P90 (%), faixa do scorecard (inclui as emissões que só a cota observada pôs na faixa)",
        "",
        *table("cobertura_faixa_scorecard", 1),
        "",
        "## CRPS (cm), faixa de decisão",
        "",
        *table("crps_faixa", 1),
        "",
        "## Confiabilidade de P(H ≥ 800): média de |freq. observada − prob. média|, bins com n ≥ 10 fora do 0,0–0,1",
        "",
        *table("confiabilidade", 3),
        "",
        "## Cobertura P10–P90 (%) na cheia de mai/2024, relatada à parte",
        "",
        *table("cheia_2024_05", 1),
        "",
        "## Pior fold na faixa conhecida (cobertura %, n)",
        "",
        head,
        sep,
    ]
    for kind in CANDIDATES:
        cells = []
        for L in leads:
            folds = {k: v for k, v in res[kind][L]["por_fold"].items() if k != MAY and v["n"] >= 30}
            if folds:
                k, v = min(folds.items(), key=lambda item: item[1]["cobertura"])
                cells.append(f"{v['cobertura']:.0f} ({k}, {v['n']})")
            else:
                cells.append("—")
        lines.append(f"| {kind} | " + " | ".join(cells) + " |")
    lines += ["", "## Decisão", ""]
    for kind in CANDIDATES:
        v = dec["candidatas"][kind]
        why = []
        if v["cobertura_fora"]:
            why.append("cobertura fora de 77–83 em " + ", ".join(f"{L} h" for L in v["cobertura_fora"]))
        if v["crps_pior"]:
            why.append("CRPS mais de 2% pior em " + ", ".join(f"{L} h" for L in v["crps_pior"]))
        if v["confiabilidade_pior"]:
            why.append("confiabilidade mais de 0,02 pior em " + ", ".join(f"{L} h" for L in v["confiabilidade_pior"]))
        mark = "passa" if v["passa"] else "não passa"
        lines.append(f"- {kind}: {mark}. Desvio máximo de 80%: {v['desvio_max']:.1f} pontos." + (" " + "; ".join(why) + "." if why else ""))
    lines += ["", f"Escolhida: {dec['escolhida'] or 'nenhuma; o painel não muda'}.", ""]
    return "\n".join(lines)


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--n-jobs", type=int, default=-1)
    args = parser.parse_args()
    run(args.n_jobs, log=lambda msg: print(msg, flush=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
