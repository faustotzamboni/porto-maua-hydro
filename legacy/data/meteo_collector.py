"""Previsão horária de precipitação no Open-Meteo.

Cada sub-bacia é representada pelo ponto da estação fluviométrica já
conferida no inventário da ANA. A API é pontual: o volume na bacia é essa
lâmina vezes a área, não uma média de vários pontos de grade.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urlencode
from urllib.request import Request, urlopen

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ENSEMBLE_URL = "https://ensemble-api.open-meteo.com/v1/ensemble"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
USER_AGENT = "porto-maua-hydro/0.1"


@dataclass(frozen=True)
class HourlyRain:
    time: datetime
    precipitation_mm: float


def _get(url: str, timeout: int = 60) -> dict:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=timeout) as response:
        return json.load(response)


def _parse_hourly(payload: dict) -> list[HourlyRain]:
    hourly = payload["hourly"]
    times = hourly["time"]
    rain = hourly["precipitation"]
    parsed: list[HourlyRain] = []
    for stamp, value in zip(times, rain):
        parsed.append(
            HourlyRain(
                datetime.strptime(stamp, "%Y-%m-%dT%H:%M"),
                0.0 if value is None or float(value) < 0 else float(value),
            )
        )
    return parsed


def fetch_hourly_precipitation(
    latitude: float,
    longitude: float,
    forecast_days: int = 4,
    past_days: int = 5,
    timeout: int = 60,
) -> list[HourlyRain]:
    """Série horária local, com os dias anteriores pedidos para a chuva de 5 dias."""
    query = urlencode(
        {
            "latitude": latitude,
            "longitude": longitude,
            "hourly": "precipitation",
            "forecast_days": forecast_days,
            "past_days": past_days,
            "timezone": "America/Sao_Paulo",
        }
    )
    return _parse_hourly(_get(f"{FORECAST_URL}?{query}", timeout))


def fetch_ensemble_precipitation(
    latitude: float,
    longitude: float,
    forecast_days: int = 4,
    timeout: int = 90,
) -> list[list[HourlyRain]]:
    """Membros do ensemble. Cada lista interna é um membro."""
    query = urlencode(
        {
            "latitude": latitude,
            "longitude": longitude,
            "hourly": "precipitation",
            "forecast_days": forecast_days,
            "timezone": "America/Sao_Paulo",
            "models": "ecmwf_ifs025",
        }
    )
    payload = _get(f"{ENSEMBLE_URL}?{query}", timeout)
    hourly = payload["hourly"]
    times = [datetime.strptime(stamp, "%Y-%m-%dT%H:%M") for stamp in hourly["time"]]
    member_keys = sorted(key for key in hourly if key.startswith("precipitation_member"))
    if not member_keys and "precipitation" in hourly:
        return [_parse_hourly(payload)]
    members: list[list[HourlyRain]] = []
    for key in member_keys:
        series = []
        for stamp, value in zip(times, hourly[key]):
            amount = 0.0 if value is None else float(value)
            series.append(HourlyRain(stamp, 0.0 if amount < 0 else amount))
        members.append(series)
    return members


def fetch_archive_precipitation(
    latitude: float,
    longitude: float,
    start: datetime,
    end: datetime,
    timeout: int = 60,
) -> list[HourlyRain]:
    """Chuva horária do arquivo Open-Meteo. Não é membro de ensemble."""
    query = urlencode(
        {
            "latitude": latitude,
            "longitude": longitude,
            "hourly": "precipitation",
            "start_date": start.strftime("%Y-%m-%d"),
            "end_date": end.strftime("%Y-%m-%d"),
            "timezone": "America/Sao_Paulo",
        }
    )
    return _parse_hourly(_get(f"{ARCHIVE_URL}?{query}", timeout))


def five_day_total_mm(series: list[HourlyRain], origin: datetime) -> float:
    """Soma da precipitação nas 120 horas anteriores a ``origin``."""
    total = 0.0
    for sample in series:
        delta_h = (origin - sample.time).total_seconds() / 3600.0
        if 0 < delta_h <= 120:
            total += sample.precipitation_mm
    return total


def forecast_from(series: list[HourlyRain], origin: datetime, hours: int) -> list[HourlyRain]:
    upcoming = [sample for sample in series if sample.time >= origin]
    return upcoming[:hours]


# Média aritmética dos pontos indicados. Guarita e Turvo permanecem na estação fluviométrica.
BASIN_SAMPLE_POINTS: dict[str, tuple[tuple[float, float], ...]] = {
    "Chapecó": ((-26.6, -51.8), (-26.9, -52.6), (-27.1, -53.0), (-27.0419, -52.9544)),
    "Várzea": ((-27.8, -52.9), (-27.5, -53.3), (-27.2, -53.6)),
    "Peperi-Guaçu": ((-26.4, -53.6), (-27.1, -53.7)),
    "Guarita": ((-27.3328, -53.6444),),
    "Turvo": ((-27.3922, -53.8808),),
}
# UHE Itá, código ANA 73200080, a montante de Foz do Chapecó.
FOZ_UPSTREAM_POINT = (-27.2764, -52.3772)


def average_rain(samples: list[list[HourlyRain]]) -> list[HourlyRain]:
    """Média aritmética, hora a hora, dos pontos da grade."""
    if not samples:
        return []
    length = min(len(series) for series in samples)
    averaged: list[HourlyRain] = []
    for index in range(length):
        stamp = samples[0][index].time
        mean = sum(series[index].precipitation_mm for series in samples) / len(samples)
        averaged.append(HourlyRain(stamp, mean))
    return averaged


def fetch_gridded_archive(name: str, start: datetime, end: datetime) -> list[HourlyRain]:
    points = BASIN_SAMPLE_POINTS[name]
    return average_rain(
        [fetch_archive_precipitation(latitude, longitude, start, end) for latitude, longitude in points]
    )


def fetch_gridded_ensemble(name: str, forecast_days: int = 4) -> list[list[HourlyRain]]:
    points = BASIN_SAMPLE_POINTS[name]
    per_point = [fetch_ensemble_precipitation(latitude, longitude, forecast_days=forecast_days) for latitude, longitude in points]
    count = min(len(series) for series in per_point)
    return [average_rain([series[index] for series in per_point]) for index in range(count)]


def fetch_upstream_ensemble(forecast_days: int = 4) -> list[list[HourlyRain]]:
    return fetch_ensemble_precipitation(FOZ_UPSTREAM_POINT[0], FOZ_UPSTREAM_POINT[1], forecast_days=forecast_days)


def basin_rain_volume_m3(precipitation_mm: float, area_km2: float) -> float:
    """1 mm sobre 1 km² equivale a 1.000 m³."""
    return precipitation_mm * area_km2 * 1_000.0
