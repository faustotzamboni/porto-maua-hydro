"""Previsão horária até 72 h com o M1 de produção.

``python -m src.product.forecast`` lê o artefato, monta a linha da hora com as mesmas
funções da tabela de features e grava o JSON, o painel e a verificação.

De 0 a 36 h a linha é o M1. De 48 a 72 h há duas: "com a chuva prevista" (M1+ECMWF) e
"sem chuva" (o mesmo modelo com acumulado previsto 0). Entre 36 e 48 h a linha principal
interpola os quantis, para não saltar na troca. Hora cheia que não é um dos prazos
treinados (1, 3, 6, 12, 18, 24, 36, 48, 60, 72) também é interpolada. A probabilidade
sai dos quantis interpolados, não de uma interpolação da probabilidade.
"""

from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd

from src.backtest import config, data, emissions
from src.features import table
from src.models import baselines, calibration
from src.product import model, panel, verify
from src.product.model import RAIN_LEADS

FORECAST_JSON = model.DIR / "forecast.json"


def _finite(value) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return np.nan
    return out if np.isfinite(out) else np.nan


def reading(series: pd.Series, when: pd.Timestamp) -> tuple[float, pd.Timestamp, float] | None:
    """Última cota publicada em ``when`` (atraso de 2 h), a hora dela e a idade em horas."""
    last = data.last_available(series, pd.DatetimeIndex([when]), config.DELAY_H["ana"], None).iloc[0]
    if pd.isna(last.valor) or pd.isna(last.hora):
        return None
    age = (when - last.hora) / pd.Timedelta(hours=1)
    return float(last.valor), pd.Timestamp(last.hora), float(age)


def trend_of(series: pd.Series, h0: float, read_at: pd.Timestamp) -> str:
    prev = data.value_at(series, pd.DatetimeIndex([read_at - pd.Timedelta(hours=baselines.TREND_WINDOW_H)]))[0]
    change = h0 - _finite(prev)
    if not np.isfinite(change):
        return "estavel"
    if change > emissions.TREND_GROUP_CM:
        return "sobe"
    if change < -emissions.TREND_GROUP_CM:
        return "desce"
    return "estavel"


def lead_rows(src: table.Sources, when: pd.Timestamp, start: pd.Timestamp | None = None) -> dict[int, pd.Series]:
    """Uma linha de features por antecedência, nas colunas que o M1 usa.

    ``start`` limita o histórico da base (testes). Sem ele, a base começa em 2018-12-01,
    porque o índice de chuva antecedente depende de todo o passado. A propagação da Foz
    e a chuva prevista são calculadas só na hora ``when``.
    """
    start = start or table.START
    index = data.hourly_grid(start, when)
    base = table.build_base(src, index)
    shared = base.loc[when]
    if not np.isfinite(_finite(shared["pm_h"])):
        raise ValueError(f"sem cota publicada em {when}")
    idx = pd.DatetimeIndex([when])
    q0, dq = table.known_foz_routing(src.ons["foz"].q, idx, config.LEADS)
    acc = table.forecast_accumulations(src.prev["ecmwf"], idx, config.LEADS)
    h0 = float(shared["pm_h"])
    read_at = when - pd.Timedelta(hours=float(shared["pm_idade_h"]))
    last_foz = data.last_available(src.ons["foz"].q, idx, config.DELAY_H["ons"])
    delta_q = baselines.foz_delta_q(
        idx, pd.DatetimeIndex([read_at]), np.array([h0]), src.ons["foz"].q, pd.DatetimeIndex(last_foz.hora), config.LEADS,
    )
    band = int(baselines.foz_band(np.array([h0]))[0])
    out = {}
    for j, lead in enumerate(config.LEADS):
        row = shared.copy()
        row["pm_h2"] = h0 ** 2 / 1000.0
        row["foz_musk_q"] = float(q0[0])
        row["foz_musk_dq"] = float(dq[0, j])
        rain = pd.DataFrame({zone: [acc[zone][0, j]] for zone in acc}, index=idx)
        incremental = table.weighted_mean(rain.drop(columns="acima_foz", errors="ignore"), src.zone_area).iloc[0]
        above = rain["acima_foz"].iloc[0] if "acima_foz" in rain.columns else np.nan
        row["tem_prev_ecmwf"] = 1.0 if np.isfinite(incremental) else 0.0
        row["chuva_prev_ecmwf_inc"] = float(incremental) if np.isfinite(incremental) else 0.0
        row["chuva_prev_ecmwf_acima_foz"] = float(above) if np.isfinite(above) else 0.0
        value = float(delta_q[0, j]) if np.isfinite(delta_q[0, j]) else 0.0
        row["foz_dqL"] = value if np.isfinite(delta_q[0, j]) else np.nan
        for b in range(len(baselines.FOZ_BETA_BANDS) + 1):
            row[f"foz_dqL_b{b}"] = value if b == band else 0.0
        out[lead] = row
    return out


def _interp(knots: dict[int, np.ndarray], hour: int) -> np.ndarray:
    if hour in knots:
        return np.asarray(knots[hour], float)
    lo = max(k for k in knots if k < hour)
    hi = min(k for k in knots if k > hour)
    weight = (hour - lo) / (hi - lo)
    mixed = (1.0 - weight) * knots[lo] + weight * knots[hi]
    return calibration.sort_quantiles(mixed.reshape(1, -1))[0]


