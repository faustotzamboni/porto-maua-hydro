"""Seleção do atraso empírico e diagnóstico de pico largo."""

from __future__ import annotations

from dataclasses import dataclass

from src.features.lagged_correlation import LagCorrelation, best_lag, lagged_pearson


@dataclass(frozen=True)
class LagEstimate:
    best: LagCorrelation | None
    plateau: tuple[LagCorrelation, ...]
    results: tuple[LagCorrelation, ...]


def estimate_lag(
    upstream: list[float | None],
    downstream: list[float | None],
    max_lag_hours: int,
    min_pairs: int = 48,
    plateau_tolerance: float = 0.02,
) -> LagEstimate:
    """k* é o atraso de maior r. Se vários atrasos ficam a até 0,02 desse pico, o máximo não é único."""
    results = lagged_pearson(
        upstream,
        downstream,
        lags=range(0, max_lag_hours + 1),
        min_pairs=min_pairs,
    )
    chosen = best_lag(results)
    if chosen is None:
        return LagEstimate(None, (), tuple(results))
    plateau = tuple(item for item in results if chosen.r - item.r <= plateau_tolerance)
    return LagEstimate(chosen, plateau, tuple(results))


def rising_mask(series: list[float | None], lookback_hours: int = 3, minimum_rise_cm: float = 5.0) -> list[bool]:
    """Hora em subida: a cota cresceu pelo menos ``minimum_rise_cm`` em ``lookback_hours``."""
    mask = [False] * len(series)
    for index in range(lookback_hours, len(series)):
        current = series[index]
        previous = series[index - lookback_hours]
        if current is None or previous is None:
            continue
        mask[index] = current - previous >= minimum_rise_cm
    return mask


def mask_series(series: list[float | None], mask: list[bool]) -> list[float | None]:
    if len(series) != len(mask):
        raise ValueError("máscara e série precisam ter o mesmo comprimento")
    return [value if keep else None for value, keep in zip(series, mask)]
