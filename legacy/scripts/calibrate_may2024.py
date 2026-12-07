"""Calibra a curva-chave, o CN e a recessão da Foz na cheia de maio de 2024.

As métricas são do próprio período de calibração. Não são uma validação fora da amostra.
"""

from __future__ import annotations

import math
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scipy.optimize import minimize  # noqa: E402

from legacy.data.gaps import regularize  # noqa: E402
from legacy.data.hourly import hourly_mean  # noqa: E402
from legacy.data.meteo_collector import BASIN_SAMPLE_POINTS, fetch_gridded_archive, fetch_archive_precipitation, FOZ_UPSTREAM_POINT  # noqa: E402
from legacy.data.series_io import read_outflow_csv, read_stage_csv  # noqa: E402
from legacy.evaluation import kling_gupta, mean_absolute_error, nash_sutcliffe, threshold_score  # noqa: E402
from legacy.models.hydrology_physics import (  # noqa: E402
    REACH_FOZ_ITAPIRANGA_M,
    REACH_ITAPIRANGA_PORTO_MAUA_M,
    FOZ_DRAINAGE_KM2,
    RatingCurve,
    TURBINE_CAPACITY_M3S,
    adjust_curve_number,
    convolve_hydrograph,
    cumulative_effective_rainfall_mm,
    foz_release_forecast,
    large_basin_time_to_peak_hours,
    muskingum_cunge,
    outlet_discharge,
    potential_retention_mm,
    route_muskingum,
    scs_lag_hours,
    staff_stage_cm,
    triangular_unit_hydrograph,
)

WIDTH_M = 500.0
SLOPE = 0.00025
# Coeficientes da rodada anterior, com n = 0,035 e pico 12 h adiantado.
PREVIOUS = {
    "nse": 0.824,
    "kge": 0.865,
    "delta_cm": -9.8,
    "delta_h": -12.0,
    "h0": 62.831,
    "cn": 71.154,
    "k_rec": 0.014017,
}
START = datetime(2024, 4, 26)
END = datetime(2024, 5, 16, 23)
BASINS = (
    ("Chapecó", 8_240.0, 280_000.0),
    ("Várzea", 5_340.0, 210_000.0),
    ("Guarita", 2_020.0, 140_000.0),
    ("Turvo", 1_540.0, 110_000.0),
    ("Peperi-Guaçu", 3_200.0, 160_000.0),
)
REFERENCE_Q = 8_000.0


def hourly_index(start: datetime, end: datetime) -> list[datetime]:
    stamps = []
    cursor = start
    while cursor <= end:
        stamps.append(cursor)
        cursor += timedelta(hours=1)
    return stamps


def load_case():
    index = hourly_index(START, END)
    rows = read_stage_csv(ROOT / "data" / "raw" / "ana_74720000_stage.csv")
    hours = hourly_mean(regularize(rows, timedelta(minutes=15)), observed_only=True)
    stage = {item.timestamp: item.value for item in hours if item.value is not None}
    release_rows = [
        (stamp, value)
        for stamp, value in read_outflow_csv(ROOT / "data" / "raw" / "ons_RIUHFC_outflow.csv")
        if stamp.minute == 0
    ]
    lookup = {stamp: value for stamp, value in release_rows}
    earlier = [value for stamp, value in release_rows if stamp <= index[0]]
    last = earlier[-1]
    release = []
    for stamp in index:
        if stamp in lookup:
            last = lookup[stamp]
        release.append(last)
    print("baixando chuva de arquivo nas grades das sub-bacias", flush=True)
    rains = {}
    for name, _area, _length in BASINS:
        archive = fetch_gridded_archive(name, START - timedelta(days=6), END)
        by_time = {sample.time: sample.precipitation_mm for sample in archive}
        rains[name] = [by_time.get(stamp, 0.0) for stamp in index]
    upstream = fetch_archive_precipitation(FOZ_UPSTREAM_POINT[0], FOZ_UPSTREAM_POINT[1], START - timedelta(days=2), END)
    upstream_map = {sample.time: sample.precipitation_mm for sample in upstream}
    upstream_rain = [upstream_map.get(stamp, 0.0) for stamp in index]
    observed = [stage[stamp] for stamp in index if stamp in stage]
    mask = [stamp in stage for stamp in index]
    return {
        "index": index,
        "observed": observed,
        "mask": mask,
        "release": release,
        "rains": rains,
        "upstream_rain": upstream_rain,
    }


