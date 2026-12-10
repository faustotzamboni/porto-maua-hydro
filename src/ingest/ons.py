"""Coletor histórico dos dados hidrológicos horários do ONS (dados abertos), com cache mensal.

Fonte: ``DADOS_HIDROLOGICOS_HO_AAAA_MM.csv`` no bucket público do ONS; existe desde 2010-01
(2009-01 e anteriores devolvem 404, conferido em 06/12/2026).

Bruto: ``data/raw/ons/ons_uruguai_AAAA-MM.parquet`` com as linhas da bacia ``URUGUAI``
(10 reservatórios), todas as colunas como texto, exatamente como no CSV, inclusive os
espaços à direita dos nomes. O filtro por bacia é a única operação: nenhum valor é alterado.
O hash e o tamanho do CSV inteiro ficam nos metadados do parquet.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from src.ingest.ana import CLOSED_AFTER_DAYS, _month_end, month_range
from src.ingest.http import fetch

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw" / "ons"
URL = "https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/dados_hidrologicos_ho/DADOS_HIDROLOGICOS_HO_{y}_{m:02d}.csv"
FIRST_MONTH = "2010-01"
BASIN = "URUGUAI"
# Reservatórios da tabela da Fase 1 (id_reservatorio já sem espaços).
PLAN_RESERVOIRS = {"RIUHFC": "FOZ CHAPECO", "RIITÁ": "ITÁ", "RIUHMA": "MACHADINHO", "RIUHBG": "BARRA GRANDE", "RIUHCN": "CAMPOS NOVOS"}


def closed_path(year: int, month: int) -> Path:
    return RAW_DIR / f"ons_uruguai_{year:04d}-{month:02d}.parquet"


def partial_path(year: int, month: int, today: date) -> Path:
    return RAW_DIR / f"ons_uruguai_{year:04d}-{month:02d}_parcial_{today:%Y%m%d}.parquet"


def parse_csv(payload: bytes) -> pd.DataFrame:
    df = pd.read_csv(io.BytesIO(payload), sep=";", dtype=str, keep_default_na=False, encoding="utf-8-sig")
    return df[df["nom_bacia"].str.strip() == BASIN].reset_index(drop=True)


def fetch_month(year: int, month: int, today: date | None = None, *, timeout: float = 600,
                retries: int | None = None, force: bool = False) -> tuple[Path, str]:
    """``force`` baixa de novo e só substitui o arquivo depois da resposta completa."""
    today = today or datetime.now(timezone.utc).date()
    closed = _month_end(year, month) <= today - timedelta(days=CLOSED_AFTER_DAYS)
    path = closed_path(year, month) if closed else partial_path(year, month, today)
    if path.exists() and not force:
        return path, "cache"
    url = URL.format(y=year, m=month)
    kwargs = {"timeout": timeout}
    if retries is not None:
        kwargs["retries"] = retries
    payload = fetch(url, **kwargs)
    df = parse_csv(payload)
    table = pa.Table.from_pandas(df, preserve_index=False)
    meta = {
        "url": url,
        "fetched_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sha256_response": hashlib.sha256(payload).hexdigest(),
        "bytes_response": len(payload),
        "filtro": f"nom_bacia.strip() == {BASIN!r}",
        "mes_fechado": closed,
    }
    table = table.replace_schema_metadata({b"source": json.dumps(meta).encode()})
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".parquet.part")
    pq.write_table(table, tmp, compression="zstd")
    tmp.replace(path)
    return path, "baixado"


def load_all() -> pd.DataFrame:
    """Meses fechados mais o parcial mais recente de cada mês aberto. Ainda é bruto (texto)."""
    by_month: dict[str, Path] = {}
    for path in sorted(RAW_DIR.glob("ons_uruguai_*.parquet")):
        month = path.stem.split("_")[2]
        current = by_month.get(month)
        if current is None or "_parcial_" in current.name and ("_parcial_" not in path.name or path.name > current.name):
            by_month[month] = path
    frames = [pq.read_table(p).to_pandas().assign(arquivo=p.name) for _, p in sorted(by_month.items())]
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def collect(start: str = FIRST_MONTH, end: date | None = None) -> pd.DataFrame:
    end = end or datetime.now(timezone.utc).date()
    log = []
    for year, month in month_range(start, end):
        try:
            path, how = fetch_month(year, month, today=end)
            log.append({"mes": f"{year:04d}-{month:02d}", "status": how, "linhas": pq.read_metadata(path).num_rows})
        except Exception as error:  # noqa: BLE001 - registra e segue
            log.append({"mes": f"{year:04d}-{month:02d}", "status": f"erro: {error!r}"[:200], "linhas": 0})
        if log[-1]["status"] != "cache":
            print(log[-1], flush=True)
    return pd.DataFrame(log)


def main() -> int:
    parser = argparse.ArgumentParser(description="Baixa o CSV horário do ONS mês a mês (bacia do Uruguai)")
    parser.add_argument("--start", default=FIRST_MONTH)
    args = parser.parse_args()
    log = collect(args.start)
    errors = log[log.status.str.startswith("erro")]
    print(f"meses: {len(log)}  linhas: {log.linhas.sum()}  erros: {len(errors)}")
    return 1 if len(errors) else 0


if __name__ == "__main__":
    raise SystemExit(main())
