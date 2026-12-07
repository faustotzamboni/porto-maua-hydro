"""Previsão de 120 h em Porto Mauá com os 50 membros do ECMWF e a curva-chave calibrada.

    Q_PM(t) = Q_roteada(Foz -> Itapiranga -> Porto Mauá, t) + soma Q_SCS(t)
"""

from __future__ import annotations

import math
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from legacy.collectors.ana_collector import fetch_telemetry  # noqa: E402
from legacy.collectors.ons_collector import monthly_url  # noqa: E402
from legacy.data.meteo_collector import (  # noqa: E402
    basin_rain_volume_m3,
    fetch_gridded_ensemble,
    fetch_hourly_precipitation,
    fetch_upstream_ensemble,
    five_day_total_mm,
    forecast_from,
)
from legacy.data.series_io import read_outflow_csv, read_stage_csv, write_outflow_csv, write_stage_csv  # noqa: E402
from legacy.evaluation import quantile  # noqa: E402
import json

from legacy.evaluation.forecast_tracker import append_forecast, historical_skill, reconcile  # noqa: E402
from legacy.models.hydrology_physics import (  # noqa: E402
    adjust_curve_number,
    convolve_hydrograph,
    cumulative_effective_rainfall_mm,
    large_basin_time_to_peak_hours,
    muskingum_cunge,
    outlet_discharge,
    potential_retention_mm,
    RatingCurve,
    foz_release_from_upstream,
    nudge_stage,
    route_muskingum,
    staff_stage_cm,
    stage_arrival_cm,
    travel_lag_hours,
    triangular_unit_hydrograph,
)

CURVE_NUMBER_II = 75.0
HORIZON_H = 120
FORECAST_H = 96
NUDGE_TAU_H = 6.0
ITAPIRANGA_LAG_H = 13

# Áreas e talvegues indicados na especificação. O ponto de chuva é a estação
# fluviométrica conferida no inventário, não um centroide calculado.
BASINS = (
    ("Chapecó", 8_240.0, 280_000.0, -27.0989, -53.0003, "73970000"),
    ("Várzea", 5_340.0, 210_000.0, -27.2786, -53.3203, "74270000"),
    ("Guarita", 2_020.0, 140_000.0, -27.3328, -53.6444, "74370000"),
    ("Turvo", 1_540.0, 110_000.0, -27.3922, -53.8808, "74470000"),
    ("Peperi-Guaçu", 2_090.0, 160_000.0, -26.9333, -53.7061, "74424500"),
)
FOZ = (-27.14, -53.0433)
ITAPIRANGA = (-27.1717, -53.7097)
PORTO_MAUA = (-27.5781, -54.6831)


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    chord = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * radius * math.atan2(math.sqrt(chord), math.sqrt(1 - chord))


