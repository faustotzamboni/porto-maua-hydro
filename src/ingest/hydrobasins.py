"""Polígonos HydroBASINS v1c (Lehner & Grill, 2013) e grade de pontos por sub-bacia.

Fonte: https://data.hydrosheds.org/file/HydroBASINS/standard/hybas_sa_lev07_v1c.zip
O zip fica em ``data/raw/hydrobasins/`` (ignorado pelo git, re-baixável).

Leitura direta de .shp/.dbf com ``struct``: o projeto não usa geopandas.
"""

from __future__ import annotations

import io
import struct
import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from matplotlib.path import Path as MplPath

from src.ingest.http import fetch_cached

ROOT = Path(__file__).resolve().parents[2]
URL = "https://data.hydrosheds.org/file/HydroBASINS/standard/hybas_sa_lev{level:02d}_v1c.zip"


def raw_zip(level: int = 7) -> Path:
    return ROOT / "data" / "raw" / "hydrobasins" / f"hybas_sa_lev{level:02d}_v1c.zip"


def download(level: int = 7) -> Path:
    path = raw_zip(level)
    fetch_cached(URL.format(level=level), path, timeout=600)
    return path


def read_dbf(payload: bytes) -> list[dict]:
    n_records, header_len, record_len = struct.unpack("<IHH", payload[4:12])
    fields = []
    offset = 32
    while payload[offset] != 0x0D:
        name = payload[offset : offset + 11].split(b"\x00", 1)[0].decode("ascii")
        kind = chr(payload[offset + 11])
        length = payload[offset + 16]
        decimals = payload[offset + 17]
        fields.append((name, kind, length, decimals))
        offset += 32
    records = []
    for index in range(n_records):
        start = header_len + index * record_len + 1
        row = {}
        pos = start
        for name, kind, length, decimals in fields:
            raw = payload[pos : pos + length].decode("latin-1").strip()
            pos += length
            if kind in "NF":
                if raw == "":
                    row[name] = None
                elif decimals == 0 and "." not in raw:
                    row[name] = int(raw)
                else:
                    row[name] = float(raw)
            else:
                row[name] = raw
        records.append(row)
    return records


def read_shp_polygons(payload: bytes) -> list[list[np.ndarray]]:
    """Cada registro vira uma lista de anéis (arrays Nx2 de lon, lat)."""
    shapes = []
    pos = 100
    while pos < len(payload):
        _, content_words = struct.unpack(">ii", payload[pos : pos + 8])
        body = payload[pos + 8 : pos + 8 + content_words * 2]
        pos += 8 + content_words * 2
        shape_type = struct.unpack("<i", body[:4])[0]
        if shape_type == 0:
            shapes.append([])
            continue
        if shape_type != 5:
            raise ValueError(f"tipo de shape {shape_type} não suportado")
        n_parts, n_points = struct.unpack("<ii", body[36:44])
        parts = list(struct.unpack(f"<{n_parts}i", body[44 : 44 + 4 * n_parts]))
        coords = np.frombuffer(body, dtype="<f8", count=2 * n_points, offset=44 + 4 * n_parts).reshape(-1, 2)
        bounds = parts + [n_points]
        shapes.append([coords[bounds[i] : bounds[i + 1]].copy() for i in range(n_parts)])
    return shapes


