"""Terceira rodada do atraso: rio em duas etapas (reports/atraso_criterio.md). ``python -m src.backtest.rio_teste``.

Só os folds; o holdout não entra. Os hidrogramas treinam desde 2019 (chuva dos postos; onde falta, ECMWF, e antes
dele ERA5). As correções e a regressão final treinam desde 2024-02-06, com chuva prevista real.

``--teto tudo|so_cima|so_baixo``: troca a chuva prevista pela medida nos postos (em toda a bacia, só acima ou só
abaixo da Foz). É teto, não previsão: diz quanto do erro é da chuva. A vazão futura da Foz nunca é informada.
"""

from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd
from joblib import Parallel, delayed

from src.backtest import atraso, config, data, emissions, fase4b, folds as fl, methods
from src.backtest.scorecard import first_observation
from src.features import onda, rain, rio, table
from src.ingest import ana_gauges, openmeteo
from src.models import ladder
from src.qc import gauges

ROOT = atraso.ROOT
NUMBERS = ROOT / "reports" / "rio_numeros.json"
PREDS = ROOT / "data" / "processed" / "backtest" / "atraso" / "rio.npz"
LEADS = (24, 48, 72)
RIVER, RIVER_UP, PHYS, PHYS_UP, REGIME, TWO, PHYS_TWO = "G_rio", "H_rio_postos_acima", "G_so_fisica", "H_so_fisica", "I_por_regime", "J_rio_duas_chuvas", "J_so_fisica"
START = pd.Timestamp("2018-10-01", tz="UTC")


def utc(frame: pd.DataFrame, grid: pd.DatetimeIndex) -> pd.DataFrame:
    frame = frame.copy()
    frame.index = frame.index.tz_localize("UTC") if frame.index.tz is None else frame.index.tz_convert("UTC")
    return frame.reindex(grid)


def sub_rain(product: str, column: str, weights: pd.DataFrame) -> pd.DataFrame:
    raw = openmeteo.load(product)
    raw = raw.loc[raw.point_id.isin(set(weights.point_id)), ["point_id", "time", column]]
    return rain.zone_means(raw, column, weights)


def upstream_gauges(sub: dict[int, str]) -> pd.DataFrame:
    """Média dos postos por sub-bacia, com o controle de qualidade causal do projeto. Cache em data/processed."""
    path = rain.CACHE_DIR / "chuva_postos_acima_foz.parquet"
    if path.exists():
        return pd.read_parquet(path)
    found = pd.read_csv(ana_gauges.ABOVE_CSV, dtype={"codigo": str})
    found["zona"] = found.hybas_id.map(sub)
    zones = gauges.build(write=False, causal=True, g=found.reset_index(drop=True))[1]
    zones.to_parquet(path)
    return zones


def forecast_zones(product: str, weights: pd.DataFrame, grid: pd.DatetimeIndex) -> dict[int, pd.DataFrame]:
    """Chuva prevista por dia de antecedência, nas zonas de baixo e nas sub-bacias de cima."""
    down = rain.load_prev(product)
    return {n: utc(down[n], grid).drop(columns="acima_foz").join(utc(sub_rain(product, c, weights), grid))
            for n, c in enumerate(rain.PREV_COLUMNS)}


