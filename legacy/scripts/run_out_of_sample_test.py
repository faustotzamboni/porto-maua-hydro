"""Cheia independente, com os coeficientes de maio de 2024 congelados."""

from __future__ import annotations

import csv
import io
import sys
from datetime import datetime, timedelta
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from legacy.scripts.calibrate_may2024 import BASINS, WIDTH_M, hourly_index, simulate  # noqa: E402
from legacy.collectors.ana_collector import fetch_telemetry  # noqa: E402
from legacy.collectors.ons_collector import monthly_url  # noqa: E402
from legacy.data.gaps import regularize  # noqa: E402
from legacy.data.hourly import hourly_mean  # noqa: E402
from legacy.data.meteo_collector import FOZ_UPSTREAM_POINT, fetch_archive_precipitation, fetch_gridded_archive  # noqa: E402
from legacy.data.series_io import write_stage_csv  # noqa: E402
from legacy.evaluation import kling_gupta, mean_absolute_error, nash_sutcliffe  # noqa: E402
from legacy.models.hydrology_physics import RatingCurve  # noqa: E402

# Outubro/novembro de 2023 devolve 504 no serviço legado. Setembro de 2026
# responde e a cota passou de 800 cm, fora da janela de calibração.
START = datetime(2026, 9, 8)
END = datetime(2026, 9, 22, 23)
STAGE_PATH = ROOT / "data" / "raw" / "ana_74720000_stage_202609.csv"
USER_AGENT = "porto-maua-hydro/0.1"


def load_settings() -> dict[str, float]:
    values: dict[str, float] = {}
    for line in (ROOT / "legacy" / "config" / "calibrated_parameters.yaml").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        key, value = line.split(":", 1)
        try:
            values[key.strip()] = float(value.strip())
        except ValueError:
            continue
    return values


def download_stage() -> None:
    collected: dict[datetime, float] = {}
    if STAGE_PATH.exists():
        import csv as csvmod

        with STAGE_PATH.open(encoding="utf-8", newline="") as handle:
            for record in csvmod.DictReader(handle):
                collected[datetime.strptime(record["timestamp"], "%Y-%m-%d %H:%M:%S")] = float(record["stage_cm"])
    cursor = START
    while cursor.date() <= END.date():
        if any(stamp.date() == cursor.date() for stamp in collected):
            cursor += timedelta(days=1)
            continue
        print(f"ANA 74720000 {cursor:%Y-%m-%d}", flush=True)
        points = []
        for _attempt in range(2):
            try:
                points = fetch_telemetry("74720000", cursor, cursor, timeout=35)
                break
            except Exception as exc:
                print(f"  falha {type(exc).__name__}", flush=True)
                points = []
        for point in points:
            if point.stage_cm is not None:
                collected[point.timestamp] = point.stage_cm
        write_stage_csv(STAGE_PATH, sorted(collected.items()))
        cursor += timedelta(days=1)
    print(f"gravado {STAGE_PATH.name} n={len(collected)}", flush=True)


def download_release() -> dict[datetime, float]:
    lookup: dict[datetime, float] = {}
    for year, month in ((START.year, START.month),):
        request = Request(monthly_url(year, month), headers={"User-Agent": USER_AGENT})
        with urlopen(request, timeout=90) as response:
            payload = response.read()
        for record in csv.DictReader(io.StringIO(payload.decode("utf-8-sig")), delimiter=";"):
            if record["id_reservatorio"].strip() != "RIUHFC":
                continue
            stamp = datetime.strptime(record["din_instante"], "%Y-%m-%d %H:%M:%S")
            if stamp.minute != 0:
                continue
            lookup[stamp] = float(record["val_vazaodefluente"])
    return lookup


