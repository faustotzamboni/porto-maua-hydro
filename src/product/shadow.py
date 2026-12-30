"""Sombra da Fase 4b: a água gerada com chuva prevista é calculada e gravada.

Não entra no painel nem no veredito. O artefato é ``data/product/sombra_modelo.json``.
Cada emissão escreve uma linha em ``data/product/sombra_linha.json``. O workflow
acrescenta essa linha em ``data/archive/log/sombra.jsonl`` no branch ``archive``,
sem reescrever as linhas anteriores.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.product import model

MODEL_PATH = model.DIR / "sombra_modelo.json"
LINE_PATH = model.DIR / "sombra_linha.json"
SOURCE_PRODUCTS = {"ecmwf": "prev_ecmwf_ifs025", "gfs": "prev_gfs_seamless", "solo": "era5_land"}


def predict_delta(spec: dict, row: pd.Series, agua: pd.DataFrame) -> float:
    """Um número: variação de cota, em cm, com o preenchimento gravado no artefato."""
    values = np.empty(len(spec["columns"]))
    agua_row = agua.iloc[0]
    for i, col in enumerate(spec["columns"]):
        if col in agua.columns:
            values[i] = agua_row[col]
        elif col in row.index:
            values[i] = row[col]
        else:
            values[i] = np.nan
    fill = np.asarray(spec["fill"], float)
    values = np.where(np.isnan(values), fill, values)
    mean = np.asarray(spec["mean"], float)
    scale = np.asarray(spec["scale"], float)
    coef = np.asarray(spec["coef"], float)
    standardized = (values - mean) / scale
    return float(standardized @ coef[:-1] + coef[-1])


def append_line(path: Path, line: dict) -> None:
    """Acrescenta um objeto JSON e uma quebra de linha. Não mexe nas linhas que já estão."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(line, ensure_ascii=False, separators=(",", ":"))
    if "\n" in text or "\r" in text:
        raise ValueError("a linha da sombra não pode ter quebra de linha")
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(text + "\n")


def _note_for(notes: list[str], source: str) -> str | None:
    keys = {"solo": ("solo", "era5_land"), "ecmwf": ("ecmwf",), "gfs": ("gfs",)}.get(source, (source,))
    for note in notes:
        if any(key in note for key in keys) and any(word in note for word in ("pulada", "erro", "sem atualização")):
            return note
    return None


def emission_line(when: pd.Timestamp, h0: float, src, rows: dict, spec: dict, notes: list[str] | None = None) -> dict:
    """Números da sombra, ou null com o motivo quando a chuva ou a umidade não entram."""
    from src.backtest.fase4b import SOIL_DELAY_H, at_hours, forecast_generated, wetness

    notes = notes or []
    index = pd.DatetimeIndex([pd.Timestamp(when)])
    wet = wetness(index)
    at_emission = np.column_stack([at_hours(wet[col], index) for col in wet.columns]) if len(wet.columns) else np.empty((1, 0))
    soil_ok = bool(at_emission.size and np.isfinite(at_emission).any())
    # Uma falha da coleta só tira o número quando a hora atrasada realmente não está no cache.
    soil_note = None if soil_ok else (_note_for(notes, "solo") or f"umidade sem a hora de {SOIL_DELAY_H} h atrás")
    prazos: dict[str, dict] = {}
    motivos: dict[str, str | None] = {"solo": soil_note}
    for name, models in spec["modelos"].items():
        prev = src.prev.get(name) if src is not None else None
        note = _note_for(notes, name)
        prazos[name] = {}
        if soil_note:
            motivos[name] = soil_note
            prazos[name] = {lead: None for lead in models}
            continue
        if not prev or 0 not in prev or prev[0].empty:
            motivos[name] = note or "sem chuva prevista no cache"
            prazos[name] = {lead: None for lead in models}
            continue
        for lead, fitted in models.items():
            agua = forecast_generated(index, prev, wet, int(lead))
            if not np.isfinite(agua.to_numpy(dtype=float)).any():
                motivos[name] = note or "chuva prevista sem a janela"
                prazos[name][lead] = None
                continue
            # 96 e 120 h não têm linha própria: o estado do rio é o da linha de 72 h, como no treino.
            row_lead = int(fitted.get("linha", lead))
            if row_lead not in rows:
                motivos[name] = "sem a linha de features"
                prazos[name][lead] = None
                continue
            prazos[name][lead] = round(float(h0) + predict_delta(fitted, rows[row_lead], agua), 1)
        if name not in motivos:
            motivos[name] = note
    return {
        "emitido_em": pd.Timestamp(when).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ"),
        "h0_cm": round(float(h0), 1),
        "prazos_cm": prazos,
        "motivos": motivos,
    }


