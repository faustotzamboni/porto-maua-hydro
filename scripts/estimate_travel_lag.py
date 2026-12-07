"""Calcula r_xy(k) e k* nas séries já gravadas em data/raw.

Não preenche falha antes da correlação. A hora entra só com a média dos
quartos de hora observados. A spline de falha curta fica disponível no
módulo de dados e não é usada aqui.

Uso, a partir de porto_maua_hydro::

    python scripts/download_lag_series.py
    python scripts/estimate_travel_lag.py
"""

from __future__ import annotations

import csv
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data.gaps import regularize  # noqa: E402
from src.data.hourly import HourlyValue, hourly_mean  # noqa: E402
from src.data.series_io import read_outflow_csv, read_stage_csv  # noqa: E402
from src.features.travel_lag import LagEstimate, estimate_lag, mask_series, rising_mask  # noqa: E402

RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
STEP = timedelta(minutes=15)


def align(observations: list[tuple[datetime, float]]) -> list[HourlyValue]:
    grid = regularize(observations, STEP)
    return hourly_mean(grid, observed_only=True)


def on_index(series: list[HourlyValue], index: list[datetime]) -> list[float | None]:
    lookup = {item.timestamp: item.value for item in series}
    return [lookup.get(stamp) for stamp in index]


def coverage(values: list[float | None]) -> tuple[int, int]:
    present = sum(value is not None for value in values)
    return present, len(values)


def write_curve(path: Path, estimate: LagEstimate) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["lag_hours", "r", "n"])
        for item in estimate.results:
            writer.writerow([item.lag_steps, f"{item.r:.6f}", item.n])


def report(title: str, estimate: LagEstimate, curve_name: str) -> None:
    print(f"\n{title}")
    if estimate.best is None:
        print("  sem k*: pares completos abaixo do mínimo de 48 em todos os atrasos")
        return
    lags = [item.lag_steps for item in estimate.plateau]
    print(
        f"  k*={estimate.best.lag_steps} h  r={estimate.best.r:.3f}  n={estimate.best.n}"
    )
    print(f"  platô (r a até 0,02 do máximo): {min(lags)}–{max(lags)} h, {len(lags)} atrasos")
    ranked = sorted(estimate.results, key=lambda item: item.r, reverse=True)[:5]
    print("  cinco maiores r:")
    for item in ranked:
        print(f"    {item.lag_steps:3d} h  r={item.r:.3f}  n={item.n}")
    write_curve(PROCESSED / curve_name, estimate)


def episodes(index: list[datetime], downstream: list[float | None], *others: list[float | None], max_hole_hours: int = 6):
    """Corta onde a cota de jusante falta por mais de ``max_hole_hours``."""
    columns = (downstream, *others)
    if not index:
        return
    start = 0
    hole = 0
    for position, value in enumerate(downstream):
        hole = hole + 1 if value is None else 0
        if hole <= max_hole_hours:
            continue
        end = position - hole + 1
        if end - start >= 24:
            yield index[start:end], tuple(column[start:end] for column in columns)
        start = position + 1
        hole = 0
    if len(index) - start >= 24:
        yield index[start:], tuple(column[start:] for column in columns)


def common_index(*series: list[HourlyValue]) -> list[datetime]:
    if not series or not series[0]:
        return []
    stamps = {point.timestamp for point in series[0]}
    for item in series[1:]:
        stamps &= {point.timestamp for point in item}
    return sorted(stamps)


def main() -> int:
    maua_path = RAW / "ana_74720000_stage.csv"
    itap_path = RAW / "ana_74329000_stage.csv"
    ons_path = RAW / "ons_RIUHFC_outflow.csv"
    missing = [path.name for path in (maua_path, itap_path, ons_path) if not path.exists()]
    if missing:
        print("séries ausentes:", ", ".join(missing))
        print("rode python scripts/download_lag_series.py")
        return 1

    maua = align(read_stage_csv(maua_path))
    itap = align(read_stage_csv(itap_path))
    outflow_obs = read_outflow_csv(ons_path)
    outflow = align(outflow_obs)
    index = common_index(maua, itap, outflow)
    maua_values = on_index(maua, index)
    itap_values = on_index(itap, index)
    outflow_values = on_index(outflow, index)
    found = False
    for episode_index, (episode_maua, episode_itap, episode_out) in episodes(
        index, maua_values, itap_values, outflow_values
    ):
        found = True
        label = f"{episode_index[0]:%Y-%m-%d} a {episode_index[-1]:%Y-%m-%d %H:%M}"
        print(f"\n=== episódio {label} ({len(episode_index)} h) ===")
        for name, values in (
            ("Porto Mauá cm", episode_maua),
            ("Itapiranga cm", episode_itap),
            ("Foz defluência m3/s", episode_out),
        ):
            present, total = coverage(values)
            numeric = [value for value in values if value is not None]
            span = f"min={min(numeric):.1f} max={max(numeric):.1f}" if numeric else "sem valor"
            print(f"  {name}: {present}/{total} horas com dado, {span}")
        slug = episode_index[0].strftime("%Y%m%d")
        full_itap = estimate_lag(episode_itap, episode_maua, max_lag_hours=72)
        report(f"Itapiranga -> Porto Mauá, série do episódio", full_itap, f"lag_itapiranga_{slug}.csv")
        rise = rising_mask(episode_itap, lookback_hours=3, minimum_rise_cm=5.0)
        print(f"  horas com subida >= 5 cm/3 h em Itapiranga: {sum(rise)}")
        rising_itap = estimate_lag(mask_series(episode_itap, rise), episode_maua, max_lag_hours=72)
        report("Itapiranga em subida -> Porto Mauá", rising_itap, f"lag_itapiranga_rising_{slug}.csv")
        full_ons = estimate_lag(episode_out, episode_maua, max_lag_hours=96)
        report("Foz do Chapecó defluência -> Porto Mauá", full_ons, f"lag_foz_{slug}.csv")
    return 0 if found else 2


if __name__ == "__main__":
    raise SystemExit(main())