def rain_series(grid: pd.DatetimeIndex, with_up: bool, with_gfs: bool = False) -> tuple[dict, dict, dict]:
    """Por zona: postos, chuva prevista por dia de antecedência e o passado contínuo (postos, senão ECMWF, senão ERA5).

    ``with_gfs``: a chuva prevista é a média de ECMWF e GFS; o passado continua sem o GFS.
    """
    sub = rio.split_above_foz()
    w = rio.up_weights(sub)
    ecmwf = forecast_zones("prev_ecmwf_ifs025", w, grid)
    gfs = forecast_zones("prev_gfs_seamless", w, grid) if with_gfs else None
    era_down = utc(rain.zone_rain("era5", "precipitation"), grid)
    era_up = utc(sub_rain("era5", "precipitation", w), grid)
    try:
        ifs = utc(sub_rain("ifs_hist", "precipitation", w), grid)
    except Exception:  # noqa: BLE001 - sem o arquivo do ECMWF, fica o ERA5
        ifs = pd.DataFrame(index=grid, columns=list(rio.UP), dtype=float)
    gd = utc(gauges.load_zones(causal=True), grid)
    gu = utc(upstream_gauges(sub), grid) if with_up else pd.DataFrame(index=grid)
    seen, prev, past = {}, {}, {}
    for z in rio.DOWN + rio.UP:
        up = z in rio.UP
        g = (gu[z] if z in gu else pd.Series(np.nan, grid)) if up else gd[z]
        seen[z] = g.to_numpy(float)
        prev[z] = {n: f[z].to_numpy("float32") for n, f in ecmwf.items()}
        fill = prev[z][0].astype(float)
        if gfs is not None:
            for n in prev[z]:
                both = 0.5 * (prev[z][n] + gfs[n][z].to_numpy("float32"))
                prev[z][n] = np.where(np.isfinite(both), both, prev[z][n])
        if up and z in ifs:
            fill = np.where(np.isfinite(fill), fill, ifs[z].to_numpy(float))
        fill = np.where(np.isfinite(fill), fill, (era_up if up else era_down)[z].to_numpy(float))
        past[z] = np.nan_to_num(np.where(np.isfinite(seen[z]), seen[z], fill))
    return seen, prev, past