def antecedent_from_archives(index: list[datetime]) -> dict[str, float]:
    totals = {}
    origin = index[0]
    for name in BASIN_SAMPLE_POINTS:
        archive = fetch_gridded_archive(name, origin - timedelta(days=6), origin)
        totals[name] = sum(
            sample.precipitation_mm
            for sample in archive
            if timedelta(0) < origin - sample.time <= timedelta(days=5)
        )
    return totals


def recession_rmse(release: list[float], upstream_rain: list[float], k_rec: float) -> float:
    errors = []
    for start in range(0, len(release) - 24, 6):
        rain_24 = sum(upstream_rain[start : start + 24])
        if rain_24 >= 15.0 or release[start] <= TURBINE_CAPACITY_M3S:
            continue
        for hour in range(24):
            predicted = TURBINE_CAPACITY_M3S + (release[start] - TURBINE_CAPACITY_M3S) * math.exp(-k_rec * hour)
            errors.append(predicted - release[start + hour])
    if not errors:
        return 0.0
    return math.sqrt(sum(error * error for error in errors) / len(errors))


def simulate(
    case: dict,
    rating: RatingCurve,
    basal_cn: float,
    antecedent: dict[str, float],
    roughness: float,
    peak_factor: float,
) -> list[float]:
    horizon = len(case["release"])
    scheme_1 = muskingum_cunge(
        REACH_FOZ_ITAPIRANGA_M, 12_000.0, WIDTH_M, roughness, SLOPE, rating=rating
    )
    scheme_2 = muskingum_cunge(
        REACH_ITAPIRANGA_PORTO_MAUA_M, 12_000.0, WIDTH_M, roughness, SLOPE, rating=rating
    )
    routed = route_muskingum(route_muskingum(case["release"], scheme_1), scheme_2)
    tributaries = []
    for name, area, _length in BASINS:
        curve = adjust_curve_number(basal_cn, antecedent.get(name, 0.0), growing_season=False)
        peak_h = large_basin_time_to_peak_hours(area) * peak_factor
        hydrograph = triangular_unit_hydrograph(area, peak_h)
        effective = cumulative_effective_rainfall_mm(case["rains"][name], potential_retention_mm(curve))
        tributaries.append(convolve_hydrograph(effective, hydrograph, horizon))
    discharge = outlet_discharge(routed, tributaries)
    stages = staff_stage_cm(discharge, rating)
    return [stage for stage, keep in zip(stages, case["mask"]) if keep]


def score(case: dict, observed: list[float], simulated: list[float], release: list[float], upstream_rain: list[float], k_rec: float) -> dict:
    nse = nash_sutcliffe(observed, simulated)
    kge = kling_gupta(observed, simulated)
    mae = mean_absolute_error(observed, simulated)
    obs_peak = max(observed)
    sim_peak = max(simulated)
    obs_time = observed.index(obs_peak)
    sim_time = simulated.index(sim_peak)
    # Map masked indexes back to hours only if the mask has no holes.
    delta_cm = sim_peak - obs_peak
    delta_h = float(sim_time - obs_time)
    rmse = recession_rmse(release, upstream_rain, k_rec)
    # (1 - NSE) + 0,01 (Δt)^2 + 0,001 |Δh|
    objective = (1.0 - nse) + 0.01 * delta_h**2 + 0.001 * abs(delta_cm)
    return {
        "objective": objective,
        "nse": nse,
        "kge": kge,
        "mae": mae,
        "delta_cm": delta_cm,
        "delta_h": delta_h,
        "recession_rmse": rmse,
        "obs_peak": obs_peak,
        "sim_peak": sim_peak,
    }


def clip(vector: list[float]) -> tuple[float, float, float, float]:
    roughness, scale_a, exponent, peak_factor = vector
    return (
        min(0.058, max(0.038, roughness)),
        min(600.0, max(30.0, scale_a)),
        min(3.0, max(1.4, exponent)),
        min(2.2, max(0.8, peak_factor)),
    )


