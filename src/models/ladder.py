"""Escada de modelos da Fase 4: ``python -m src.models.ladder`` (o scorecard chama sozinho se faltar o cache).

Cada antecedência é gravada em ``data/processed/backtest/fase4/lead_LL.npz`` assim que termina; uma nova
execução retoma da primeira que falta (``--refazer`` apaga tudo e começa do zero).

Alvo: ΔH(L) = H(t + L) − cota publicada em t, um modelo por antecedência. Tudo fora da amostra:
- fold externo k (deixa um ano de fora, carência de 72 h): treina sem k e prevê k;
- par aninhado {j, k}: treina sem j e sem k e prevê os dois. As previsões dos pares (j, k), j ≠ k,
  formam o conjunto de calibração do fold k (conformal e escolha de hiperparâmetros do M2), sem
  nenhuma linha de k e sem o modelo ter visto j.
O holdout não entra: só emissões com fold (``folds.assign``) treinam ou são previstas.

Métodos:
- M1: regressão linear por quantis em cascata. Modelo completo quando há leitura de Alto Uruguai e
  de Itapiranga; sem a estação que faltar quando não há (as reservas da tarefa 5).
- M1 + chuva prevista ECMWF: M1 com a chuva prevista (previous_dayN publicado) e um indicador de
  quando ela existe (desde 2024-02). Só o scorecard (b) julga.
- M1 + chuva perfeita (teto): M1 com a chuva ERA5 observada em (t, t + L]. Não é previsão.
- M2: LightGBM quantílico, com restrições monotônicas, faltantes como NaN e 2 configurações
  escolhidas por fold só no conjunto de calibração.
- Reservas: M1 sem Alto Uruguai, sem Itapiranga e sem ONS (usinas e Foz), para quando a fonte falhar.
"""

from __future__ import annotations

import argparse
import time
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import Parallel, delayed

from src.backtest import config, folds as fl
from src.features import table
from src.models import baselines, calibration, gbm, linear_quantile

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data" / "processed" / "backtest" / "fase4"
QUANTILES = config.QUANTILES
TREND_CODE = {"desce": 0, "estavel": 1, "sobe": 2}

M1 = "M1 regressão quantílica"
M1_ECMWF = "M1 + chuva prevista ECMWF"
M1_TETO = "M1 + chuva perfeita (teto)"
M2 = "M2 LightGBM"
M1_NO_AU = "M1 reserva sem Alto Uruguai"
M1_NO_ITA = "M1 reserva sem Itapiranga"
M1_NO_ONS = "M1 reserva sem ONS"
SLUG = {M1: "m1", M1_ECMWF: "m1_ecmwf", M1_TETO: "m1_teto", M2: "m2", M1_NO_AU: "m1_sem_au", M1_NO_ITA: "m1_sem_ita",
        M1_NO_ONS: "m1_sem_ons"}

PM = ["pm_h", "pm_h2", "pm_d1", "pm_d3", "pm_d6", "pm_d12", "pm_d24", "pm_acel3", "pm_idade_h"]
AU = ["au_h", "au_d1", "au_d3", "au_d6", "au_d12", "au_d24", "au_d_atraso"]
ITA = ["ita_h", "ita_d3", "ita_d6", "ita_d12", "ita_d24", "ita_d_atraso"]
UPSTREAM = ["irai_d6", "irai_d12", "irai_d24", "irai_d_atraso", "chapeco_d6", "chapeco_d24"]
ONS = ["foz_q", "foz_dq6", "foz_dq24", "foz_afl", "foz_afl_dq6", "ita_uhe_dq24", "qqx_dq24", "foz_musk_q", "foz_musk_dq",
       "foz_dqL_b0", "foz_dqL_b1", "foz_dqL_b2"]
RAIN = ["chuva_inc_6h", "chuva_inc_24h", "chuva_inc_72h", "chuva_inc_168h", "api_inc", "um7_28_inc"]
SEASON = ["sazon_sen", "sazon_cos"]
ECMWF = ["chuva_prev_ecmwf_inc", "chuva_prev_ecmwf_acima_foz", "tem_prev_ecmwf"]
TETO = ["teto_chuva_era5_inc", "teto_chuva_era5_acima_foz"]
ZONES = ("chapeco", "guarita", "peperi", "turvo", "varzea", "foz_irai", "irai_itapiranga", "itapiranga_altouruguai",
         "altouruguai_portomaua")