@dataclass
class Basin:
    hybas_id: int
    next_down: int
    sub_area_km2: float
    up_area_km2: float
    rings: list[np.ndarray]

    def contains(self, lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
        """Regra par-ímpar sobre todos os anéis, para respeitar buracos."""
        pts = np.column_stack([lon, lat])
        inside = np.zeros(len(pts), dtype=bool)
        for ring in self.rings:
            inside ^= MplPath(ring).contains_points(pts)
        return inside


def load(level: int = 7) -> list[Basin]:
    with zipfile.ZipFile(raw_zip(level)) as archive:
        stem = f"hybas_sa_lev{level:02d}_v1c"
        records = read_dbf(archive.read(stem + ".dbf"))
        shapes = read_shp_polygons(archive.read(stem + ".shp"))
    return [
        Basin(r["HYBAS_ID"], r["NEXT_DOWN"], float(r["SUB_AREA"]), float(r["UP_AREA"]), shape)
        for r, shape in zip(records, shapes)
    ]


def upstream_of(basins: list[Basin], outlet_id: int) -> list[Basin]:
    """O próprio polígono de saída e todos os que drenam para ele."""
    children: dict[int, list[Basin]] = {}
    by_id = {b.hybas_id: b for b in basins}
    for basin in basins:
        children.setdefault(basin.next_down, []).append(basin)
    found, stack = [], [by_id[outlet_id]]
    while stack:
        current = stack.pop()
        found.append(current)
        stack.extend(children.get(current.hybas_id, []))
    return found


def containing(basins: list[Basin], lon: float, lat: float) -> list[Basin]:
    return [b for b in basins if b.contains(np.array([lon]), np.array([lat]))[0]]


LEVEL = 8
# Polígono de nível 8 que contém o posto: área acumulada 90.708,7 km² (ANA: 90.700).
OUTLET_PORTO_MAUA = 6080818260
# Zonas da mais a montante para a mais a jusante. Cada polígono fica na primeira zona
# cujo posto de controle o tem a montante. Coordenadas do HidroInventario (config/stations.yaml).
ZONE_STATIONS: list[tuple[str, str, float, float]] = [
    ("acima_foz", "74040080", -53.0433, -27.14),
    ("chapeco", "73960000", -52.9544, -27.0419),
    ("varzea", "74270000", -53.3203, -27.2786),
    ("guarita", "74370000", -53.6444, -27.3328),
    ("peperi", "74424500", -53.7061, -26.9333),
    ("turvo", "74470000", -53.8808, -27.3922),
    ("foz_irai", "74100000", -53.2297, -27.1756),
    ("irai_itapiranga", "74329000", -53.7097, -27.1717),
    ("itapiranga_altouruguai", "74500000", -54.1397, -27.3019),
    ("altouruguai_portomaua", "74720000", -54.6831, -27.5781),
]
GRID_STEP = {"acima_foz": 0.5}
DEFAULT_STEP = 0.25


def zone_of_each(basins: list[Basin]) -> tuple[dict[int, str], list[dict]]:
    """Devolve {hybas_id: zona} e a conferência de área de cada posto de controle."""
    by_id = {b.hybas_id: b for b in basins}
    zone: dict[int, str] = {}
    checks = []
    for name, code, lon, lat in ZONE_STATIONS:
        hits = containing(basins, lon, lat)
        outlet = hits[0]
        if name == "altouruguai_portomaua":
            outlet = by_id[OUTLET_PORTO_MAUA]
        checks.append({"zona": name, "posto": code, "hybas_id": outlet.hybas_id, "up_area_km2": outlet.up_area_km2})
        for basin in upstream_of(basins, outlet.hybas_id):
            zone.setdefault(basin.hybas_id, name)
    return zone, checks


def build_grid(basins: list[Basin], zone: dict[int, str]) -> list[dict]:
    """Pontos alinhados à grade do ECMWF (múltiplos de 0,25°) que caem dentro de cada polígono.

    Acima da Foz o passo é 0,5°: a afluência dessa área já é medida pelo ONS.
    Na área incremental (passo 0,25°), polígono sem ponto interno recebe o ponto
    de grade mais próximo do seu centro.
    """
    rows = []
    for basin in basins:
        name = zone[basin.hybas_id]
        step = GRID_STEP.get(name, DEFAULT_STEP)
        allpts = np.vstack(basin.rings)
        lon0, lat0 = np.floor(allpts.min(axis=0) / step) * step
        lon1, lat1 = np.ceil(allpts.max(axis=0) / step) * step
        lons, lats = np.meshgrid(np.arange(lon0, lon1 + 1e-9, step), np.arange(lat0, lat1 + 1e-9, step))
        lons, lats = lons.ravel(), lats.ravel()
        inside = basin.contains(lons, lats)
        chosen = list(zip(lons[inside], lats[inside]))
        nearest = False
        if not chosen and step == DEFAULT_STEP:
            outer = max(basin.rings, key=len)
            c_lon, c_lat = outer.mean(axis=0)
            chosen = [(round(c_lon / DEFAULT_STEP) * DEFAULT_STEP, round(c_lat / DEFAULT_STEP) * DEFAULT_STEP)]
            nearest = True
        for lon, lat in chosen:
            rows.append(
                {
                    "lat": round(float(lat), 2),
                    "lon": round(float(lon), 2),
                    "hybas_id": basin.hybas_id,
                    "zona": name,
                    "passo_grau": step,
                    "ponto_mais_proximo": nearest,
                    "sub_area_km2": basin.sub_area_km2,
                }
            )
    return rows


OUT_DIR = ROOT / "data" / "processed" / "basins"
GRID_CSV = OUT_DIR / "grid_points.csv"
MEMBERSHIP_CSV = OUT_DIR / "grid_membership.csv"
POLYGONS_GEOJSON = OUT_DIR / "porto_maua_lev08.geojson"
ZONES_CSV = OUT_DIR / "zones.csv"


def write_outputs() -> dict:
    import json

    import pandas as pd

    download(LEVEL)
    basins = upstream_of(load(LEVEL), OUTLET_PORTO_MAUA)
    zone, checks = zone_of_each(basins)
    membership = pd.DataFrame(build_grid(basins, zone))
    points = (
        membership[["lat", "lon", "passo_grau"]]
        .sort_values(["passo_grau", "lat", "lon"])
        .drop_duplicates(["lat", "lon"])
        .reset_index(drop=True)
    )
    points.insert(0, "point_id", [f"p{i:03d}" for i in range(len(points))])
    membership = membership.merge(points[["point_id", "lat", "lon"]], on=["lat", "lon"])
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    points.to_csv(GRID_CSV, index=False)
    membership.to_csv(MEMBERSHIP_CSV, index=False)
    zones = pd.DataFrame([{"hybas_id": b.hybas_id, "zona": zone[b.hybas_id], "sub_area_km2": b.sub_area_km2} for b in basins])
    zone_table = zones.groupby("zona").agg(poligonos=("hybas_id", "count"), area_km2=("sub_area_km2", "sum")).reset_index()
    zone_table = zone_table.merge(pd.DataFrame(checks), on="zona")
    zone_table.to_csv(ZONES_CSV, index=False)
    features = [
        {
            "type": "Feature",
            "properties": {"hybas_id": b.hybas_id, "next_down": b.next_down, "zona": zone[b.hybas_id],
                           "sub_area_km2": b.sub_area_km2, "up_area_km2": b.up_area_km2},
            "geometry": {"type": "MultiPolygon", "coordinates": [[np.round(r, 4).tolist()] for r in b.rings]},
        }
        for b in basins
    ]
    POLYGONS_GEOJSON.write_text(
        json.dumps({"type": "FeatureCollection", "source": URL.format(level=LEVEL), "features": features}),
        encoding="utf-8",
    )
    return {"poligonos": len(basins), "area_km2": round(sum(b.sub_area_km2 for b in basins), 1), "pontos": len(points)}


def load_grid():
    import pandas as pd

    return pd.read_csv(GRID_CSV)


if __name__ == "__main__":
    print(write_outputs())