def main() -> int:
    case = load_case()
    print("chuva antecedente de 5 dias", flush=True)
    antecedent = antecedent_from_archives(case["index"])
    for name, total in antecedent.items():
        print(f"  {name}: {total:.1f} mm", flush=True)
    observed = case["observed"]
    h0 = PREVIOUS["h0"]
    basal_cn = PREVIOUS["cn"]
    k_rec = PREVIOUS["k_rec"]
    evaluations = {"n": 0}

    def metrics_of(vector: list[float]) -> dict:
        roughness, scale_a, exponent, peak_factor = clip(list(vector))
        simulated = simulate(
            case, RatingCurve(scale_a, exponent, h0), basal_cn, antecedent, roughness, peak_factor
        )
        metrics = score(case, observed, simulated, case["release"], case["upstream_rain"], k_rec)
        metrics["roughness"] = roughness
        metrics["a"] = scale_a
        metrics["b"] = exponent
        metrics["peak_factor"] = peak_factor
        metrics["simulated"] = simulated
        return metrics

    def objective(vector: list[float]) -> float:
        try:
            metrics = metrics_of(vector)
        except (ValueError, ZeroDivisionError, OverflowError):
            return 1_000.0
        evaluations["n"] += 1
        if evaluations["n"] % 20 == 0:
            print(
                f"  eval {evaluations['n']}: NSE={metrics['nse']:.3f} "
                f"dH={metrics['delta_cm']:.0f} dT={metrics['delta_h']:.0f} "
                f"n={metrics['roughness']:.3f} tp={metrics['peak_factor']:.2f}",
                flush=True,
            )
        return metrics["objective"]

    starts = [
        [0.045, 198.0, 1.90, 1.0],
        [0.050, 198.0, 1.90, 1.3],
        [0.055, 180.0, 1.80, 1.6],
        [0.058, 220.0, 2.00, 1.9],
        [0.042, 160.0, 1.70, 1.2],
        [0.048, 250.0, 2.10, 2.1],
    ]
    bounds = [(0.038, 0.058), (30.0, 600.0), (1.4, 3.0), (0.8, 2.2)]
    print("calibrando fase e crista", flush=True)
    best: dict | None = None
    for start in starts:
        for method in ("Nelder-Mead", "L-BFGS-B"):
            found = minimize(
                objective,
                start,
                method=method,
                bounds=bounds,
                options={"maxiter": 80, "fatol": 0.002, "xatol": 0.005} if method == "Nelder-Mead" else {"maxiter": 40},
            )
            try:
                metrics = metrics_of(found.x)
            except (ValueError, ZeroDivisionError, OverflowError):
                continue
            print(
                f"  {method} NSE={metrics['nse']:.3f} dH={metrics['delta_cm']:.1f} "
                f"dT={metrics['delta_h']:.0f} n={metrics['roughness']:.3f} "
                f"a={metrics['a']:.1f} b={metrics['b']:.3f} tp={metrics['peak_factor']:.2f}",
                flush=True,
            )
            if best is None or metrics["objective"] < best["objective"]:
                best = metrics
    if best is None:
        print("a busca não devolveu um ponto válido")
        return 1
    metrics = best
    simulated = metrics["simulated"]
    score_gate = threshold_score(observed, simulated, 800.0)
    timing_ok = abs(metrics["delta_h"]) <= 3.0 and metrics["nse"] >= 0.78
    print(f"NSE = {metrics['nse']:.3f}")
    print(f"KGE = {metrics['kge']:.3f}")
    print(f"MAE = {metrics['mae']:.1f} cm")
    print(f"delta_h_pico = {metrics['delta_cm']:.1f} cm")
    print(f"delta_t_pico = {metrics['delta_h']:.0f} h")
    print(
        f"n={metrics['roughness']:.4f} a={metrics['a']:.4f} b={metrics['b']:.4f} "
        f"h0={h0:.1f} tp_fator={metrics['peak_factor']:.3f}"
    )
    print(
        f"limiar 800 cm: TP={score_gate.true_positive} FP={score_gate.false_positive} "
        f"FN={score_gate.false_negative} TN={score_gate.true_negative} "
        f"lead={score_gate.lead_hours}"
    )
    print(f"restricoes={'atendidas' if timing_ok else 'nao atendidas'}")
    a = metrics["a"]
    exponent = metrics["b"]
    roughness = metrics["roughness"]
    peak_factor = metrics["peak_factor"]
    basal_cn = PREVIOUS["cn"]
    k_rec = PREVIOUS["k_rec"]

    config = ROOT / "legacy" / "config" / "calibrated_parameters.yaml"
    config.write_text(
        "\n".join(
            [
                "# Calibração no próprio evento 26/04/2024–16/05/2024.",
                "# NSE e KGE abaixo não são validação fora da amostra.",
                f"rating_a: {a:.6f}",
                f"rating_b: {exponent:.6f}",
                f"rating_h0_cm: {h0:.3f}",
                f"manning_n: {roughness:.6f}",
                f"tributary_peak_factor: {peak_factor:.6f}",
                f"curve_number: {basal_cn:.3f}",
                f"k_recession_per_hour: {k_rec:.6f}",
                f"turbine_m3s: {TURBINE_CAPACITY_M3S:.1f}",
                f"foz_drainage_km2: {FOZ_DRAINAGE_KM2:.1f}",
                f"nse_calibration: {metrics['nse']:.4f}",
                f"kge_calibration: {metrics['kge']:.4f}",
                f"mae_cm: {metrics['mae']:.2f}",
                f"peak_delta_cm: {metrics['delta_cm']:.2f}",
                f"peak_delta_hours: {metrics['delta_h']:.1f}",
                f"constraints_met: {'true' if timing_ok else 'false'}",
                "",
            ]
        ),
        encoding="utf-8",
    )
    rating = RatingCurve(a, exponent, h0)
    scheme_1 = muskingum_cunge(REACH_FOZ_ITAPIRANGA_M, 12_000.0, WIDTH_M, roughness, SLOPE, rating=rating)
    scheme_2 = muskingum_cunge(REACH_ITAPIRANGA_PORTO_MAUA_M, 12_000.0, WIDTH_M, roughness, SLOPE, rating=rating)
    travel_h = (scheme_1.cells * scheme_1.storage_s + scheme_2.cells * scheme_2.storage_s) / 3600.0
    lag_rows = []
    for name, area, length in BASINS:
        lag_rows.append(
            f"| {name} | {scs_lag_hours(length, SLOPE, basal_cn):.0f} | {large_basin_time_to_peak_hours(area) * peak_factor:.1f} |"
        )
    precision = "indefinida" if score_gate.precision is None else f"{score_gate.precision:.3f}"
    recall = "indefinida" if score_gate.recall is None else f"{score_gate.recall:.3f}"
    lead = "indefinido" if score_gate.lead_hours is None else f"{score_gate.lead_hours} h"
    report = f"""# Auditoria da cheia de maio de 2024

Segunda calibração, no mesmo intervalo 26/04/2024–16/05/2024. A rugosidade e o fator de tempo de pico dos afluentes entram na perda junto com a curva-chave. Acima de 800 cm a largura da planície reduz a celeridade. h0, CN e a recessão da Foz ficaram nos valores da rodada anterior.

Estas métricas repetem o período de ajuste.

| Métrica | Antes (n = 0,035) | Depois |
|---|---:|---:|
| NSE | {PREVIOUS['nse']:.3f} | {metrics['nse']:.3f} |
| KGE | {PREVIOUS['kge']:.3f} | {metrics['kge']:.3f} |
| Δh de pico (cm) | {PREVIOUS['delta_cm']:.1f} | {metrics['delta_cm']:.1f} |
| Δt de pico (h) | {PREVIOUS['delta_h']:.0f} | {metrics['delta_h']:.0f} |

Manning n = {roughness:.4f}. Curva-chave a = {a:.3f}, b = {exponent:.3f}, h0 = {h0:.1f} cm. Fator de t_p = {peak_factor:.3f}. Tempo de viagem K total dos dois trechos = {travel_h:.1f} h. MAE = {metrics['mae']:.1f} cm. Pico observado {metrics['obs_peak']:.1f} cm, pico simulado {metrics['sim_peak']:.1f} cm. NSE ≥ 0,78 e |Δt| ≤ 3 h: {"sim" if timing_ok else "não"}.

| Sub-bacia | Lag SCS ilimitado (h) | t_p adotado (h) |
|---|---:|---:|
{chr(10).join(lag_rows)}

| Trecho | Células | K (h) | X | C0 | C1 | C2 |
|---|---:|---:|---:|---:|---:|---:|
| Foz–Itapiranga | {scheme_1.cells} | {scheme_1.storage_s / 3600:.2f} | {scheme_1.weighting:.3f} | {scheme_1.c0:.3f} | {scheme_1.c1:.3f} | {scheme_1.c2:.3f} |
| Itapiranga–Porto Mauá | {scheme_2.cells} | {scheme_2.storage_s / 3600:.2f} | {scheme_2.weighting:.3f} | {scheme_2.c0:.3f} | {scheme_2.c1:.3f} | {scheme_2.c2:.3f} |

## Limiar de 800 cm

|  | Previsto acima | Previsto abaixo |
|---|---:|---:|
| Observado acima | {score_gate.true_positive} | {score_gate.false_negative} |
| Observado abaixo | {score_gate.false_positive} | {score_gate.true_negative} |

Precisão: {precision}. Sensibilidade: {recall}. Lead time do primeiro cruzamento: {lead}.
"""
    report_path = ROOT / "reports" / "VALIDATION_AND_UNCERTAINTY_AUDIT.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report, encoding="utf-8")
    print(f"parâmetros: {config}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
