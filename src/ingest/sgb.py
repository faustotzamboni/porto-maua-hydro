"""SGB SACE Uruguai: gráfico de ~30 dias de Porto Mauá, com as cotas de atenção, alerta e inundação.

O painel https://sace.sgb.gov.br/uruguai/ busca os dados por DWR (POST, corpo em texto, sem
sessão). A resposta é JavaScript com um Highcharts embutido e vai inteira para
``data/raw/sgb/porto_maua_grafico_<UTC>.js``. O SGB não publica previsão numérica para Porto
Mauá no painel público (verificado em 06/12/2026).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from src.ingest.http import fetch

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw" / "sgb"
POINT_ID_PORTO_MAUA = 56
CHART_URL = "https://sace.sgb.gov.br/uruguai/dwr/call/plaincall/GeradorGraficoService.obtemGraficoPontoMonitoramento.dwr"


def chart_body(point_id: int) -> bytes:
    lines = [
        "callCount=1", "windowName=", "c0-scriptName=GeradorGraficoService", "c0-methodName=obtemGraficoPontoMonitoramento",
        "c0-id=0", "c0-param0=string:divGraficoDados", f"c0-param1=number:{point_id}", "c0-param2=number:765",
        "c0-param3=number:410", "c0-param4=boolean:true", "c0-param5=string:GPM", "c0-param6=boolean:false",
        "batchId=1", "page=%2Furuguai%2F", "httpSessionId=", "scriptSessionId=",
    ]
    return ("\n".join(lines) + "\n").encode()


def _unescape(payload: str) -> str:
    text = payload.replace('\\"', '"')
    return re.sub(r"\\u([0-9A-Fa-f]{4})", lambda m: chr(int(m.group(1), 16)), text)


def thresholds(payload: str) -> dict[str, float]:
    found = re.findall(r'"text":"(Cota de [^"]+)"[^}]*\}\},"value":([0-9.]+)', _unescape(payload))
    return {name: float(value) for name, value in found}


def stage_series(payload: str) -> pd.Series:
    """Cada série do Highcharts traz ``data`` antes de ``name``."""
    series = {name: data for data, name in re.findall(r'"data":(\[\[.*?\]\])[^\[]*?"name":"([^"]+)"', _unescape(payload))}
    if "Cota (cm)" not in series:
        return pd.Series(dtype=float)
    pairs = json.loads(series["Cota (cm)"])
    index = pd.to_datetime([p[0] for p in pairs], unit="ms", utc=True)
    return pd.Series([p[1] for p in pairs], index=index, name="cota_cm")


def collect(point_id: int = POINT_ID_PORTO_MAUA) -> Path:
    payload = fetch(CHART_URL, data=chart_body(point_id), timeout=60)
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%MZ")
    path = RAW_DIR / f"porto_maua_grafico_{now}.js"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    path.with_suffix(".sha256").write_text(hashlib.sha256(payload).hexdigest() + "\n")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.parse_args()
    path = collect()
    text = path.read_text(encoding="utf-8", errors="replace")
    series = stage_series(text)
    print(path.name, thresholds(text))
    if len(series):
        print(f"cota: {len(series)} pontos, {series.index.min()} a {series.index.max()}")
    return 0 if thresholds(text) else 1


if __name__ == "__main__":
    raise SystemExit(main())