M2_FEATURES = ([c for c in PM if c != "pm_h2"] + AU + ITA + ["irai_h", "irai_d1", "irai_d3"] + UPSTREAM + ["chapeco_h", "chapeco_d12"]
               + [c for c in ONS if not c.startswith("foz_dqL_b")] + ["foz_dqL", "cascata_sup_q"] + RAIN
               + [f"chuva_{z}_{h}h" for z in ZONES for h in (24, 72)] + ["um0_7_inc"] + SEASON)
MONOTONE_PREFIX = ("au_d", "ita_d", "irai_d", "chapeco_d", "foz_dq", "foz_afl_dq", "ita_uhe_dq", "qqx_dq", "foz_musk_dq", "chuva_", "api_")
# Disponibilidade das estações que entram em cascata no M1: coluna que diz se a leitura existe.
CASCADE = {"au": "au_h", "ita": "ita_h"}


@dataclass(frozen=True)
class LinearSet:
    """Conjunto de modelos lineares em cascata, um por padrão de disponibilidade de Alto Uruguai e Itapiranga."""
    name: str
    extra: tuple[str, ...] = ()
    drop_ons: bool = False

    def columns(self, has_au: bool, has_ita: bool) -> list[str]:
        cols = PM + (AU if has_au else []) + (ITA if has_ita else []) + UPSTREAM + ([] if self.drop_ons else ONS) + RAIN + SEASON
        return cols + list(self.extra)


SETS = {"base": LinearSet("base"), "ecmwf": LinearSet("ecmwf", tuple(ECMWF)), "teto": LinearSet("teto", tuple(TETO)),
        "sem_ons": LinearSet("sem_ons", drop_ons=True)}
PATTERNS = {(True, True): "au_ita", (True, False): "au", (False, True): "ita", (False, False): "nenhum"}
# Método linear -> (conjunto, quais estações ele pode usar)
LINEAR_METHODS = {M1: ("base", True, True), M1_ECMWF: ("ecmwf", True, True), M1_TETO: ("teto", True, True),
                  M1_NO_AU: ("base", False, True), M1_NO_ITA: ("base", True, False), M1_NO_ONS: ("sem_ons", True, True)}


def weights(h0: np.ndarray, pm_d6: np.ndarray) -> np.ndarray:
    """Peso conhecido na emissão: mais peso perto da faixa de decisão e em subida (PLANO_MESTRE, Fase 4)."""
    h0 = np.asarray(h0, float)
    near = (h0 >= 500) & (h0 <= 1100)
    rising = np.nan_to_num(np.asarray(pm_d6, float)) > 5
    return 1.0 + 2.0 * near + 1.0 * rising


def lead_frame(base: pd.DataFrame, L: int, dq: np.ndarray) -> pd.DataFrame:
    f = table.load(L).reindex(base.index)
    f = f.drop(columns=[c for c in f.columns if c.startswith("alvo_")])
    f["pm_h2"] = f.pm_h**2 / 1000.0
    band = baselines.foz_band(base.h0.to_numpy())
    f["foz_dqL"] = dq
    for b in range(len(baselines.FOZ_BETA_BANDS) + 1):
        f[f"foz_dqL_b{b}"] = np.where(band == b, np.nan_to_num(dq), 0.0)
    has_prev = f.chuva_prev_ecmwf_inc.notna()
    f["tem_prev_ecmwf"] = has_prev.astype(float)
    for c in ("chuva_prev_ecmwf_inc", "chuva_prev_ecmwf_acima_foz"):
        f[c] = f[c].fillna(0.0)
    return f


def _fit_predict(kind: str, X: np.ndarray, y: np.ndarray, w: np.ndarray, train: np.ndarray, rows: np.ndarray,
                 cfg: dict | None = None, monotone: list[int] | None = None) -> np.ndarray:
    if kind == "linear":
        fill = np.nan_to_num(np.nanmedian(X[train], axis=0))
        Xf = np.where(np.isnan(X), fill, X)
        return linear_quantile.fit(Xf[train], y[train], QUANTILES, w[train]).predict(Xf[rows])
    return gbm.fit(X[train], y[train], QUANTILES, w[train], monotone, cfg).predict(X[rows])


