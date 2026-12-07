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
from pathlib import Path

import pandas as pd

from src.collectors.ana_collector import _rows
from src.ingest import ana, hydrobasins

ROOT = Path(__file__).resolve().parents[2]
INVENTORY_DIR = ROOT / "data" / "raw" / "ana" / "inventario"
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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--download", action="store_true", help="sonda e baixa as séries mensais (rota legada)")
    parser.add_argument("--shard", default="0/1", help="i/n: baixa só os postos de posição i, i+n, ... (processos em paralelo)")
    args = parser.parse_args()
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
