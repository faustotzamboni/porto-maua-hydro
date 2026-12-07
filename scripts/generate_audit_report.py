"""Hindcast da cheia de maio de 2024 e relatório de métricas.

O ensemble ECMWF IFS 0,25° aberto não conserva membros de maio de 2024:
a API só aceita datas de 2026-08-04 a 2026-12-10. Este hindcast usa a chuva
horária do arquivo Open-Meteo e a defluência observada da Foz do Chapecó.
A figura confronta a cota observada com essa simulação. Não há pluma de
50 membros para o evento.
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data.gaps import regularize  # noqa: E402
from src.data.hourly import hourly_mean  # noqa: E402
from src.data.meteo_collector import fetch_archive_precipitation  # noqa: E402
from src.data.series_io import read_outflow_csv, read_stage_csv  # noqa: E402
from src.evaluation import (  # noqa: E402
    kling_gupta,
    mean_absolute_error,
    nash_sutcliffe,
    threshold_score,
)
from legacy.models.hydrology_physics import (  # noqa: E402
    REACH_FOZ_ITAPIRANGA_M,
    REACH_ITAPIRANGA_PORTO_MAUA_M,
    adjust_curve_number,
    convolve_hydrograph,
    cumulative_effective_rainfall_mm,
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
ROUGHNESS = 0.035
SLOPE = 0.00025
CURVE_NUMBER_II = 75.0
SHUTDOWN_CM = 800.0
START = datetime(2024, 4, 26)
END = datetime(2024, 5, 16, 23)
BASINS = (
    ("Chapecó", 8_240.0, 280_000.0, -27.0989, -53.0003),
    ("Várzea", 5_340.0, 210_000.0, -27.2786, -53.3203),
    ("Guarita", 2_020.0, 140_000.0, -27.3328, -53.6444),
    ("Turvo", 1_540.0, 110_000.0, -27.3922, -53.8808),
    ("Peperi-Guaçu", 3_200.0, 160_000.0, -26.9333, -53.7061),
)


def hourly_index(start: datetime, end: datetime) -> list[datetime]:
    stamps = []
    cursor = start
    while cursor <= end:
        stamps.append(cursor)
        cursor += timedelta(hours=1)
    return stamps


def observed_stage(index: list[datetime]) -> dict[datetime, float]:
    rows = read_stage_csv(ROOT / "data" / "raw" / "ana_74720000_stage.csv")
    hours = hourly_mean(regularize(rows, timedelta(minutes=15)), observed_only=True)
    return {item.timestamp: item.value for item in hours if item.value is not None and item.timestamp in set(index)}


def observed_release(index: list[datetime]) -> tuple[list[float], int]:
    rows = [(stamp, value) for stamp, value in read_outflow_csv(ROOT / "data" / "raw" / "ons_RIUHFC_outflow.csv") if stamp.minute == 0]
    lookup = {stamp: value for stamp, value in rows}
    earlier = [value for stamp, value in rows if stamp <= index[0]]
    filled = 0
    values: list[float] = []
    last = earlier[-1] if earlier else None
    for stamp in index:
        if stamp in lookup:
            last = lookup[stamp]
        elif last is None:
            raise RuntimeError(f"defluência ausente no início da cheia, em {stamp}")
        else:
            filled += 1
        values.append(last)
    return values, filled


def rain_series(index: list[datetime]) -> tuple[dict[str, list[float]], dict[str, float], int]:
    antecedent_origin = index[0]
    rains: dict[str, list[float]] = {}
    curves: dict[str, float] = {}
    missing = 0
    for name, _area, _length, latitude, longitude in BASINS:
        archive = fetch_archive_precipitation(latitude, longitude, START - timedelta(days=5), END)
        by_time = {sample.time: sample.precipitation_mm for sample in archive}
        antecedent = sum(
            value
            for stamp, value in by_time.items()
            if timedelta(0) < antecedent_origin - stamp <= timedelta(days=5)
        )
        curves[name] = adjust_curve_number(CURVE_NUMBER_II, antecedent, growing_season=False)
        series = []
        for stamp in index:
            if stamp in by_time:
                series.append(by_time[stamp])
            else:
                series.append(0.0)
                missing += 1
        rains[name] = series
    return rains, curves, missing


def simulate(index: list[datetime], release: list[float], rains: dict[str, list[float]], curves: dict[str, float], stage0: float) -> list[float]:
    reference = release[len(release) // 2]
    scheme_1 = muskingum_cunge(REACH_FOZ_ITAPIRANGA_M, reference, WIDTH_M, ROUGHNESS, SLOPE)
    scheme_2 = muskingum_cunge(REACH_ITAPIRANGA_PORTO_MAUA_M, reference, WIDTH_M, ROUGHNESS, SLOPE)
    routed = route_muskingum(route_muskingum(release, scheme_1), scheme_2)
    tributaries = []
    horizon = len(index)
    for name, area, _length, *_coords in BASINS:
        hydrograph = triangular_unit_hydrograph(area, large_basin_time_to_peak_hours(area))
        effective = cumulative_effective_rainfall_mm(rains[name], potential_retention_mm(curves[name]))
        tributaries.append(convolve_hydrograph(effective, hydrograph, horizon))
    discharge = outlet_discharge(routed, tributaries)
    return staff_stage_cm(discharge, stage0, WIDTH_M, ROUGHNESS, SLOPE)


def write_report(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def draw(path: Path, times: list[datetime], observed: list[float], simulated: list[float]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt

    figure, axis = plt.subplots(figsize=(11, 5))
    axis.plot(times, observed, color="black", linewidth=1.4, label="Cota observada")
    axis.plot(times, simulated, color="#1f4e79", linewidth=1.4, label="Hindcast")
    axis.axhline(SHUTDOWN_CM, color="#b00020", linestyle="--", linewidth=1.0, label="800 cm")
    axis.set_ylabel("Cota (cm)")
    axis.set_title("Maio de 2024 — Porto Mauá. Hindcast com chuva de arquivo, sem ensemble")
    axis.legend(frameon=False)
    axis.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
    figure.autofmt_xdate()
    figure.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=140)
    plt.close(figure)


def main() -> int:
    index = hourly_index(START, END)
    stage = observed_stage(index)
    release, filled_hours = observed_release(index)
    rains, curves, missing_rain = rain_series(index)
    stage0 = stage[index[0]]
    simulated = simulate(index, release, rains, curves, stage0)
    paired = [(stamp, stage[stamp], simulated[offset]) for offset, stamp in enumerate(index) if stamp in stage]
    observed = [item[1] for item in paired]
    modelled = [item[2] for item in paired]
    times = [item[0] for item in paired]
    nse = nash_sutcliffe(observed, modelled)
    kge = kling_gupta(observed, modelled)
    mae = mean_absolute_error(observed, modelled)
    obs_peak = max(paired, key=lambda item: item[1])
    sim_peak = max(paired, key=lambda item: item[2])
    delta_cm = sim_peak[2] - obs_peak[1]
    delta_h = (sim_peak[0] - obs_peak[0]).total_seconds() / 3600.0
    score = threshold_score(observed, modelled, SHUTDOWN_CM)
    precision = "indefinida" if score.precision is None else f"{score.precision:.3f}"
    recall = "indefinida" if score.recall is None else f"{score.recall:.3f}"
    lead = "indefinido" if score.lead_hours is None else f"{score.lead_hours} h"

    print(f"NSE = {nse:.3f}")
    print(f"KGE = {kge:.3f}")
    print(f"MAE = {mae:.1f} cm")
    print(f"delta_h_pico = {delta_cm:.1f} cm")
    print(f"delta_t_pico = {delta_h:.0f} h")
    print(f"limiar 800 cm: TP={score.true_positive} FP={score.false_positive} FN={score.false_negative} TN={score.true_negative}")
    print(f"precisão={precision} sensibilidade={recall} lead={lead}")

    lag_lines = []
    for name, _area, length, *_coords in BASINS:
        raw = scs_lag_hours(length, SLOPE, CURVE_NUMBER_II)
        adopted = large_basin_time_to_peak_hours(_area)
        lag_lines.append(f"| {name} | {raw:.0f} | {adopted:.1f} |")

    scheme_1 = muskingum_cunge(REACH_FOZ_ITAPIRANGA_M, release[len(release) // 2], WIDTH_M, ROUGHNESS, SLOPE)
    scheme_2 = muskingum_cunge(REACH_ITAPIRANGA_PORTO_MAUA_M, release[len(release) // 2], WIDTH_M, ROUGHNESS, SLOPE)
    report = f"""# Auditoria da cheia de maio de 2024