@dataclass
class Problem:
    """Uma antecedência: linhas pontuáveis, alvo, pesos, folds e máscaras de treino."""
    L: int
    j: int
    frame: pd.DataFrame
    y: np.ndarray  # ΔH
    h0: np.ndarray
    w: np.ndarray
    labels: np.ndarray
    names: list[str]
    tm: dict[str, np.ndarray]


def jobs_for(prob: Problem, kind: str, X: np.ndarray, avail: np.ndarray, cfg=None, monotone=None):
    """Tarefas (chave, args) do fold externo e dos pares, só em linhas onde as features existem."""
    usable = pd.notna(prob.labels) & np.isfinite(prob.y) & avail
    out = []
    for k in prob.names:
        rows = np.flatnonzero((prob.labels == k) & avail)
        out.append((("ext", k), (kind, X, prob.y, prob.w, usable & prob.tm[k], rows, cfg, monotone)))
    for a, b in combinations(prob.names, 2):
        rows = np.flatnonzero(np.isin(prob.labels, [a, b]) & avail)
        out.append((("par", a, b), (kind, X, prob.y, prob.w, usable & prob.tm[a] & prob.tm[b], rows, cfg, monotone)))
    return out


def run_jobs(jobs: list, n_jobs: int) -> dict:
    keys = [k for k, _ in jobs]
    res = Parallel(n_jobs=n_jobs, max_nbytes="1M")(delayed(_fit_predict)(*args) for _, args in jobs)
    return {k: (args[5], r) for (k, args), r in zip(jobs, res)}


def assemble(prob: Problem, results: dict, pick: np.ndarray) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """Previsão externa (n, Q) e, para cada fold k, as previsões dos pares (j, k) nas linhas de j ≠ k."""
    n = len(prob.y)
    outer = np.full((n, len(QUANTILES)), np.nan)
    nested = {k: np.full((n, len(QUANTILES)), np.nan) for k in prob.names}
    for key, (rows, pred) in results.items():
        sel = pick[rows]
        rows, pred = rows[sel], pred[sel]
        if key[0] == "ext":
            outer[rows] = pred
        else:
            _, a, b = key
            lab = prob.labels[rows]
            nested[b][rows[lab == a]] = pred[lab == a]
            nested[a][rows[lab == b]] = pred[lab == b]
    return outer, nested


def pinball_score(q: np.ndarray, y: np.ndarray, w: np.ndarray) -> float:
    ok = np.isfinite(y) & np.isfinite(q).all(axis=1)
    d = y[ok, None] - q[ok]
    taus = np.asarray(QUANTILES)[None, :]
    loss = np.maximum(taus * d, (taus - 1) * d).mean(axis=1)
    return float(np.sum(w[ok] * loss) / np.sum(w[ok]))


