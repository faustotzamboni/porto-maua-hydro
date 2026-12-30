"""Coletor histórico do Open-Meteo: ERA5-Land (chuva e umidade do solo) e previsões passadas.

Pontos: ``data/processed/basins/grid_points.csv``. Tudo é pedido em ``timezone=GMT``, então
as horas já chegam em UTC. Isso evita a ambiguidade do horário de verão brasileiro (vigente até
fev/2019), que existiria com ``America/Sao_Paulo``.

Bruto: ``data/raw/openmeteo/<produto>/<produto>_<AAAA>_<lote>.parquet`` em formato longo,
uma linha por ponto e hora, com os valores como a API devolveu. ``lat_grid``/``lon_grid``
são as coordenadas da célula que a API escolheu para o ponto pedido.

Cota do plano gratuito: ~10.000 chamadas ponderadas por dia; um ano de um ponto pesa ~26.
O coletor guarda cada bloco assim que chega e, ao receber 429, para e pode ser retomado.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from src.ingest.http import FetchError, fetch

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw" / "openmeteo"
GRID_CSV = ROOT / "data" / "processed" / "basins" / "grid_points.csv"
BATCH = 10


@dataclass(frozen=True)
class Product:
    name: str
    url: str
    model: str
    variables: tuple[str, ...]
    first_year: int
    # dias de atraso típico da fonte; bloco que termina depois de hoje - atraso fica como parcial
    lag_days: int


PRODUCTS = {
    # A chuva horária vem do ERA5 (0,25°). Pelo Open-Meteo, ``precipitation`` do ERA5-Land chega
    # inteiramente nula (conferido em 07/12/2026 nos blocos 2016-2020); o ERA5-Land fica só para
    # a umidade do solo. A coluna nula continua nos arquivos brutos, como a fonte devolveu.
    "era5": Product(
        "era5",
        "https://archive-api.open-meteo.com/v1/archive",
        "era5",
        ("precipitation",),
        2016,
        6,
    ),
    "era5_land": Product(
        "era5_land",
        "https://archive-api.open-meteo.com/v1/archive",
        "era5_land",
        ("precipitation", "soil_moisture_0_to_7cm", "soil_moisture_7_to_28cm"),
        2016,
        6,
    ),
    # Começo de cada rodada do ECMWF IFS (9 km) costurado, desde 2017. É a chuva já passada, melhor que a do
    # ERA5 nesta bacia; não é previsão com antecedência.
    "ifs_hist": Product(
        "ifs_hist",
        "https://archive-api.open-meteo.com/v1/archive",
        "ecmwf_ifs",
        ("precipitation",),
        2019,
        2,
    ),
    # Previous Runs API: valor da rodada de N dias antes para a mesma hora válida. Primeiro dia com
    # previous_day3 (busca binária em 07/12/2026): ECMWF IFS 0,25° 2024-02-06; GFS 2024-01-22.
    # A Historical Forecast API (desde 2022) costura só o início de cada rodada e não serve como
    # previsão com antecedência; por isso não é baixada.
    "prev_ecmwf_ifs025": Product(
        "prev_ecmwf_ifs025",
        "https://previous-runs-api.open-meteo.com/v1/forecast",
        "ecmwf_ifs025",
        ("precipitation", *(f"precipitation_previous_day{n}" for n in range(1, 6))),
        2024,
        1,
    ),
    "prev_gfs_seamless": Product(
        "prev_gfs_seamless",
        "https://previous-runs-api.open-meteo.com/v1/forecast",
        "gfs_seamless",
        ("precipitation", *(f"precipitation_previous_day{n}" for n in range(1, 6))),
        2024,
        1,
    ),
}


def block_path(product: str, year: int, batch: int, partial_on: date | None) -> Path:
    suffix = "" if partial_on is None else f"_parcial_{partial_on:%Y%m%d}"
    return RAW_DIR / product / f"{product}_{year:04d}_b{batch:02d}{suffix}.parquet"


def request_url(product: Product, points: pd.DataFrame, start: date, end: date, extra: dict | None = None) -> str:
    query = {
        "latitude": ",".join(f"{v:g}" for v in points.lat),
        "longitude": ",".join(f"{v:g}" for v in points.lon),
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "hourly": ",".join(product.variables),
        "models": product.model,
        "timezone": "GMT",
        **(extra or {}),
    }
    return product.url + "?" + urlencode(query, safe=",")


def parse(payload: bytes, points: pd.DataFrame) -> pd.DataFrame:
    data = json.loads(payload)
    if isinstance(data, dict):
        data = [data]
    if len(data) != len(points):
        raise ValueError(f"API devolveu {len(data)} locais para {len(points)} pedidos")
    frames = []
    for point, loc in zip(points.itertuples(index=False), data):
        hourly = loc["hourly"]
        frame = pd.DataFrame({k: v for k, v in hourly.items() if k != "time"})
        frame.insert(0, "time", pd.to_datetime(hourly["time"]).tz_localize("UTC"))
        frame.insert(0, "elevation", float(loc.get("elevation", float("nan"))))
        frame.insert(0, "lon_grid", float(loc["longitude"]))
        frame.insert(0, "lat_grid", float(loc["latitude"]))
        frame.insert(0, "point_id", point.point_id)
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def fetch_block(product: Product, year: int, batch: int, points: pd.DataFrame, today: date) -> tuple[Path, str]:
    start = date(year, 1, 1)
    last_available = today - timedelta(days=product.lag_days)
    end = min(date(year, 12, 31), last_available)
    closed = date(year, 12, 31) <= last_available
    path = block_path(product.name, year, batch, None if closed else today)
    if path.exists():
        return path, "cache"
    url = request_url(product, points, start, end)
    payload = fetch(url, timeout=900, retries=3)
    df = parse(payload, points)
    table = pa.Table.from_pandas(df, preserve_index=False)
    meta = {
        "url": url,
        "fetched_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sha256_response": hashlib.sha256(payload).hexdigest(),
        "bloco_fechado": closed,
    }
    table = table.replace_schema_metadata({b"source": json.dumps(meta).encode()})
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".parquet.part")
    pq.write_table(table, tmp, compression="zstd")
    tmp.replace(path)
    return path, "baixado"


def collect(product_name: str, first_year: int | None = None, today: date | None = None) -> pd.DataFrame:
    product = PRODUCTS[product_name]
    today = today or datetime.now(timezone.utc).date()
    grid = pd.read_csv(GRID_CSV)
    log = []
    for year in range(first_year or product.first_year, today.year + 1):
        for batch, offset in enumerate(range(0, len(grid), BATCH)):
            points = grid.iloc[offset : offset + BATCH]
            try:
                path, how = fetch_block(product, year, batch, points, today)
                log.append({"ano": year, "lote": batch, "status": how})
            except FetchError as error:
                log.append({"ano": year, "lote": batch, "status": f"erro: {error}"[:200]})
                print(log[-1], flush=True)
                if "429" in str(error) or "tentativas" in str(error):
                    print("limite da API atingido; retome mais tarde (o que já veio está gravado)", flush=True)
                    return pd.DataFrame(log)
                continue
            if how != "cache":
                print(log[-1], flush=True)
    return pd.DataFrame(log)


def load(product_name: str) -> pd.DataFrame:
    """Blocos fechados mais o parcial mais recente de cada bloco aberto."""
    chosen: dict[str, Path] = {}
    for path in sorted((RAW_DIR / product_name).glob(f"{product_name}_*.parquet")):
        key = "_".join(path.stem.split("_parcial_")[0].split("_")[-2:])
        current = chosen.get(key)
        if current is None or "_parcial_" in current.name and ("_parcial_" not in path.name or path.name > current.name):
            chosen[key] = path
    frames = [pq.read_table(p).to_pandas() for _, p in sorted(chosen.items())]
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def main() -> int:
    parser = argparse.ArgumentParser(description="Baixa séries históricas do Open-Meteo para a grade das sub-bacias")
    parser.add_argument("product", choices=sorted(PRODUCTS))
    parser.add_argument("--first-year", type=int)
    args = parser.parse_args()
    log = collect(args.product, args.first_year)
    print(log.status.str.split(":").str[0].value_counts().to_string())
    return 1 if log.status.str.startswith("erro").any() else 0


if __name__ == "__main__":
    raise SystemExit(main())
