"""Cliente do inventário e da série telemétrica legada da ANA.

O inventário público é ``HidroInventario``. A série horária ainda exposta sem
credencial é ``DadosHidrometeorologicos`` em ``telemetria1ws``. A ANA avisou
que esse serviço legado seria descontinuado em 30/06/2026 e que a base
secundária tem defasagem. A API atual (HidroWebService) exige identificador
e senha obtidos em hidro@ana.gov.br; este módulo não finge autenticar.

Cotas da ANA vêm em centímetros de régua. Vazão, quando existe, vem em m³/s.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.parse import urlencode
from urllib.request import Request, urlopen

INVENTORY_URL = "https://www.ana.gov.br/telemetria1ws/ServiceANA.asmx/HidroInventario"
TELEMETRY_URL = "https://www.ana.gov.br/telemetria1ws/ServiceANA.asmx/DadosHidrometeorologicos"
USER_AGENT = "porto-maua-hydro/0.1"


@dataclass(frozen=True)
class StationRecord:
    code: str
    name: str
    river: str
    municipality: str
    state: str
    latitude: float | None
    longitude: float | None
    drainage_area_km2: float | None
    operating: bool | None
    telemetric: bool | None
    telemetry_start: str
    telemetry_end: str
    operator: str


@dataclass(frozen=True)
class TelemetryPoint:
    timestamp: datetime
    stage_cm: float | None
    discharge_m3s: float | None
    rain_mm: float | None


@dataclass(frozen=True)
class IntervalReport:
    count: int
    first: datetime | None
    last: datetime | None
    median_step_hours: float | None
    step_counts: dict[float, int]
    age_hours: float | None


def _local(tag: str) -> str:
    return tag.split("}", 1)[-1]


def _fetch(url: str, timeout: int) -> bytes:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=timeout) as response:
        return response.read()


def _rows(payload: bytes) -> list[dict[str, str]]:
    root = ET.fromstring(payload)
    rows: list[dict[str, str]] = []
    for element in root.iter():
        children = list(element)
        if not children:
            continue
        row = {_local(child.tag): (child.text or "").strip() for child in children}
        if "Codigo" in row or "DataHora" in row or "Nivel" in row:
            rows.append(row)
    return rows


def _optional_float(value: str) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value.replace(",", "."))
    except ValueError:
        return None


def _flag(value: str) -> bool | None:
    if value == "1":
        return True
    if value == "0":
        return False
    return None


def fetch_inventory(
    *,
    code: str = "",
    code_from: str = "",
    code_to: str = "",
    name: str = "",
    river: str = "",
    station_type: str = "1",
    timeout: int = 120,
) -> list[StationRecord]:
    """Consulta o inventário fluviométrico (``station_type='1'``) ou pluviométrico (``'2'``).

    ``code`` fixa os limites inicial e final no mesmo identificador. A busca por
    nome no serviço é literal e sensível a acento: ``PORTO MAUA`` não devolve
    ``PORTO MAUÁ``.
    """
    if code:
        code_from = code_to = code
    query = {
        "codEstDE": code_from,
        "codEstATE": code_to,
        "tpEst": station_type,
        "nmEst": name,
        "nmRio": river,
        "codSubBacia": "",
        "codBacia": "",
        "nmMunicipio": "",
        "nmEstado": "",
        "sgResp": "",
        "sgOper": "",
        "telemetrica": "",
    }
    payload = _fetch(INVENTORY_URL + "?" + urlencode(query), timeout)
    records: list[StationRecord] = []
    for row in _rows(payload):
        if "Codigo" not in row:
            continue
        records.append(
            StationRecord(
                code=row.get("Codigo", ""),
                name=row.get("Nome", ""),
                river=row.get("RioNome", ""),
                municipality=row.get("nmMunicipio", ""),
                state=row.get("nmEstado", ""),
                latitude=_optional_float(row.get("Latitude", "")),
                longitude=_optional_float(row.get("Longitude", "")),
                drainage_area_km2=_optional_float(row.get("AreaDrenagem", "")),
                operating=_flag(row.get("Operando", "")),
                telemetric=_flag(row.get("TipoEstacaoTelemetrica", "")),
                telemetry_start=row.get("PeriodoTelemetricaInicio", ""),
                telemetry_end=row.get("PeriodoTelemetricaFim", ""),
                operator=row.get("OperadoraSigla", ""),
            )
        )
    return records


def _parse_timestamp(value: str) -> datetime | None:
    for fmt in ("%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M:%S", "%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def fetch_telemetry(
    code: str,
    start: datetime,
    end: datetime,
    timeout: int = 180,
) -> list[TelemetryPoint]:
    """Baixa a série do webservice legado. Datas no formato exigido pelo ASMX, ``dd/mm/aaaa``."""
    query = {
        "codEstacao": code,
        "dataInicio": start.strftime("%d/%m/%Y"),
        "dataFim": end.strftime("%d/%m/%Y"),
    }
    payload = _fetch(TELEMETRY_URL + "?" + urlencode(query), timeout)
    points: list[TelemetryPoint] = []
    for row in _rows(payload):
        stamp = _parse_timestamp(row.get("DataHora", ""))
        if stamp is None:
            continue
        points.append(
            TelemetryPoint(
                timestamp=stamp,
                stage_cm=_optional_float(row.get("Nivel", "")),
                discharge_m3s=_optional_float(row.get("Vazao", "")),
                rain_mm=_optional_float(row.get("Chuva", "")),
            )
        )
    points.sort(key=lambda item: item.timestamp)
    return points


def summarize_interval(points: list[TelemetryPoint], now: datetime | None = None) -> IntervalReport:
    """Mede o passo mediano entre medições consecutivas e a idade do último ponto.

    O passo mediano é o intervalo de atualização observado na amostra, não o
    intervalo nominal declarado no cadastro.
    """
    stamps = [point.timestamp for point in points]
    if len(stamps) < 2:
        last = stamps[-1] if stamps else None
        age = None
        if last is not None and now is not None:
            age = (now - last).total_seconds() / 3600
        return IntervalReport(len(points), last, last, None, {}, age)

    deltas = [(right - left).total_seconds() / 3600 for left, right in zip(stamps, stamps[1:])]
    positive = sorted(delta for delta in deltas if delta > 0)
    counts: dict[float, int] = {}
    for delta in positive:
        key = round(delta, 3)
        counts[key] = counts.get(key, 0) + 1
    median = positive[len(positive) // 2]
    reference = now or stamps[-1]
    age = (reference - stamps[-1]).total_seconds() / 3600
    return IntervalReport(len(points), stamps[0], stamps[-1], median, counts, age)


def default_window(days: int = 7, today: datetime | None = None) -> tuple[datetime, datetime]:
    end = today or datetime.now()
    return end - timedelta(days=days), end