def calibrate(prob: Problem, outer: np.ndarray, nested: dict, trend: np.ndarray, y_abs: np.ndarray,
              since: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Em cota: quantis densos (n, |ALL_Q|), P(H >= limiar) (n, T), a mesma P pela isotônica (n, T) e os 7 quantis conformais."""
    n = len(prob.y)
    dense = np.full((n, len(config.ALL_Q)), np.nan)
    probs = np.full((n, len(config.THRESHOLDS)), np.nan)
    probs_iso = np.full((n, len(config.THRESHOLDS)), np.nan)
    q7 = np.full((n, len(QUANTILES)), np.nan)
    top = len(QUANTILES) - 1
    for k in prob.names:
        test = (prob.labels == k) & np.isfinite(outer).all(axis=1)
        if not test.any():
            continue
        qc = calibration.sort_quantiles(prob.h0[:, None] + nested[k])
        cal = since & np.isfinite(qc).all(axis=1) & np.isfinite(y_abs)
        g_cal = calibration.groups(prob.h0[cal], qc[cal, top], trend[cal])
        table_k = calibration.conformal_offsets(qc[cal], y_abs[cal], g_cal, QUANTILES)
        qc_cal = calibration.apply_offsets(qc[cal], g_cal, table_k)
        qt = calibration.sort_quantiles(prob.h0[test, None] + outer[test])
        g = calibration.groups(prob.h0[test], qt[:, top], trend[test])
        qt = calibration.apply_offsets(qt, g, table_k)
        q7[test] = qt
        dense[test] = calibration.dense_quantiles(qt, QUANTILES, config.ALL_Q)
        for t, thr in enumerate(config.THRESHOLDS):
            probs[test, t] = calibration.exceedance(qt, QUANTILES, thr)
            iso = calibration.isotonic_map(calibration.exceedance(qc_cal, QUANTILES, thr), (y_abs[cal] >= thr).astype(float))
            probs_iso[test, t] = iso(probs[test, t])
    return dense, probs, probs_iso, q7


def problems(base: pd.DataFrame, folds: list[fl.Fold], dq: np.ndarray):
    labels = fl.assign(base.index, folds).to_numpy()
    names = [f.name for f in folds if (labels == f.name).any()]
    tm = {k: fl.train_mask(base.index, folds, k) for k in names}
    h0 = base.h0.to_numpy(float)
    for j, L in enumerate(config.LEADS):
        frame = lead_frame(base, L, dq[:, j])
        assert np.allclose(frame.pm_h.to_numpy(float), h0, equal_nan=True), "pm_h da tabela de features difere da cota publicada"
        y = base[f"y_{L}"].to_numpy(float) - h0
        yield Problem(L, j, frame, y, h0, weights(h0, frame.pm_d6.to_numpy()), labels, names, tm)


# Campos gravados por método e antecedência (float32). Os quantis densos do scorecard saem dos 7 conformais na leitura.
FIELDS = ("point", "qraw", "q7a", "pa", "pa_iso", "q7b", "pb", "pb_iso")


def _calibrated(prob: Problem, outer: np.ndarray, nested: dict, trend: np.ndarray, since_b: np.ndarray) -> dict:
    y_abs = prob.h0 + prob.y
    med = QUANTILES.index(0.5)
    out = {"point": prob.h0 + outer[:, med], "qraw": calibration.sort_quantiles(prob.h0[:, None] + outer)}
    _, out["pa"], out["pa_iso"], out["q7a"] = calibrate(prob, outer, nested, trend, y_abs, np.ones(len(y_abs), bool))
    _, out["pb"], out["pb_iso"], out["q7b"] = calibrate(prob, outer, nested, trend, y_abs, since_b)
    return out


def lead_path(L: int) -> Path:
    return CACHE / f"lead_{L:02d}.npz"


def _lead_done(L: int, base: pd.DataFrame) -> bool:
    path = lead_path(L)
    if not path.exists():
        return False
    with np.load(path) as z:
        return np.array_equal(z["index"], _key(base))


def _save_lead(L: int, base: pd.DataFrame, per_method: dict, cfg_rows: list) -> None:
    """Grava a antecedência assim que termina: um desligamento perde no máximo a antecedência em curso."""
    CACHE.mkdir(parents=True, exist_ok=True)
    payload = {f"{SLUG[m]}__{k}": np.asarray(v, "float32") for m, arrs in per_method.items() for k, v in arrs.items()}
    tmp = CACHE / f"lead_{L:02d}.tmp.npz"
    np.savez_compressed(tmp, index=_key(base), **payload)
    tmp.replace(lead_path(L))
    pd.DataFrame(cfg_rows).to_csv(CACHE / f"m2_config_{L:02d}.csv", index=False)


def run(base: pd.DataFrame, folds: list[fl.Fold], dq: np.ndarray, n_jobs: int = -1, log=print) -> None:
    """Treina e calibra cada antecedência que ainda não está no cache (retoma de onde parou)."""
    n = len(base)
    trend = base.tendencia.map(TREND_CODE).to_numpy(int)
    since_b = np.asarray(base.index >= config.FORECAST_RAIN_START)
    for prob in problems(base, folds, dq):
        if _lead_done(prob.L, base):
            log(f"  {prob.L:>2} h: já no cache")
            continue
        results, cfg_rows = {}, []
        t0 = time.time()
        avail = {k: np.isfinite(prob.frame[c].to_numpy(float)) for k, c in CASCADE.items()}
        per_set = {}
        jobs = []
        for sname, s in SETS.items():
            for (ha, hi), pname in PATTERNS.items():
                cols = s.columns(ha, hi)
                X = prob.frame[cols].to_numpy(float)
                ok = (avail["au"] if ha else True) & (avail["ita"] if hi else True)
                ok = np.broadcast_to(ok, (n,)).copy()
                jobs += [((sname, pname) + key, args) for key, args in jobs_for(prob, "linear", X, ok)]
        done = run_jobs(jobs, n_jobs)
        for key, val in done.items():
            per_set.setdefault(key[:2], {})[key[2:]] = val
        for method, (sname, use_au, use_ita) in LINEAR_METHODS.items():
            ha = avail["au"] & use_au
            hi = avail["ita"] & use_ita
            outer = np.full((n, len(QUANTILES)), np.nan)
            nested = {k: np.full((n, len(QUANTILES)), np.nan) for k in prob.names}
            for (pa_, pi_), pname in PATTERNS.items():
                pick = (ha == pa_) & (hi == pi_)
                o, nd = assemble(prob, per_set[(sname, pname)], pick)
                outer = np.where(np.isnan(outer), o, outer)
                for k in prob.names:
                    nested[k] = np.where(np.isnan(nested[k]), nd[k], nested[k])
            results[method] = _calibrated(prob, outer, nested, trend, since_b)
        t1 = time.time()
        X2 = prob.frame[M2_FEATURES].to_numpy(float)
        mono = [1 if c.startswith(MONOTONE_PREFIX) else 0 for c in M2_FEATURES]
        everywhere = np.ones(n, bool)
        by_cfg = []
        for c, cfg in enumerate(gbm.GRID):
            done = run_jobs(jobs_for(prob, "gbm", X2, everywhere, cfg, mono), n_jobs)
            by_cfg.append(assemble(prob, done, everywhere))
        outer = np.full((n, len(QUANTILES)), np.nan)
        nested = {}
        for k in prob.names:
            scores = []
            for o, nd in by_cfg:
                cal = np.isfinite(nd[k]).all(axis=1)
                scores.append(pinball_score(nd[k][cal], prob.y[cal], prob.w[cal]))
            c = int(np.argmin(scores))
            cfg_rows.append({"fold": k, "antecedência": prob.L, "config": c, **{f"pinball_cfg{i}": s for i, s in enumerate(scores)}})
            test = prob.labels == k
            outer[test] = by_cfg[c][0][test]
            nested[k] = by_cfg[c][1][k]
        results[M2] = _calibrated(prob, outer, nested, trend, since_b)
        _save_lead(prob.L, base, results, cfg_rows)
        log(f"  {prob.L:>2} h: lineares {t1 - t0:.0f} s, LightGBM {time.time() - t1:.0f} s, gravado")


def _key(base: pd.DataFrame) -> np.ndarray:
    return base.index.asi8


def m2_configs() -> pd.DataFrame:
    files = sorted(CACHE.glob("m2_config_*.csv"))
    return pd.concat([pd.read_csv(f) for f in files], ignore_index=True) if files else pd.DataFrame()


def load(base: pd.DataFrame) -> dict[str, dict] | None:
    """Junta as antecedências gravadas; None se faltar alguma. Acrescenta os quantis densos ``qa``/``qb``."""
    if not all(_lead_done(L, base) for L in config.LEADS):
        return None
    out = {m: {} for m in SLUG}
    per_lead = [np.load(lead_path(L)) for L in config.LEADS]
    for m, slug in SLUG.items():
        for k in FIELDS:
            out[m][k] = np.stack([z[f"{slug}__{k}"] for z in per_lead], axis=1)
        for v in ("a", "b"):
            out[m][f"q{v}"] = calibration.dense_quantiles(out[m][f"q7{v}"], QUANTILES, config.ALL_Q).astype("float32")
    for z in per_lead:
        z.close()
    return out


def load_or_run(base: pd.DataFrame, folds: list[fl.Fold], dq: np.ndarray) -> dict[str, dict]:
    res = load(base)
    if res is None:
        print("Fase 4: treinando a escada de modelos (folds externos e pares aninhados, ~6 min por antecedência)...", flush=True)
        run(base, folds, dq, log=lambda s: print(s, flush=True))
        res = load(base)
    return res


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--refazer", action="store_true", help="apaga o cache da Fase 4 e treina tudo de novo")
    args = parser.parse_args()
    from src.backtest import emissions, methods, scorecard

    if args.refazer:
        for f in [*CACHE.glob("lead_*.npz"), *CACHE.glob("m2_config_*.csv")]:
            f.unlink()
    first = scorecard.first_observation()
    folds = fl.build_folds(first)
    base = emissions.build(first, config.HOLDOUT_START)
    load_or_run(base, folds, methods.foz_dq(base))
    print(f"gravado {CACHE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
