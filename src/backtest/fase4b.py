"""Fase 4b, só nos folds. O holdout não entra.

Três experimentos, julgados contra o M1 já gravado em ``data/processed/backtest/fase4``
(``m1__point``, a mediana fora da amostra da escada). Nada aqui é publicado no painel.

Critério de folga, o mesmo que tirou o M2 na Fase 4, escrito antes de ver estes erros:
MAE na faixa 600–1000 cm, agregado sem a cheia de mai/2024, pelo menos 5% menor que o M1,
e pelo menos 5% menor em 4 folds com 30 pares ou mais. A chuva prevista real só é testada
se a água gerada com chuva perfeita (teto) ficar abaixo de 90 cm em 72 h nessa faixa.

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


def wins_margin(mae_new: float, mae_ref: float, by_fold_new: dict, by_fold_ref: dict, pairs: dict) -> dict:
    """Agregado 5% melhor e 4 folds com 5% de ganho. A cheia de mai/2024 não entra na conta."""
    valid = [name for name, n in pairs.items() if name != MAY and n >= MIN_PAIRS]
    gains = [
        name for name in valid
        if _finite(by_fold_new.get(name)) and _finite(by_fold_ref.get(name))
        and by_fold_ref[name] > 0 and by_fold_new[name] <= (1.0 - MARGIN) * by_fold_ref[name]
    ]
    agg = bool(_finite(mae_new) and _finite(mae_ref) and mae_ref > 0 and mae_new <= (1.0 - MARGIN) * mae_ref)
    return {
        "agregado_5pct": agg,
        "folds_validos": valid,
        "folds_com_5pct": gains,
        "passa": bool(agg and len(gains) >= MIN_FOLDS),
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


def oof_median(x: np.ndarray, y: np.ndarray, weight: np.ndarray, index: pd.DatetimeIndex, folds, labels, horizon: int) -> np.ndarray:
    """Mediana linear, um fold de cada vez. NaN vira a mediana das linhas de treino."""
    pred = np.full(len(y), np.nan)
    for fold in folds:
        train = fl.train_mask(index, folds, fold.name, horizon_h=horizon) & np.isfinite(y)
        test = (labels == fold.name) & np.isfinite(y)
        if train.sum() < 200 or not test.any():
            continue
        fill = np.nanmedian(x[train], axis=0)
        fill = np.where(np.isfinite(fill), fill, 0.0)
        model = linear_quantile.fit(np.where(np.isnan(x[train]), fill, x[train]), y[train], (0.5,), weight[train])
        pred[test] = model.predict(np.where(np.isnan(x[test]), fill, x[test]))[:, 0]
    return pred


def _finite(value) -> bool:
    return value is not None and bool(np.isfinite(value))


def band_stats(pred: np.ndarray, obs: np.ndarray, h0: np.ndarray, m1: np.ndarray | None, labels: np.ndarray, names: list[str]) -> dict:
    """Faixa 600–1000: observação, cota na emissão ou M1. Agregado sem a cheia de mai/2024."""
    pred = np.asarray(pred, float)
    known = np.isfinite(pred) & np.isfinite(obs)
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
        rows.append({
            "pico": f"{event.hora_pico_utc:%Y-%m-%d %H}h",
            "fold": fold,
            "obs_cm": float(event.pico_cm),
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

    for lead in LEADS:
        log(f"antecedência {lead} h")
        obs = base[f"y_{lead}"].to_numpy(float)
        frame = ladder.lead_frame(base, lead, methods.foz_dq(base)[:, lead_at[lead]])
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
        blocks = {
            "m1": ref,
            "persistencia": persist,
            "curva": pack(stage_curve, obs, h0, m1_lead, labels72, names, ref),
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
                "agua_teto": peak_summary(peak_errors(base.index, stage_water, folds)),
                "barragem_cota": peak_summary(peak_errors(base.index, stage_dam, folds)),
            }
        results["leads"][str(lead)] = blocks
        log(
            f"  M1 {fmt(ref['mae'])} persist {fmt(persist['mae'])} curva {fmt(blocks['curva']['mae'])} "
            f"água {fmt(blocks['agua_teto']['mae'])} barragem {fmt(blocks['barragem_cota']['mae'])}"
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
        long[str(lead)] = {"agua_teto": stats, "persistencia": persist}
        log(f"  {lead} h água {fmt(stats['mae'])} persist {fmt(persist['mae'])} n={stats['n']}")
    results["longos"] = long

    ceiling = results["leads"]["72"]["agua_teto"]["mae"]
    results["teto_72_abaixo_de_90"] = bool(ceiling is not None and ceiling < CEILING_72_CM)
    results["chuva_prevista_testada"] = False
    if results["teto_72_abaixo_de_90"]:
        log("teto abaixo de 90 cm; a chuva prevista real não está neste comando — o teto passou e o teste real fica de fora deste arquivo")
    else:
        log(f"teto em 72 h = {fmt(ceiling)} cm, acima de {CEILING_72_CM:.0f}. Chuva prevista real não testada.")

    results["sombra"] = decide_shadow(results)
    NUMBERS.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    REPORT.write_text(render(results), encoding="utf-8")
    log(f"gravado {REPORT.relative_to(ROOT)} e {NUMBERS.relative_to(ROOT)}")
    log(f"sombra: {results['sombra'] or 'nenhuma'}")
    return 0


def data_value_at_lead(base: pd.DataFrame, lead: int) -> np.ndarray:
    from src.backtest import data

    observed = data.ana_observed("74720000")
    return data.value_at(observed, base.index + pd.Timedelta(hours=lead))


def pack(pred, obs, h0, m1, labels, names, ref) -> dict:
    stats = band_stats(pred, obs, h0, m1, labels, names)
    stats["contra_m1"] = wins_margin(stats["mae"], ref["mae"], stats["por_fold"], ref["por_fold"], stats["pares"])
    return stats


def peak_summary(rows: list[dict]) -> dict:
    if not rows:
        return {"n": 0, "mediana_cm": None}
    err = np.array([row["erro_cm"] for row in rows], float)
    return {"n": int(len(rows)), "mediana_cm": float(np.median(err)), "eventos": rows}


def decide_shadow(results: dict) -> list[str]:
    """Só modelo que usa dado disponível na emissão. Chuva perfeita não entra na sombra."""
    adopted = []
    for name in ("curva", "barragem_cota"):
        passed = [lead for lead, block in results["leads"].items() if block[name]["contra_m1"]["passa"]]
        if passed:
            adopted.append(f"{name} em {', '.join(passed)} h")
    return adopted


def _shadow_sentence(results: dict) -> str:
    if results["sombra"]:
        return ", ".join(results["sombra"]) + "."
    passed = [lead for lead, block in results["leads"].items() if block["agua_teto"]["contra_m1"]["passa"]]
    ceiling = fmt(results["leads"]["72"]["agua_teto"]["mae"])
    extra = ""
    if passed:
        extra = (
            f" A água com chuva perfeita chega à folga em {' e '.join(passed)} h, mas é teto, não previsão."
        )
    return (
        "nenhuma. Curva e barragens não passam da folga contra o M1."
        + extra
        + f" O teto em 72 h fica em {ceiling} cm, e o corte para testar a chuva prevista era {CEILING_72_CM:.0f} cm."
    )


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
        for name, title in (("m1", "M1"), ("curva", "curva"), ("agua_teto", "água teto"), ("barragem_cota", "barragens")):
            item = picos[name]
            lines.append(f"- {title}: {item['mediana_cm']:+.0f} cm em {item['n']} eventos." if item["n"] else f"- {title}: sem evento.")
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
            f"persistência {fmt(block['persistencia']['mae'])} cm (n = {block['agua_teto']['n']}). "
            "O estado do rio é o das features de 72 h; não há M1 nesse prazo."
        )
    ceiling = results["leads"]["72"]["agua_teto"]["mae"]
    lines += [
        "",
        f"Teto em 72 h: {fmt(ceiling)} cm. O corte para testar a chuva prevista era {CEILING_72_CM:.0f} cm. "
        + ("O teto passou; a chuva prevista real não foi rodada neste comando."
           if results["teto_72_abaixo_de_90"] else
           "O teto não passou. A chuva prevista real não foi testada."),
        "",
        "Sombra (calcula e grava, sem ir ao painel): " + _shadow_sentence(results),
        "",
        "Atrasos da água gerada, em horas, fixados antes do erro: "
        + ", ".join(f"{name} {lag}" for name, lag in LAG_H.items()) + ".",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
