"""Leitura pontual dos dados hidráulicos horários abertos do ONS.

O identificador estável do reservatório é ``id_reservatorio`` (texto, com
acento no caso de Itá). ``cod_usina`` é outro campo e não substitui o primeiro.
Os nomes no arquivo vêm com espaços à direita.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import datetime
from urllib.request import Request, urlopen

USER_AGENT = "porto-maua-hydro/0.1"
HOURLY_CSV = (
    "https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/"
    "dados_hidrologicos_ho/DADOS_HIDROLOGICOS_HO_{year}_{month:02d}.csv"
)


@dataclass(frozen=True)
class ReservoirSample:
    reservoir_id: str
    name: str
    plant_code: str
    basin: str
    reservoir_type: str
    count: int
    first: datetime
    last: datetime
    median_step_hours: float | None


def monthly_url(year: int, month: int) -> str:
    return HOURLY_CSV.format(year=year, month=month)


def load_reservoirs(
    year: int,
    month: int,
    names: tuple[str, ...] = ("FOZ CHAPECO", "ITÁ"),
    timeout: int = 120,
) -> list[ReservoirSample]:
    request = Request(monthly_url(year, month), headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=timeout) as response:
        payload = response.read()
    reader = csv.DictReader(io.StringIO(payload.decode("utf-8-sig")), delimiter=";")
    grouped: dict[str, list[dict[str, str]]] = {name: [] for name in names}
    for row in reader:
        name = row["nom_reservatorio"].strip()
        if name in grouped:
            grouped[name].append(row)

    samples: list[ReservoirSample] = []
    for name, rows in grouped.items():
        if not rows:
            continue
        stamps = sorted(datetime.strptime(row["din_instante"], "%Y-%m-%d %H:%M:%S") for row in rows)
        deltas = [(right - left).total_seconds() / 3600 for left, right in zip(stamps, stamps[1:]) if right > left]
        deltas.sort()
        median = deltas[len(deltas) // 2] if deltas else None
        head = rows[0]
        samples.append(
            ReservoirSample(
                reservoir_id=head["id_reservatorio"].strip(),
                name=name,
                plant_code=head["cod_usina"].strip(),
                basin=head["nom_bacia"].strip(),
                reservoir_type=head["tip_reservatorio"].strip(),
                count=len(rows),
                first=stamps[0],
                last=stamps[-1],
                median_step_hours=median,
            )
        )
    return samples