Hindcast de 26/04/2024 a 16/05/2024 em Porto Mauá. A defluência é a série horária observada da UHE Foz do Chapecó (`RIUHFC`). A chuva é o arquivo horário do Open-Meteo nas cinco estações fluviométricas. O ensemble ECMWF IFS 0,25° não está disponível para essas datas: a API rejeita `start_date` anterior a 2026-08-04. Por isso não há mediana nem pluma P10–P90 de previsão neste evento.

Horas com cota observada: {len(paired)}. Horas de defluência preenchidas com o valor anterior: {filled_hours}. Horas de chuva ausentes, tratadas como zero: {missing_rain}. A cota simulada parte da cota observada na primeira hora e segue a variação de lâmina de Manning da vazão calculada.

O tempo de pico das sub-bacias não usa Kirpich. O lag SCS ilimitado, com a declividade 0,00025 da calha, fica muito acima da faixa pedida. O hidrograma usa o tempo de pico da reta em log(área) entre 12 h no Turvo e 24 h na Várzea. O Chapecó cai nessa reta, dentro de 24–36 h.

| Sub-bacia | Lag SCS ilimitado (h) | t_p adotado (h) |
|---|---:|---:|
{chr(10).join(lag_lines)}

Muskingum-Cunge com L = 100 km e 160 km, referência na vazão mediana do período.