def physics(base, folds, labels, since, grid, with_up: bool, end: pd.Timestamp, log, with_gfs: bool = False,
            truth: str = "") -> dict:
    """{fold de fora: {L: cota prevista}} pela física, e o mesmo para as linhas de treino, com o fold delas também fora."""
    n = len(grid)
    seen, prev, past = rain_series(grid, with_up, with_gfs)
    area = pd.read_csv(table.ZONES_CSV).set_index("zona").area_km2
    cap = atraso_capacity(area)
    eff, wet = {}, {}
    for z, r in past.items():
        wet[z] = onda.bucket(r)
        eff[z] = r * onda.runoff_share(np.r_[0.0, wet[z][:-1]], cap)
    curve = fase4b.fit_rating(*fase4b.consisted_pairs()[["h", "q"]].to_numpy(float).T)
    foz = data.ons_observed("RIUHFC").reindex(grid).interpolate(limit=12)
    stage = data.ana_observed("74720000").reindex(grid)
    qpm = fase4b.discharge_of(stage.to_numpy(float), *curve)
    lab = fl.assign(grid, folds, 72).to_numpy(dtype=object)
    lab = np.where(pd.isna(lab), "", lab)
    edge = np.zeros(n, bool)
    for i in np.flatnonzero(lab[1:] != lab[:-1]):
        edge[max(0, i - config.EMBARGO_H):i + config.EMBARGO_H] = True
    usable = (lab != "") & ~edge & np.asarray(grid < end) & (np.arange(n) > 2 * rio.BACK)
    hu, hd, hf = rio.hats(rio.K_UP), rio.hats(rio.K_DOWN), rio.hats(rio.K_FOZ)
    conv = lambda x, h: np.convolve(x, h)[:n]
    one = np.ones((n, 1))
    xa = np.column_stack([conv(eff[z], h) for z in rio.UP for h in hu] + [one])
    fz = foz.to_numpy(float)
    fz0 = np.nan_to_num(foz.ffill().bfill().to_numpy(float))
    xb = np.column_stack([conv(fz0, h) for h in hf] + [conv(eff[z], h) for z in rio.DOWN for h in hd] + [one])
    ya = foz.rolling(6, center=True, min_periods=3).mean().to_numpy(float)
    ka = rio.Kernels(xa, np.nan_to_num(ya), np.sqrt(1 + 4 * (np.nan_to_num(ya) > 4000)), lab, usable & np.isfinite(ya))
    kb = rio.Kernels(xb, np.nan_to_num(qpm), np.sqrt(1 + 4 * (np.nan_to_num(qpm) > 5000)), lab, usable & np.isfinite(qpm) & np.isfinite(fz))

    pos = grid.get_indexer(base.index[since])

    def rain_of(z: str) -> np.ndarray:
        window = rio.emission_rain(pos, seen[z], prev[z])
        if truth == "tudo" or truth == ("so_cima" if z in rio.UP else "so_baixo"):
            real = seen[z][pos[:, None] + np.arange(-rio.WINDOW, rio.AHEAD + 1)[None, :]]
            window = np.where(np.isfinite(real), real, window).astype("float32")
        return window

    flow = {z: rio.emission_flow(pos, eff[z], wet[z], rain_of(z), cap) for z in rio.DOWN + rio.UP}
    ta = {t: rio.toeplitz(hu, t) for t in rio.TAU}
    fa = {t: np.column_stack([flow[z] @ ta[t] for z in rio.UP] + [np.ones(len(pos))]) for t in rio.TAU}
    tl = (0, *LEADS)
    fb = {L: np.column_stack([flow[z] @ rio.toeplitz(hd, L) for z in rio.DOWN] + [np.ones(len(pos))]) for L in tl}
    tf = {L: rio.toeplitz(hf, L) for L in tl}
    known = fz0[np.clip(pos[:, None] + np.minimum(rio.OFF, -config.DELAY_H["ons"])[None, :], 0, None)]
    ahead = rio.OFF > -config.DELAY_H["ons"]
    level = lambda a, b: fz0[np.stack([pos - k for k in range(a, b)], 1)].mean(1)
    f0, f6, f24 = level(2, 5), level(8, 11), level(2, 26)
    h0 = base.h0.to_numpy(float)[since]
    q0 = fase4b.discharge_of(h0, *curve)
    qtrend = q0 - fase4b.discharge_of(base.h_prev6.to_numpy(float)[since], *curve)
    lb = labels[since]
    names = [f.name for f in folds if (lb == f.name).any()]
    masks = {k: fl.train_mask(base.index, folds, k)[since] for k in names}
    w = np.sqrt(ladder.weights(h0, (base.h0 - base.h_prev6).to_numpy(float)[since]))
    log(f"  {'com' if with_up else 'sem'} postos acima: matrizes prontas, {len(pos)} emissões, balde {cap:.0f} mm")

    def one_set(out_fold: str, row_fold: str):
        """Hidrogramas sem ``out_fold`` nem ``row_fold``; correções treinadas nas linhas permitidas de ``out_fold``."""
        a, b = ka.fit({out_fold, row_fold}), kb.fit({out_fold, row_fold})
        sim = {t: fa[t] @ a for t in rio.TAU}
        rows = masks[out_fold]
        foz_hat = np.empty((len(pos), len(rio.TAU)))
        for i, t in enumerate(rio.TAU):
            y = ya[np.clip(pos + t, 0, n - 1)]
            x = np.column_stack([sim[t] - sim[0], f0 - sim[0], f0 - f6, f0 - f24])
            good = rows & np.isfinite(y) & np.isfinite(x).all(1)
            foz_hat[:, i] = f0 + x @ rio.least_squares(x, y - f0, w, good)
        full = known.copy()
        for j in np.flatnonzero(ahead):
            o = max(rio.OFF[j], 0)
            i = min(o // 3, len(rio.TAU) - 2)
            f = (o - rio.TAU[i]) / 3
            full[:, j] = np.clip((1 - f) * foz_hat[:, i] + f * foz_hat[:, i + 1], 50, None)
        nf = len(rio.K_FOZ)
        simb = {L: (full @ tf[L]) @ b[:nf] + fb[L] @ b[nf:] for L in tl}
        out = {}
        for L in LEADS:
            obs = base[f"y_{L}"].to_numpy(float)[since]
            y = fase4b.discharge_of(obs, *curve) - q0
            x = np.column_stack([simb[L] - simb[0], q0 - simb[0], qtrend])
            good = rows & np.isfinite(y) & np.isfinite(x).all(1)
            q = q0 + x @ rio.least_squares(x, y, w, good)
            out[L] = fase4b.stage_of(np.clip(q, 60, None), *curve)
        return out_fold, row_fold, out, foz_hat[:, [8, 16]]

    pairs = [(k, j) for k in names for j in names]
    res = Parallel(n_jobs=8, prefer="threads")(delayed(one_set)(k, j) for k, j in pairs)
    pred = {k: {L: np.full(len(pos), np.nan) for L in LEADS} for k in names}
    foz_out = np.full((len(pos), 2), np.nan)
    for k, j, out, fh in res:
        t = lb == j
        for L in LEADS:
            pred[k][L][t] = out[L][t]
        if k == j:
            foz_out[t] = fh[t]
    a, b = ka.fit(set()), kb.fit(set())
    lag = {z: np.round((lambda u: (u * np.arange(len(u))).sum() / max(u.sum(), 1e-9))(a[i * len(hu):(i + 1) * len(hu)] @ hu)) for i, z in enumerate(rio.UP)}
    good = pd.notna(lb)
    foz_err = {}
    for i, t in enumerate((24, 48)):
        y = ya[np.clip(pos + t, 0, n - 1)]
        m = good & np.isfinite(y) & np.isfinite(foz_out[:, i]) & (np.maximum(y, f0) > 4000)
        foz_err[t] = (float(np.mean(abs(foz_out[m, i] - y[m]))), float(np.mean(abs(f0[m] - y[m]))))
    log(f"  tempo médio até a Foz (h): {lag}; erro da Foz >4000 m³/s, previsto × repetir: "
        + "; ".join(f"{t} h {v[0]:.0f} × {v[1]:.0f}" for t, v in foz_err.items()))
    return pred


def atraso_capacity(area) -> float:
    era5 = rain.zone_rain("era5", "precipitation")
    return onda.capacity_from_balance(era5 if era5.index.tz is not None else era5.tz_localize("UTC"), area)


def main() -> int:
    log = lambda m: print(m, flush=True)
    variants = [(RIVER_UP, PHYS_UP, True), (TWO, PHYS_TWO, True)] if "--so-hj" in sys.argv else [
        (RIVER, PHYS, False), (RIVER_UP, PHYS_UP, True), (TWO, PHYS_TWO, True)]
    truth = sys.argv[sys.argv.index("--teto") + 1] if "--teto" in sys.argv else ""
    if truth:
        variants = [(RIVER_UP, PHYS_UP, True)]
    first = first_observation()
    folds = fl.build_folds(first)
    base = emissions.build(first, config.HOLDOUT_START)
    if base.index.max() >= config.HOLDOUT_START:
        raise RuntimeError("emissão do holdout entrou no experimento")
    labels = fl.assign(base.index, folds, horizon_h=72).to_numpy()
    since = np.asarray(base.index >= config.FORECAST_RAIN_START)
    grid = pd.date_range(START, config.HOLDOUT_START + pd.Timedelta(hours=config.MAX_LEAD), freq="h")
    h0 = base.h0.to_numpy(float)
    weight = ladder.weights(h0, (base.h0 - base.h_prev6).to_numpy(float))
    dq = methods.foz_dq(base)
    phys = {name: physics(base, folds, labels, since, grid, up, config.HOLDOUT_START, log, name == TWO, truth) for name, _, up in variants}
    with np.load(atraso.ROOT / "data" / "processed" / "backtest" / "atraso" / "previsoes.npz") as z:
        old = {k: z[k] for k in z.files}
    at = {lead: j for j, lead in enumerate(config.LEADS)}
    names = [f.name for f in folds if ((labels == f.name) & since).any()]
    tasks, keys = [], []
    for lead in LEADS:
        x0 = fase4b.feature_matrix(ladder.lead_frame(base, lead, dq[:, at[lead]]), None)[0]
        y = base[f"y_{lead}"].to_numpy(float) - h0
        for name, _, _ in variants:
            for k in names:
                extra = np.full(len(base), np.nan)
                extra[since] = phys[name][k][lead] - h0[since]
                x = np.column_stack([x0, extra])
                train = fl.train_mask(base.index, folds, k) & since & np.isfinite(y) & np.isfinite(extra)
                test = np.flatnonzero((labels == k) & since & np.isfinite(extra))
                keys.append((name, lead, k, test))
                tasks.append(delayed(atraso_fit)(x[train], y[train], weight[train], x[test]))
    done = Parallel(n_jobs=10, max_nbytes="1M")(tasks)
    ev, observed = atraso.events(config.FORECAST_RAIN_START, config.HOLDOUT_START), data.ana_observed("74720000")
    blocks, save = {}, {"index": base.index.asi8}
    for lead in LEADS:
        obs = base[f"y_{lead}"].to_numpy(float)
        with np.load(ladder.lead_path(lead)) as z:
            if not np.array_equal(z["index"], base.index.asi8):
                raise RuntimeError(f"cache do M1 em {lead} h não casa com as emissões")
            ref = np.asarray(z["m1_ecmwf__point" if lead in (48, 60, 72) else "m1__point"], float)
        preds = {atraso.REF: ref, atraso.SHADOW: old[f"{atraso.SHADOW}__{lead}"]}
        for name, only, _ in variants:
            p, f = np.full(len(base), np.nan), np.full(len(base), np.nan)
            for (nm, L, k, test), v in zip(keys, done):
                if nm == name and L == lead:
                    p[test] = h0[test] + v
            for k in names:
                t = labels[since] == k
                f[np.flatnonzero(since)[t]] = phys[name][k][lead][t]
            preds[name], preds[only] = p, f
            save[f"{name}__{lead}"], save[f"{only}__{lead}"] = p, f
        if PHYS_UP in preds:
            preds[REGIME] = save[f"{REGIME}__{lead}"] = rio.by_regime(preds[PHYS_UP], preds[atraso.SHADOW], h0)
        blocks[str(lead)] = atraso.measures(preds, base.index, lead, obs, h0, labels, since, ev, observed)
        log(f"\n{lead} h  n {blocks[str(lead)]['n']}, {len(blocks[str(lead)]['cheias'])} cheias")
        for n, v in blocks[str(lead)]["versoes"].items():
            log(f"  {n:20s} faixa {v['faixa']:5.0f}  descida {v['descida']:5.0f}  atraso {v['atraso_h']:4.0f} h  baixo {v['baixo']:4.0f}  "
                f"falso {v['alarme_falso_h']:3d} h  perdidas {v['perdidas_h']:3d} h  mai/24 {v['faixa_mai2024']:4.0f}  {({k[-4:]: round(x) for k, x in v['por_fold'].items()})}")
    judged = tuple(n for n, _, _ in variants) + (REGIME,)
    dec = atraso.verdict(blocks, judged)
    for n in judged:
        log(f"{n}: passa={dec[n]['passa']} {dec[n]['checagens']}")
    if not truth:
        np.savez_compressed(PREDS, **save)
    out = NUMBERS.with_name(f"rio_teto_{truth}.json") if truth else NUMBERS
    out.write_text(json.dumps({"blocos": blocks, "decisao": dec}, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return 0


def atraso_fit(x, y, w, x_test):
    from src.models import linear_quantile

    fill = np.nan_to_num(np.nanmedian(x, axis=0))
    model = linear_quantile.fit(np.where(np.isnan(x), fill, x), y, (0.5,), w)
    return model.predict(np.where(np.isnan(x_test), fill, x_test))[:, 0]


if __name__ == "__main__":
    raise SystemExit(main())