def main() -> int:
    settings = load_settings()
    download_stage()
    index = [stamp for stamp in hourly_index(START, END) if stamp <= END]
    rows = []
    # read written csv
    import csv as csvmod

    with STAGE_PATH.open(encoding="utf-8", newline="") as handle:
        for record in csvmod.DictReader(handle):
            rows.append((datetime.strptime(record["timestamp"], "%Y-%m-%d %H:%M:%S"), float(record["stage_cm"])))
    hours = hourly_mean(regularize(rows, timedelta(minutes=15)), observed_only=True)
    stage = {item.timestamp: item.value for item in hours if item.value is not None}
    if not stage or max(stage.values()) < 800.0:
        print(f"cota máxima no período: {max(stage.values()) if stage else 'sem dados'}")
        print("a janela não contém cota >= 800 cm")
        return 1
    release_map = download_release()
    earlier = [value for stamp, value in sorted(release_map.items()) if stamp <= index[0]]
    if not earlier:
        print("ONS sem defluência no início da janela")
        return 1
    last = earlier[-1]
    release = []
    for stamp in index:
        if stamp in release_map:
            last = release_map[stamp]
        release.append(last)
    print("chuva de arquivo, setembro de 2026", flush=True)
    rains = {}
    for name, _area, _length in BASINS:
        archive = fetch_gridded_archive(name, START - timedelta(days=6), END)
        by_time = {sample.time: sample.precipitation_mm for sample in archive}
        rains[name] = [by_time.get(stamp, 0.0) for stamp in index]
    origin = index[0]
    antecedent = {}
    for name, _area, _length in BASINS:
        archive = fetch_gridded_archive(name, origin - timedelta(days=6), origin)
        antecedent[name] = sum(
            sample.precipitation_mm for sample in archive if timedelta(0) < origin - sample.time <= timedelta(days=5)
        )
    upstream = fetch_archive_precipitation(FOZ_UPSTREAM_POINT[0], FOZ_UPSTREAM_POINT[1], START, END)
    upstream_rain = []
    upstream_map = {sample.time: sample.precipitation_mm for sample in upstream}
    for stamp in index:
        upstream_rain.append(upstream_map.get(stamp, 0.0))
    mask = [stamp in stage for stamp in index]
    observed = [stage[stamp] for stamp in index if stamp in stage]
    case = {"release": release, "rains": rains, "mask": mask, "upstream_rain": upstream_rain}
    rating = RatingCurve(settings["rating_a"], settings["rating_b"], settings["rating_h0_cm"])
    simulated = simulate(
        case,
        rating,
        settings["curve_number"],
        antecedent,
        settings["manning_n"],
        settings["tributary_peak_factor"],
    )
    nse = nash_sutcliffe(observed, simulated)
    kge = kling_gupta(observed, simulated)
    mae = mean_absolute_error(observed, simulated)
    obs_peak = max(observed)
    sim_peak = max(simulated)
    obs_time = observed.index(obs_peak)
    sim_time = simulated.index(sim_peak)
    print(f"NSE = {nse:.3f}")
    print(f"KGE = {kge:.3f}")
    print(f"MAE = {mae:.1f} cm")
    print(f"delta_h_pico = {sim_peak - obs_peak:.1f} cm")
    print(f"delta_t_pico = {sim_time - obs_time:.0f} h")
    print(f"pico_observado = {obs_peak:.1f} cm")
    print(f"pico_simulado = {sim_peak:.1f} cm")
    report = ROOT / "reports" / "VALIDATION_AND_UNCERTAINTY_AUDIT.md"
    addition = f"""

## Fora da amostra: 08/09/2026 a 22/09/2026

Outubro e novembro de 2023 não saíram do serviço legado (erro 504). Esta janela responde e a cota passou de 800 cm. Os parâmetros de `legacy/config/calibrated_parameters.yaml` ficaram congelados. A chuva é o arquivo Open-Meteo e a defluência é a série horária da Foz do Chapecó.

| Métrica | Valor |
|---|---:|
| NSE | {nse:.3f} |
| KGE | {kge:.3f} |
| MAE (cm) | {mae:.1f} |
| Δh de pico (cm) | {sim_peak - obs_peak:.1f} |
| Δt de pico (h) | {sim_time - obs_time:.0f} |
| Pico observado (cm) | {obs_peak:.1f} |
| Pico simulado (cm) | {sim_peak:.1f} |
"""
    text = report.read_text(encoding="utf-8") if report.exists() else ""
    marker = "## Fora da amostra: 08/09/2026 a 22/09/2026"
    if marker in text:
        text = text[: text.index(marker)].rstrip() + "\n"
    report.write_text(text + addition, encoding="utf-8")
    print(f"anexado em {report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
