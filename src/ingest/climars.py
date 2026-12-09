"""Cota e alertas de Porto Mauá no ClimaRS (SEMA / Defesa Civil).

A telemetria legada da ANA chega atrasada em relação a este painel. A cota daqui é
reserva e conferência da leitura atual; não entra no modelo. O corpo gravado em
``data/raw/climars/`` é o JSON que a fonte devolveu, sem campo derivado.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from src.ingest.http import fetch

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw" / "climars"
COTAS_URL = "https://clima.rs.gov.br/climars/api/v1/ana/cotas/municipio/4315057?limite=5"
ALERTAS_URL = "https://clima.rs.gov.br/climars/api/v1/alertas/4315057"
PORTO_MAUA = "74720000"
LOCAL = "America/Sao_Paulo"


def _save(kind: str, payload: bytes) -> Path:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = RAW_DIR / f"{kind}_{stamp}.json"
    path.write_bytes(payload)
    return path


def fetch_cotas() -> tuple[dict | None, Path | None]:
    payload = fetch(COTAS_URL, timeout=30, retries=1)
    path = _save("cotas", payload)
    rows = json.loads(payload)
    chosen = next((row for row in rows if str(row.get("codigoEstacao")) == PORTO_MAUA), None)
    return chosen, path


def fetch_alertas() -> tuple[dict, Path]:
    payload = fetch(ALERTAS_URL, timeout=30, retries=1)
    path = _save("alertas", payload)
    return json.loads(payload), path


def reading_time(text: str) -> pd.Timestamp:
    """``08/12/2026 20:30:00`` é hora de Brasília, como o ClimaRS rotula."""
    local = pd.to_datetime(text, dayfirst=True).tz_localize(LOCAL)
    return local.tz_convert("UTC")


def current_level(row: dict) -> tuple[float, pd.Timestamp]:
    return float(row["nivelCm"]), reading_time(row["dataHoraMedicao"])


def alert_lines(payload: dict) -> list[dict]:
    lines = []
    for item in payload.get("alertas") or []:
        title = item.get("titulo") or item.get("evento") or item.get("tipo") or item.get("nome") or "Alerta"
        detail = item.get("descricao") or item.get("mensagem") or item.get("recomendacao") or ""
        when = item.get("dataInicio") or item.get("inicio") or item.get("validade") or ""
        lines.append({"titulo": str(title), "detalhe": str(detail), "quando": str(when)})
    return lines
