"""Pluviômetros telemétricos da ANA dentro da bacia de Porto Mauá.

No serviço legado (``DadosHidrometeorologicos``) a chuva sai pelo código da plataforma
fluviométrica: os códigos pluviométricos (26xxxxx, 27xxxxx) respondem "Sem dados para esta
estação". Por isso a lista vem do HidroInventario de estações fluviométricas telemétricas
(``hidroinventario_tpEst1_*``, sub-bacias 73 e 74) que caem nos polígonos HydroBASINS a
montante de Porto Mauá. Um mês fechado de cada uma (``PROBE_MONTH``) diz se a plataforma
tem sensor de chuva; só essas são baixadas inteiras, pelo coletor mensal de ``src.ingest.ana``.
"""

from __future__ import annotations

import argparse
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd

from src.collectors.ana_collector import _rows
from src.ingest import ana, hydrobasins
from src.ingest.http import FetchError, fetch

ROOT = Path(__file__).resolve().parents[2]
INVENTORY_DIR = ROOT / "data" / "raw" / "ana" / "inventario"
# Postos acima da Foz (sub-bacias 70 a 73) que mediam chuva em out/2026. Só para os testes; o painel não os usa.
ABOVE_CSV = INVENTORY_DIR / "postos_acima_foz.csv"
GAUGES_CSV = ROOT / "data" / "processed" / "basins" / "ana_pluviometros.csv"
# A rodada só começa onde há alvo: Porto Mauá tem telemetria desde 2018-12, com 3 meses de chuva antecedente.
FIRST_MONTH = "2018-09"
PROBE_MONTH = (2026, 10)


def inventory() -> pd.DataFrame:
    rows = []
    for path in sorted(INVENTORY_DIR.glob("hidroinventario_tpEst1_*.xml")):
        rows += [r for r in _rows(path.read_bytes()) if "Codigo" in r]
    df = pd.DataFrame(rows).drop_duplicates("Codigo")
    df["lat"] = df.Latitude.astype(float)
    df["lon"] = df.Longitude.astype(float)
    return df


def gauges_in_basin() -> pd.DataFrame:
    inv = inventory()
    basins = hydrobasins.upstream_of(hydrobasins.load(hydrobasins.LEVEL), hydrobasins.OUTLET_PORTO_MAUA)
    zone, _ = hydrobasins.zone_of_each(basins)
    inv["hybas_id"] = pd.NA
    for basin in basins:
        inside = basin.contains(inv.lon.to_numpy(), inv.lat.to_numpy())
        inv.loc[inside, "hybas_id"] = basin.hybas_id
    found = inv[inv.hybas_id.notna()].copy()
    found["zona"] = found.hybas_id.map(zone)
    found["telemetria_inicio"] = found.PeriodoTelemetricaInicio.str[:7]
    cols = ["Codigo", "Nome", "lat", "lon", "hybas_id", "zona", "telemetria_inicio", "OperadoraSigla"]
    return found[cols].rename(columns={"Codigo": "codigo", "Nome": "nome", "OperadoraSigla": "operadora"}).sort_values("codigo")


def probe_rain(code: str) -> int:
    """Registros com chuva no mês de sondagem (o mês fica no cache bruto como qualquer outro)."""
    year, month = PROBE_MONTH
    path, _ = ana.fetch_month(code, year, month)
    return int(pd.read_parquet(path, columns=["chuva"]).chuva.notna().sum())


def fetch_year(code: str, year: int, first: str = "2000-01") -> str:
    """Um pedido por posto e ano, gravado nos mesmos arquivos mensais do coletor. ``first``: AAAA-MM do início."""
    months = [m for m in range(1, 13) if f"{year}-{m:02d}" >= first and not ana.closed_path(code, year, m).exists()]
    if not months:
        return "cache"
    url = ana.LEGACY_URL + "?" + urlencode(
        {"codEstacao": code, "dataInicio": f"01/{months[0]:02d}/{year}", "dataFim": f"31/12/{year}"})
    payload = fetch(url, timeout=120, retries=3)
    frame = ana.parse_legacy(payload)
    month = pd.to_datetime(frame.data_hora).dt.month
    meta = {"route": "legado", "url": url, "fetched_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "sha256_response": hashlib.sha256(payload).hexdigest(), "bytes_response": len(payload), "mes_fechado": True}
    for m in months:
        ana._write(frame[month == m].reset_index(drop=True), ana.closed_path(code, year, m), meta)
    return "baixado"


def download_above(first_year: int = 2019, last_year: int = 2025) -> int:
    """Histórico dos postos acima da Foz, anos fechados. O limite de um pedido por segundo é o do coletor."""
    listed = pd.read_csv(ABOVE_CSV, dtype={"codigo": str})
    failed = 0
    for year in range(last_year, first_year - 1, -1):
        for row in listed.itertuples():
            first = "2000-01" if pd.isna(row.telemetria_inicio) else str(row.telemetria_inicio)
            if first[:4] > str(year):
                continue
            try:
                fetch_year(row.codigo, year, first)
            except FetchError as error:
                failed += 1
                print(row.codigo, year, f"erro: {error}"[:150], flush=True)
        print(year, "ok", flush=True)
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--download", action="store_true", help="sonda e baixa as séries mensais (rota legada)")
    parser.add_argument("--shard", default="0/1", help="i/n: baixa só os postos de posição i, i+n, ... (processos em paralelo)")
    parser.add_argument("--acima", action="store_true", help="baixa o histórico dos postos acima da Foz (só para os testes)")
    args = parser.parse_args()
    if args.acima:
        return download_above()
    shard, shards = (int(x) for x in args.shard.split("/"))
    gauges = gauges_in_basin()
    print(gauges.groupby("zona").size().to_string())
    # Acima da Foz a afluência já vem medida pelo ONS; os pluviômetros servem para conferir a grade na área incremental.
    incremental = gauges[(gauges.zona != "acima_foz") & ~gauges.codigo.isin(ana.STATIONS)]
    print(f"área incremental: {len(incremental)} plataformas (fora as 7 já coletadas)", flush=True)
    if not args.download:
        listed = write_list()
        print(f"lista em {GAUGES_CSV.name}: {int((listed.chuva_registros_sondagem > 0).sum())} com chuva no mês de sondagem")
        return 0
    errors = 0
    for row in incremental.iloc[shard::shards].itertuples():
        rain = probe_rain(row.codigo)
        if rain == 0:
            print(row.codigo, row.nome, "sem chuva no mês de sondagem", flush=True)
            continue
        start = max(FIRST_MONTH, row.telemetria_inicio or FIRST_MONTH)
        log = ana.collect([row.codigo], start=start)
        errors += int(log.status.str.startswith("erro").sum())
        print(row.codigo, row.nome, "meses", len(log), "linhas", int(log.linhas.sum()), flush=True)
    print(f"erros: {errors}")
    return 1 if errors else 0


def write_list() -> pd.DataFrame:
    """Lista com a sondagem já feita (lê o mês de sondagem do cache bruto; não vai à rede)."""
    gauges = gauges_in_basin()
    year, month = PROBE_MONTH
    rain = {}
    for code in gauges.codigo:
        path = ana.closed_path(code, year, month)
        rain[code] = int(pd.read_parquet(path, columns=["chuva"]).chuva.notna().sum()) if path.exists() else pd.NA
    gauges["chuva_registros_sondagem"] = gauges.codigo.map(rain)
    GAUGES_CSV.parent.mkdir(parents=True, exist_ok=True)
    gauges.to_csv(GAUGES_CSV, index=False)
    return gauges


if __name__ == "__main__":
    raise SystemExit(main())
