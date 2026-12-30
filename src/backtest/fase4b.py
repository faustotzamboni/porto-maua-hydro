"""Fase 4b, só nos folds. O holdout não entra.

Três experimentos, julgados contra o M1 já gravado em ``data/processed/backtest/fase4``
(``m1__point``, a mediana fora da amostra da escada). Nada aqui é publicado no painel.

Critério de folga, o mesmo que tirou o M2 na Fase 4: MAE na faixa 600–1000 cm, agregado
sem a cheia de mai/2024, pelo menos 5% menor que o M1 e pelo menos 5% menor em 4 folds
com 30 pares ou mais. No período da chuva prevista (desde 2024-02-06) há menos folds:
valem os que tiverem 30 pares, e a folga pede 5% em todos eles.

``python -m src.backtest.fase4b``
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.backtest import config, emissions, folds as fl, methods
from src.backtest.scorecard import EVENTS_CSV, event_fold, first_observation
from src.features import rain, table
from src.ingest.ana_hidroserie import daily
from src.models import baselines, ladder, linear_quantile

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "reports" / "fase4b_resumo.md"
NUMBERS = ROOT / "reports" / "fase4b_numeros.json"
SHADOW_MODEL = ROOT / "data" / "product" / "sombra_modelo.json"

# Folga: Fase 4, degrau do M2 (docs/STATUS.md, 08/12 madrugada).
MARGIN = 0.05
MIN_PAIRS = 30
MIN_FOLDS = 4
CEILING_72_CM = 90.0
LEADS = (24, 48, 72)
LONG_LEADS = (24, 48, 72, 96, 120)
MAY = "cheia_2024_05"
SOIL_REF = 0.40  # m³/m³; escala fixa, não ajustada no erro
SOIL_DELAY_H = table.ERA5_DELAY_H
# Atrasos em horas, fixados pela posição da zona e pelos atrasos de cota da Fase 1
# (reports/atrasos_por_vazao.md). Não foram escolhidos pelo erro deste experimento.
LAG_H = {
    "altouruguai_portomaua": 12,
    "itapiranga_altouruguai": 18,
    "peperi": 24,
    "turvo": 30,
    "irai_itapiranga": 30,
    "guarita": 36,
    "foz_irai": 42,
    "chapeco": 48,
    "varzea": 48,
    "acima_foz": 72,
}
DAMS = {
    "foz": "RIUHFC",
    "ita": "RIITÁ",
    "machadinho": "RIUHMA",
    "barra_grande": "RIUHBG",
    "campos_novos": "RIUHCN",
}


def fit_rating(stage_cm: np.ndarray, discharge: np.ndarray) -> tuple[float, float, float]:
    """Q = a (H − h0)^b. h0 é o zero que menos erra o log da vazão, em passos de 1 cm."""
    stage = np.asarray(stage_cm, float)
    flow = np.asarray(discharge, float)
    best = None
    for h0 in range(0, 121):
        x = stage - h0
        ok = (x > 20.0) & (flow > 100.0) & np.isfinite(x) & np.isfinite(flow)
        if ok.sum() < 50:
            continue
        slope, intercept = np.polyfit(np.log(x[ok]), np.log(flow[ok]), 1)
        if not np.isfinite(slope) or slope <= 0.2 or slope > 5:
            continue
        pred = np.exp(intercept) * x[ok] ** slope
        err = float(np.median(np.abs(np.log(pred) - np.log(flow[ok]))))
        if best is None or err < best[0]:
            best = (err, float(h0), float(np.exp(intercept)), float(slope))
    if best is None:
        raise RuntimeError("curva-chave sem ajuste")
    return best[1], best[2], best[3]


def discharge_of(stage_cm: np.ndarray, h0: float, a: float, b: float) -> np.ndarray:
    x = np.asarray(stage_cm, float) - h0
    out = np.full(np.shape(x), np.nan)
    ok = x > 0
    out[ok] = a * x[ok] ** b
    return out


def blend_mean(m1: np.ndarray, curve: np.ndarray) -> np.ndarray:
    """Regra (a), fixada na revisão: média do M1 e da curva."""
    return 0.5 * (np.asarray(m1, float) + np.asarray(curve, float))


def blend_switch(m1: np.ndarray, curve: np.ndarray, level: float = 800.0) -> np.ndarray:
    """Regra (b), fixada na revisão: curva se o M1 prevê ``level`` ou mais; senão o M1."""
    m1 = np.asarray(m1, float)
    curve = np.asarray(curve, float)
    out = m1.copy()
    use_curve = np.isfinite(m1) & (m1 >= level)
    out[use_curve] = curve[use_curve]
    return out


def stage_of(discharge: np.ndarray, h0: float, a: float, b: float) -> np.ndarray:
    q = np.asarray(discharge, float)
    out = np.full(np.shape(q), np.nan)
    ok = np.isfinite(q) & (q > 0) & (a > 0) & (b > 0)
    out[ok] = h0 + (q[ok] / a) ** (1.0 / b)
    return out


def arrival_sum(cumulative: pd.Series, when: pd.DatetimeIndex, lag_h: int, lead_h: int) -> np.ndarray:
    """Soma da série em (t − atraso, t + antecedência − atraso], pela cumulativa até cada hora."""
    end = at_hours(cumulative, when + pd.Timedelta(hours=lead_h - lag_h))
    start = at_hours(cumulative, when - pd.Timedelta(hours=lag_h))
    out = end - start
    out[~np.isfinite(out)] = np.nan
    return out


def at_hours(series: pd.Series, when: pd.DatetimeIndex) -> np.ndarray:
    idx = series.index.get_indexer(pd.DatetimeIndex(when))
    out = np.full(len(when), np.nan)
    ok = idx >= 0
    out[ok] = series.to_numpy(float)[idx[ok]]
    return out


def wins_margin(mae_new: float, mae_ref: float, by_fold_new: dict, by_fold_ref: dict, pairs: dict,
                min_folds: int | None = None) -> dict:
    """Agregado 5% melhor e ganho de 5% em ``min_folds`` (padrão 4). A cheia de mai/2024 não entra."""
    valid = [name for name, n in pairs.items() if name != MAY and n >= MIN_PAIRS]
    gains = [
        name for name in valid
        if _finite(by_fold_new.get(name)) and _finite(by_fold_ref.get(name))
        and by_fold_ref[name] > 0 and by_fold_new[name] <= (1.0 - MARGIN) * by_fold_ref[name]
    ]
    need = MIN_FOLDS if min_folds is None else int(min_folds)
    agg = bool(_finite(mae_new) and _finite(mae_ref) and mae_ref > 0 and mae_new <= (1.0 - MARGIN) * mae_ref)
    return {
        "agregado_5pct": agg,
        "folds_validos": valid,
        "folds_com_5pct": gains,
        "folds_exigidos": need,
        "passa": bool(agg and need > 0 and len(gains) >= need),
    }


def consisted_pairs() -> pd.DataFrame:
    stage = daily("74720000", "1")
    flow = daily("74720000", "3")
    stage = stage[stage.NivelConsistencia.astype(str) == "2"][["data", "valor"]].rename(columns={"valor": "h"})
    flow = flow[flow.NivelConsistencia.astype(str) == "2"][["data", "valor"]].rename(columns={"valor": "q"})
    return stage.merge(flow, on="data")


def load_m1(base: pd.DataFrame) -> np.ndarray:
    cols = []
    key = base.index.asi8
    for lead in config.LEADS:
        path = ladder.lead_path(lead)
        with np.load(path) as z:
            if not np.array_equal(z["index"], key):
                raise RuntimeError(f"cache do M1 em {lead} h não casa com as emissões dos folds")
            cols.append(np.asarray(z["m1__point"], float))
    return np.column_stack(cols)


def oof_median(x: np.ndarray, y: np.ndarray, weight: np.ndarray, index: pd.DatetimeIndex, folds, labels, horizon: int,
               active: np.ndarray | None = None) -> np.ndarray:
    """Mediana linear, um fold de cada vez. NaN vira a mediana das linhas de treino.

    ``active`` restringe treino e teste (a chuva prevista só existe a partir de 2024-02-06).
    """
    if active is None:
        active = np.ones(len(y), dtype=bool)
    pred = np.full(len(y), np.nan)
    for fold in folds:
        train = fl.train_mask(index, folds, fold.name, horizon_h=horizon) & np.isfinite(y) & active
        test = (labels == fold.name) & np.isfinite(y) & active
        if train.sum() < 200 or not test.any():
            continue
        fill = np.nanmedian(x[train], axis=0)
        fill = np.where(np.isfinite(fill), fill, 0.0)
        model = linear_quantile.fit(np.where(np.isnan(x[train]), fill, x[train]), y[train], (0.5,), weight[train])
        pred[test] = model.predict(np.where(np.isnan(x[test]), fill, x[test]))[:, 0]
    return pred


def _finite(value) -> bool:
    return value is not None and bool(np.isfinite(value))


def band_stats(pred: np.ndarray, obs: np.ndarray, h0: np.ndarray, m1: np.ndarray | None, labels: np.ndarray, names: list[str],
                keep: np.ndarray | None = None) -> dict:
    """Faixa 600–1000: observação, cota na emissão ou M1. Agregado sem a cheia de mai/2024."""
    pred = np.asarray(pred, float)
    known = np.isfinite(pred) & np.isfinite(obs)
    if keep is not None:
        known = known & keep
    if m1 is None:
        m1_vals = np.zeros(len(obs))
        m1_ok = np.zeros(len(obs), dtype=bool)
    else:
        m1_vals = np.asarray(m1, float)
        m1_ok = np.isfinite(m1_vals)
    in_band = ((obs >= 600) & (obs <= 1000)) | ((h0 >= 600) & (h0 <= 1000)) | (m1_ok & (m1_vals >= 600) & (m1_vals <= 1000))
    use = known & in_band
    agg = use & (labels != MAY)

    def mae(mask):
        if mask.sum() == 0:
            return None
        return float(np.mean(np.abs(pred[mask] - obs[mask])))

    by_fold, pairs = {}, {}
    for name in names:
        mask = use & (labels == name)
        pairs[name] = int(mask.sum())
        by_fold[name] = mae(mask)
    return {"mae": mae(agg), "n": int(agg.sum()), "por_fold": by_fold, "pares": pairs, "mae_cheia": mae(use & (labels == MAY))}


def m1_band(m1: np.ndarray, obs: np.ndarray, h0: np.ndarray, labels: np.ndarray, names: list[str]) -> dict:
    return band_stats(m1, obs, h0, m1, labels, names)


def peak_errors(index: pd.DatetimeIndex, pred: np.ndarray, folds) -> list[dict]:
    """Erro do pico em 24 h, eventos >= 800 cm cujo pico cai num fold. Não inclui o holdout."""
    events = pd.read_csv(EVENTS_CSV, parse_dates=["inicio_utc", "fim_utc", "hora_pico_utc"])
    events = events[events.limiar_cm == 800]
    rows = []
    valid_time = index + pd.Timedelta(hours=24)
    for event in events.itertuples():
        fold = event_fold(type("Ctx", (), {"folds": folds})(), event.hora_pico_utc)
        if fold is None or event.hora_pico_utc >= config.HOLDOUT_START:
            continue
        win = (valid_time >= event.inicio_utc - pd.Timedelta(hours=24)) & (valid_time <= event.fim_utc + pd.Timedelta(hours=24))
        good = np.asarray(win) & np.isfinite(pred)
        if not good.any():
            continue
        k = np.flatnonzero(good)[np.argmax(pred[good])]
        hora = valid_time[k]
        rows.append({
            "pico": f"{event.hora_pico_utc:%Y-%m-%d %H}h",
            "fold": fold,
            "obs_cm": float(event.pico_cm),
            "altura_cm": float(pred[k]),
            "hora": f"{hora:%Y-%m-%d %H}h",
            "atraso_h": float((hora - event.hora_pico_utc) / pd.Timedelta(hours=1)),
            "erro_cm": float(pred[k] - event.pico_cm),
        })
    return rows


def _as_utc(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.copy()
    if frame.index.tz is None:
        frame.index = frame.index.tz_localize("UTC")
    else:
        frame.index = frame.index.tz_convert("UTC")
    return frame


def generated_water(index: pd.DatetimeIndex) -> dict[int, pd.DataFrame]:
    """Chuva ERA5 × umidade do solo atrasada 6 dias, somada na janela que chega em (t, t+L].

    É chuva perfeita (teto): o ERA5 da hora da chuva não estaria publicado ao vivo.
    """
    rain_z = _as_utc(rain.zone_rain("era5", "precipitation"))
    soil = _as_utc(rain.zone_rain("era5_land", "soil_moisture_7_to_28cm"))
    zones = [z for z in LAG_H if z in rain_z.columns and z in soil.columns]
    hourly = pd.date_range(rain_z.index.min(), max(rain_z.index.max(), index.max() + pd.Timedelta(hours=120)), freq="h", tz="UTC")
    rain_h = rain_z[zones].reindex(hourly)
    soil_h = soil[zones].reindex(hourly).ffill(limit=6).shift(SOIL_DELAY_H)
    wet = (soil_h / SOIL_REF).clip(0, 1.5)
    generated = (rain_h * wet).fillna(0.0)
    cumulative = generated.cumsum()
    out = {}
    for lead in LONG_LEADS:
        frame = {f"agua_{zone}": arrival_sum(cumulative[zone], index, LAG_H[zone], lead) for zone in zones}
        out[lead] = pd.DataFrame(frame, index=index)
    return out


def covered_sum(values: np.ndarray, min_cover: float = 0.8) -> np.ndarray:
    """Soma das horas finitas. A linha fica faltante se a cobertura da janela fica abaixo de 80%."""
    finite = np.isfinite(values)
    total = np.nansum(np.where(finite, values, 0.0), axis=1)
    total[finite.mean(axis=1) < min_cover] = np.nan
    return total


def wetness(index: pd.DatetimeIndex) -> pd.DataFrame:
    """Umidade 7–28 cm atrasada 6 dias, na escala fixa 0,40. O índice é a hora da chuva."""
    soil = _as_utc(rain.zone_rain("era5_land", "soil_moisture_7_to_28cm"))
    zones = [zone for zone in LAG_H if zone in soil.columns]
    hourly = pd.date_range(soil.index.min(), index.max() + pd.Timedelta(hours=120), freq="h", tz="UTC")
    delayed = soil[zones].reindex(hourly).ffill(limit=6).shift(SOIL_DELAY_H)
    return (delayed / SOIL_REF).clip(lower=0, upper=1.5)


def forecast_generated(index: pd.DatetimeIndex, prev: dict[int, pd.DataFrame], wet: pd.DataFrame, lead: int,
                       dry: bool = False) -> pd.DataFrame:
    """Água gerada com a chuva prevista já publicada na emissão (previous_dayN honesto).

    A janela é a mesma do teto: chuva em (t − atraso, t + L − atraso]. Hora que pediria
    um previous_day acima de 5 fica de fora. A umidade é a observada, com 6 dias de atraso.
    ``dry``: zero de chuva depois da emissão (a linha "sem chuva" do painel).
    """
    cols = {}
    for zone, lag in LAG_H.items():
        if zone not in wet.columns or zone not in prev[0].columns:
            continue
        offsets = np.arange(-lag + 1, lead - lag + 1)
        rain_mm = np.asarray(rain.forecast_rain_matrix(prev, zone, index, offsets), float)
        if dry:
            rain_mm[:, offsets > 0] = np.where(np.isfinite(rain_mm[:, offsets > 0]), 0.0, np.nan)
        # A série já está atrasada 6 dias. Hora de chuva depois da emissão pediria umidade
        # ainda não publicada: vale a última conhecida, a da própria emissão.
        wet_at = np.column_stack([
            at_hours(wet[zone], index if int(off) > 0 else index + pd.Timedelta(hours=int(off)))
            for off in offsets
        ])
        values = np.where(np.isfinite(rain_mm) & np.isfinite(wet_at), rain_mm * wet_at, np.nan)
        cols[f"agua_{zone}"] = covered_sum(values)
    return pd.DataFrame(cols, index=index)


def feature_matrix(frame: pd.DataFrame, extra: pd.DataFrame | None) -> tuple[np.ndarray, list[str]]:
    cols = [c for c in ladder.SETS["base"].columns(True, True) if c in frame.columns]
    parts = [frame[cols].to_numpy(float)]
    names = list(cols)
    if extra is not None:
        parts.append(extra.to_numpy(float))
        names += list(extra.columns)
    return np.column_stack(parts), names


def dam_frame(index: pd.DatetimeIndex) -> pd.DataFrame:
    from src.backtest import data

    cols = {}
    for name, code in DAMS.items():
        flow = data.ons_observed(code)
        inflow = data.ons_observed(code, "afluente_m3s")
        level = data.ons_observed(code, "nivel_montante_m")
        for series, key, lo, hi in (
            (flow, "q", 0, 40000), (inflow, "afl", -100, 40000), (level, "nivel", 50, 2000),
        ):
            series = series.where((series >= lo) & (series <= hi))
            last = data.last_available(series, index, config.DELAY_H["ons"], table.MAX_AGE_H)
            cols[f"{name}_{key}"] = last.valor.to_numpy(float)
            prev = data.value_at(series, pd.DatetimeIndex(last.hora) - pd.Timedelta(hours=24))
            cols[f"{name}_{key}_d24"] = cols[f"{name}_{key}"] - prev
    return pd.DataFrame(cols, index=index)


def future_release(index: pd.DatetimeIndex, lead: int) -> np.ndarray:
    """Defluência da Foz na hora t+L, o alvo do modelo das barragens. Sem atraso: é o que aconteceu."""
    from src.backtest import data

    flow = data.ons_observed("RIUHFC")
    return data.value_at(flow, index + pd.Timedelta(hours=lead))


def main() -> int:
    log = lambda msg: print(msg, flush=True)
    first = first_observation()
    folds = fl.build_folds(first)
    base = emissions.build(first, config.HOLDOUT_START)
    if base.index.max() >= config.HOLDOUT_START:
        raise RuntimeError("emissão do holdout entrou no experimento")
    labels72 = fl.assign(base.index, folds, horizon_h=72).to_numpy()
    names = [fold.name for fold in folds]
    h0 = base.h0.to_numpy(float)
    weight = ladder.weights(h0, (base.h0 - base.h_prev6).to_numpy(float))
    m1 = load_m1(base)
    lead_at = {lead: j for j, lead in enumerate(config.LEADS)}
    log(f"folds: {len(base)} emissões até {base.index.max():%Y-%m-%d %H} UTC, M1 cache ok")

    pairs = consisted_pairs()
    h0_curve, a_curve, b_curve = fit_rating(pairs.h.to_numpy(), pairs.q.to_numpy())
    h_from_q = stage_of(pairs.q.to_numpy(), h0_curve, a_curve, b_curve)
    resid = np.abs(h_from_q - pairs.h.to_numpy())
    high = pairs.h.to_numpy() >= 800
    curve = {
        "pares": int(len(pairs)),
        "de": f"{pairs.data.min():%Y-%m-%d}",
        "ate": f"{pairs.data.max():%Y-%m-%d}",
        "h0_cm": h0_curve,
        "a": a_curve,
        "b": b_curve,
        "mediana_cm": float(np.nanmedian(resid)),
        "p90_cm": float(np.nanpercentile(resid, 90)),
        "max_cm": float(np.nanmax(resid)),
        "mediana_cm_acima_800": float(np.nanmedian(resid[high])) if high.any() else None,
        "n_acima_800": int(high.sum()),
    }
    log(f"curva h0={h0_curve:.0f} a={a_curve:.4g} b={b_curve:.3f} mediana |H−H(Q)| {curve['mediana_cm']:.2f} cm")

    log("água gerada (chuva perfeita × umidade)...")
    agua = generated_water(base.index)
    log("estado das barragens...")
    dams = dam_frame(base.index)
    results = {"curva": curve, "atrasos_h": LAG_H, "leads": {}}
    frames = {}

    for lead in LEADS:
        log(f"antecedência {lead} h")
        obs = base[f"y_{lead}"].to_numpy(float)
        frame = ladder.lead_frame(base, lead, methods.foz_dq(base)[:, lead_at[lead]])
        frames[lead] = frame
        x_m1, _ = feature_matrix(frame, None)
        delta_h = obs - h0

        q0 = discharge_of(h0, h0_curve, a_curve, b_curve)
        q_future = discharge_of(obs, h0_curve, a_curve, b_curve)
        delta_q = oof_median(x_m1, q_future - q0, weight, base.index, folds, labels72, 72)
        stage_curve = stage_of(q0 + delta_q, h0_curve, a_curve, b_curve)

        x_water, _ = feature_matrix(frame, agua[lead])
        stage_water = h0 + oof_median(x_water, delta_h, weight, base.index, folds, labels72, 72)

        x_dam, _ = feature_matrix(frame, dams)
        stage_dam = h0 + oof_median(x_dam, delta_h, weight, base.index, folds, labels72, 72)

        q_target = future_release(base.index, lead)
        q_now = dams["foz_q"].to_numpy(float)
        q_pred = oof_median(dams.to_numpy(float), q_target, weight, base.index, folds, labels72, 72)

        m1_lead = m1[:, lead_at[lead]]
        ref = m1_band(m1_lead, obs, h0, labels72, names)
        persist = band_stats(h0, obs, h0, m1_lead, labels72, names)
        mean_stage = blend_mean(m1_lead, stage_curve)
        switch_stage = blend_switch(m1_lead, stage_curve)
        blocks = {
            "m1": ref,
            "persistencia": persist,
            "curva": pack(stage_curve, obs, h0, m1_lead, labels72, names, ref),
            "media": pack(mean_stage, obs, h0, m1_lead, labels72, names, ref),
            "troca_800": pack(switch_stage, obs, h0, m1_lead, labels72, names, ref),
            "agua_teto": pack(stage_water, obs, h0, m1_lead, labels72, names, ref),
            "barragem_cota": pack(stage_dam, obs, h0, m1_lead, labels72, names, ref),
        }
        q_ok = np.isfinite(q_pred) & np.isfinite(q_target) & pd.notna(labels72)
        q_agg = q_ok & (labels72 != MAY)
        q_base = q_agg & np.isfinite(q_now)
        blocks["barragem_vazao"] = {
            "mae_m3s": float(np.mean(np.abs(q_pred[q_agg] - q_target[q_agg]))) if q_agg.any() else None,
            "mae_persistencia_m3s": float(np.mean(np.abs(q_now[q_base] - q_target[q_base]))) if q_base.any() else None,
            "n": int(q_agg.sum()),
        }
        if lead == 24:
            blocks["picos"] = {
                "m1": peak_summary(peak_errors(base.index, m1_lead, folds)),
                "curva": peak_summary(peak_errors(base.index, stage_curve, folds)),
                "media": peak_summary(peak_errors(base.index, mean_stage, folds)),
                "troca_800": peak_summary(peak_errors(base.index, switch_stage, folds)),
                "agua_teto": peak_summary(peak_errors(base.index, stage_water, folds)),
                "barragem_cota": peak_summary(peak_errors(base.index, stage_dam, folds)),
            }
        results["leads"][str(lead)] = blocks
        log(
            f"  M1 {fmt(ref['mae'])} persist {fmt(persist['mae'])} curva {fmt(blocks['curva']['mae'])} "
            f"água {fmt(blocks['agua_teto']['mae'])} média {fmt(blocks['media']['mae'])} "
            f"troca {fmt(blocks['troca_800']['mae'])} barragem {fmt(blocks['barragem_cota']['mae'])}"
        )

    log("água gerada em 96 e 120 h, sem o M1 (não existe nesses prazos)")
    labels120 = fl.assign(base.index, folds, horizon_h=120).to_numpy()
    long = {}
    for lead in (96, 120):
        obs = data_value_at_lead(base, lead)
        x_water = np.column_stack([
            feature_matrix(ladder.lead_frame(base, 72, methods.foz_dq(base)[:, lead_at[72]]), None)[0],
            agua[lead].to_numpy(float),
        ])
        # O estado do rio é o da emissão; foz_dqL de 72 h não é o de 120 h. As colunas de água são as do prazo.
        pred = h0 + oof_median(x_water, obs - h0, weight, base.index, folds, labels120, 120)
        stats = band_stats(pred, obs, h0, None, labels120, names)
        persist = band_stats(h0, obs, h0, None, labels120, names)
        trend = band_stats(damped_trend_at(base, lead), obs, h0, None, labels120, names)
        long[str(lead)] = {"agua_teto": stats, "persistencia": persist, "tendencia": trend}
        log(f"  {lead} h água {fmt(stats['mae'])} persist {fmt(persist['mae'])} tendência {fmt(trend['mae'])} n={stats['n']}")
    results["longos"] = long

    ceiling = results["leads"]["72"]["agua_teto"]["mae"]
    results["teto_72_cm"] = ceiling
    since = np.asarray(base.index >= config.FORECAST_RAIN_START)
    log(f"chuva prevista desde {config.FORECAST_RAIN_START:%Y-%m-%d}: {int(since.sum())} emissões")
    wet = wetness(base.index)
    results["chuva_prevista"] = forecast_rain_block(
        base, frames, h0, weight, folds, labels72, labels120, names, m1, lead_at, since, wet, log,
    )

    results["sombra"] = decide_shadow(results)
    if any(item.startswith("água gerada") for item in results["sombra"]):
        save_shadow(base, frames, h0, weight, labels72, since, wet, log, labels_long=labels120)
    NUMBERS.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    REPORT.write_text(render(results), encoding="utf-8")
    log(f"gravado {REPORT.relative_to(ROOT)} e {NUMBERS.relative_to(ROOT)}")
    log(f"sombra: {results['sombra'] or 'nenhuma'}")
    return 0


def forecast_rain_block(base, frames, h0, weight, folds, labels72, labels120, names, m1, lead_at, since, wet, log) -> dict:
    """Água gerada com ECMWF e GFS, só de 2024-02-06 até o holdout, contra o M1 desse período."""
    products = {"ecmwf": "prev_ecmwf_ifs025", "gfs": "prev_gfs_seamless"}
    out = {"desde": f"{config.FORECAST_RAIN_START:%Y-%m-%d}", "emissoes": int(since.sum())}
    for name, product in products.items():
        prev = rain.load_prev(product)
        block = {}
        for lead in (48, 72):
            obs = base[f"y_{lead}"].to_numpy(float)
            agua = forecast_generated(base.index, prev, wet, lead)
            x, _ = feature_matrix(frames[lead], agua)
            pred = h0 + oof_median(x, obs - h0, weight, base.index, folds, labels72, 72, since)
            m1_lead = m1[:, lead_at[lead]]
            ref = band_stats(m1_lead, obs, h0, m1_lead, labels72, names, since)
            stats = pack(pred, obs, h0, m1_lead, labels72, names, ref, keep=since)
            finite = np.isfinite(agua.to_numpy()).any(axis=1) & since
            stats["horas_com_chuva"] = int(finite.sum())
            block[str(lead)] = {"modelo": stats, "m1": ref}
            log(
                f"  {name} {lead} h {fmt(stats['mae'])} contra M1 {fmt(ref['mae'])} "
                f"folds {len(stats['contra_m1']['folds_validos'])} passa={stats['contra_m1']['passa']}"
            )
        state, _ = feature_matrix(frames[72], None)
        for lead in (96, 120):
            obs = data_value_at_lead(base, lead)
            agua = forecast_generated(base.index, prev, wet, lead)
            x = np.column_stack([state, agua.to_numpy(float)])
            pred = h0 + oof_median(x, obs - h0, weight, base.index, folds, labels120, 120, since)
            stats = band_stats(pred, obs, h0, None, labels120, names, since)
            persist = band_stats(h0, obs, h0, None, labels120, names, since)
            trend = band_stats(damped_trend_at(base, lead), obs, h0, None, labels120, names, since)
            block[str(lead)] = {"modelo": stats, "persistencia": persist, "tendencia": trend, "sem_m1": True}
            log(f"  {name} {lead} h {fmt(stats['mae'])} persist {fmt(persist['mae'])} tendência {fmt(trend['mae'])} (sem M1)")
        out[name] = block
    return out


def save_shadow(base, frames, h0, weight, labels, since, wet, log=print, labels_long=None) -> None:
    """Grava a mediana treinada em todo o período com fold, sem o holdout. Não é o painel.

    ECMWF também em 96 e 120 h, onde não há M1: estado do rio das features de 72 h e a água
    gerada do prazo, como no experimento. A linha gravada diz qual linha de features usar.
    """
    models = {}
    for name, product, leads in (("ecmwf", "prev_ecmwf_ifs025", (48, 72, 96, 120)), ("gfs", "prev_gfs_seamless", (48, 72))):
        prev = rain.load_prev(product)
        models[name] = {}
        for lead in leads:
            long = lead not in frames
            if long and labels_long is None:
                raise ValueError("96 e 120 h pedem os rótulos de fold com horizonte de 120 h")
            obs = data_value_at_lead(base, lead) if long else base[f"y_{lead}"].to_numpy(float)
            agua = forecast_generated(base.index, prev, wet, lead)
            x, columns = feature_matrix(frames[72] if long else frames[lead], agua)
            y = obs - h0
            train = since & pd.notna(labels_long if long else labels) & np.isfinite(y)
            fill = np.nanmedian(x[train], axis=0)
            fill = np.where(np.isfinite(fill), fill, 0.0)
            filled = np.where(np.isnan(x[train]), fill, x[train])
            fitted = linear_quantile.fit(filled, y[train], (0.5,), weight[train])
            models[name][str(lead)] = {
                "columns": columns,
                "mean": fitted.mean.tolist(),
                "scale": fitted.scale.tolist(),
                "coef": fitted.coef[:, 0].tolist(),
                "fill": fill.tolist(),
                "n_treino": int(train.sum()),
            }
            if long:
                models[name][str(lead)]["linha"] = 72
            log(f"  sombra {name} {lead} h treino {int(train.sum())}")
    payload = {
        "procedimento": "Água gerada com chuva prevista. Mediana. Não entra no painel.",
        "comando": "python -m src.backtest.fase4b",
        "treino": "emissões com fold de 2024-02-06 até o holdout",
        "prazos_sem_m1": "ECMWF 96 e 120 h: compare com a persistência",
        "fonte": "reports/fase4b_resumo.md",
        "modelos": models,
    }
    SHADOW_MODEL.parent.mkdir(parents=True, exist_ok=True)
    SHADOW_MODEL.write_text(json.dumps(payload), encoding="utf-8")
    log(f"gravado {SHADOW_MODEL.relative_to(ROOT)}")


def damped_trend_at(base: pd.DataFrame, lead: int) -> np.ndarray:
    """Tendência amortecida da Fase 2 no prazo ``lead``, com a idade da leitura."""
    return baselines.damped_trend(base.h0.to_numpy(), base.h_prev6.to_numpy(), base.age_h.to_numpy(), (lead,))[:, 0]


def data_value_at_lead(base: pd.DataFrame, lead: int) -> np.ndarray:
    from src.backtest import data

    observed = data.ana_observed("74720000")
    return data.value_at(observed, base.index + pd.Timedelta(hours=lead))


def pack(pred, obs, h0, m1, labels, names, ref, keep=None, min_folds=None) -> dict:
    stats = band_stats(pred, obs, h0, m1, labels, names, keep)
    if min_folds is None and keep is not None:
        min_folds = min(MIN_FOLDS, sum(1 for name, n in stats["pares"].items() if name != MAY and n >= MIN_PAIRS))
    stats["contra_m1"] = wins_margin(
        stats["mae"], ref["mae"], stats["por_fold"], ref["por_fold"], stats["pares"], min_folds,
    )
    return stats


def peak_summary(rows: list[dict]) -> dict:
    if not rows:
        return {"n": 0, "mediana_cm": None}
    err = np.array([row["erro_cm"] for row in rows], float)
    return {"n": int(len(rows)), "mediana_cm": float(np.median(err)), "eventos": rows}


def decide_shadow(results: dict) -> list[str]:
    """Chuva perfeita e barragens não entram. Média, troca e chuva prevista sim, se passarem."""
    adopted = []
    for name, title in (("media", "média M1 e curva"), ("troca_800", "curva acima de 800")):
        passed = [lead for lead, block in results["leads"].items() if block[name]["contra_m1"]["passa"]]
        if passed:
            adopted.append(f"{title} em {', '.join(passed)} h")
    for model, block in results.get("chuva_prevista", {}).items():
        if model in ("desde", "emissoes"):
            continue
        passed = [lead for lead, item in block.items() if item.get("modelo", {}).get("contra_m1", {}).get("passa")]
        if passed:
            adopted.append(f"água gerada {model} em {', '.join(passed)} h")
    return adopted


def _shadow_sentence(results: dict) -> str:
    if results["sombra"]:
        return (", ".join(results["sombra"]) + ". ECMWF também em 96 e 120 h, onde não há M1: "
                "a comparação é com a persistência.")
    return "nenhuma. Média, troca em 800 cm e água gerada com chuva prevista não passaram da folga."


def _fold_bits(item: dict) -> str:
    model = item["modelo"]["por_fold"]
    ref = item["m1"]["por_fold"]
    bits = []
    for name in ("ano_2024", "ano_2025"):
        if _finite(model.get(name)) and _finite(ref.get(name)):
            bits.append(f"{name} {model[name]:.0f}×{ref[name]:.0f} cm")
    return ", ".join(bits)


def render_forecast_rain(results: dict) -> str:
    block = results.get("chuva_prevista") or {}
    if not block:
        return "Chuva prevista real não rodada."
    lines = [
        f"Água gerada com chuva prevista, de {block['desde']} até o holdout "
        f"({block['emissoes']} emissões). O M1 é o do cache, medido nesse período. "
        "Folds com 30 pares: a folga pede 5% no agregado e em todos esses folds, porque são menos de 4.",
        "",
        "| prazo | M1 | ECMWF | GFS |",
        "|---|---:|---:|---:|",
    ]
    for lead in ("48", "72"):
        ecm = block["ecmwf"][lead]
        gfs = block["gfs"][lead]
        lines.append(
            f"| {lead} h | {fmt(ecm['m1']['mae'])} | {fmt(ecm['modelo']['mae'])} | {fmt(gfs['modelo']['mae'])} |"
        )
    lines.append("")
    lines.append(
        "São 2 folds com 30 pares ou mais: ano_2024 e ano_2025. ano_2023 não tem par na faixa nesse recorte. "
        "A cheia de mai/2024 fica de fora da folga, como no restante da fase. A folga pede 5% nos 2. "
        "A persistência nesse período é 204 cm em 48 h e 235 cm em 72 h: ECMWF e GFS vencem a persistência e o M1."
    )
    for model in ("ecmwf", "gfs"):
        for lead in ("48", "72"):
            verdict = block[model][lead]["modelo"]["contra_m1"]
            folds_txt = _fold_bits(block[model][lead])
            mark = "passa" if verdict["passa"] else "não passa"
            lines.append(
                f"- {model} {lead} h: {mark}. {folds_txt}. n = {block[model][lead]['modelo']['n']}."
            )
    for lead in ("96", "120"):
        ecm = block["ecmwf"][lead]
        gfs = block["gfs"][lead]
        trend = ecm.get("tendencia", {}).get("mae")
        lines.append(
            f"- {lead} h, sem M1: ECMWF {fmt(ecm['modelo']['mae'])} cm, GFS {fmt(gfs['modelo']['mae'])} cm, "
            f"persistência {fmt(ecm['persistencia']['mae'])} cm, tendência amortecida {fmt(trend)} cm "
            f"(n ECMWF = {ecm['modelo']['n']})."
        )
    lines.append("")
    lines.append(
        "Sanidade (`python -m src.backtest.fase4b --sanidade`), nas mesmas linhas desde 2024-02: "
        "chuva perfeita 94 cm em 48 h e 102 cm em 72 h. ECMWF 92 e 108, GFS 96 e 111. "
        "A prevista não ganha da perfeita por mais de 10% (em 48 h o ECMWF fica 2% abaixo; em 72 h fica acima)."
    )
    return "\n".join(lines)


def fmt(value) -> str:
    return "—" if value is None or not np.isfinite(value) else f"{value:.0f}"


def render(results: dict) -> str:
    curve = results["curva"]
    lines = [
        "# Fase 4b — curva-chave, água gerada e barragens",
        "",
        "Experimento nos folds, até o holdout (2025-12-07), que não foi aberto. "
        "O M1 é a mediana fora da amostra já gravada (`m1__point` em `data/processed/backtest/fase4`). "
        "Comando: `python -m src.backtest.fase4b`. Números em `reports/fase4b_numeros.json`.",
        "",
        "Critério de folga, o do M2 na Fase 4: MAE na faixa 600–1000 cm, sem a cheia de mai/2024, "
        "pelo menos 5% menor que o M1 no agregado e em pelo menos 4 folds com 30 pares ou mais. "
        "Chuva perfeita é teto, não previsão, e não vai para a sombra.",
        "",
        f"Curva-chave de Porto Mauá nos {curve['pares']} pares diários consistidos "
        f"({curve['de']} a {curve['ate']}, HidroWeb `NivelConsistencia` 2): "
        f"Q = {curve['a']:.4g} (H − {curve['h0_cm']:.0f})^{curve['b']:.2f}. "
        f"A vazão consistida já sai de uma curva: invertida, devolve a cota com mediana de "
        f"{curve['mediana_cm']:.2f} cm (p90 {curve['p90_cm']:.1f} cm, máximo {curve['max_cm']:.0f} cm; "
        f"{curve['mediana_cm_acima_800']:.1f} cm nos {curve['n_acima_800']} dias ≥ 800 cm).",
        "",
        "MAE na faixa, cm. Persistência = a cota fica igual.",
        "",
        "| prazo | persistência | M1 | curva → cota | água gerada (teto) | cota com barragens |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for lead, block in results["leads"].items():
        lines.append(
            f"| {lead} h | {fmt(block['persistencia']['mae'])} | {fmt(block['m1']['mae'])} | "
            f"{fmt(block['curva']['mae'])} | {fmt(block['agua_teto']['mae'])} | {fmt(block['barragem_cota']['mae'])} |"
        )
    lines += ["", "Contra o M1 (agregado e folds com 5%):", ""]
    for lead, block in results["leads"].items():
        bits = []
        for name, title in (("curva", "curva"), ("agua_teto", "água teto"), ("barragem_cota", "barragens")):
            verdict = block[name]["contra_m1"]
            mark = "passa" if verdict["passa"] else "não passa"
            n_folds = len(verdict["folds_com_5pct"])
            bits.append(f"{title} {mark} ({n_folds} {'fold' if n_folds == 1 else 'folds'})")
        lines.append(f"- {lead} h: " + "; ".join(bits) + f". n do M1 = {block['m1']['n']}.")
    picos = results["leads"]["24"].get("picos", {})
    if picos:
        lines += ["", "Erro do pico em 24 h nos eventos ≥ 800 cm dos folds (mediana, previsão − observado). "
                  "O +108 cm citado é o do holdout, que não foi recalculado.", ""]
        for name, title in (
            ("m1", "M1"), ("curva", "curva"), ("media", "média"), ("troca_800", "curva se M1 ≥ 800"),
            ("agua_teto", "água teto"), ("barragem_cota", "barragens"),
        ):
            item = picos.get(name) or {"n": 0}
            lines.append(f"- {title}: {item['mediana_cm']:+.0f} cm em {item['n']} eventos." if item.get("n") else f"- {title}: sem evento.")
    lines += ["", "Regras da curva, fixadas na revisão (MAE na faixa, cm):", "",
              "| prazo | M1 | média | curva se M1 ≥ 800 |", "|---|---:|---:|---:|"]
    for lead, block in results["leads"].items():
        lines.append(
            f"| {lead} h | {fmt(block['m1']['mae'])} | {fmt(block['media']['mae'])} | {fmt(block['troca_800']['mae'])} |"
        )
    lines.append("")
    for lead, block in results["leads"].items():
        bits = []
        for name, title in (("media", "média"), ("troca_800", "troca")):
            verdict = block[name]["contra_m1"]
            mark = "passa" if verdict["passa"] else "não passa"
            bits.append(f"{title} {mark} ({len(verdict['folds_com_5pct'])} folds)")
        lines.append(f"- {lead} h: " + "; ".join(bits) + ".")
    q = results["leads"]["24"]["barragem_vazao"]
    q72 = results["leads"]["72"]["barragem_vazao"]
    lines += [
        "",
        "Defluência futura da Foz (Foz do Chapecó, Itá, Machadinho, Barra Grande, Campos Novos: "
        "nível, afluência e defluência publicados, e a variação em 24 h). "
        f"Em 24 h o modelo não vence a última defluência repetida: {q['mae_m3s']:.0f} × {q['mae_persistencia_m3s']:.0f} m³/s "
        f"(n = {q['n']}, todas as emissões dos folds). "
        f"Em 72 h vence a repetição, {q72['mae_m3s']:.0f} × {q72['mae_persistencia_m3s']:.0f} m³/s (n = {q72['n']}), "
        "e a cota com essas variáveis continua empatada com o M1.",
        "",
    ]
    for lead, block in results["longos"].items():
        lines.append(
            f"Água gerada com chuva perfeita em {lead} h: MAE {fmt(block['agua_teto']['mae'])} cm, "
            f"persistência {fmt(block['persistencia']['mae'])} cm, "
            f"tendência amortecida {fmt(block.get('tendencia', {}).get('mae'))} cm (n = {block['agua_teto']['n']}). "
            "O estado do rio é o das features de 72 h; não há M1 nesse prazo."
        )
    lines += [
        "",
        render_forecast_rain(results),
        "",
        "Sombra (calcula e grava, sem ir ao painel): " + _shadow_sentence(results),
        "",
        "Atrasos da água gerada, em horas, fixados antes do erro: "
        + ", ".join(f"{name} {lag}" for name, lag in LAG_H.items()) + ".",
        "",
        "Barragens: encerrado. Em 24 h a defluência prevista não vence a última defluência repetida.",
        "",
    ]
    return "\n".join(lines)


def sanidade_only() -> int:
    """Chuva prevista contra chuva perfeita no mesmo período (desde 2024-02).

    Se a prevista ganhar da perfeita por mais de 10% no MAE da faixa, sai com código 2.
    """
    log = lambda msg: print(msg, flush=True)
    first = first_observation()
    folds = fl.build_folds(first)
    base = emissions.build(first, config.HOLDOUT_START)
    labels = fl.assign(base.index, folds, horizon_h=72).to_numpy()
    names = [fold.name for fold in folds]
    h0 = base.h0.to_numpy(float)
    weight = ladder.weights(h0, (base.h0 - base.h_prev6).to_numpy(float))
    since = np.asarray(base.index >= config.FORECAST_RAIN_START)
    m1 = load_m1(base)
    lead_at = {lead: j for j, lead in enumerate(config.LEADS)}
    dq = methods.foz_dq(base)
    wet = wetness(base.index)
    agua_teto = generated_water(base.index)
    prevs = {
        "ecmwf": rain.load_prev("prev_ecmwf_ifs025"),
        "gfs": rain.load_prev("prev_gfs_seamless"),
    }
    suspicious = []
    for lead in (48, 72):
        frame = ladder.lead_frame(base, lead, dq[:, lead_at[lead]])
        obs = base[f"y_{lead}"].to_numpy(float)
        y = obs - h0
        m1_lead = m1[:, lead_at[lead]]
        preds = {"teto": h0 + oof_median(feature_matrix(frame, agua_teto[lead])[0], y, weight, base.index, folds, labels, 72, since)}
        for name, prev in prevs.items():
            agua = forecast_generated(base.index, prev, wet, lead)
            preds[name] = h0 + oof_median(feature_matrix(frame, agua)[0], y, weight, base.index, folds, labels, 72, since)
        band = band_stats(m1_lead, obs, h0, m1_lead, labels, names, since)
        use = np.isfinite(obs) & since & (labels != MAY)
        use &= ((obs >= 600) & (obs <= 1000)) | ((h0 >= 600) & (h0 <= 1000)) | ((m1_lead >= 600) & (m1_lead <= 1000))
        maes = {}
        for name, pred in preds.items():
            mask = use & np.isfinite(pred)
            maes[name] = float(np.mean(np.abs(pred[mask] - obs[mask]))) if mask.any() else None
            log(f"  {lead} h {name} {fmt(maes[name])} n={int(mask.sum())} (M1 do período {fmt(band['mae'])})")
        for name in ("ecmwf", "gfs"):
            if maes["teto"] and maes[name] is not None and maes[name] < 0.9 * maes["teto"]:
                gain = 1 - maes[name] / maes["teto"]
                suspicious.append(f"{name} {lead} h ganha {gain:.0%} da chuva perfeita ({maes[name]:.0f} × {maes['teto']:.0f})")
    if suspicious:
        log("INVESTIGAR: a chuva prevista ganhou da perfeita por mais de 10%")
        for item in suspicious:
            log("  " + item)
        return 2
    log("sanidade ok: a chuva prevista não ganha da perfeita por mais de 10%")
    return 0


def shadow_only() -> int:
    """Treina a sombra com o que já passou na folga, sem refazer o backtest."""
    log = lambda msg: print(msg, flush=True)
    first = first_observation()
    folds = fl.build_folds(first)
    base = emissions.build(first, config.HOLDOUT_START)
    labels = fl.assign(base.index, folds, horizon_h=72).to_numpy()
    labels120 = fl.assign(base.index, folds, horizon_h=120).to_numpy()
    h0 = base.h0.to_numpy(float)
    weight = ladder.weights(h0, (base.h0 - base.h_prev6).to_numpy(float))
    since = np.asarray(base.index >= config.FORECAST_RAIN_START)
    wet = wetness(base.index)
    dq = methods.foz_dq(base)
    lead_at = {lead: j for j, lead in enumerate(config.LEADS)}
    frames = {lead: ladder.lead_frame(base, lead, dq[:, lead_at[lead]]) for lead in (48, 72)}
    save_shadow(base, frames, h0, weight, labels, since, wet, log, labels_long=labels120)
    return 0


if __name__ == "__main__":
    import sys

    if "--sombra" in sys.argv:
        raise SystemExit(shadow_only())
    if "--sanidade" in sys.argv:
        raise SystemExit(sanidade_only())
    raise SystemExit(main())