def _pack(hour: int, q: np.ndarray, h0: float) -> dict:
    if hour == 0:
        p800 = 1.0 if h0 >= config.THRESHOLDS[0] else 0.0
        p720 = 1.0 if h0 >= config.THRESHOLDS[1] else 0.0
    else:
        p800 = model.exceedance(q, config.THRESHOLDS[0])
        p720 = model.exceedance(q, config.THRESHOLDS[1])
    return {
        "p10": round(float(q[config.QUANTILES.index(0.10)]), 1),
        "p50": round(float(q[config.QUANTILES.index(0.50)]), 1),
        "p90": round(float(q[config.QUANTILES.index(0.90)]), 1),
        "p800": round(float(p800), 3),
        "p720": round(float(p720), 3),
    }


def hourly(bundle: model.Bundle, rows: dict[int, pd.Series], h0: float, trend: str) -> tuple[list[dict], bool]:
    rain_ok = all(float(rows[lead]["tem_prev_ecmwf"]) == 1.0 for lead in RAIN_LEADS)
    main = {0: np.full(len(config.QUANTILES), h0)}
    for lead in config.LEADS:
        scenario = "com_chuva" if rain_ok and lead in RAIN_LEADS else "m1"
        main[lead] = model.predict_quantiles(bundle, rows[lead], h0, trend, lead, scenario)
    dry = {lead: model.predict_quantiles(bundle, rows[lead], h0, trend, lead, "sem_chuva") for lead in RAIN_LEADS}
    hours = []
    for hour in range(0, config.MAX_LEAD + 1):
        q = _interp(main, hour)
        if hour < 36:
            name = "m1"
        elif hour == 36:
            name = "m1"
        elif not rain_ok:
            name = "m1"
        elif hour < 48:
            name = "transicao"
        else:
            name = "com_chuva"
        item = {"h": hour, "linha": name, **_pack(hour, q, h0), "sem_chuva": None}
        if hour >= 48:
            item["sem_chuva"] = _pack(hour, _interp(dry, hour), h0)
        hours.append(item)
    return hours, rain_ok


def _iso(when: pd.Timestamp) -> str:
    return pd.Timestamp(when).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def document_from(bundle: model.Bundle, when: pd.Timestamp, h0: float, read_at: pd.Timestamp, age_h: float,
                  trend: str, rows: dict[int, pd.Series] | None, motivo: str | None = None) -> dict:
    fresh = motivo is None and np.isfinite(h0) and age_h <= config.MAX_AGE_H and rows is not None
    hours, rain_ok = hourly(bundle, rows, h0, trend) if fresh else ([], False)
    doc = {
        "emitido_em": _iso(when),
        "veredito": bool(fresh),
        "motivo": None if fresh else (motivo or "dados atrasados"),
        "cota_cm": None if not np.isfinite(h0) else round(float(h0), 1),
        "cota_lida_em": None if read_at is None else _iso(read_at),
        "idade_horas": None if not np.isfinite(age_h) else round(float(age_h), 2),
        "tendencia": trend,
        "modelo": bundle.meta.get("procedimento", "M1 congelado, retreinado"),
        "treino_ate_utc": bundle.meta.get("treino_ultima_hora_utc"),
        "desempenho_publicado": model.PUBLISHED,
        "limitacoes": list(model.LIMITACOES),
        "chuva_prevista": bool(rain_ok) if fresh else False,
        "chuva_observada_ate_utc": bundle.meta.get("chuva_observada_ate_utc"),
        "horas": hours,
    }
    return doc


def build(when: pd.Timestamp | None = None, bundle: model.Bundle | None = None, src: table.Sources | None = None,
          start: pd.Timestamp | None = None) -> dict:
    when = (pd.Timestamp.now(tz="UTC") if when is None else pd.Timestamp(when)).floor("h")
    if when.tzinfo is None:
        when = when.tz_localize("UTC")
    bundle = bundle or model.load()
    src = src or table.load_sources()
    got = reading(src.ana["pm"], when)
    if got is None:
        return document_from(bundle, when, np.nan, None, np.nan, "estavel", None, "sem leitura de Porto Mauá")
    h0, read_at, age = got
    trend = trend_of(src.ana["pm"], h0, read_at)
    if age > config.MAX_AGE_H:
        return document_from(bundle, when, h0, read_at, age, trend, None, "dados atrasados")
    rows = lead_rows(src, when, start)
    return document_from(bundle, when, h0, read_at, age, trend, rows)


def write_outputs(doc: dict) -> None:
    model.DIR.mkdir(parents=True, exist_ok=True)
    FORECAST_JSON.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    verify.append(doc)
    panel.write(doc)
    verify.write_page()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quando", help="hora UTC da emissão (AAAA-MM-DD HH); padrão: hora atual")
    parser.add_argument("--sem-atualizar", action="store_true", help="não baixa a hora aberta; usa o que já está no disco")
    args = parser.parse_args()
    if not model.NPZ_PATH.exists():
        raise SystemExit("falta o modelo de produção: python -m src.product.train")
    if not args.sem_atualizar:
        from src.product import refresh

        refresh.refresh()
    when = pd.Timestamp(args.quando, tz="UTC") if args.quando else pd.Timestamp.now(tz="UTC")
    doc = build(when)
    write_outputs(doc)
    age = doc["idade_horas"]
    print(f"emissão {doc['emitido_em']} veredito={doc['veredito']} cota={doc['cota_cm']} idade_h={age}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
