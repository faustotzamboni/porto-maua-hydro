"""Varia os parâmetros calibrados em ±10% e confere pico, horário e estabilidade."""

from __future__ import annotations

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from legacy.scripts.calibrate_may2024 import antecedent_from_archives, load_case, simulate  # noqa: E402
from legacy.models.hydrology_physics import RatingCurve  # noqa: E402


def load_yaml(path: Path) -> dict[str, float]:
    values: dict[str, float] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        key, value = line.split(":", 1)
        try:
            values[key.strip()] = float(value.strip())
        except ValueError:
            continue
    return values


def peak(series: list[float]) -> tuple[float, int]:
    height = max(series)
    return height, series.index(height)


def stable(series: list[float]) -> bool:
    if any(not math.isfinite(value) for value in series):
        return False
    if min(series) < 0 or max(series) > 5_000:
        return False
    turns = 0
    previous = 0.0
    for left, right in zip(series, series[1:]):
        slope = right - left
        if abs(slope) < 1.0:
            continue
        sign = 1.0 if slope > 0 else -1.0
        if previous != 0 and sign != previous:
            turns += 1
        previous = sign
    return turns < 40


def main() -> int:
    parameters = load_yaml(ROOT / "legacy" / "config" / "calibrated_parameters.yaml")
    case = load_case()
    antecedent = antecedent_from_archives(case["index"])
    base = {
        "n": parameters["manning_n"],
        "a": parameters["rating_a"],
        "b": parameters["rating_b"],
        "tp": parameters["tributary_peak_factor"],
    }
    h0 = parameters["rating_h0_cm"]
    curve = parameters["curve_number"]
    print(f"{'caso':<16} {'h_max':>8} {'t_pico_h':>8} {'estavel':>8}")
    for name, factor in (
        ("base", 1.0),
        ("n +10%", 1.1),
        ("n -10%", 0.9),
        ("a +10%", 1.1),
        ("a -10%", 0.9),
        ("b +10%", 1.1),
        ("b -10%", 0.9),
        ("tp +10%", 1.1),
        ("tp -10%", 0.9),
    ):
        trial = dict(base)
        if name.startswith("n"):
            trial["n"] = min(0.058, max(0.038, base["n"] * factor))
        elif name.startswith("a"):
            trial["a"] = base["a"] * factor
        elif name.startswith("b"):
            trial["b"] = base["b"] * factor
        elif name.startswith("tp"):
            trial["tp"] = base["tp"] * factor
        series = simulate(
            case,
            RatingCurve(trial["a"], trial["b"], h0),
            curve,
            antecedent,
            trial["n"],
            trial["tp"],
        )
        height, when = peak(series)
        print(f"{name:<16} {height:8.1f} {when:8d} {'sim' if stable(series) else 'nao':>8}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
