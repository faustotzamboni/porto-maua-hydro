"""Agregação horária sem inventar a hora que não foi medida."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from legacy.data.gaps import GridPoint


@dataclass(frozen=True)
class HourlyValue:
    timestamp: datetime
    value: float | None
    n_observed: int


def hourly_mean(grid: list[GridPoint], observed_only: bool = True) -> list[HourlyValue]:
    """Média dos quartos de hora dentro de [H, H+1).

    Com ``observed_only=True``, pontos de spline não entram. A hora fica
    ausente quando não há observação.
    """
    buckets: dict[datetime, list[float]] = {}
    if not grid:
        return []
    start = grid[0].timestamp.replace(minute=0, second=0, microsecond=0)
    end = grid[-1].timestamp.replace(minute=0, second=0, microsecond=0)
    cursor = start
    while cursor <= end:
        buckets[cursor] = []
        cursor += timedelta(hours=1)
    for point in grid:
        if point.value is None:
            continue
        if observed_only and point.origin != "observed":
            continue
        hour = point.timestamp.replace(minute=0, second=0, microsecond=0)
        buckets.setdefault(hour, []).append(point.value)
    return [
        HourlyValue(hour, (sum(values) / len(values)) if values else None, len(values))
        for hour, values in buckets.items()
    ]
