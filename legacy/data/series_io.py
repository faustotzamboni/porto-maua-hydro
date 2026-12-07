"""Leitura e gravação das séries usadas no atraso."""

from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path


def write_stage_csv(path: Path, rows: list[tuple[datetime, float | None]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["timestamp", "stage_cm"])
        for stamp, value in rows:
            writer.writerow([stamp.strftime("%Y-%m-%d %H:%M:%S"), "" if value is None else f"{value:.4f}"])


def read_stage_csv(path: Path) -> list[tuple[datetime, float]]:
    rows: list[tuple[datetime, float]] = []
    with path.open(encoding="utf-8", newline="") as handle:
        for record in csv.DictReader(handle):
            if record["stage_cm"] == "":
                continue
            rows.append((datetime.strptime(record["timestamp"], "%Y-%m-%d %H:%M:%S"), float(record["stage_cm"])))
    return rows


def write_outflow_csv(path: Path, rows: list[tuple[datetime, float]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["timestamp", "outflow_m3s"])
        for stamp, value in rows:
            writer.writerow([stamp.strftime("%Y-%m-%d %H:%M:%S"), f"{value:.4f}"])


def read_outflow_csv(path: Path) -> list[tuple[datetime, float]]:
    rows: list[tuple[datetime, float]] = []
    with path.open(encoding="utf-8", newline="") as handle:
        for record in csv.DictReader(handle):
            rows.append((datetime.strptime(record["timestamp"], "%Y-%m-%d %H:%M:%S"), float(record["outflow_m3s"])))
    return rows