def previous_product(rows: dict, h0: float) -> dict[str, float | None]:
    """Mediana do M1 com ECMWF, que era a do painel até 30/12/2026. Fica gravada para a comparação ao vivo continuar."""
    out: dict[str, float | None] = {}
    try:
        bundle = model.load()
    except FileNotFoundError:
        return out
    for lead in model.RAIN_LEADS:
        out[str(lead)] = None
        if lead in rows and float(rows[lead].get("tem_prev_ecmwf", 0.0)) == 1.0:
            q = model.predict_quantiles(bundle, rows[lead], h0, "estavel", lead, "com_chuva", family="ecmwf")
            out[str(lead)] = round(float(q[model.config.QUANTILES.index(0.5)]), 1)
    return out


def _iso(moment) -> str | None:
    if moment is None or pd.isna(moment):
        return None
    return pd.Timestamp(moment).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def _last_finite(frame: pd.DataFrame | None) -> pd.Timestamp | None:
    if frame is None or frame.empty:
        return None
    ok = np.isfinite(frame.to_numpy(dtype=float)).any(axis=1)
    if not ok.any():
        return None
    moment = pd.Timestamp(frame.index[np.flatnonzero(ok)[-1]])
    return moment.tz_localize("UTC") if moment.tzinfo is None else moment


def source_ages(src, now: pd.Timestamp) -> dict:
    """Por fonte: quando o cache recebeu a última resposta inteira, a idade disso agora e a última hora com dado.

    Com "sem atualização" a sombra usa o cache antigo. A idade separa essas linhas na avaliação.
    ``baixado_em`` nulo: o cache foi refeito do bruto e a hora da coleta não é conhecida.
    """
    from src.features import rain

    out = {}
    for key, product in SOURCE_PRODUCTS.items():
        got = rain.last_update(product)
        frame = None
        if key == "solo":
            path = rain.CACHE_DIR / f"chuva_zona_{product}_soil_moisture_7_to_28cm.parquet"
            if path.exists():
                frame = pd.read_parquet(path)
        elif src is not None and src.prev.get(key):
            frame = src.prev[key].get(0)
        out[key] = {
            "baixado_em": _iso(got),
            "idade_h": None if got is None else round(max(0.0, (now - got) / pd.Timedelta(hours=1)), 1),
            "dado_ate": _iso(_last_finite(frame)),
        }
    return out


def record(when: pd.Timestamp, h0: float, src=None, rows: dict | None = None, notes: list[str] | None = None,
           log=print, now: pd.Timestamp | None = None) -> dict | None:
    """Escreve a linha desta emissão. O branch archive é quem acumula; este arquivo é só a linha nova."""
    if not MODEL_PATH.exists() or not np.isfinite(h0):
        return None
    spec = json.loads(MODEL_PATH.read_text(encoding="utf-8"))
    if src is None or rows is None:
        from src.features import table
        from src.product.forecast import lead_rows

        src = src or table.load_sources(missing_gauges_ok=True)
        rows = rows or lead_rows(src, when)
    try:
        line = emission_line(when, h0, src, rows, spec, notes)
    except FileNotFoundError as error:
        line = {
            "emitido_em": pd.Timestamp(when).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ"),
            "h0_cm": round(float(h0), 1),
            "prazos_cm": {},
            "motivos": {"erro": f"arquivo ausente: {error.filename or error}"},
        }
    line["m1_anterior_cm"] = previous_product(rows, h0)
    line["fontes"] = source_ages(src, pd.Timestamp.now(tz="UTC") if now is None else pd.Timestamp(now))
    # Membros do ECMWF já arquivados. Sem backtest. Se a conta passar de 8 min, a linha segue sem esse número.
    from src.product.ensemble_shadow import scenarios

    try:
        line["ensemble_ecmwf"] = scenarios(when, h0, rows, spec)
    except Exception as error:
        line["ensemble_ecmwf"] = {"motivo": f"ensemble não calculado: {error}", "prazos": {}}
    LINE_PATH.parent.mkdir(parents=True, exist_ok=True)
    LINE_PATH.write_text(json.dumps(line, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    log(f"sombra {line['emitido_em']} {line['prazos_cm']}")
    return line
