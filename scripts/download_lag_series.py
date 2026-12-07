"""Baixa cotas e defluência em blocos de dois dias.

Uma consulta de oito dias seguidos devolveu 504 em 05/11/2026. A consulta de
05–06/05/2024, de dois dias, devolveu a série de 15 min. Este script usa
esse tamanho de bloco e guarda só o que chegou.
"""

from __future__ import annotations

import csv
import io
import sys
from datetime import datetime, timedelta
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.collectors.ana_collector import fetch_telemetry  # noqa: E402
from src.collectors.ons_collector import monthly_url  # noqa: E402
from src.data.series_io import write_outflow_csv, write_stage_csv  # noqa: E402

RAW = ROOT / "data" / "raw"
USER_AGENT = "porto-maua-hydro/0.1"
STATIONS = ("74720000", "74329000")
WINDOWS = (
    (datetime(2024, 4, 26), datetime(2024, 5, 16)),
    (datetime(2026, 10, 29), datetime(2026, 11, 5)),
)
ONS_MONTHS = ((2024, 4), (2024, 5), (2026, 10), (2026, 11))


def day_blocks(start: datetime, end: datetime, days: int = 2):
    cursor = start
    while cursor <= end:
        stop = min(cursor + timedelta(days=days - 1), end)
        yield cursor, stop
        cursor = stop + timedelta(days=1)


def fetch_stage(code: str, start: datetime, end: datetime) -> list[tuple[datetime, float]]:
    points = fetch_telemetry(code, start, end, timeout=45)
    return [(point.timestamp, point.stage_cm) for point in points if point.stage_cm is not None]


def download_ons(year: int, month: int) -> list[tuple[datetime, float]]:
    request = Request(monthly_url(year, month), headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=90) as response:
        payload = response.read()
    rows: list[tuple[datetime, float]] = []
    reader = csv.DictReader(io.StringIO(payload.decode("utf-8-sig")), delimiter=";")
    for record in reader:
        if record["id_reservatorio"].strip() != "RIUHFC":
            continue
        rows.append(
            (
                datetime.strptime(record["din_instante"], "%Y-%m-%d %H:%M:%S"),
                float(record["val_vazaodefluente"]),
            )
        )
    return rows


def summarize(rows: list[tuple[datetime, float]]) -> str:
    if not rows:
        return "vazia"
    values = [value for _, value in rows]
    return f"n={len(rows)} {rows[0][0]} -> {rows[-1][0]} min={min(values):.1f} max={max(values):.1f}"


def main() -> int:
    collected: dict[str, dict[datetime, float]] = {code: {} for code in STATIONS}
    for code in STATIONS:
        for window_start, window_end in WINDOWS:
            for start, stop in day_blocks(window_start, window_end):
                label = f"ANA {code} {start:%Y-%m-%d}..{stop:%Y-%m-%d}"
                try:
                    rows = fetch_stage(code, start, stop)
                except Exception as exc:
                    print(f"{label} FALHA {type(exc).__name__}: {exc}", flush=True)
                    continue
                for stamp, value in rows:
                    collected[code][stamp] = value
                print(f"{label} {summarize(rows)}", flush=True)
        merged = sorted(collected[code].items())
        path = RAW / f"ana_{code}_stage.csv"
        write_stage_csv(path, merged)
        print(f"GRAVADO {path.name} {summarize(merged)}", flush=True)

    outflow: dict[datetime, float] = {}
    for year, month in ONS_MONTHS:
        try:
            rows = download_ons(year, month)
        except Exception as exc:
            print(f"ONS {year}-{month:02d} FALHA {type(exc).__name__}: {exc}", flush=True)
            continue
        for stamp, value in rows:
            outflow[stamp] = value
        print(f"ONS RIUHFC {year}-{month:02d} {summarize(sorted(rows))}", flush=True)
    merged_out = sorted(outflow.items())
    path = RAW / "ons_RIUHFC_outflow.csv"
    write_outflow_csv(path, merged_out)
    print(f"GRAVADO {path.name} {summarize(merged_out)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
