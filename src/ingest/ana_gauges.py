"""Pluviômetros telemétricos da ANA dentro da bacia de Porto Mauá.

Lê o HidroInventario gravado em ``data/raw/ana/inventario/`` (estações pluviométricas,
sub-bacias 73 e 74) e guarda as que caem num dos 137 polígonos HydroBASINS a montante
de Porto Mauá. A série de cada uma é baixada pelo mesmo coletor mensal de ``src.ingest.ana``.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from src.collectors.ana_collector import _rows
from src.ingest import ana, hydrobasins

ROOT = Path(__file__).resolve().parents[2]
INVENTORY_DIR = ROOT / "data" / "raw" / "ana" / "inventario"
GAUGES_CSV = ROOT / "data" / "processed" / "basins" / "ana_pluviometros.csv"
# A rodada só começa onde há alvo: Porto Mauá tem telemetria desde 2018-12, com 3 meses de chuva antecedente.
FIRST_MONTH = "2018-09"


def inventory() -> pd.DataFrame:
    rows = []
    for path in sorted(INVENTORY_DIR.glob("hidroinventario_tpEst2_*.xml")):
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
    cols = ["Codigo", "Nome", "lat", "lon", "hybas_id", "zona", "Operando", "TipoEstacaoTelemetrica", "telemetria_inicio", "OperadoraSigla"]
    return found[cols].rename(columns={"Codigo": "codigo", "Nome": "nome", "Operando": "operando",
                                       "TipoEstacaoTelemetrica": "telemetrica", "OperadoraSigla": "operadora"}).sort_values("codigo")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--download", action="store_true", help="baixa as séries mensais (rota legada)")
    parser.add_argument("--shard", default="0/1", help="i/n: baixa só os postos de posição i, i+n, ... (processos em paralelo)")
    args = parser.parse_args()
    shard, shards = (int(x) for x in args.shard.split("/"))
    gauges = gauges_in_basin()
    GAUGES_CSV.parent.mkdir(parents=True, exist_ok=True)
    gauges.to_csv(GAUGES_CSV, index=False)
    print(gauges.groupby("zona").size().to_string())
    print(f"total: {len(gauges)}  operando: {(gauges.operando == '1').sum()}  telemétricas: {(gauges.telemetrica == '1').sum()}")
    if not args.download:
        return 0
    # Acima da Foz a afluência já vem medida pelo ONS; os pluviômetros servem para conferir a grade na área incremental.
    chosen = gauges[(gauges.telemetrica == "1") & (gauges.operando == "1") & (gauges.zona != "acima_foz")]
    print(f"a baixar: {len(chosen)} postos; esta fatia: {len(chosen.iloc[shard::shards])}", flush=True)
    chosen = chosen.iloc[shard::shards]
    errors = 0
    for row in chosen.itertuples():
        start = max(FIRST_MONTH, row.telemetria_inicio or FIRST_MONTH)
        log = ana.collect([row.codigo], start=start)
        errors += int(log.status.str.startswith("erro").sum())
        print(row.codigo, row.nome, "meses", len(log), "linhas", int(log.linhas.sum()), flush=True)
    print(f"erros: {errors}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
