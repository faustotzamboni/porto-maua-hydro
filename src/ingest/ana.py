"""Coletor histórico da telemetria ANA, com cache mensal e duas rotas.

Rota 1 (em uso): serviço legado ``telemetria1ws/ServiceANA.asmx/DadosHidrometeorologicos``,
sem credencial. A ANA anunciou a descontinuação dele; em 06/12/2026 ainda respondia.

Rota 2 (pronta, sem credencial): HidroWebService (``https://www.ana.gov.br/hidrowebservice``).
Exige identificador e senha pedidos a hidro@ana.gov.br, lidos das variáveis de ambiente
``ANA_HIDRO_ID`` e ``ANA_HIDRO_SENHA``. Sem elas, ``fetch_month_hidrowebservice`` recusa.

Bruto: ``data/raw/ana/<codigo>/<codigo>_AAAA-MM.parquet``, uma linha por registro do XML,
na ordem da resposta, sem deduplicar nem ordenar. ``data_hora`` é o texto da fonte (sem fuso).
Mês ainda aberto vai para ``..._AAAA-MM_parcial_<AAAAMMDD>.parquet`` e nunca é reaproveitado
como mês fechado.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from src.ingest.http import fetch

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw" / "ana"
LEGACY_URL = "https://www.ana.gov.br/telemetria1ws/ServiceANA.asmx/DadosHidrometeorologicos"
HIDROWEB_URL = "https://www.ana.gov.br/hidrowebservice"
# Mês só é tratado como fechado depois desta carência: a ANA às vezes completa a base com atraso.
CLOSED_AFTER_DAYS = 5

# Estações da tabela da Fase 1 (início da telemetria segundo o HidroInventario, config/stations.yaml).
STATIONS: dict[str, tuple[str, str]] = {
    "74720000": ("PORTO MAUÁ", "2018-12"),
    "74500000": ("ALTO URUGUAI", "1992-09"),
    "74329000": ("ITAPIRANGA", "2016-06"),
    "74100000": ("IRAÍ", "1996-03"),
    "74050000": ("UHE FOZ DO CHAPECÓ JUSANTE", "2009-10"),
    "73960000": ("BARRA DO CHAPECÓ AUX.", "2015-09"),
    "74800000": ("PORTO LUCENA", "2004-06"),
}

SCHEMA = pa.schema(
    [
        ("cod_estacao", pa.string()),
        ("data_hora", pa.string()),
        ("vazao", pa.float64()),
        ("nivel", pa.float64()),
        ("chuva", pa.float64()),
    ]
)


def _num(text: str | None) -> float | None:
    if text is None or text.strip() == "":
        return None
    return float(text.replace(",", "."))


def parse_legacy(payload: bytes) -> pd.DataFrame:
    root = ET.fromstring(payload)
    rows = []
    for element in root.iter():
        if element.tag.split("}", 1)[-1] != "DadosHidrometereologicos":
            continue
        fields = {child.tag.split("}", 1)[-1]: child.text for child in element}
        rows.append(
            {
                "cod_estacao": (fields.get("CodEstacao") or "").strip(),
                "data_hora": (fields.get("DataHora") or "").strip(),
                "vazao": _num(fields.get("Vazao")),
                "nivel": _num(fields.get("Nivel")),
                "chuva": _num(fields.get("Chuva")),
            }
        )
    return pd.DataFrame(rows, columns=SCHEMA.names)


def month_range(first: str, last: date) -> list[tuple[int, int]]:
    year, month = map(int, first.split("-"))
    out = []
    while (year, month) <= (last.year, last.month):
        out.append((year, month))
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return out


def _month_end(year: int, month: int) -> date:
    nxt = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    return nxt - timedelta(days=1)


def closed_path(code: str, year: int, month: int) -> Path:
    return RAW_DIR / code / f"{code}_{year:04d}-{month:02d}.parquet"


def partial_path(code: str, year: int, month: int, today: date) -> Path:
    return RAW_DIR / code / f"{code}_{year:04d}-{month:02d}_parcial_{today:%Y%m%d}.parquet"


def legacy_url(code: str, year: int, month: int) -> str:
    query = {
        "codEstacao": code,
        "dataInicio": date(year, month, 1).strftime("%d/%m/%Y"),
        "dataFim": _month_end(year, month).strftime("%d/%m/%Y"),
    }
    return LEGACY_URL + "?" + urlencode(query)


def _write(df: pd.DataFrame, path: Path, meta: dict) -> None:
    table = pa.Table.from_pandas(df, schema=SCHEMA, preserve_index=False)
    table = table.replace_schema_metadata({b"source": json.dumps(meta).encode()})
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".parquet.part")
    pq.write_table(table, tmp, compression="zstd")
    tmp.replace(path)


def fetch_month(code: str, year: int, month: int, today: date | None = None, *, timeout: float = 300,
                retries: int | None = None, force: bool = False) -> tuple[Path, str]:
    """Baixa um mês pela rota legada. Devolve (arquivo, 'cache' | 'baixado').

    ``force`` baixa de novo mesmo com o arquivo no disco e só o substitui depois
    da resposta completa. Se a rede falha, o arquivo anterior fica.
    """
    today = today or datetime.now(timezone.utc).date()
    closed = _month_end(year, month) <= today - timedelta(days=CLOSED_AFTER_DAYS)
    path = closed_path(code, year, month) if closed else partial_path(code, year, month, today)
    if path.exists() and not force:
        return path, "cache"
    url = legacy_url(code, year, month)
    kwargs = {"timeout": timeout}
    if retries is not None:
        kwargs["retries"] = retries
    payload = fetch(url, **kwargs)
    df = parse_legacy(payload)
    _write(
        df,
        path,
        {
            "route": "legado",
            "url": url,
            "fetched_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "sha256_response": hashlib.sha256(payload).hexdigest(),
            "bytes_response": len(payload),
            "mes_fechado": closed,
        },
    )
    return path, "baixado"


def fetch_month_hidrowebservice(code: str, year: int, month: int) -> Path:
    """Rota 2. Fica parada até existir credencial; não tenta autenticar sem ela."""
    ident, password = os.environ.get("ANA_HIDRO_ID"), os.environ.get("ANA_HIDRO_SENHA")
    if not ident or not password:
        raise PermissionError("HidroWebService exige ANA_HIDRO_ID e ANA_HIDRO_SENHA (credencial pedida a hidro@ana.gov.br)")
    raise NotImplementedError(
        "Credencial presente, mas a rota ainda não foi conferida contra a documentação do HidroWebService. "
        "Implementar ao receber a credencial: autenticação OAuth em /EstacoesTelemetricas/OAUth/v1 e "
        "consulta em /EstacoesTelemetricas/HidroinfoanaSerieTelemetricaAdotada/v1."
    )


def load_station(code: str) -> pd.DataFrame:
    """Junta os meses fechados e o parcial mais recente de cada mês aberto. Ainda é bruto: sem fuso, sem QC."""
    files = sorted((RAW_DIR / code).glob(f"{code}_*.parquet"))
    by_month: dict[str, Path] = {}
    for path in files:
        month = path.stem.split("_")[1]
        current = by_month.get(month)
        if current is None or "_parcial_" in current.name and ("_parcial_" not in path.name or path.name > current.name):
            by_month[month] = path
    frames = [pq.read_table(p).to_pandas().assign(arquivo=p.name) for _, p in sorted(by_month.items())]
    if not frames:
        return pd.DataFrame(columns=SCHEMA.names + ["arquivo"])
    return pd.concat(frames, ignore_index=True)


def collect(codes: list[str], start: str | None = None, end: date | None = None) -> pd.DataFrame:
    end = end or datetime.now(timezone.utc).date()
    log = []
    for code in codes:
        first = start or STATIONS[code][1]
        for year, month in month_range(first, end):
            try:
                path, how = fetch_month(code, year, month, today=end)
                rows = pq.read_metadata(path).num_rows
                log.append({"codigo": code, "mes": f"{year:04d}-{month:02d}", "status": how, "linhas": rows})
            except Exception as error:  # noqa: BLE001 - registra e segue para o próximo mês
                log.append({"codigo": code, "mes": f"{year:04d}-{month:02d}", "status": f"erro: {error!r}"[:200], "linhas": 0})
            if log[-1]["status"] != "cache":
                print(log[-1], flush=True)
    return pd.DataFrame(log)


def main() -> int:
    parser = argparse.ArgumentParser(description="Baixa a telemetria ANA mês a mês (rota legada)")
    parser.add_argument("codes", nargs="*", default=list(STATIONS))
    parser.add_argument("--start", help="AAAA-MM; padrão é o início da telemetria de cada estação")
    args = parser.parse_args()
    log = collect(args.codes, start=args.start)
    errors = log[log.status.str.startswith("erro")]
    print(log.groupby("codigo").agg(meses=("mes", "count"), linhas=("linhas", "sum")).to_string())
    print(f"erros: {len(errors)}")
    return 1 if len(errors) else 0


if __name__ == "__main__":
    raise SystemExit(main())
