"""Testa o inventário e a telemetria recente da estação Porto Mauá.

Uso, a partir de ``porto_maua_hydro``::

    python scripts/test_porto_maua_connection.py

O código 74720000 foi lido do inventário da ANA em 05/11/2026. O script volta
a consultar esse código e não o trata como constante física: se o inventário
devolver outro nome ou outro rio, a execução falha.
"""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.collectors.ana_collector import (  # noqa: E402
    default_window,
    fetch_inventory,
    fetch_telemetry,
    summarize_interval,
)

PORTO_MAUA = "74720000"


def main() -> int:
    records = fetch_inventory(code=PORTO_MAUA)
    if len(records) != 1:
        print(f"inventário devolveu {len(records)} registros para {PORTO_MAUA}")
        return 1
    station = records[0]
    print(
        "inventario",
        station.code,
        station.name,
        station.river,
        station.municipality,
        f"operando={station.operating}",
        f"telemetrica={station.telemetric}",
        f"inicio={station.telemetry_start}",
        f"fim={station.telemetry_end or 'aberto'}",
    )
    if station.name.strip().upper() != "PORTO MAUÁ" or "URUGUAI" not in station.river.upper():
        print("o código não corresponde a Porto Mauá no rio Uruguai")
        return 1

    start, end = default_window(days=7)
    print(f"janela {start:%d/%m/%Y} a {end:%d/%m/%Y}")
    points = fetch_telemetry(PORTO_MAUA, start, end)
    report = summarize_interval(points, now=datetime.now())
    with_stage = [point for point in points if point.stage_cm is not None]
    with_discharge = [point for point in points if point.discharge_m3s is not None]
    last_stage = with_stage[-1] if with_stage else None
    print(
        "telemetria",
        f"n={report.count}",
        f"com_cota={len(with_stage)}",
        f"com_vazao={len(with_discharge)}",
        f"primeiro={report.first}",
        f"ultimo={report.last}",
        f"passo_mediano_h={report.median_step_hours}",
        f"idade_h={None if report.age_hours is None else round(report.age_hours, 2)}",
        f"passos={report.step_counts}",
    )
    if last_stage is not None:
        print(f"ultima_cota_cm={last_stage.stage_cm} em {last_stage.timestamp}")
    if report.count < 2 or report.last is None or len(with_stage) < 2:
        print("sem série telemétrica suficiente nesta janela")
        return 2
    if report.age_hours is not None and report.age_hours > 48:
        print("último ponto tem mais de 48 h; a série não está recente nesta fonte")
        return 3
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"falha de conexão: {type(exc).__name__}: {exc}")
        raise SystemExit(4) from exc