def hourly_release(path: Path) -> list[tuple[datetime, float]]:
    rows = [(stamp, value) for stamp, value in read_outflow_csv(path) if stamp.minute == 0]
    rows.sort()
    if len(rows) < 2:
        return rows
    filled: list[tuple[datetime, float]] = [rows[0]]
    for stamp, value in rows[1:]:
        previous, previous_value = filled[-1]
        gap = int((stamp - previous).total_seconds() // 3600) - 1
        for step in range(gap):
            filled.append((previous + timedelta(hours=step + 1), previous_value))
        filled.append((stamp, value))
    return filled


def print_checks(lengths: tuple[float, float], roughness: float, rating: RatingCurve, width_m: float, slope: float) -> None:
    retention = potential_retention_mm(CURVE_NUMBER_II)
    print("Validação das equações")
    print(f"  S(CN=75) = {retention:.2f} mm")
    print(f"  CN I (5 dias secos) = {adjust_curve_number(75, 0):.2f}")
    print(f"  CN III (5 dias úmidos) = {adjust_curve_number(75, 80):.2f}")
    for name, area, thalweg, *_rest in BASINS:
        tp = large_basin_time_to_peak_hours(area)
        hydrograph = triangular_unit_hydrograph(area, tp)
        volume = sum(hydrograph) * 3600.0
        print(
            f"  {name}: tp={tp:.1f} h  "
            f"volume de 1 mm={volume:.0f} m3  alvo={area * 1000:.0f} m3"
        )
    for label, length in (("Foz-Itapiranga", lengths[0]), ("Itapiranga-Porto Mauá", lengths[1])):
        scheme = muskingum_cunge(length, 12_000.0, width_m, roughness, slope, rating=rating)
        print(
            f"  Muskingum {label}: L={length / 1000:.1f} km  células={scheme.cells}  "
            f"dx={scheme.length_step_m / 1000:.1f} km  K={scheme.storage_s / 3600:.2f} h  "
            f"X={scheme.weighting:.3f}  C0={scheme.c0:.3f}  C1={scheme.c1:.3f}  C2={scheme.c2:.3f}"
        )


def load_calibration(path: Path) -> dict[str, float]:
    values: dict[str, float] = {}
    required = (
        "rating_a",
        "rating_b",
        "rating_h0_cm",
        "manning_n",
        "curve_number",
        "tributary_peak_factor",
        "k_recession_per_hour",
        "turbine_m3s",
        "foz_drainage_km2",
        "bed_width_m",
        "channel_slope",
        "reach_foz_itapiranga_m",
        "reach_itapiranga_porto_maua_m",
        "shutdown_cm",
        "prealert_cm",
    )
    text = path.read_text(encoding="utf-8").splitlines()
    raw = {}
    for line in text:
        if not line or line.startswith("#"):
            continue
        key, value = line.split(":", 1)
        raw[key.strip()] = value.strip()
    missing = [key for key in required if key not in raw]
    if missing:
        raise KeyError("faltam em calibrated_parameters.yaml: " + ", ".join(missing))
    for key in required:
        values[key] = float(raw[key])
    return values


def refresh_releases() -> dict[str, list[tuple[datetime, float]]]:
    import csv
    import io
    from urllib.request import Request, urlopen

    files = {
        "RIUHFC": ROOT / "data" / "raw" / "ons_RIUHFC_outflow.csv",
        "RIITÁ": ROOT / "data" / "raw" / "ons_RIITA_outflow.csv",
    }
    merged = {
        reservoir_id: {stamp: value for stamp, value in hourly_release(path)} if path.exists() else {}
        for reservoir_id, path in files.items()
    }
    now = datetime.now()
    request = Request(monthly_url(now.year, now.month), headers={"User-Agent": "porto-maua-hydro/0.1"})
    with urlopen(request, timeout=90) as response:
        payload = response.read()
    for record in csv.DictReader(io.StringIO(payload.decode("utf-8-sig")), delimiter=";"):
        reservoir_id = record["id_reservatorio"].strip()
        if reservoir_id not in merged:
            continue
        stamp = datetime.strptime(record["din_instante"], "%Y-%m-%d %H:%M:%S")
        if stamp.minute != 0:
            continue
        merged[reservoir_id][stamp] = float(record["val_vazaodefluente"])
    series = {reservoir_id: sorted(values.items()) for reservoir_id, values in merged.items()}
    for reservoir_id, path in files.items():
        if series[reservoir_id]:
            write_outflow_csv(path, series[reservoir_id])
    return series


def _ledger_stages() -> list[tuple[datetime, float]]:
    path = ROOT / "data" / "processed" / "forecast_ledger.csv"
    if not path.exists():
        return []
    import csv

    rows: list[tuple[datetime, float]] = []
    with path.open(encoding="utf-8", newline="") as handle:
        for record in csv.DictReader(handle):
            if not record.get("cota_observada_emissao_cm"):
                continue
            rows.append(
                (
                    datetime.strptime(record["data_emissao"], "%Y-%m-%d %H:%M:%S"),
                    float(record["cota_observada_emissao_cm"]),
                )
            )
    return rows


def live_stage(code: str) -> list[tuple[datetime, float]]:
    """Junta a consulta ao vivo, o CSV e as réguas já gravadas no livro.

    Uma consulta que termina mais cedo não apaga uma leitura mais nova.
    """
    end = datetime.now() + timedelta(days=1)
    fresh: list[tuple[datetime, float]] = []
    for days in (2, 1):
        try:
            points = fetch_telemetry(code, end - timedelta(days=days), end, timeout=40)
        except Exception:
            continue
        fresh = [(point.timestamp, point.stage_cm) for point in points if point.stage_cm is not None]
        if fresh:
            break
    path = ROOT / "data" / "raw" / f"ana_{code}_stage.csv"
    stored = read_stage_csv(path) if path.exists() else []
    if code == "74720000" and stored:
        cursor = stored[-1][0]
        while cursor < end - timedelta(days=2):
            try:
                points = fetch_telemetry(code, cursor, cursor + timedelta(days=2), timeout=40)
            except Exception:
                break
            extra = [(point.timestamp, point.stage_cm) for point in points if point.stage_cm is not None]
            if not extra or extra[-1][0] <= cursor:
                break
            fresh.extend(extra)
            cursor = extra[-1][0] + timedelta(minutes=15)
    merged = {stamp: value for stamp, value in stored}
    for stamp, value in fresh:
        merged[stamp] = value
    if code == "74720000":
        for stamp, value in _ledger_stages():
            merged.setdefault(stamp, value)
    if not merged:
        raise RuntimeError(f"sem telemetria recente para {code}")
    series = sorted(merged.items())
    if code in {"74720000", "74329000"}:
        write_stage_csv(path, series)
    cutoff = datetime.now() - timedelta(days=14)
    recent = [(stamp, value) for stamp, value in series if stamp >= cutoff]
    return recent or series[-96:]


def trend_label(points: list[tuple[datetime, float]]) -> str:
    if len(points) < 2:
        return "sem tendência"
    latest_time, latest = points[-1]
    target = latest_time - timedelta(hours=3)
    earlier = [(stamp, value) for stamp, value in points if stamp <= target]
    if not earlier:
        return "sem tendência"
    delta = latest - earlier[-1][1]
    if delta >= 2.0:
        return "subindo"
    if delta <= -2.0:
        return "descendo"
    return "estável"


def window_probability(traces: list[list[float]], horizon: int, shutdown_cm: float) -> float:
    """Chance de a cota ter tocado o limiar em algum momento até o horizonte."""
    hits = sum(any(value >= shutdown_cm for value in trace[:horizon]) for trace in traces)
    return hits / len(traces)


def level_probability(traces: list[list[float]], horizon: int, shutdown_cm: float) -> float:
    """Chance de a cota ainda estar no limiar ou acima dele naquela hora."""
    hits = sum(trace[horizon - 1] >= shutdown_cm for trace in traces)
    return hits / len(traces)


def verdict(probabilities: list[float]) -> str:
    if any(probability >= 0.60 for probability in probabilities):
        return "TRAVESSIA INVIÁVEL"
    if any(probability >= 0.15 for probability in probabilities):
        return "ALERTA DE RISCO"
    return "SEGURO"


def save_plot(
    history: list[tuple[datetime, float]],
    origin: datetime,
    traces: list[list[float]],
    shutdown_cm: float,
    prealert_cm: float,
    probabilities: dict[int, float],
    current_cm: float,
    rate_cm_h: float,
    release_m3s: float,
    issued_at: datetime,
) -> Path:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt

    future = [issued_at] + [origin + timedelta(hours=hour) for hour in range(len(traces[0]))]
    p10 = [current_cm] + [quantile([trace[hour] for trace in traces], 0.10) for hour in range(len(traces[0]))]
    p25 = [current_cm] + [quantile([trace[hour] for trace in traces], 0.25) for hour in range(len(traces[0]))]
    p50 = [current_cm] + [quantile([trace[hour] for trace in traces], 0.50) for hour in range(len(traces[0]))]
    p75 = [current_cm] + [quantile([trace[hour] for trace in traces], 0.75) for hour in range(len(traces[0]))]
    p90 = [current_cm] + [quantile([trace[hour] for trace in traces], 0.90) for hour in range(len(traces[0]))]
    cutoff = origin - timedelta(hours=48)
    recent = [(stamp, value) for stamp, value in history if stamp >= cutoff]
    probability_window = probabilities.get(120, probabilities.get(72, 0.0))
    if probability_window >= 0.60:
        banner, message = "#9b1c1c", "TRAVESSIA INVIÁVEL - Balsa paralisada ou interrupção iminente"
    elif probability_window >= 0.15:
        banner, message = "#b58105", "ALERTA - Risco de paralisação nas próximas 48h. Antecipe a viagem"
    else:
        banner, message = "#1b7f3a", "TRAVESSIA SEGURA - Balsa operando normalmente"
    chance = "    ".join(
        f"P(acima) {hour}h {probabilities[hour]:.0%}" for hour in (24, 48, 72, 120) if hour in probabilities
    )
    figure, axis = plt.subplots(figsize=(15, 9))
    figure.subplots_adjust(top=0.82, bottom=0.12, left=0.08, right=0.96)
    figure.add_artist(plt.Rectangle((0.0, 0.875), 1.0, 0.125, transform=figure.transFigure, color=banner, zorder=0))
    figure.text(0.04, 0.945, message, color="white", fontsize=13, fontweight="bold", va="center")
    figure.text(
        0.04,
        0.905,
        f"Régua {current_cm:.0f} cm ({current_cm / 100:.2f} m)    dh/dt {rate_cm_h:+.1f} cm/h    "
        f"Foz {release_m3s:.0f} m³/s    {issued_at:%d/%m/%Y %H:%M}",
        color="white",
        fontsize=10,
        va="center",
    )
    figure.text(0.04, 0.885, chance, color="white", fontsize=10, va="center")
    if recent:
        axis.plot(
            [stamp for stamp, _ in recent],
            [value for _, value in recent],
            color="black",
            linewidth=2.4,
            marker="o",
            markevery=8,
            label="Observada, ANA 74720000",
        )
    axis.fill_between(future, p10, p90, color="#c6dbef", label="P10–P90")
    axis.fill_between(future, p25, p75, color="#6baed6", alpha=0.85, label="P25–P75")
    axis.plot(future, p50, color="#08306b", linewidth=2.2, label="Mediana P50")
    axis.axhline(shutdown_cm, color="#b00020", linestyle="--", linewidth=2.2, label="Paralisação da Balsa: 8,00 m", zorder=4)
    axis.axhline(prealert_cm, color="#e6b800", linestyle="--", linewidth=1.8, label="Atenção: 7,20 m", zorder=4)
    axis.set_ylabel("Cota (cm)")
    axis.set_title("Rio Uruguai — Porto Mauá / Alba Posse (Projeção 120h)", pad=10)
    axis.set_yticks([400, 500, 600, 700, 800, 900, 1000])
    axis.set_axisbelow(True)
    axis.grid(axis="y", linestyle=":", alpha=0.4)
    axis.xaxis.set_major_locator(mdates.HourLocator(byhour=[0, 12]))
    axis.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m %Hh"))
    axis.grid(axis="x", linestyle=":", alpha=0.4)
    plt.setp(axis.get_xticklabels(), rotation=45, ha="right")
    axis.legend(loc="upper left", framealpha=0.75, fontsize=8)
    path = ROOT / "reports" / "latest_forecast.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=300, bbox_inches="tight", pad_inches=0.35)
    dist = ROOT / "dist"
    dist.mkdir(parents=True, exist_ok=True)
    figure.savefig(dist / "latest_forecast.png", dpi=300, bbox_inches="tight", pad_inches=0.35)
    plt.close(figure)
    return path


def main() -> int:
    parameter_path = ROOT / "legacy" / "config" / "calibrated_parameters.yaml"
    if not parameter_path.exists():
        print("faltam parâmetros em legacy/config/calibrated_parameters.yaml")
        return 1
    print("Conectando às APIs da ANA e ONS...")
    settings = load_calibration(parameter_path)
    rating = RatingCurve(settings["rating_a"], settings["rating_b"], settings["rating_h0_cm"])
    basal_cn = settings["curve_number"]
    k_rec = settings["k_recession_per_hour"]
    roughness = settings["manning_n"]
    peak_factor = settings["tributary_peak_factor"]
    width_m = settings["bed_width_m"]
    slope = settings["channel_slope"]
    reach_1 = settings["reach_foz_itapiranga_m"]
    reach_2 = settings["reach_itapiranga_porto_maua_m"]
    shutdown_cm = settings["shutdown_cm"]
    prealert_cm = settings["prealert_cm"]
    print_checks((reach_1, reach_2), roughness, rating, width_m, slope)
    print(
        f"Curva-chave: a={rating.a:.3f}  b={rating.b:.3f}  h0={rating.h0_cm:.1f} cm  "
        f"CN={basal_cn:.1f}  k_rec={k_rec:.4f} /h"
    )

    maua = live_stage("74720000")
    try:
        itapiranga = live_stage("74329000")
    except Exception:
        itapiranga = []
    releases = refresh_releases()
    release = releases["RIUHFC"]
    ita_release = releases.get("RIITÁ", [])
    observed_stage = maua[-1][1]
    observed_time = maua[-1][0]
    status_path = ROOT / "data" / "processed" / "forecast_status.json"
    if status_path.exists():
        previous = json.loads(status_path.read_text(encoding="utf-8"))
        previous_time = datetime.strptime(previous["observed_at"], "%d/%m/%Y %H:%M")
        if previous_time > observed_time:
            print(
                f"A régua de {observed_time:%d/%m %H:%M} é mais antiga que a já publicada "
                f"({previous_time:%d/%m %H:%M}). A previsão não foi substituída."
            )
            return 0
    history = [(stamp, value) for stamp, value in release if stamp <= observed_time][-120:]
    last_release = history[-1][1]
    origin = history[-1][0] + timedelta(hours=1)
    straight_1 = haversine_m(*FOZ, *ITAPIRANGA)
    straight_2 = haversine_m(*ITAPIRANGA, *PORTO_MAUA)
    print(
        f"Talvegue: {reach_1 / 1000:.0f} km e {reach_2 / 1000:.0f} km "
        f"(retas {straight_1 / 1000:.1f} e {straight_2 / 1000:.1f} km)"
    )
    print("Coletando os 50 membros do modelo ECMWF IFS 0.25°...")
    if itapiranga:
        print(f"Itapiranga agora: {itapiranga[-1][1]:.0f} cm em {itapiranga[-1][0]:%d/%m %H:%M}")

    curve_numbers: dict[str, float] = {}
    member_rain: dict[str, list[list[float]]] = {}
    member_count = None
    for name, area, _thalweg, _lat, _lon, code in BASINS:
        observed = fetch_hourly_precipitation(_lat, _lon)
        antecedent = five_day_total_mm(observed, origin)
        curve_numbers[name] = adjust_curve_number(basal_cn, antecedent, growing_season=True)
        members = fetch_gridded_ensemble(name, forecast_days=6)
        if member_count is None:
            member_count = len(members)
        aligned = []
        for member in members:
            rains = [sample.precipitation_mm for sample in forecast_from(member, origin, HORIZON_H)]
            rains.extend([0.0] * (HORIZON_H - len(rains)))
            aligned.append(rains[:HORIZON_H])
        member_rain[name] = aligned
        print(f"  {name} ({code}): antecedente={antecedent:.1f} mm  CN={curve_numbers[name]:.1f}  membros={len(aligned)}")

    upstream_members = fetch_upstream_ensemble(forecast_days=6)
    upstream_rain: list[list[float]] = []
    for member in upstream_members:
        rains = [sample.precipitation_mm for sample in forecast_from(member, origin, HORIZON_H)]
        rains.extend([0.0] * (HORIZON_H - len(rains)))
        upstream_rain.append(rains[:HORIZON_H])
    if len(upstream_rain) != member_count:
        raise RuntimeError("o ensemble de montante não tem o mesmo número de membros")

    print("Calculando hidrogramas e propagação hidráulica...")
    recent_release = sorted(value for _, value in history[-24:])
    reference_q = recent_release[len(recent_release) // 2]
    scheme_1 = muskingum_cunge(reach_1, reference_q, width_m, roughness, slope, rating=rating)
    scheme_2 = muskingum_cunge(reach_2, reference_q, width_m, roughness, slope, rating=rating)
    history_q = [value for _, value in history]
    ita_lag = travel_lag_hours(ita_release, release, origin)
    # A vazão que já passa na usina permanece. A chuva nova entra por cima,
    # na área de drenagem da barragem, e não substitui essa vazão.
    incremental_area = settings["foz_drainage_km2"]
    incremental_hydrograph = triangular_unit_hydrograph(
        incremental_area, large_basin_time_to_peak_hours(incremental_area)
    )
    print(
        f"Foz segue Itá com atraso de {ita_lag} h e também permanece na última vazão. "
        f"Chuva nova sobre {incremental_area:.0f} km² soma-se a essas duas trajetórias. "
        f"Muskingum na mediana das últimas 24 h: {reference_q:.0f} m³/s."
    )
    hydrographs = {
        name: triangular_unit_hydrograph(area, large_basin_time_to_peak_hours(area) * peak_factor)
        for name, area, *_rest in BASINS
    }
    arrival = stage_arrival_cm(itapiranga, observed_time, HORIZON_H, lag_hours=ITAPIRANGA_LAG_H)
    traces: list[list[float]] = []
    residual = 0.0
    assert member_count is not None
    for member_index in range(member_count):
        effective_increment = cumulative_effective_rainfall_mm(
            upstream_rain[member_index], potential_retention_mm(basal_cn)
        )
        increment = convolve_hydrograph(effective_increment, incremental_hydrograph, HORIZON_H)
        followed = foz_release_from_upstream(release, ita_release, origin, HORIZON_H, ita_lag)
        persisted = [last_release] * HORIZON_H
        boundaries = (followed, persisted) if ita_release else (persisted,)
        for boundary in boundaries:
            future_release = [base + extra for base, extra in zip(boundary, increment)]
            routed = route_muskingum(route_muskingum(history_q + future_release, scheme_1), scheme_2)
            tributaries = []
            for name, _area, *_rest in BASINS:
                effective = cumulative_effective_rainfall_mm(
                    member_rain[name][member_index], potential_retention_mm(curve_numbers[name])
                )
                tributaries.append([0.0] * len(history_q) + convolve_hydrograph(effective, hydrographs[name], HORIZON_H))
            full_stage = staff_stage_cm(outlet_discharge(routed, tributaries), rating)
            simulated_now = full_stage[len(history_q) - 1]
            residual = observed_stage - simulated_now
            leads = [((origin + timedelta(hours=hour)) - observed_time).total_seconds() / 3600.0 for hour in range(HORIZON_H)]
            nudged = nudge_stage(full_stage[-HORIZON_H:], residual, leads, tau_hours=NUDGE_TAU_H)
            traces.append([stage + extra for stage, extra in zip(nudged, arrival)])

    skill = historical_skill(ROOT, maua, observed_time)
    skill_numbers = reconcile(ROOT, maua, observed_time)
    horizons = (12, 24, 48, 72, 120)
    above = [level_probability(traces, horizon, shutdown_cm) for horizon in horizons]
    crossed = [window_probability(traces, horizon, shutdown_cm) for horizon in horizons]
    bands = {}
    for horizon in horizons:
        column = [trace[horizon - 1] for trace in traces]
        bands[horizon] = (quantile(column, 0.10), quantile(column, 0.90), above[horizons.index(horizon)])

    direction = trend_label(maua)
    earlier = [(stamp, value) for stamp, value in maua if stamp <= observed_time - timedelta(hours=3)]
    rate = 0.0 if not earlier else (observed_stage - earlier[-1][1]) / 3.0
    decision_probability = dict(zip(horizons, above))[48]
    decision = verdict([decision_probability])
    print()
    print(f"COTA ATUAL: {observed_stage:.0f} cm ({observed_stage / 100:.2f} m), {direction}, {observed_time:%d/%m %H:%M}")
    print(f"Resíduo da simulação na régua, antes do ajuste de {NUDGE_TAU_H:.0f} h: {residual:+.0f} cm")
    print(f"DEFLUÊNCIA FOZ: {last_release:.0f} m3/s em {history[-1][0]:%d/%m %H:%M}")
    for horizon, low_high_probability, crossing in zip(horizons, bands.values(), crossed):
        low, high, probability = low_high_probability
        print(
            f"HORIZONTE +{horizon}h: P10–P90 {low:.0f}–{high:.0f} cm | "
            f"P(ainda acima) {probability:.0%} | P(já cruzou) {crossing:.0%}"
        )
    print(f"VEREDITO OPERACIONAL DE VIAGEM: {decision}")
    figure = save_plot(
        maua,
        origin,
        traces,
        shutdown_cm,
        prealert_cm,
        {horizon: probability for horizon, probability in zip(horizons, above)},
        observed_stage,
        rate,
        last_release,
        observed_time,
    )
    append_forecast(ROOT, observed_time, origin, traces, observed_stage, horizons=(12, 24, 48, 72))
    status = {
        "observed_at": observed_time.strftime("%d/%m/%Y %H:%M"),
        "stage_cm": observed_stage,
        "stage_m": observed_stage / 100.0,
        "rate_cm_h": rate,
        "trend": direction,
        "foz_m3s": last_release,
        "residual_cm": residual,
        "nudge_tau_h": NUDGE_TAU_H,
        "decision": decision,
        "decision_probability": decision_probability,
        "probabilities": {str(horizon): probability for horizon, probability in zip(horizons, above)},
        "rows": [
            {
                "horizon": horizon,
                "p10": quantile([trace[horizon - 1] for trace in traces], 0.10),
                "p50": quantile([trace[horizon - 1] for trace in traces], 0.50),
                "p90": quantile([trace[horizon - 1] for trace in traces], 0.90),
                "probability": above_probability,
                "crossed": crossed_probability,
            }
            for horizon, above_probability, crossed_probability in zip(horizons, above, crossed)
        ],
        "mae_24": None if not skill_numbers else skill_numbers.get("24"),
        "mae_48": None if not skill_numbers else skill_numbers.get("48"),
        "mae_72": None if not skill_numbers else skill_numbers.get("72"),
    }
    status_path = ROOT / "data" / "processed" / "forecast_status.json"
    status_path.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"gráfico: {figure}")
    if skill:
        print(skill)
    from legacy.service.build_site import build

    build()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
