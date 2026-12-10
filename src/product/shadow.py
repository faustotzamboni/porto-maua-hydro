"""Sombra da Fase 4b: a água gerada com chuva prevista é calculada e gravada.

Não entra no painel nem no veredito. O artefato é ``data/product/sombra_modelo.json``,
treinado só até o holdout. A saída de cada emissão é ``data/product/sombra.json``.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from src.product import model

MODEL_PATH = model.DIR / "sombra_modelo.json"
OUT_PATH = model.DIR / "sombra.json"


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


def record(when: pd.Timestamp, h0: float, src=None, rows: dict | None = None, log=print) -> dict | None:
    """Grava a sombra desta emissão. Falha aqui não pode derrubar a previsão do painel."""
    if not MODEL_PATH.exists() or not np.isfinite(h0):
        return None
    spec = json.loads(MODEL_PATH.read_text(encoding="utf-8"))
    if src is None or rows is None:
        from src.features import table
        from src.product.forecast import lead_rows

        src = src or table.load_sources()
        rows = rows or lead_rows(src, when)
    from src.backtest.fase4b import forecast_generated, wetness

    index = pd.DatetimeIndex([pd.Timestamp(when)])
    wet = wetness(index)
    deadlines = {}
    for name, models in spec["modelos"].items():
        prev = src.prev.get(name)
        deadlines[name] = {}
        if not prev or 0 not in prev or prev[0].empty:
            deadlines[name] = {lead: None for lead in models}
            continue
        for lead, fitted in models.items():
            agua = forecast_generated(index, prev, wet, int(lead))
            if not np.isfinite(agua.to_numpy(float)).any():
                deadlines[name][lead] = None
                continue
            deadlines[name][lead] = round(float(h0) + predict_delta(fitted, rows[int(lead)], agua), 1)
    doc = {
        "emitido_em": pd.Timestamp(when).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ"),
        "painel": False,
        "modelo_h0_cm": round(float(h0), 1),
        "prazos_cm": deadlines,
        "nota": spec.get("procedimento", ""),
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"sombra gravada em {OUT_PATH.name}")
    return doc
