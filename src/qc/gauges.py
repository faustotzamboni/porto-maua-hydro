"""Chuva horária dos pluviômetros telemétricos da ANA na área incremental, com QC, e média por zona.

Bruto: ``data/raw/ana/<codigo>/`` (campo ``chuva``, mm desde o registro anterior, hora local UTC−3).
Saída em ``data/processed/series/``:
- ``chuva_postos_horario.parquet``: time_utc, codigo, chuva_mm (soma em (T − 1 h, T]), flag;
- ``chuva_zona_postos_horario.parquet``: tempo x zona, média dos postos válidos, mais ``n_<zona>``.

Regras:
- ``travado``: o mesmo valor >= 5 mm em 3 registros seguidos (contador acumulado preso);
- ``excesso``: mais de 60 mm na hora;
- ``isolado``: mais de 20 mm na hora com pelo menos 3 vizinhos a até 60 km medindo e nenhum
  passando de 2 mm;
- ``dia_excessivo``: mais de 250 mm no dia UTC.
Hora sem registro fica sem valor (não vira zero).

``travado`` e ``dia_excessivo`` invalidam o trecho inteiro, inclusive as horas anteriores à repetição
ou ao acumulado passar de 250 mm. A versão causal (``--causal``, sufixo ``_causal``, usada pelas features)
só invalida a partir do 3º registro repetido e da hora em que o acumulado do dia passa de 250 mm.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from src.ingest import ana

ROOT = Path(__file__).resolve().parents[2]
GAUGES_CSV = ROOT / "data" / "processed" / "basins" / "ana_pluviometros.csv"
OUT_DIR = ROOT / "data" / "processed" / "series"
STATION_OUT = OUT_DIR / "chuva_postos_horario.parquet"
ZONE_OUT = OUT_DIR / "chuva_zona_postos_horario.parquet"

STUCK_MM = 5.0
STUCK_RUN = 3
HOUR_MAX_MM = 60.0
ISOLATED_MM = 20.0
NEIGHBOR_KM = 60.0
NEIGHBOR_MIN = 3
NEIGHBOR_DRY_MM = 2.0
DAY_MAX_MM = 250.0


def gauges() -> pd.DataFrame:
    g = pd.read_csv(GAUGES_CSV, dtype={"codigo": str})
    return g[g.codigo.map(lambda c: (ana.RAW_DIR / c).exists())].reset_index(drop=True)


def stuck_mask(values: np.ndarray, min_mm: float = STUCK_MM, run: int = STUCK_RUN, causal: bool = False) -> np.ndarray:
    """Registros que repetem o mesmo valor >= ``min_mm`` por ``run`` registros seguidos (a partir do primeiro;
    ``causal``: a partir do ``run``-ésimo)."""
    v = np.asarray(values, float)
    out = np.zeros(len(v), bool)
    start = 0
    for i in range(1, len(v) + 1):
        if i == len(v) or v[i] != v[start]:
            if i - start >= run and v[start] >= min_mm:
                out[start + (run - 1 if causal else 0):i] = True
            start = i
    return out


def station_hourly(raw: pd.DataFrame, causal: bool = False) -> pd.DataFrame:
    """``raw``: data_hora (local UTC−3), chuva. Devolve time_utc, chuva_mm, flag (sem QC espacial)."""
    d = raw.loc[raw.chuva.notna(), ["data_hora", "chuva"]].copy()
    d["t"] = pd.to_datetime(d.data_hora) + pd.Timedelta(hours=3)
    d = d[d.chuva >= 0].sort_values("t").drop_duplicates("t", keep="last")
    stuck = stuck_mask(d.chuva.to_numpy(), causal=causal)
    d["hora"] = d.t.dt.ceil("h")
    d["travado"] = stuck
    g = d.groupby("hora")
    out = pd.DataFrame({"chuva_mm": g.chuva.sum(), "travado": g.travado.any()})
    out.index = out.index.tz_localize("UTC")
    out["flag"] = np.where(out.travado, "travado", np.where(out.chuva_mm > HOUR_MAX_MM, "excesso", "ok"))
    return out.drop(columns="travado").rename_axis("time_utc")


def neighbors(g: pd.DataFrame, km: float = NEIGHBOR_KM) -> list[np.ndarray]:
    lat, lon = np.radians(g.lat.to_numpy()), np.radians(g.lon.to_numpy())
    dlat = lat[:, None] - lat[None, :]
    dlon = lon[:, None] - lon[None, :]
    a = np.sin(dlat / 2) ** 2 + np.cos(lat[:, None]) * np.cos(lat[None, :]) * np.sin(dlon / 2) ** 2
    dist = 2 * 6371.0 * np.arcsin(np.sqrt(a))
    return [np.flatnonzero((dist[i] <= km) & (np.arange(len(g)) != i)) for i in range(len(g))]


def spatial_qc(values: np.ndarray, near: list[np.ndarray]) -> np.ndarray:
    """``values``: horas x postos (NaN = sem dado ou já invalidado). Devolve máscara ``isolado``."""
    out = np.zeros(values.shape, bool)
    for i, nb in enumerate(near):
        if len(nb) < NEIGHBOR_MIN:
            continue
        wet = values[:, i] > ISOLATED_MM
        if not wet.any():
            continue
        other = values[np.ix_(wet, nb)]
        n_ok = np.isfinite(other).sum(axis=1)
        dry = np.nanmax(np.where(np.isfinite(other), other, -np.inf), axis=1) <= NEIGHBOR_DRY_MM
        out[np.flatnonzero(wet)[(n_ok >= NEIGHBOR_MIN) & dry], i] = True
    return out


def excessive_day(clean: np.ndarray, index: pd.DatetimeIndex, causal: bool = False) -> np.ndarray:
    """Horas com valor num dia UTC de mais de ``DAY_MAX_MM``; ``causal``: só depois que o acumulado do dia passa do limite."""
    frame = pd.DataFrame(clean, index=index)
    day = index.normalize()
    if causal:
        acc = frame.fillna(0.0).groupby(day).cumsum()
        return (acc > DAY_MAX_MM).to_numpy() & np.isfinite(clean)
    total = frame.groupby(day).transform("sum")
    return (total > DAY_MAX_MM).to_numpy() & np.isfinite(clean)


def outputs(causal: bool) -> tuple:
    tag = "_causal" if causal else ""
    return OUT_DIR / f"chuva_postos_horario{tag}.parquet", OUT_DIR / f"chuva_zona_postos_horario{tag}.parquet"


def build(write: bool = True, causal: bool = False, g: pd.DataFrame | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    g = gauges() if g is None else g
    frames = {}
    for code in g.codigo:
        h = station_hourly(ana.load_station(code), causal)
        if not h.empty:
            frames[code] = h
    g = g[g.codigo.isin(frames)].reset_index(drop=True)
    index = pd.date_range(min(f.index[0] for f in frames.values()), max(f.index[-1] for f in frames.values()), freq="1h")
    vals = np.full((len(index), len(g)), np.nan)
    flags = np.full((len(index), len(g)), "", dtype=object)
    for j, code in enumerate(g.codigo):
        f = frames[code].reindex(index)
        vals[:, j] = f.chuva_mm.to_numpy()
        flags[:, j] = f.flag.fillna("").to_numpy()
    clean = np.where(flags == "ok", vals, np.nan)
    iso = spatial_qc(clean, neighbors(g))
    flags[iso] = "isolado"
    clean[iso] = np.nan
    bad_day = excessive_day(clean, index, causal)
    flags[bad_day] = "dia_excessivo"
    clean[bad_day] = np.nan

    has = flags != ""
    r, c = np.nonzero(has)
    station = pd.DataFrame({"time_utc": index[r], "codigo": g.codigo.to_numpy()[c],
                            "chuva_mm": vals[r, c].astype("float32"), "flag": flags[r, c]})
    zone_cols = {}
    for zone, members in g.groupby("zona").groups.items():
        sub = clean[:, list(members)]
        n = np.isfinite(sub).sum(axis=1)
        with np.errstate(invalid="ignore"):
            zone_cols[zone] = np.where(n > 0, np.nansum(sub, axis=1) / np.maximum(n, 1), np.nan).astype("float32")
        zone_cols[f"n_{zone}"] = n.astype("int16")
    zones = pd.DataFrame(zone_cols, index=index.rename("time_utc"))
    if write:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        station_out, zone_out = outputs(causal)
        station.to_parquet(station_out, compression="zstd", index=False)
        zones.to_parquet(zone_out, compression="zstd")
    return station, zones


def load_zones(causal: bool = False) -> pd.DataFrame:
    return pd.read_parquet(outputs(causal)[1])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--causal", action="store_true", help="regras que só olham o passado (features)")
    args = parser.parse_args()
    station, zones = build(causal=args.causal)
    print(station.flag.value_counts().to_string())
    print("gravado " + " e ".join(str(p.relative_to(ROOT)) for p in outputs(args.causal)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
