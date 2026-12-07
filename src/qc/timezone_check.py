"""Fase 1, tarefa 2: teste empírico do fuso de cada fonte.

Âncora absoluta: a chuva do ERA5 no Open-Meteo, pedida com ``timezone=GMT``. A chuva horária
dos postos telemétricos da ANA é correlacionada com a do ERA5 na célula mais próxima,
deslocando a série da ANA de -6 a +6 h. Se a ANA grava hora de Brasília (UTC-3), o pico
cai em +3 h: o registro das 12:00 corresponde às 15:00 UTC. O teste é repetido só nos
verões com horário de verão (até fev/2019), para ver se a ANA o aplicava.

Relativo: defluência do ONS na Foz do Chapecó contra a cota da ANA em 74050000 (jusante
imediata da barragem; tempo de viagem ~0). Pico em 0 h = mesmo fuso.

Consistência: tempos de viagem Itapiranga -> Porto Mauá e Foz -> Itapiranga em variações
horárias de cota/vazão.

Saída: ``reports/fuso_horario.md``.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from src.ingest import ana, ons, openmeteo
from src.report import md_table

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "reports" / "fuso_horario.md"
LAGS = range(-6, 7)
# Horário de verão brasileiro nos anos cobertos pela telemetria (início e fim, hora local).
DST_PERIODS = [
    ("2012-10-21", "2013-02-17"), ("2013-10-20", "2014-02-16"), ("2014-10-19", "2015-02-22"),
    ("2015-10-18", "2016-02-21"), ("2016-10-16", "2017-02-19"), ("2017-10-15", "2018-02-18"),
    ("2018-11-04", "2019-02-17"),
]
RAIN_STATIONS = {"74720000": (-27.5781, -54.6831), "74329000": (-27.1717, -53.7097), "74500000": (-27.3019, -54.1397),
                 "74100000": (-27.1756, -53.2297), "73960000": (-27.0419, -52.9544)}


def ana_naive(code: str) -> pd.DataFrame:
    """Série bruta com o horário como a fonte deu (sem fuso), ordenada e sem duplicatas exatas."""
    df = ana.load_station(code)
    df["t"] = pd.to_datetime(df.data_hora)
    return df.sort_values("t").drop_duplicates("t").set_index("t")


def nearest_point(lat: float, lon: float) -> str:
    grid = pd.read_csv(openmeteo.GRID_CSV)
    d = (grid.lat - lat) ** 2 + ((grid.lon - lon) * np.cos(np.radians(lat))) ** 2
    return grid.point_id.iloc[int(d.argmin())]


def era5_point(point_id: str) -> pd.Series:
    frames = []
    for path in sorted((openmeteo.RAW_DIR / "era5").glob("era5_*.parquet")):
        table = pq.read_table(path, columns=["point_id", "time", "precipitation"])
        df = table.to_pandas()
        frames.append(df[df.point_id == point_id])
    df = pd.concat(frames).drop_duplicates("time", keep="last")
    return df.set_index(df.time.dt.tz_localize(None)).precipitation.astype(float).sort_index()


def lagged_corr(a: pd.Series, b: pd.Series, lags=LAGS) -> pd.Series:
    """corr(a(t), b(t + lag)). As duas séries em índice horário."""
    out = {}
    for lag in lags:
        shifted = b.copy()
        shifted.index = shifted.index - pd.Timedelta(hours=lag)
        joined = pd.concat([a, shifted], axis=1, join="inner").dropna()
        out[lag] = joined.iloc[:, 0].corr(joined.iloc[:, 1]) if len(joined) > 100 else np.nan
    return pd.Series(out)


def in_periods(index: pd.DatetimeIndex, periods) -> np.ndarray:
    mask = np.zeros(len(index), dtype=bool)
    for start, end in periods:
        mask |= (index >= pd.Timestamp(start)) & (index < pd.Timestamp(end))
    return mask


def station_hourly_rain(code: str) -> pd.Series:
    """Soma em (H-1h, H], no relógio da fonte. A ANA grava chuva incremental por registro."""
    s = ana_naive(code).chuva
    s = s[(s >= 0) & (s < 200)]
    return s.resample("1h", label="right", closed="right").sum(min_count=1)


def ana_vs_era5() -> pd.DataFrame:
    rows = []
    for code, (lat, lon) in RAIN_STATIONS.items():
        try:
            rain = station_hourly_rain(code)
        except Exception:  # noqa: BLE001 - estação ainda não baixada
            continue
        era = era5_point(nearest_point(lat, lon))
        dst = in_periods(rain.index, DST_PERIODS)
        for label, part in (("fora do horário de verão", rain[~dst]), ("horário de verão", rain[dst])):
            if part.notna().sum() < 500:
                continue
            corr = lagged_corr(part, era)
            rows.append({"posto": code, "periodo": label, "horas": int(part.notna().sum()),
                         "lag_pico_h": int(corr.idxmax()), "r_pico": round(corr.max(), 3),
                         "r_0h": round(corr.get(0), 3), "r_3h": round(corr.get(3), 3)})
    return pd.DataFrame(rows)


def ons_series(reservoir: str, column: str) -> pd.Series:
    df = ons.load_all()
    from src.qc.process import ons_instant

    df = df[df.id_reservatorio.str.strip() == reservoir]
    t = ons_instant(df.din_instante)
    v = pd.to_numeric(df[column].str.replace(",", "."), errors="coerce")
    return pd.Series(v.to_numpy(), index=t).sort_index().groupby(level=0).first()


def hourly_stage(code: str) -> pd.Series:
    s = ana_naive(code).nivel.dropna()
    return s[s.index.minute == 0]


def ons_vs_ana_foz() -> pd.DataFrame:
    defl = ons_series("RIUHFC", "val_vazaodefluente")
    stage = hourly_stage("74050000")
    rows = []
    for label, a, b in (("defluência ONS x cota 74050000", defl.diff(), stage.diff()),):
        corr = lagged_corr(a, b)
        rows.append({"par": label, "lag_pico_h": int(corr.idxmax()), "r_pico": round(corr.max(), 3), "r_0h": round(corr.get(0), 3),
                     "r_-3h": round(corr.get(-3), 3), "r_3h": round(corr.get(3), 3)})
    return pd.DataFrame(rows)


def travel_checks() -> pd.DataFrame:
    pm = hourly_stage("74720000").diff()
    ita = hourly_stage("74329000").diff()
    defl = ons_series("RIUHFC", "val_vazaodefluente").diff()
    rows = []
    for label, a, b in (("Itapiranga -> Porto Mauá (ANA x ANA)", ita, pm), ("Foz defluência ONS -> Itapiranga (ONS x ANA)", defl, ita),
                        ("Foz defluência ONS -> Porto Mauá (ONS x ANA)", defl, pm)):
        corr = lagged_corr(a, b, lags=range(0, 49))
        rows.append({"par": label, "lag_pico_h": int(corr.idxmax()), "r_pico": round(corr.max(), 3)})
    return pd.DataFrame(rows)


def run() -> str:
    a = ana_vs_era5()
    b = ons_vs_ana_foz()
    c = travel_checks()
    lines = [
        "# Teste empírico de fuso (Fase 1, tarefa 2)",
        "",
        "Gerado por `python -m src.qc.timezone_check`. Lag positivo = a série da fonte está atrasada em relação à referência.",
        "",
        "## ANA contra ERA5-Land (UTC)",
        "",
        "Chuva horária dos postos (soma em (H-1, H] no relógio da ANA) contra o ERA5-Land do Open-Meteo na célula da grade mais próxima.",
        "Pico em +3 h significa que a ANA grava hora de Brasília (UTC-3).",
        "",
        md_table(a) if not a.empty else "(sem dados)",
        "",
        "## ONS contra ANA na Foz do Chapecó",
        "",
        "Variação horária da defluência (ONS, RIUHFC) contra variação da cota em 74050000, logo a jusante da barragem.",
        "Pico em 0 h significa que ONS e ANA usam o mesmo relógio.",
        "",
        md_table(b),
        "",
        "## Consistência dos tempos de viagem (variações horárias)",
        "",
        md_table(c),
        "",
    ]
    text = "\n".join(lines)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(text, encoding="utf-8")
    return text


if __name__ == "__main__":
    print(run())
