"""Motor hidrológico determinístico: SCS, hidrograma triangular e Muskingum-Cunge.

As fórmulas abaixo são as da especificação. Os comprimentos de talvegue, o CN
e a seção retangular entram como parâmetros; este módulo não os estima.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta


def potential_retention_mm(curve_number: float) -> float:
    """Retenção potencial SCS, em milímetros. ``S = 25400 / CN - 254``."""
    if not 0 < curve_number <= 100:
        raise ValueError("CN precisa estar em (0, 100]")
    return 25400.0 / curve_number - 254.0


def adjust_curve_number(curve_number_ii: float, antecedent_5day_mm: float, growing_season: bool = True) -> float:
    """Ajusta o CN II pelas classes de umidade do SCS a partir da chuva de 5 dias.

    Limiares da estação de crescimento: 35,56 mm e 53,34 mm.
    Estação dormente: 12,7 mm e 27,94 mm.
    """
    dry_mm, wet_mm = (35.56, 53.34) if growing_season else (12.7, 27.94)
    if antecedent_5day_mm < dry_mm:
        return 4.2 * curve_number_ii / (10.0 - 0.058 * curve_number_ii)
    if antecedent_5day_mm > wet_mm:
        return 23.0 * curve_number_ii / (10.0 + 0.13 * curve_number_ii)
    return curve_number_ii


def cumulative_effective_rainfall_mm(rain_mm: list[float], retention_mm: float) -> list[float]:
    """Precipitação efetiva horária pela fórmula cumulativa do SCS.

    ``Pef = (P - 0,2 S)^2 / (P + 0,8 S)`` quando a chuva acumulada supera
    a abstração inicial. Cada hora recebe só o acréscimo do acumulado.
    Aplicar a fórmula a cada hora isolada zeraria qualquer hora com P < 0,2 S.
    """
    if retention_mm < 0:
        raise ValueError("a retenção não pode ser negativa")
    initial_abstraction = 0.2 * retention_mm
    cumulative_rain = 0.0
    previous_effective = 0.0
    hourly: list[float] = []
    for rain in rain_mm:
        if rain < 0:
            raise ValueError("chuva horária negativa")
        cumulative_rain += rain
        if cumulative_rain <= initial_abstraction:
            effective = 0.0
        else:
            excess = cumulative_rain - initial_abstraction
            effective = excess * excess / (cumulative_rain + 0.8 * retention_mm)
        hourly.append(effective - previous_effective)
        previous_effective = effective
    return hourly


# Talvegue = reta entre as estações vezes sinuosidade 1,5, nos valores indicados.
REACH_FOZ_ITAPIRANGA_M = 100_000.0
REACH_ITAPIRANGA_PORTO_MAUA_M = 160_000.0
# Faixas de tempo de pico para bacias acima de 1.000 km². Kirpich não entra nesse regime.
# A reta em log(área) liga o Turvo (1.540 km², 12 h) à Várzea (5.340 km², 24 h).
# O Chapecó cai na mesma reta, dentro de 24–36 h.
_TP_AREA_LOW_KM2 = 1_540.0
_TP_AREA_HIGH_KM2 = 5_340.0


def large_basin_time_to_peak_hours(area_km2: float) -> float:
    """Tempo de pico para bacia grande, em horas.

    Kirpich, com os talvegues e a declividade da calha, devolve mais de 60 h
    e não é usado. O tempo de pico cresce com o logaritmo da área entre os
    limites físicos indicados: 12–24 h até a Várzea e 24–36 h no Chapecó.
    """
    if area_km2 <= 0:
        raise ValueError("a área precisa ser positiva")
    weight = math.log(area_km2 / _TP_AREA_LOW_KM2) / math.log(_TP_AREA_HIGH_KM2 / _TP_AREA_LOW_KM2)
    peak = 12.0 + 12.0 * weight
    if area_km2 <= _TP_AREA_HIGH_KM2:
        return min(24.0, max(12.0, peak))
    return min(36.0, max(24.0, peak))


def scs_lag_hours(length_m: float, slope: float, curve_number: float) -> float:
    """Lag do SCS (TR-55), em horas. Serve para mostrar a estimativa ilimitada.

    ``t_lag = L_ft^0,8 (S+1)^0,7 / (1900 sqrt(Y))``, com S em polegadas e Y em %.
    """
    if length_m <= 0 or slope <= 0:
        raise ValueError("comprimento e declividade precisam ser positivos")
    retention_in = (1000.0 / curve_number) - 10.0
    slope_percent = slope * 100.0
    length_ft = length_m / 0.3048
    return (length_ft**0.8 * (retention_in + 1.0) ** 0.7) / (1900.0 * math.sqrt(slope_percent))


def kirpich_tc_hours(thalweg_m: float, slope: float) -> float:
    """Tempo de concentração de Kirpich.

    ``t_c (min) = 0,0195 L(m)^0,77 S^-0,385``. A fórmula foi ajustada para
    bacias pequenas; o valor devolvido é o da expressão, sem correção.
    """
    if thalweg_m <= 0 or slope <= 0:
        raise ValueError("comprimento e declividade precisam ser positivos")
    minutes = 0.0195 * thalweg_m**0.77 * slope**-0.385
    return minutes / 60.0


def triangular_unit_hydrograph(area_km2: float, time_to_peak_h: float, step_h: float = 1.0) -> list[float]:
    """Hidrograma unitário triangular SCS para 1 mm, em m³/s.

    ``Q_p = 0,208 A Pe / t_p``, com ``t_b = 2,67 t_p``. As ordenadas horárias
    são reescaladas para o volume de 1 mm sobre a área.
    """
    if area_km2 <= 0 or time_to_peak_h <= 0 or step_h <= 0:
        raise ValueError("área, t_p e o passo precisam ser positivos")
    base_h = 2.67 * time_to_peak_h
    peak = 0.208 * area_km2 / time_to_peak_h
    count = max(1, math.ceil(base_h / step_h))
    ordinates: list[float] = []
    for index in range(count):
        time_h = (index + 0.5) * step_h
        if time_h <= time_to_peak_h:
            discharge = peak * time_h / time_to_peak_h
        elif time_h < base_h:
            discharge = peak * (base_h - time_h) / (base_h - time_to_peak_h)
        else:
            discharge = 0.0
        ordinates.append(discharge)
    target_m3 = area_km2 * 1_000.0
    volume_m3 = sum(ordinates) * step_h * 3600.0
    if volume_m3 <= 0:
        raise ValueError("hidrograma unitário sem volume")
    scale = target_m3 / volume_m3
    return [value * scale for value in ordinates]


def convolve_hydrograph(effective_rain_mm: list[float], unit_hydrograph: list[float], horizon: int) -> list[float]:
    """Convolução causal. ``horizon`` é o número de horas devolvidas."""
    output = [0.0] * horizon
    for rain_index, rain in enumerate(effective_rain_mm):
        if rain == 0:
            continue
        for uh_index, ordinate in enumerate(unit_hydrograph):
            time_index = rain_index + uh_index
            if time_index >= horizon:
                break
            output[time_index] += rain * ordinate
    return output


def manning_depth_m(discharge_m3s: float, width_m: float, roughness: float, slope: float) -> float:
    """Lâmina de um retângulo largo: ``y = (Q n / (B sqrt(S0)))^(3/5)``."""
    if discharge_m3s < 0 or width_m <= 0 or roughness <= 0 or slope <= 0:
        raise ValueError("parâmetros hidráulicos inválidos")
    if discharge_m3s == 0:
        return 0.0
    unit = discharge_m3s * roughness / (width_m * math.sqrt(slope))
    return unit ** (3.0 / 5.0)


def kinematic_celerity_m_s(depth_m: float, roughness: float, slope: float) -> float:
    """Celeridade cinemática de seção larga: ``c = (5/3) V``."""
    if depth_m <= 0:
        raise ValueError("a lâmina de referência precisa ser positiva")
    velocity = (1.0 / roughness) * depth_m ** (2.0 / 3.0) * math.sqrt(slope)
    return (5.0 / 3.0) * velocity


@dataclass(frozen=True)
class MuskingumCunge:
    cells: int
    length_step_m: float
    storage_s: float
    weighting: float
    c0: float
    c1: float
    c2: float


def effective_width_m(
    discharge_m3s: float,
    bed_width_m: float,
    roughness: float,
    slope: float,
    rating: RatingCurve | None = None,
) -> float:
    """Largura de calha. Acima de 800 cm na curva-chave a planície entra e a onda desacelera."""
    if rating is None:
        return bed_width_m
    stage = stage_from_discharge_cm(discharge_m3s, rating)
    return floodplain_width_m(stage, bed_width_m=bed_width_m)


def muskingum_cunge(
    length_m: float,
    reference_discharge_m3s: float,
    width_m: float,
    roughness: float,
    slope: float,
    step_s: float = 3600.0,
    rating: RatingCurve | None = None,
) -> MuskingumCunge:
    """Coeficientes lineares com ``C0 + C1 + C2 = 1`` e coeficientes não negativos.

    O trecho é dividido até cada célula caber no intervalo de ``dx`` em que
    ``X >= 0`` e ``Δt`` fica entre ``2KX`` e ``2K(1-X)``. Com cota de
    referência acima de 800 cm, a largura composta reduz a celeridade.
    """
    if length_m <= 0 or step_s <= 0:
        raise ValueError("comprimento e passo de tempo precisam ser positivos")
    if not 0.03 <= roughness <= 0.08:
        raise ValueError("rugosidade fora da faixa física admitida")
    reference = max(reference_discharge_m3s, 1.0)
    width = effective_width_m(reference, width_m, roughness, slope, rating)
    depth = manning_depth_m(reference, width, roughness, slope)
    celerity = kinematic_celerity_m_s(depth, roughness, slope)
    diffusion_length = reference / (width * slope * celerity)
    admissible = celerity * step_s
    cell_count = 1
    while True:
        dx = length_m / cell_count
        if dx <= diffusion_length + admissible or cell_count > 500:
            break
        cell_count += 1
    dx = length_m / cell_count
    if dx > diffusion_length:
        weighting = 0.5 * (1.0 - diffusion_length / dx)
    else:
        weighting = 0.0
    storage = dx / celerity
    lower = 2.0 * storage * weighting
    upper = 2.0 * storage * (1.0 - weighting)
    if step_s > upper and cell_count == 1:
        weighting = 0.0
        lower = 0.0
        upper = 2.0 * storage
    denominator = 2.0 * storage * (1.0 - weighting) + step_s
    c0 = (step_s - 2.0 * storage * weighting) / denominator
    c1 = (step_s + 2.0 * storage * weighting) / denominator
    c2 = (2.0 * storage * (1.0 - weighting) - step_s) / denominator
    if c0 < -1e-9 or c1 < -1e-9 or c2 < -1e-9:
        raise ValueError(
            f"coeficientes negativos: C0={c0:.4f} C1={c1:.4f} C2={c2:.4f} dx={dx:.0f}"
        )
    return MuskingumCunge(cell_count, dx, storage, weighting, c0, c1, c2)


def route_muskingum(inflow_m3s: list[float], scheme: MuskingumCunge) -> list[float]:
    """Propaga ``inflow`` por todas as células, em série. Estado inicial permanente."""
    if not inflow_m3s:
        return []
    discharge = list(inflow_m3s)
    for _ in range(scheme.cells):
        previous_in = discharge[0]
        previous_out = discharge[0]
        routed = [discharge[0]]
        for current_in in discharge[1:]:
            current_out = (
                scheme.c0 * current_in + scheme.c1 * previous_in + scheme.c2 * previous_out
            )
            routed.append(current_out)
            previous_in = current_in
            previous_out = current_out
        discharge = routed
    return discharge


def outlet_discharge(routed_mainstem_m3s: list[float], tributaries_m3s: list[list[float]]) -> list[float]:
    """Continuidade no exutório: calha roteada mais a soma dos afluentes."""
    total = list(routed_mainstem_m3s)
    for series in tributaries_m3s:
        if len(series) != len(total):
            raise ValueError("afluente e calha precisam ter o mesmo número de horas")
        for index, value in enumerate(series):
            total[index] += value
    return total


@dataclass(frozen=True)
class RatingCurve:
    """``Q = a ((h - h0) / 100) ^ b``, com h e h0 em centímetros e Q em m³/s."""

    a: float
    b: float
    h0_cm: float


def floodplain_width_m(stage_cm: float, bed_width_m: float = 500.0, alpha: float = 80.0, beta: float = 1.0, bankfull_cm: float = 800.0) -> float:
    """Largura composta. Acima de 800 cm a planície abre com ``(h - 800) / 100`` em metros."""
    if stage_cm <= bankfull_cm:
        return bed_width_m
    overflow_m = (stage_cm - bankfull_cm) / 100.0
    return bed_width_m + alpha * overflow_m**beta


def discharge_from_stage_m3s(stage_cm: float, rating: RatingCurve) -> float:
    head_m = (stage_cm - rating.h0_cm) / 100.0
    if head_m <= 0:
        return 0.0
    return rating.a * head_m**rating.b


def stage_from_discharge_cm(discharge_m3s: float, rating: RatingCurve) -> float:
    """Inversa da curva-chave. O expoente ``1/b`` amortece a cota quando a vazão cresce."""
    if rating.a <= 0 or rating.b <= 0:
        raise ValueError("a e b da curva-chave precisam ser positivos")
    if discharge_m3s <= 0:
        return rating.h0_cm
    return rating.h0_cm + 100.0 * (discharge_m3s / rating.a) ** (1.0 / rating.b)


def staff_stage_cm(discharge_m3s: list[float], rating: RatingCurve) -> list[float]:
    return [stage_from_discharge_cm(discharge, rating) for discharge in discharge_m3s]


NUDGE_TAU_HOURS = 18.0


def nudge_stage(simulated_cm: list[float], residual_cm: float, lead_hours: list[float], tau_hours: float = NUDGE_TAU_HOURS) -> list[float]:
    """Corrige a cota futura pelo resíduo atual, com decaimento exponencial.

    Em Δt = 0 a correção devolve a cota observada. Com τ = 18 h, a física da
    bacia recupera o comando da trajetória ao longo do primeiro dia.
    """
    if tau_hours <= 0:
        raise ValueError("a constante de nudging precisa ser positiva")
    if len(simulated_cm) != len(lead_hours):
        raise ValueError("simulado e antecedência precisam ter o mesmo comprimento")
    return [
        simulated + residual_cm * math.exp(-lead / tau_hours)
        for simulated, lead in zip(simulated_cm, lead_hours)
    ]


TURBINE_CAPACITY_M3S = 2_100.0
FOZ_DRAINAGE_KM2 = 53_000.0


def foz_release_forecast(
    initial_m3s: float,
    rain_next_24h_mm: float,
    recession_per_hour: float,
    hours: int,
    curve_number: float,
    turbine_m3s: float = TURBINE_CAPACITY_M3S,
    drainage_km2: float = FOZ_DRAINAGE_KM2,
) -> list[float]:
    """Trajetória de defluência da Foz do Chapecó.

    Abaixo de 15 mm em 24 h, recessão exponencial até 2.100 m³/s.
    Entre 15 e 50 mm, a última defluência permanece.
    Acima de 50 mm, a usina fio d'água acompanha o maior valor entre a
    defluência atual e o escoamento médio da chuva efetiva na área de 53.000 km².
    """
    if hours < 1:
        return []
    if recession_per_hour < 0:
        raise ValueError("a recessão não pode ser negativa")
    if rain_next_24h_mm < 15.0:
        return [
            turbine_m3s
            + (initial_m3s - turbine_m3s) * math.exp(-recession_per_hour * hour)
            for hour in range(hours)
        ]
    if rain_next_24h_mm <= 50.0:
        return [initial_m3s] * hours
    effective = cumulative_effective_rainfall_mm(
        [rain_next_24h_mm], potential_retention_mm(curve_number)
    )[0]
    runoff_m3s = effective * drainage_km2 * 1_000.0 / 86_400.0
    spill = max(initial_m3s, turbine_m3s + runoff_m3s)
    return [spill] * hours


def _hourly_until(series: list[tuple[datetime, float]], origin: datetime) -> dict[datetime, float]:
    values: dict[datetime, float] = {}
    for stamp, value in series:
        if stamp > origin or stamp.minute != 0:
            continue
        values[stamp] = value
    return values


def travel_lag_hours(
    upstream: list[tuple[datetime, float]],
    downstream: list[tuple[datetime, float]],
    origin: datetime,
    low: int = 6,
    high: int = 36,
) -> int:
    """Atraso, em horas, em que a vazão de montante mais se parece com a de jusante.

    Usa só o que já foi medido até ``origin``. Se a correlação ficar abaixo de 0,5,
    devolve 12 h, compatível com a distância Itá–Foz e a celeridade desta cheia.
    """
    up = _hourly_until(upstream, origin)
    down = _hourly_until(downstream, origin)
    best_lag = 12
    best_r: float | None = None
    for lag in range(low, high + 1):
        left: list[float] = []
        right: list[float] = []
        for stamp, value in down.items():
            source = up.get(stamp - timedelta(hours=lag))
            if source is None:
                continue
            left.append(source)
            right.append(value)
        if len(left) < 24:
            continue
        mean_left = sum(left) / len(left)
        mean_right = sum(right) / len(right)
        cov = sum((a - mean_left) * (b - mean_right) for a, b in zip(left, right))
        var_left = sum((a - mean_left) ** 2 for a in left)
        var_right = sum((b - mean_right) ** 2 for b in right)
        if var_left == 0 or var_right == 0:
            continue
        correlation = cov / math.sqrt(var_left * var_right)
        if best_r is None or correlation > best_r:
            best_r = correlation
            best_lag = lag
    if best_r is None or best_r < 0.5:
        return 12
    return best_lag


def foz_release_from_upstream(
    foz: list[tuple[datetime, float]],
    ita: list[tuple[datetime, float]],
    origin: datetime,
    hours: int,
    lag_hours: int,
) -> list[float]:
    """Defluência futura da Foz a partir da vazão já medida em Itá.

    As duas usinas são fio d'água. A água que já passou por Itá e ainda não
    chegou à Foz entra nas primeiras ``lag_hours``. Depois disso a última
    vazão de Itá permanece. Não há recessão até a capacidade das turbinas.
    """
    if hours < 1:
        return []
    foz_hourly = _hourly_until(foz, origin)
    if not foz_hourly:
        raise ValueError("não há defluência da Foz até a origem da previsão")
    last_foz_time = max(foz_hourly)
    last_foz = foz_hourly[last_foz_time]
    ita_hourly = _hourly_until(ita, origin)
    if not ita_hourly:
        return [last_foz] * hours
    last_ita_time = max(ita_hourly)
    last_ita = ita_hourly[last_ita_time]
    ita_at_lag = ita_hourly.get(last_foz_time - timedelta(hours=lag_hours))
    if ita_at_lag is None or ita_at_lag < 100.0:
        scale = 1.0
    else:
        scale = min(1.5, max(0.9, last_foz / ita_at_lag))
    release: list[float] = []
    for hour in range(hours):
        arrival = origin + timedelta(hours=hour) - timedelta(hours=lag_hours)
        measured = ita_hourly.get(arrival)
        if measured is None:
            measured = last_ita
        release.append(scale * measured)
    return release


def stage_arrival_cm(
    upstream_stage: list[tuple[datetime, float]],
    observed_time: datetime,
    horizon: int,
    lag_hours: int = 13,
    gain: float = 0.5,
) -> list[float]:
    """Cota, em cm, que a variação já vista em Itapiranga ainda vai entregar.

    O atraso de 13 h é o meio da faixa medida em maio de 2024: 12 h na subida
    e 14 h na série inteira. O ganho 0,5 deixa metade dessa variação por conta
    da propagação da Foz, que já carrega a mesma onda.
    """
    if horizon < 1 or lag_hours < 1 or not upstream_stage:
        return [0.0] * max(horizon, 0)
    known = sorted((stamp, value) for stamp, value in upstream_stage if stamp <= observed_time)
    if len(known) < 2:
        return [0.0] * horizon
    latest_time, latest = known[-1]
    earlier = [value for stamp, value in known if stamp <= latest_time - timedelta(hours=lag_hours)]
    if not earlier:
        return [0.0] * horizon
    delta = latest - earlier[-1]
    window = 2 * lag_hours
    correction: list[float] = []
    for hour in range(horizon):
        lead = hour + 1
        if lead >= window:
            weight = 0.0
        elif lead <= lag_hours:
            weight = lead / lag_hours
        else:
            weight = (window - lead) / lag_hours
        correction.append(gain * delta * weight)
    return correction
