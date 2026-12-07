"""Séries históricas diárias (HidroWeb) pelo método público ``HidroSerieHistorica`` do serviço legado.

``tipoDados``: 1 = cotas (cm), 3 = vazões (m³/s). Cada linha é um mês, com os valores diários
em ``Cota01..Cota31`` / ``Vazao01..Vazao31`` e ``NivelConsistencia`` 1 (bruto) ou 2 (consistido).

Medições de descarga e curva-chave não saem por esta rota; o download de documentos do
HidroWeb (``snirh.gov.br/hidroweb/rest/api/documento/convencionais``) passou a responder 401
em 07/12/2026 e fica pendente da credencial.

Bruto: ``data/raw/ana/hidroserie/<codigo>_tipo<N>_<AAAAMMDD>.parquet``, um arquivo por coleta,
todos os campos como texto.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from src.collectors.ana_collector import _rows
from src.ingest.http import fetch

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw" / "ana" / "hidroserie"
URL = "https://www.ana.gov.br/telemetria1ws/ServiceANA.asmx/HidroSerieHistorica"
TIPOS = {"1": "cota", "3": "vazao"}


def fetch_series(code: str, tipo: str, today=None) -> Path:
    today = today or datetime.now(timezone.utc).date()
    path = RAW_DIR / f"{code}_tipo{tipo}_{today:%Y%m%d}.parquet"
    if path.exists():
        return path
    query = {"codEstacao": code, "dataInicio": "01/01/1900", "dataFim": today.strftime("%d/%m/%Y"), "tipoDados": tipo, "nivelConsistencia": ""}
    url = URL + "?" + urlencode(query)
    payload = fetch(url, timeout=300)
    rows = [r for r in _rows(payload) if "DataHora" in r]
    df = pd.DataFrame(rows).astype(str)
    table = pa.Table.from_pandas(df, preserve_index=False)
    meta = {"url": url, "fetched_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "sha256_response": hashlib.sha256(payload).hexdigest()}
    table = table.replace_schema_metadata({b"source": json.dumps(meta).encode()})
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, path, compression="zstd")
    return path


def daily(code: str, tipo: str) -> pd.DataFrame:
    """Formato longo: data, valor, nível de consistência. Usa o arquivo mais recente."""
    path = sorted(RAW_DIR.glob(f"{code}_tipo{tipo}_*.parquet"))[-1]
    df = pq.read_table(path).to_pandas()
    prefix = "Cota" if tipo == "1" else "Vazao"
    value_cols = [f"{prefix}{d:02d}" for d in range(1, 32) if f"{prefix}{d:02d}" in df.columns]
    long = df.melt(id_vars=["DataHora", "NivelConsistencia"], value_vars=value_cols, var_name="dia", value_name="valor")
    month = pd.to_datetime(long.DataHora.str[:10])
    long["data"] = month + pd.to_timedelta(long.dia.str[-2:].astype(int) - 1, unit="D")
    long = long[long.data.dt.month == month.dt.month]
    long["valor"] = pd.to_numeric(long.valor.replace({"": None, "None": None}), errors="coerce")
    return long[["data", "NivelConsistencia", "valor"]].dropna(subset=["valor"]).sort_values(["data", "NivelConsistencia"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("codes", nargs="*", default=["74720000"])
    args = parser.parse_args()
    for code in args.codes:
        for tipo, name in TIPOS.items():
            path = fetch_series(code, tipo)
            d = daily(code, tipo)
            by_level = d.groupby("NivelConsistencia").data.agg(["min", "max", "count"])
            print(code, name, path.name)
            print(by_level.to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
