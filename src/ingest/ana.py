"""Coletor histórico da telemetria ANA, com cache mensal e duas rotas.

Rota 1 (em uso): serviço legado ``telemetria1ws/ServiceANA.asmx/DadosHidrometeorologicos``,
sem credencial. A ANA anunciou a descontinuação dele; em 06/12/2026 ainda respondia.

Rota 2 (reserva da coleta ao vivo desde 19/12/2026): HidroWebService
(``https://www.ana.gov.br/hidrowebservice``). Identificador e senha vêm de ``ANA_HIDRO_ID`` e
``ANA_HIDRO_SENHA``: segredos do repositório no Actions, ``.env`` no PC (fora do git). Uma consulta
traz 30 dias de várias estações; ``write_month_hidrowebservice`` grava no mesmo esquema da rota 1.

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
import threading
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, urlencode

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from src.ingest.http import FetchError, fetch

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


# Rota 2: HidroWebService. Credencial recebida em 16/12/2026. Conferida em 19/12/2026 contra a
# rota legada: 74720000 e 74500000, dezembro inteiro (1.783 e 1.791 linhas), mesmas horas locais
# e diferença zero em nível, vazão e chuva.
HIDRO_LOGIN = "EstacoesTelemetricas/OAUth/v1"
HIDRO_SERIES = "EstacoesTelemetricas/HidroinfoanaSerieTelemetricaAdotada/v2"
# A ANA dá 1 h de validade ao token; ele é reusado por 50 min.
HIDRO_TOKEN_REUSE_S = 50 * 60
# A telemetria da ANA vem em hora local, UTC-3 (src.qc.process.ANA_UTC_OFFSET_H).
ANA_LOCAL_OFFSET_H = 3
_token: dict = {}
_token_lock = threading.Lock()


def _load_dotenv() -> None:
    """Lê o .env da raiz, se existir, só para o que ainda não está no ambiente. Nunca imprime valores."""
    path = ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def hidro_credentials() -> tuple[str, str] | None:
    """ANA_HIDRO_ID e ANA_HIDRO_SENHA do ambiente (segredos no Actions) ou do .env local."""
    _load_dotenv()
    ident, password = os.environ.get("ANA_HIDRO_ID"), os.environ.get("ANA_HIDRO_SENHA")
    return (ident, password) if ident and password else None


def _hidro_token(timeout: float) -> str:
    creds = hidro_credentials()
    if creds is None:
        raise PermissionError("HidroWebService exige ANA_HIDRO_ID e ANA_HIDRO_SENHA")
    with _token_lock:
        if _token.get("value") and time.monotonic() - _token["at"] < HIDRO_TOKEN_REUSE_S:
            return _token["value"]
        payload = fetch(f"{HIDROWEB_URL}/{HIDRO_LOGIN}", timeout=timeout, retries=0,
                        extra_headers={"Identificador": creds[0], "Senha": creds[1]})
        # O login devolve "token" (32 caracteres, recusado nas consultas) e "tokenautenticacao" (JWT).
        token = (json.loads(payload).get("items") or {}).get("tokenautenticacao")
        if not token:
            raise FetchError("login do HidroWebService veio sem tokenautenticacao")
        _token.update(value=token, at=time.monotonic())
        return token


def _num_any(value) -> float | None:
    if value is None:
        return None
    return _num(str(value))


def parse_hidrowebservice(payload: bytes) -> pd.DataFrame:
    """Resposta da v2 no esquema do bruto: hora local em texto, como a rota legada, mais nova primeiro."""
    items = json.loads(payload).get("items") or []
    rows = [
        {
            "cod_estacao": str(item.get("codigoestacao") or "").strip(),
            "data_hora": str(item.get("Data_Hora_Medicao") or "").strip()[:19],
            "vazao": _num_any(item.get("Vazao_Adotada")),
            "nivel": _num_any(item.get("Cota_Adotada")),
            "chuva": _num_any(item.get("Chuva_Adotada")),
        }
        for item in items
    ]
    df = pd.DataFrame(rows, columns=SCHEMA.names)
    return df.sort_values(["cod_estacao", "data_hora"], ascending=[True, False], kind="stable").reset_index(drop=True)


def fetch_recent_hidrowebservice(codes: list[str], *, timeout: float = 60, now: datetime | None = None) -> pd.DataFrame:
    """Últimos 30 dias das estações numa consulta só (a v2 aceita códigos separados por vírgula)."""
    now = now or datetime.now(timezone.utc)
    local_day = (now - timedelta(hours=ANA_LOCAL_OFFSET_H)).date()
    token = _hidro_token(timeout)
    query = urlencode(
        {
            "Codigos_Estacoes": ",".join(codes),
            "Tipo Filtro Data": "DATA_LEITURA",
            "Data de Busca (yyyy-MM-dd)": local_day.isoformat(),
            "Range Intervalo de busca": "DIAS_30",
        },
        quote_via=quote,
    )
    payload = fetch(f"{HIDROWEB_URL}/{HIDRO_SERIES}?{query}", timeout=timeout, retries=0,
                    extra_headers={"Authorization": f"Bearer {token}"})
    return parse_hidrowebservice(payload)


def _latest_on_disk(code: str, year: int, month: int) -> Path | None:
    closed = closed_path(code, year, month)
    if closed.exists():
        return closed
    partials = sorted((RAW_DIR / code).glob(f"{code}_{year:04d}-{month:02d}_parcial_*.parquet"))
    return partials[-1] if partials else None


def write_month_hidrowebservice(frame: pd.DataFrame, code: str, year: int, month: int, today: date) -> tuple[Path, int]:
    """Grava o mês com as linhas da rota 2 como parcial do dia.

    A janela da v2 é de 30 dias. O que o arquivo anterior do mês tem antes dela continua, para o
    parcial não perder o começo do mês. Um mês fechado já no disco não é tocado: ele vence o parcial.
    """
    prefix = f"{year:04d}-{month:02d}"
    new = frame[(frame.cod_estacao == code) & frame.data_hora.str.startswith(prefix)]
    if new.empty:
        raise FetchError(f"rota 2 sem linhas de {code} em {prefix}")
    previous = _latest_on_disk(code, year, month)
    if previous is not None and previous == closed_path(code, year, month):
        return previous, 0
    if previous is not None:
        old = pq.read_table(previous).to_pandas()
        older = old[old.data_hora.astype(str) < new.data_hora.min()]
        new = pd.concat([new, older], ignore_index=True)
    path = partial_path(code, year, month, today)
    _write(
        new[SCHEMA.names],
        path,
        {
            "route": "hidrowebservice",
            "url": f"{HIDROWEB_URL}/{HIDRO_SERIES}",
            "fetched_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "mes_fechado": False,
        },
    )
    return path, len(new)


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
