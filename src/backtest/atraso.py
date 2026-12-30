"""Atraso da previsão: as versões e o critério de ``reports/atraso_criterio.md``, escritos antes de rodar.

``python -m src.backtest.atraso``. Só os folds; o holdout não entra. Nada aqui é publicado no painel.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import Parallel, delayed

from src.backtest import config, data, emissions, fase4b, folds as fl, methods
from src.backtest.scorecard import EVENTS_CSV, first_observation
from src.features import onda, rain, table
from src.models import ladder, linear_quantile
from src.qc import gauges

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "reports" / "atraso.md"
NUMBERS = ROOT / "reports" / "atraso_numeros.json"
CACHE = ROOT / "data" / "processed" / "backtest" / "atraso"
LEADS = (24, 48, 72)
JUDGED = (48, 72)
REF, SHADOW, LONG, WAVE, SOIL, CURVE = "m1_publicado", "sombra", "a_treino_longo", "b_onda", "c_onda_solo", "d_onda_solo_curva"
CANDIDATES = (WAVE, SOIL, CURVE)
# Segunda rodada: escrita no critério depois da primeira e antes de rodar.
SHORT, MEAN = "e_onda_solo_treino_real", "f_media_sombra_c"
SECOND = (SHORT, MEAN)
TITLES = {REF: "M1 publicado", SHADOW: "sombra atual", LONG: "A, treino longo (diagnóstico)", WAVE: "B, onda",
          SOIL: "C, onda e solo", CURVE: "D, onda, solo e curva", SHORT: "E, C com treino real", MEAN: "F, média sombra e C"}
EVENT_CM = 720.0
LAGS = np.arange(-12, 73)
FLOW_SCALE = 15.0  # m³/s por cm perto de 500 cm: deixa o alvo da curva na mesma ordem do alvo em cm
N_JOBS = 12


def fit_fold(x, y, w, train, test):
    fill = np.nan_to_num(np.nanmedian(x[train], axis=0))
    model = linear_quantile.fit(np.where(np.isnan(x[train]), fill, x[train]), y[train], (0.5,), w[train])
    return model.predict(np.where(np.isnan(x[test]), fill, x[test]))[:, 0]


def lag_hours(forecast: pd.Series, observed: pd.Series) -> float:
    """Deslocamento k (h) que dá a maior correlação entre a previsão em v e a régua em v − k."""
    best = (-np.inf, np.nan)
    for k in LAGS:
        shifted = observed.reindex(forecast.index - pd.Timedelta(hours=int(k))).to_numpy(float)
        ok = np.isfinite(shifted) & np.isfinite(forecast.to_numpy(float))
        if ok.sum() < 48 or np.std(shifted[ok]) == 0 or np.std(forecast.to_numpy(float)[ok]) == 0:
            continue
        c = float(np.corrcoef(shifted[ok], forecast.to_numpy(float)[ok])[0, 1])
        if c > best[0]:
            best = (c, float(k))
    return best[1]


def events(start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    ev = pd.read_csv(EVENTS_CSV, parse_dates=["inicio_utc", "fim_utc", "hora_pico_utc"])
    return ev[(ev.limiar_cm == EVENT_CM) & (ev.hora_pico_utc >= start) & (ev.fim_utc < end)].reset_index(drop=True)


def event_lags(preds: dict[str, np.ndarray], index: pd.DatetimeIndex, lead: int, observed: pd.Series, ev: pd.DataFrame) -> list[dict]:
    span = pd.Timedelta(hours=72)
    valid = index + pd.Timedelta(hours=lead)
    rows = []
    for e in ev.itertuples():
        window = pd.date_range(e.inicio_utc - span, e.fim_utc + span, freq="h")
        series = {n: pd.Series(p, index=valid).reindex(window) for n, p in preds.items()}
        if min(s.notna().mean() for s in series.values()) < 0.7:
            continue
        rows.append({"pico": f"{e.hora_pico_utc:%Y-%m-%d}", "pico_cm": float(e.pico_cm),
                     "atraso_h": {n: lag_hours(s, observed) for n, s in series.items()},
                     "maior_previsto_cm": {n: float(s.max()) for n, s in series.items()}})
    return rows


def measures(preds: dict[str, np.ndarray], index, lead, obs, h0, labels, active, ev, observed) -> dict:
    """As cinco medidas do critério, nas mesmas linhas para todas as versões."""
    ok = active & np.isfinite(obs) & pd.notna(labels) & np.all([np.isfinite(p) for p in preds.values()], axis=0)
    ref = preds[REF]
    band = ((obs >= 600) & (obs <= 1000)) | ((h0 >= 600) & (h0 <= 1000)) | ((ref >= 600) & (ref <= 1000))
    normal = labels != fase4b.MAY
    near = np.zeros(len(index), bool)
    for e in ev.itertuples():
        near |= np.asarray(abs(index - e.hora_pico_utc) <= pd.Timedelta(hours=24))
    masks = {"faixa": ok & band & normal, "faixa_mai2024": ok & band & ~normal, "descida": ok & near,
             "baixo": ok & (h0 < 600) & (obs < 600)}
    out = {"n": {k: int(m.sum()) for k, m in masks.items()}, "versoes": {}}
    lags = event_lags({n: np.where(ok, p, np.nan) for n, p in preds.items()}, index, lead, observed, ev)
    out["cheias"] = lags
    for name, p in preds.items():
        err = np.abs(p - obs)
        item = {k: float(err[m].mean()) if m.any() else None for k, m in masks.items()}
        item["por_fold"] = {f: float(err[masks["faixa"] & (labels == f)].mean()) for f in np.unique(labels[masks["faixa"]])}
        item["vies_descida"] = float((p - obs)[masks["descida"]].mean()) if masks["descida"].any() else None
        item["alarme_falso_h"] = int((ok & (p >= 800) & (obs < 720)).sum())
        item["perdidas_h"] = int((ok & (p < 720) & (obs >= 800)).sum())
        item["atraso_h"] = float(np.median([r["atraso_h"][name] for r in lags])) if lags else None
        out["versoes"][name] = item
    return out


def verdict(blocks: dict, names: tuple[str, ...] = CANDIDATES) -> dict:
    out = {}
    for name in names:
        checks = {}
        for lead in JUDGED:
            v = blocks[str(lead)]["versoes"]
            m, r, s = v[name], v[REF], v[SHADOW]
            checks[str(lead)] = {
                "erro_faixa": bool(m["faixa"] <= 0.95 * r["faixa"] and m["faixa"] <= s["faixa"]),
                "atraso": bool(m["atraso_h"] <= r["atraso_h"] - 6),
                "descida": bool(m["descida"] <= 0.90 * r["descida"]),
                "rio_baixo": bool(m["baixo"] <= 1.05 * r["baixo"]),
                "alarme_falso": bool(m["alarme_falso_h"] <= r["alarme_falso_h"]),
            }
        out[name] = {"checagens": checks, "passa": all(all(c.values()) for c in checks.values()),
                     "media_faixa": float(np.mean([blocks[str(L)]["versoes"][name]["faixa"] for L in JUDGED]))}
    passed = [n for n in names if out[n]["passa"]]
    out["escolhida"] = min(passed, key=lambda n: out[n]["media_faixa"]) if passed else None
    return out


def build_inputs(log=print) -> dict:
    first = first_observation()
    folds = fl.build_folds(first)
    base = emissions.build(first, config.HOLDOUT_START)
    if base.index.max() >= config.HOLDOUT_START:
        raise RuntimeError("emissão do holdout entrou no experimento")
    labels = fl.assign(base.index, folds, horizon_h=72).to_numpy()
    h0 = base.h0.to_numpy(float)
    weight = ladder.weights(h0, (base.h0 - base.h_prev6).to_numpy(float))
    since = np.asarray(base.index >= config.FORECAST_RAIN_START)
    dq = methods.foz_dq(base)
    at = {lead: j for j, lead in enumerate(config.LEADS)}
    prev = rain.load_prev()
    era5 = rain.zone_rain("era5", "precipitation")
    soil = rain.zone_rain("era5_land", "soil_moisture_7_to_28cm")
    area = pd.read_csv(table.ZONES_CSV).set_index("zona").area_km2
    gz = gauges.load_zones(causal=True)
    gauge = gz[[c for c in gz.columns if not str(c).startswith("n_")]]
    era5_utc = era5 if era5.index.tz is not None else era5.tz_localize("UTC")
    capacity = onda.capacity_from_balance(era5_utc, area)
    log(f"{len(base)} emissões, {int(since.sum())} com chuva prevista; balde {capacity:.0f} mm")
    water = onda.Water(base.index, gauge, prev, soil, area, capacity, era5)
    wave = {"solo": water.arrivals((0, *LEADS), "solo", ~since), "balde": water.arrivals((0, *LEADS), "balde", ~since)}
    log("vazões que chegam: ok")
    wet = fase4b.wetness(base.index)
    perfect = fase4b.generated_water(base.index)
    curve = fase4b.fit_rating(*fase4b.consisted_pairs()[["h", "q"]].to_numpy(float).T)
    jobs, refs = {}, {}
    for lead in LEADS:
        frame = ladder.lead_frame(base, lead, dq[:, at[lead]])
        obs = base[f"y_{lead}"].to_numpy(float)
        with np.load(ladder.lead_path(lead)) as z:
            if not np.array_equal(z["index"], base.index.asi8):
                raise RuntimeError(f"cache do M1 em {lead} h não casa com as emissões")
            refs[lead] = np.asarray(z["m1_ecmwf__point" if lead in (48, 60, 72) else "m1__point"], float)
            if lead in (48, 60, 72):
                refs[(lead, "sem_chuva")] = np.asarray(z["m1__point"], float)
        forecast = fase4b.forecast_generated(base.index, prev, wet, lead)
        mixed = forecast.where(pd.Series(since, index=base.index), perfect[lead][forecast.columns])
        x = {
            SHADOW: fase4b.feature_matrix(frame, forecast)[0],
            LONG: fase4b.feature_matrix(frame, mixed)[0],
            WAVE: fase4b.feature_matrix(frame, onda.grouped(wave["solo"], lead))[0],
            SOIL: fase4b.feature_matrix(frame, onda.grouped(wave["balde"], lead))[0],
        }
        q0, qf = fase4b.discharge_of(h0, *curve), fase4b.discharge_of(obs, *curve)
        for name, xx in x.items():
            jobs[(name, lead)] = (xx, obs - h0, since if name == SHADOW else np.ones(len(h0), bool))
        jobs[(CURVE, lead)] = (x[SOIL], (qf - q0) / FLOW_SCALE, np.ones(len(h0), bool))
        jobs[(SHORT, lead)] = (x[SOIL], obs - h0, since)
    return {"base": base, "folds": folds, "labels": labels, "h0": h0, "weight": weight, "since": since, "jobs": jobs,
            "refs": refs, "curve": curve, "capacity": capacity}


def run(inputs: dict, log=print) -> dict[tuple[str, int], np.ndarray]:
    base, folds, labels = inputs["base"], inputs["folds"], inputs["labels"]
    masks = {f.name: fl.train_mask(base.index, folds, f.name) for f in folds}
    tasks, keys = [], []
    for key, (x, y, active) in inputs["jobs"].items():
        for f in folds:
            train = masks[f.name] & np.isfinite(y) & active
            test = np.flatnonzero((labels == f.name) & active)
            if train.sum() < 200 or not len(test):
                continue
            keys.append((key, test))
            tasks.append(delayed(fit_fold)(x, y, inputs["weight"], np.flatnonzero(train), test))
    log(f"{len(tasks)} ajustes em {N_JOBS} processos")
    results = Parallel(n_jobs=N_JOBS, max_nbytes="1M")(tasks)
    raw = {key: np.full(len(base), np.nan) for key in inputs["jobs"]}
    for (key, test), pred in zip(keys, results):
        raw[key][test] = pred
    h0 = inputs["h0"]
    out = {}
    for (name, lead), p in raw.items():
        if name == CURVE:
            q0 = fase4b.discharge_of(h0, *inputs["curve"])
            out[(name, lead)] = fase4b.stage_of(q0 + p * FLOW_SCALE, *inputs["curve"])
        else:
            out[(name, lead)] = h0 + p
    for lead in LEADS:
        out[(REF, lead)] = inputs["refs"][lead]
        out[(MEAN, lead)] = 0.5 * (out[(SHADOW, lead)] + out[(SOIL, lead)])
    return out


def evaluate(inputs: dict, preds: dict) -> dict:
    base, labels, h0, since = inputs["base"], inputs["labels"], inputs["h0"], inputs["since"]
    observed = data.ana_observed("74720000")
    names = (REF, SHADOW, LONG, WAVE, SOIL, CURVE, SHORT, MEAN)
    only_real = (SHADOW, SHORT, MEAN)  # treinadas ou montadas só com chuva prevista real
    real = events(config.FORECAST_RAIN_START, config.HOLDOUT_START)
    old = events(base.index.min(), config.FORECAST_RAIN_START)
    res = {"previsao_real": {}, "teto": {}}
    for lead in LEADS:
        obs = base[f"y_{lead}"].to_numpy(float)
        res["previsao_real"][str(lead)] = measures(
            {n: preds[(n, lead)] for n in names}, base.index, lead, obs, h0, labels, since, real, observed)
        res["teto"][str(lead)] = measures(
            {n: preds[(n, lead)] for n in names if n not in only_real}, base.index, lead, obs, h0, labels, ~since, old, observed)
    res["veredito"] = verdict(res["previsao_real"])
    res["veredito_segunda"] = verdict(res["previsao_real"], SECOND)
    res["balde_mm"] = inputs["capacity"]
    return res


def main() -> int:
    log = lambda m: print(m, flush=True)
    inputs = build_inputs(log)
    preds = run(inputs, log)
    CACHE.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(CACHE / "previsoes.npz", index=inputs["base"].index.asi8,
                        **{f"{n}__{lead}": p for (n, lead), p in preds.items()})
    res = evaluate(inputs, preds)
    NUMBERS.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for part in ("previsao_real", "teto"):
        for lead, block in res[part].items():
            log(f"\n{part} {lead} h  n={block['n']}  cheias={len(block['cheias'])}")
            for name, v in block["versoes"].items():
                num = lambda k: "—" if v[k] is None else f"{v[k]:.0f}"
                log(f"  {TITLES[name]:32s} faixa {num('faixa'):>4s} mai/24 {num('faixa_mai2024'):>4s} descida {num('descida'):>4s} "
                    f"(viés {num('vies_descida'):>4s}) baixo {num('baixo'):>3s} atraso {num('atraso_h'):>3s} h "
                    f"falso {v['alarme_falso_h']:>3d} h perdidas {v['perdidas_h']:>3d} h")
    for part in ("veredito", "veredito_segunda"):
        log(f"\n{part}: escolhida = {res[part]['escolhida']}")
        for name, item in res[part].items():
            if isinstance(item, dict):
                bad = [f"{lead} h {k}" for lead, c in item["checagens"].items() for k, good in c.items() if not good]
                log(f"  {TITLES[name]}: " + ("passa" if item["passa"] else "não passa: " + ", ".join(bad)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
