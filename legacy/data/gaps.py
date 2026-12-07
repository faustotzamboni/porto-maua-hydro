"""Grade regular e preenchimento cúbico só para falhas curtas.

Uma falha é o intervalo entre duas observações válidas. Ela é preenchida
quando dura menos de duas horas e existem dois pontos válidos de cada lado,
em passo regular. Fora disso o valor continua ausente. O preenchimento não
entra no cálculo de k*: interpolar a subida desloca o atraso.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True)
class GridPoint:
    timestamp: datetime
    value: float | None
    origin: str


def regularize(
    observations: list[tuple[datetime, float]],
    step: timedelta,
) -> list[GridPoint]:
    """Coloca observações numa grade. Dois valores no mesmo passo: fica o primeiro."""
    if step.total_seconds() <= 0:
        raise ValueError("o passo da grade precisa ser positivo")
    if not observations:
        return []
    ordered = sorted(observations, key=lambda item: item[0])
    start = _floor(ordered[0][0], step)
    end = _floor(ordered[-1][0], step)
    bins: dict[datetime, float] = {}
    for stamp, value in ordered:
        slot = _floor(stamp, step)
        bins.setdefault(slot, value)
    grid: list[GridPoint] = []
    cursor = start
    while cursor <= end:
        if cursor in bins:
            grid.append(GridPoint(cursor, bins[cursor], "observed"))
        else:
            grid.append(GridPoint(cursor, None, "missing"))
        cursor += step
    return grid


def fill_short_gaps(
    grid: list[GridPoint],
    step: timedelta,
    max_gap: timedelta = timedelta(hours=2),
) -> list[GridPoint]:
    """Spline cúbica local nas falhas estritamente mais curtas que ``max_gap``."""
    if not grid:
        return []
    filled = list(grid)
    index = 0
    while index < len(filled):
        if filled[index].value is not None:
            index += 1
            continue
        start = index
        while index < len(filled) and filled[index].value is None:
            index += 1
        end = index
        if start == 0 or end == len(filled):
            continue
        left = start - 1
        right = end
        gap = filled[right].timestamp - filled[left].timestamp
        if gap >= max_gap:
            continue
        if left - 1 < 0 or right + 1 >= len(filled):
            continue
        support = [filled[left - 1], filled[left], filled[right], filled[right + 1]]
        if any(point.value is None for point in support):
            continue
        if support[1].timestamp - support[0].timestamp != step:
            continue
        if support[3].timestamp - support[2].timestamp != step:
            continue
        xs = [_hours(point.timestamp) for point in support]
        ys = [point.value for point in support if point.value is not None]
        for slot in range(start, end):
            estimated = _lagrange(xs, ys, _hours(filled[slot].timestamp))
            filled[slot] = GridPoint(filled[slot].timestamp, estimated, "spline")
    return filled


def _floor(stamp: datetime, step: timedelta) -> datetime:
    origin = datetime(1970, 1, 1)
    seconds = (stamp - origin).total_seconds()
    size = step.total_seconds()
    return origin + timedelta(seconds=size * (seconds // size))


def _hours(stamp: datetime) -> float:
    return (stamp - datetime(1970, 1, 1)).total_seconds() / 3600


def _lagrange(xs: list[float], ys: list[float], target: float) -> float:
    total = 0.0
    for index, (x_value, y_value) in enumerate(zip(xs, ys)):
        term = y_value
        for other, x_other in enumerate(xs):
            if other == index:
                continue
            term *= (target - x_other) / (x_value - x_other)
        total += term
    return total
