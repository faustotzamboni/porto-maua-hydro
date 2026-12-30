"""Previsão horária até 72 h com o M1 de produção.

``python -m src.product.forecast`` lê o artefato, monta a linha da hora com as mesmas
funções da tabela de features e grava o JSON, o painel e a verificação.

De 0 a 36 h a linha é o M1. De 48 a 72 h há duas: "com a chuva prevista" (água gerada por
sub-bacia; sem a umidade do solo, M1+ECMWF) e "sem chuva" (o mesmo modelo com chuva prevista 0). Entre 36 e 48 h as duas linhas
misturam linearmente os quantis do M1 em 36 h com os do prazo de 48 h, para não saltar
na troca: a linha "sem chuva" sai da principal em 36 h. Hora cheia que não é um dos prazos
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
from src.product import history, model, panel, verify
from src.product.model import RAIN_LEADS

FORECAST_JSON = model.DIR / "forecast.json"
# A sombra reusa a mesma leitura. Um segundo load_sources falha se os pluviômetros
# foram pulados e o parquet da chuva por zona não foi gerado.
LAST_LIVE: dict = {}


# Idade máxima da previsão que a página mantém quando a ANA não responde (a mesma de table.MAX_AGE_H).
KEEP_LAST_H = 6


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


def add_water(rows: dict[int, pd.Series], prev: dict, idx: pd.DatetimeIndex) -> None:
    """Colunas da água gerada, com a chuva prevista e com zero de chuva. ``tem_agua`` = 0 pede o modelo anterior."""
    from src.backtest import fase4b

    try:
        wet = fase4b.wetness(idx)
    except FileNotFoundError:
        wet = None
    for lead in RAIN_LEADS:
        rows[lead]["tem_agua"] = 0.0
        if wet is None or wet.empty or not prev or 0 not in prev or prev[0].empty:
            continue
        water = fase4b.forecast_generated(idx, prev, wet, lead).iloc[0]
        dry = fase4b.forecast_generated(idx, prev, wet, lead, dry=True).iloc[0]
        for col in water.index:
            rows[lead][col] = float(water[col])
            rows[lead][model.DRY_PREFIX + col] = float(dry[col])
        rows[lead]["tem_agua"] = float(len(water) == len(fase4b.LAG_H) and np.isfinite(water).all() and np.isfinite(dry).all())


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
    add_water(out, src.prev["ecmwf"], idx)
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


def ons_ok(row: pd.Series) -> bool:
    if "foz_q" not in getattr(row, "index", []):
        return True
    return bool(np.isfinite(_finite(row.get("foz_q"))))


_SKIP_LABEL = (
    ("irai", "sem Iraí"),
    ("chapeco", "sem Barra do Chapecó"),
    ("pluviometros", "sem pluviômetros"),
)


def reserva_nome(row: pd.Series, rain_ok: bool, skipped: frozenset[str] = frozenset()) -> str:
    """Nome da reserva da Fase 4 em uso. Vazio se o modelo principal está completo.

    ``skipped`` são as fontes que estouraram o tempo nesta emissão. Iraí, Barra do
    Chapecó e os pluviômetros não têm modelo próprio: o M1 preenche essas colunas
    com a mediana do treino. Alto Uruguai, Itapiranga, ONS e a chuva prevista trocam
    o modelo.
    """
    parts = []
    if not ons_ok(row) or "ons" in skipped:
        parts.append("sem ONS")
    if not np.isfinite(_finite(row.get("au_h"))) or "au" in skipped:
        parts.append("sem Alto Uruguai")
    if not np.isfinite(_finite(row.get("ita_h"))) or "ita" in skipped:
        parts.append("sem Itapiranga")
    if not rain_ok and "sem ONS" not in parts:
        parts.append("sem chuva prevista")
    for key, label in _SKIP_LABEL:
        if key in skipped and label not in parts:
            parts.append(label)
    return "" if not parts else "reserva " + " e ".join(parts)


def long_family(bundle: model.Bundle, rows: dict[int, pd.Series]) -> str | None:
    """Família de 48 a 72 h: a água gerada, se o artefato a tem e as colunas estão inteiras nos três prazos."""
    if not all((model.WATER, lead, "au_ita") in bundle.fitted for lead in RAIN_LEADS):
        return None
    return model.WATER if all(_finite(rows[lead].get("tem_agua")) == 1.0 for lead in RAIN_LEADS) else "ecmwf"


def hourly(bundle: model.Bundle, rows: dict[int, pd.Series], h0: float, trend: str,
           skipped: frozenset[str] = frozenset()) -> tuple[list[dict], bool, str]:
    sample = rows[config.LEADS[0]]
    rain_ok = all(float(rows[lead]["tem_prev_ecmwf"]) == 1.0 for lead in RAIN_LEADS)
    family = "sem_ons" if ("ons" in skipped or not ons_ok(sample)) else None
    # A chave é (família, antecedência, padrão). ("sem_ons", 24) nunca está no artefato.
    if family == "sem_ons" and not any(key[:2] == ("sem_ons", 24) for key in bundle.fitted):
        family = None
    # A reserva sem ONS não tem as colunas da chuva prevista. A linha não pode dizer "com chuva".
    uses_rain = rain_ok and family is None
    long = long_family(bundle, rows) if uses_rain else None
    main = {0: np.full(len(config.QUANTILES), h0)}
    for lead in config.LEADS:
        scenario = "com_chuva" if uses_rain and lead in RAIN_LEADS else "m1"
        chosen = long if scenario == "com_chuva" else family
        main[lead] = model.predict_quantiles(bundle, rows[lead], h0, trend, lead, scenario, family=chosen)
    dry = {}
    if family is None:
        dry = {lead: model.predict_quantiles(bundle, rows[lead], h0, trend, lead, "sem_chuva", family=long) for lead in RAIN_LEADS}
        dry[36] = main[36]
    hours = []
    for hour in range(0, config.MAX_LEAD + 1):
        q = _interp(main, hour)
        if hour < 36:
            name = "m1"
        elif hour == 36:
            name = "m1"
        elif not uses_rain:
            name = "m1"
        elif hour < 48:
            name = "transicao"
        else:
            name = "com_chuva"
        item = {"h": hour, "linha": name, **_pack(hour, q, h0), "sem_chuva": None}
        if hour > 36 and dry:
            item["sem_chuva"] = _pack(hour, _interp(dry, hour), h0)
        hours.append(item)
    reserva = reserva_nome(sample, uses_rain, skipped)
    if long == "ecmwf":
        reserva = f"{reserva} e sem umidade do solo" if reserva else "reserva sem umidade do solo"
    return hours, uses_rain, reserva


def _iso(when: pd.Timestamp) -> str:
    return pd.Timestamp(when).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def travessia(hours: list[dict]) -> str:
    """Frase das próximas 24 h a partir da maior P(cota >= 800).

    Abaixo de 0,15 a travessia é provável; de 0,15 a 0,50, incerta; daí para cima, improvável.
    Os cortes seguem a faixa em que o aviso passa a mudar a decisão (0,15) e o aviso firme (0,50).
    """
    window = [item for item in hours if 1 <= item["h"] <= 24]
    chance = max((item["p800"] for item in window), default=1.0)
    if chance < 0.15:
        word = "provável"
    elif chance < 0.50:
        word = "incerta"
    else:
        word = "improvável"
    return f"Travessia {word} nas próximas 24 h"


def document_from(bundle: model.Bundle, when: pd.Timestamp, h0: float, read_at: pd.Timestamp | None, age_h: float,
                  trend: str, rows: dict[int, pd.Series] | None, motivo: str | None = None, extra: dict | None = None,
                  skipped: frozenset[str] = frozenset()) -> dict:
    """O atraso vira aviso. A previsão, quando existe, continua na página."""
    stale = not np.isfinite(age_h) or age_h > config.MAX_AGE_H or motivo not in (None, "dados atrasados")
    if rows is not None and np.isfinite(h0):
        hours, rain_ok, reserva = hourly(bundle, rows, h0, trend, skipped)
    else:
        hours, rain_ok, reserva = [], False, ""
    long = (long_family(bundle, rows) or "ecmwf") if rain_ok else None
    doc = {
        "emitido_em": _iso(when),
        "veredito": bool(hours) and not stale,
        "aviso_atraso": bool(stale),
        "motivo": motivo if stale else None,
        "cota_cm": None if not np.isfinite(h0) else round(float(h0), 1),
        "cota_lida_em": None if read_at is None else _iso(read_at),
        "idade_horas": None if not np.isfinite(age_h) else round(float(age_h), 2),
        "tendencia": trend,
        "modelo": bundle.meta.get("procedimento", "M1 congelado, retreinado"),
        "reserva": reserva,
        "modelo_48_72": long,
        "treino_ate_utc": bundle.meta.get("treino_ultima_hora_utc"),
        "desempenho_publicado": model.PUBLISHED,
        "limitacoes": list(model.LIMITACOES),
        "chuva_prevista": bool(rain_ok),
        "chuva_observada_ate_utc": bundle.meta.get("chuva_observada_ate_utc"),
        "travessia": travessia(hours) if hours else "",
        "horas": hours,
        "observado": [],
        "alertas": [],
        "alertas_fonte": "Defesa Civil / ClimaRS",
    }
    if extra:
        doc.update(extra)
    if doc.get("cota_cm") is not None and doc.get("cota_lida_em"):
        doc["cota_cm"] = doc["cota_cm"]
    return doc


def observed_week(series: pd.Series, when: pd.Timestamp) -> list[dict]:
    start = when - pd.Timedelta(days=7)
    window = series.loc[(series.index >= start) & (series.index <= when)].dropna()
    return [{"t": _iso(t), "cm": round(float(value), 1)} for t, value in window.items()]


def _latest(series: pd.Series, when: pd.Timestamp, delay_h: int) -> tuple[float, pd.Timestamp] | None:
    last = data.last_available(series, pd.DatetimeIndex([when]), delay_h, None).iloc[0]
    if pd.isna(last.valor) or pd.isna(last.hora):
        return None
    return float(last.valor), pd.Timestamp(last.hora)


def blank_sources(src: table.Sources, skipped: frozenset[str]) -> table.Sources:
    """Tira da emissão a fonte que estourou o tempo, sem alterar ``src``."""
    if not skipped:
        return src
    ana_series = dict(src.ana)
    ons = dict(src.ons)
    prev = dict(src.prev)
    gauge = src.gauge_rain
    for name in ("au", "ita", "irai", "chapeco"):
        if name in skipped and name in ana_series:
            ana_series[name] = ana_series[name].iloc[0:0]
    if "ons" in skipped:
        ons = {key: pd.DataFrame({"q": frame.q.iloc[0:0], "afl": frame.afl.iloc[0:0]}) for key, frame in ons.items()}
    if "ecmwf" in skipped and "ecmwf" in prev:
        prev["ecmwf"] = {day: frame.iloc[0:0] for day, frame in prev["ecmwf"].items()}
    if "pluviometros" in skipped:
        gauge = gauge.iloc[0:0]
    return table.Sources(ana_series, ons, gauge, src.soil, prev, src.era5, src.zone_area)


def _blank_gauge_features(rows: dict[int, pd.Series]) -> None:
    """A chuva dos postos, se faltou, vira NaN. O índice de umidade do solo não entra aqui.

    O acumulado antecedente trata hora sem registro como zero. Na emissão em que os
    postos foram pulados, a mediana do treino é o que o M1 faz com coluna faltante.
    """
    for row in rows.values():
        for col in row.index:
            name = str(col)
            if name.startswith("chuva_prev") or name.startswith("teto_"):
                continue
            if name.startswith("chuva_") or name.startswith("api"):
                row[col] = np.nan


def build(when: pd.Timestamp | None = None, bundle: model.Bundle | None = None, src: table.Sources | None = None,
          start: pd.Timestamp | None = None, climars: dict | None = None, alertas: list | None = None,
          skipped: frozenset[str] = frozenset()) -> dict:
    when = (pd.Timestamp.now(tz="UTC") if when is None else pd.Timestamp(when)).floor("h")
    if when.tzinfo is None:
        when = when.tz_localize("UTC")
    bundle = bundle or model.load()
    src = src or table.load_sources(missing_gauges_ok="pluviometros" in skipped)
    src = blank_sources(src, skipped)
    ana_now = _latest(src.ana["pm"], when, 0)
    clima = None
    if climars is None or alertas is None:
        try:
            from src.ingest import climars as clima_mod

            if climars is None:
                row, _path = clima_mod.fetch_cotas()
                if row:
                    level, moment = clima_mod.current_level(row)
                    climars = {"cm": level, "lido_em": moment}
                else:
                    climars = {}
            if alertas is None:
                payload, _path = clima_mod.fetch_alertas()
                alertas = clima_mod.alert_lines(payload)
        except Exception:
            climars = climars or {}
            alertas = alertas or []
    climars = climars or {}
    if "cm" in climars and "lido_em" in climars:
        clima = (float(climars["cm"]), pd.Timestamp(climars["lido_em"]))
    candidates = []
    if ana_now:
        candidates.append(("ANA", *ana_now))
    if clima:
        candidates.append(("ClimaRS (SEMA)", *clima))
    if candidates:
        fonte, display_cm, display_at = max(candidates, key=lambda item: item[2])
    else:
        fonte, display_cm, display_at = "ANA", np.nan, None
    observado = observed_week(src.ana["pm"], when)
    if clima is not None and (not observado or clima[1] > pd.Timestamp(observado[-1]["t"])):
        observado.append({"t": _iso(clima[1]), "cm": round(clima[0], 1)})
    conferencia = {
        "ana_cm": None if ana_now is None else round(ana_now[0], 1),
        "ana_lida_em": None if ana_now is None else _iso(ana_now[1]),
        "climars_cm": None if clima is None else round(clima[0], 1),
        "climars_lida_em": None if clima is None else _iso(clima[1]),
    }
    if ana_now and clima:
        conferencia["diferenca_cm"] = round(clima[0] - ana_now[0], 1)
    model_got = reading(src.ana["pm"], when)
    rows = None
    trend = "estavel"
    model_h0, model_at = (np.nan, None)
    if model_got is not None:
        model_h0, model_at, _model_age = model_got
        trend = trend_of(src.ana["pm"], model_h0, model_at)
        try:
            rows = lead_rows(src, when, start)
        except ValueError:
            rows = None
        if rows is not None and "pluviometros" in skipped:
            _blank_gauge_features(rows)
        LAST_LIVE["src"] = src
        LAST_LIVE["rows"] = rows
    display_age = (when - display_at) / pd.Timedelta(hours=1) if display_at is not None else np.nan
    extra = {
        "cota_cm": None if not np.isfinite(display_cm) else round(float(display_cm), 1),
        "cota_lida_em": None if display_at is None else _iso(display_at),
        "cota_fonte": fonte,
        "modelo_h0_cm": None if not np.isfinite(model_h0) else round(float(model_h0), 1),
        "modelo_h0_lido_em": None if model_at is None else _iso(model_at),
        "observado": observado,
        "alertas": alertas or [],
        "conferencia": conferencia,
    }
    if skipped:
        extra["fontes_puladas"] = sorted(skipped)
    motivo = None if np.isfinite(display_age) and display_age <= config.MAX_AGE_H else "dados atrasados"
    return document_from(bundle, when, model_h0 if np.isfinite(model_h0) else display_cm, model_at or display_at,
                         float(display_age) if np.isfinite(display_age) else np.nan, trend, rows, motivo, extra, skipped)


def keep_last(doc: dict, records: list[dict], max_h: int = KEEP_LAST_H) -> dict:
    """Documento da página quando esta emissão saiu sem previsão: a última previsão, com a hora dela.

    Vale só para a página. O livro guarda a emissão como ela foi, sem horas, e a verificação não
    conta a mesma previsão duas vezes. De 08 a 22/12/2026, 53 de 300 emissões saíram sem previsão
    porque a ANA não respondeu, e em todas havia uma boa de 1 a 5 h antes.
    """
    if doc.get("horas"):
        return doc
    when = pd.Timestamp(doc["emitido_em"])
    good = [r for r in records if r.get("horas") and r.get("veredito")
            and pd.Timedelta(0) < when - pd.Timestamp(r["emitido_em"]) <= pd.Timedelta(hours=max_h)]
    if not good:
        return doc
    last = max(good, key=lambda r: pd.Timestamp(r["emitido_em"]))
    passed = int((when - pd.Timestamp(last["emitido_em"])) / pd.Timedelta(hours=1))
    hours = [{**item, "h": item["h"] - passed} for item in last["horas"] if item["h"] >= passed]
    seen = {item["t"]: item for item in (last.get("observado") or []) + (doc.get("observado") or [])}
    return {**doc, "horas": hours, "travessia": travessia(hours), "previsao_de": last["emitido_em"],
            "observado": [seen[t] for t in sorted(seen)], "tendencia": last.get("tendencia", doc.get("tendencia")),
            "chuva_prevista": last.get("chuva_prevista", False), "reserva": last.get("reserva", "")}


def write_outputs(doc: dict) -> None:
    model.DIR.mkdir(parents=True, exist_ok=True)
    FORECAST_JSON.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    verify.append(doc)
    records = verify.read_records()
    page = keep_last(doc, records)
    series = placar = full = None
    try:
        series = history.update()
        full = history.with_observed(series, page.get("observado") or [])
        placar = verify.placar(records, full)
    except Exception as error:  # noqa: BLE001 - o histórico não pode derrubar a previsão
        print(f"histórico erro: {error!r}"[:200], flush=True)
    panel.write(page, series=series, placar=placar)
    verify.write_page(obs=full)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quando", help="hora UTC da emissão (AAAA-MM-DD HH); padrão: hora atual")
    parser.add_argument("--sem-atualizar", action="store_true", help="não baixa a hora aberta; usa o que já está no disco")
    args = parser.parse_args()
    if not model.NPZ_PATH.exists():
        raise SystemExit("falta o modelo de produção: python -m src.product.train")
    skipped: frozenset[str] = frozenset()
    if not args.sem_atualizar:
        from src.product import refresh

        _notes, skipped = refresh.refresh()
    else:
        _notes = []
    when = pd.Timestamp(args.quando, tz="UTC") if args.quando else pd.Timestamp.now(tz="UTC")
    doc = build(when, skipped=skipped)
    write_outputs(doc)
    if doc.get("modelo_h0_cm") is not None:
        try:
            from src.product import shadow

            shadow.record(when.floor("h"), doc["modelo_h0_cm"], src=LAST_LIVE.get("src"), rows=LAST_LIVE.get("rows"), notes=_notes)
        except Exception as error:  # noqa: BLE001 - a sombra não pode derrubar o painel
            print(f"sombra erro: {error!r}"[:200], flush=True)
    age = doc["idade_horas"]
    reserva = f" {doc['reserva']}" if doc.get("reserva") else ""
    print(f"emissão {doc['emitido_em']} veredito={doc['veredito']} cota={doc['cota_cm']} idade_h={age}{reserva}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
