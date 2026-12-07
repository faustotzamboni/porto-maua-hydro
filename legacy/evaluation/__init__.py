"""NSE, KGE, erro de pico e classificação do limiar de 800 cm."""

from __future__ import annotations

import math
from dataclasses import dataclass


def nash_sutcliffe(observed: list[float], simulated: list[float]) -> float:
    if len(observed) != len(simulated) or len(observed) < 2:
        raise ValueError("as séries precisam ter o mesmo comprimento, com ao menos dois pontos")
    mean = sum(observed) / len(observed)
    numerator = sum((o - s) ** 2 for o, s in zip(observed, simulated))
    denominator = sum((o - mean) ** 2 for o in observed)
    if denominator == 0:
        raise ValueError("a série observada é constante")
    return 1.0 - numerator / denominator


def kling_gupta(observed: list[float], simulated: list[float]) -> float:
    """KGE de Gupta. Desvios usam o mesmo divisor nas duas séries."""
    if len(observed) != len(simulated) or len(observed) < 2:
        raise ValueError("as séries precisam ter o mesmo comprimento, com ao menos dois pontos")
    correlation = _pearson(observed, simulated)
    if correlation is None:
        raise ValueError("desvio nulo impede o KGE")
    alpha = _std(simulated) / _std(observed)
    beta = (sum(simulated) / len(simulated)) / (sum(observed) / len(observed))
    return 1.0 - math.sqrt((correlation - 1.0) ** 2 + (alpha - 1.0) ** 2 + (beta - 1.0) ** 2)


def mean_absolute_error(observed: list[float], simulated: list[float]) -> float:
    if len(observed) != len(simulated) or not observed:
        raise ValueError("as séries precisam ter o mesmo comprimento")
    return sum(abs(o - s) for o, s in zip(observed, simulated)) / len(observed)


@dataclass(frozen=True)
class PeakError:
    observed_cm: float
    simulated_cm: float
    delta_cm: float
    delta_hours: int


def peak_error(observed: list[float], simulated: list[float]) -> PeakError:
    obs_peak = max(observed)
    sim_peak = max(simulated)
    obs_time = observed.index(obs_peak)
    sim_time = simulated.index(sim_peak)
    return PeakError(obs_peak, sim_peak, sim_peak - obs_peak, sim_time - obs_time)


@dataclass(frozen=True)
class ThresholdScore:
    true_positive: int
    false_positive: int
    false_negative: int
    true_negative: int
    precision: float | None
    recall: float | None
    lead_hours: int | None


def threshold_score(observed: list[float], simulated: list[float], level_cm: float) -> ThresholdScore:
    tp = fp = fn = tn = 0
    for obs, sim in zip(observed, simulated):
        obs_over = obs >= level_cm
        sim_over = sim >= level_cm
        if obs_over and sim_over:
            tp += 1
        elif sim_over:
            fp += 1
        elif obs_over:
            fn += 1
        else:
            tn += 1
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    obs_cross = next((index for index, value in enumerate(observed) if value >= level_cm), None)
    sim_cross = next((index for index, value in enumerate(simulated) if value >= level_cm), None)
    lead = None if obs_cross is None or sim_cross is None else obs_cross - sim_cross
    return ThresholdScore(tp, fp, fn, tn, precision, recall, lead)


def quantile(values: list[float], probability: float) -> float:
    if not values:
        raise ValueError("amostra vazia")
    if not 0 <= probability <= 1:
        raise ValueError("o quantil precisa estar em [0, 1]")
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * probability
    low = math.floor(position)
    high = math.ceil(position)
    if low == high:
        return ordered[low]
    weight = position - low
    return ordered[low] * (1.0 - weight) + ordered[high] * weight


def _std(values: list[float]) -> float:
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / (len(values) - 1)
    return math.sqrt(variance)


def _pearson(left: list[float], right: list[float]) -> float | None:
    mean_left = sum(left) / len(left)
    mean_right = sum(right) / len(right)
    cov = sum((a - mean_left) * (b - mean_right) for a, b in zip(left, right))
    var_left = sum((a - mean_left) ** 2 for a in left)
    var_right = sum((b - mean_right) ** 2 for b in right)
    if var_left == 0 or var_right == 0:
        return None
    return cov / math.sqrt(var_left * var_right)