| Trecho | Células | K (h) | X | C0 | C1 | C2 |
|---|---:|---:|---:|---:|---:|---:|
| Foz–Itapiranga | {scheme_1.cells} | {scheme_1.storage_s / 3600:.2f} | {scheme_1.weighting:.3f} | {scheme_1.c0:.3f} | {scheme_1.c1:.3f} | {scheme_1.c2:.3f} |
| Itapiranga–Porto Mauá | {scheme_2.cells} | {scheme_2.storage_s / 3600:.2f} | {scheme_2.weighting:.3f} | {scheme_2.c0:.3f} | {scheme_2.c1:.3f} | {scheme_2.c2:.3f} |

## Métricas

| Métrica | Valor |
|---|---:|
| NSE | {nse:.3f} |
| KGE | {kge:.3f} |
| MAE (cm) | {mae:.1f} |
| Δh de pico (cm) | {delta_cm:.1f} |
| Δt de pico (h) | {delta_h:.0f} |
| Pico observado (cm) | {obs_peak[1]:.1f} em {obs_peak[0]:%d/%m %H:%M} |
| Pico simulado (cm) | {sim_peak[2]:.1f} em {sim_peak[0]:%d/%m %H:%M} |

Δh é o pico simulado menos o pico observado. Δt positivo significa pico simulado depois do observado.

## Limiar de 800 cm

|  | Previsto acima | Previsto abaixo |
|---|---:|---:|
| Observado acima | {score.true_positive} | {score.false_negative} |
| Observado abaixo | {score.false_positive} | {score.true_negative} |

Precisão: {precision}. Sensibilidade: {recall}. Lead time do primeiro cruzamento: {lead}. Lead positivo significa que a simulação cruza 800 cm antes da régua.

## Figura

`reports/validation_may2024_ensemble.png` mostra a cota observada e o hindcast. A pluma não foi desenhada porque os 50 membros não existem para maio de 2024.
"""
    write_report(ROOT / "reports" / "VALIDATION_AND_UNCERTAINTY_AUDIT.md", report)
    draw(ROOT / "reports" / "validation_may2024_ensemble.png", times, observed, modelled)
    print(f"relatório: {ROOT / 'reports' / 'VALIDATION_AND_UNCERTAINTY_AUDIT.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
