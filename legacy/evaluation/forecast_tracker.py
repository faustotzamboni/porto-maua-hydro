"""Livro das previsões emitidas e o erro depois que a hora alvo já passou."""

from __future__ import annotations

import csv
from datetime import datetime, timedelta
from pathlib import Path

COLUMNS = [
    "data_emissao",
    "data_alvo",
    "horizonte_horas",
    "p10_cm",
    "p50_cm",
    "p90_cm",
    "cota_observada_emissao_cm",
    "cota_observada_alvo_cm",
]


def ledger_path(root: Path) -> Path:
    return root / "data" / "processed" / "forecast_ledger.csv"


def _field(row: dict[str, str], *names: str) -> str:
    for name in names:
        if row.get(name):
            return row[name]
    return ""


def _normalize(row: dict[str, str]) -> dict[str, str]:
    return {
        "data_emissao": _field(row, "data_emissao", "execution_time"),
        "data_alvo": _field(row, "data_alvo", "target_time"),
        "horizonte_horas": _field(row, "horizonte_horas", "horizon_hours"),
        "p10_cm": _field(row, "p10_cm"),
        "p50_cm": _field(row, "p50_cm"),
        "p90_cm": _field(row, "p90_cm"),
        "cota_observada_emissao_cm": _field(row, "cota_observada_emissao_cm", "observed_at_exec_cm"),
        "cota_observada_alvo_cm": _field(row, "cota_observada_alvo_cm", "observed_cm"),
    }


def _read(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return [_normalize(row) for row in csv.DictReader(handle)]


def _write(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def append_forecast(
    root: Path,
    execution_time: datetime,
    origin: datetime,
    traces: list[list[float]],
    observed_now_cm: float,
    horizons: tuple[int, ...] = (12, 24, 48, 72),
    quantile_fn=None,
) -> None:
    from legacy.evaluation import quantile as default_quantile

    pick = quantile_fn or default_quantile
    path = ledger_path(root)
    rows = _read(path)
    issued = execution_time.strftime("%Y-%m-%d %H:%M:%S")
    fresh = []
    for horizon in horizons:
        index = min(horizon, len(traces[0])) - 1
        column = [trace[index] for trace in traces]
        fresh.append(
            {
                "data_emissao": issued,
                "data_alvo": (origin + timedelta(hours=horizon)).strftime("%Y-%m-%d %H:%M:%S"),
                "horizonte_horas": str(horizon),
                "p10_cm": f"{pick(column, 0.10):.2f}",
                "p50_cm": f"{pick(column, 0.50):.2f}",
                "p90_cm": f"{pick(column, 0.90):.2f}",
                "cota_observada_emissao_cm": f"{observed_now_cm:.2f}",
                "cota_observada_alvo_cm": "",
            }
        )
    keys = {(row["data_emissao"], row["horizonte_horas"]) for row in fresh}
    rows = [row for row in rows if (row["data_emissao"], row["horizonte_horas"]) not in keys]
    rows.extend(fresh)
    _write(path, rows)


def _nearest(observations: list[tuple[datetime, float]], target: datetime) -> float | None:
    best = None
    best_gap = timedelta(minutes=45)
    for stamp, value in observations:
        gap = abs(stamp - target)
        if gap <= best_gap:
            best = value
            best_gap = gap
    return best


def reconcile(root: Path, observations: list[tuple[datetime, float]], now: datetime) -> dict[str, float] | None:
    """Preenche a cota observada nas horas alvo já vencidas e devolve o MAE."""
    path = ledger_path(root)
    rows = _read(path)
    if not rows:
        return None
    changed = False
    for row in rows:
        if row["cota_observada_alvo_cm"]:
            continue
        target = datetime.strptime(row["data_alvo"], "%Y-%m-%d %H:%M:%S")
        if target > now:
            continue
        observed = _nearest(observations, target)
        if observed is None:
            continue
        row["cota_observada_alvo_cm"] = f"{observed:.2f}"
        changed = True
    if changed:
        _write(path, rows)
    scored = [row for row in rows if row["cota_observada_alvo_cm"]]
    if not scored:
        return None
    summary: dict[str, float] = {}
    for horizon in ("24", "48", "72"):
        group = [row for row in scored if row["horizonte_horas"] == horizon]
        if not group:
            continue
        summary[horizon] = sum(
            abs(float(row["p50_cm"]) - float(row["cota_observada_alvo_cm"])) for row in group
        ) / len(group)
    correct = sum(
        (float(row["p50_cm"]) >= 800.0) == (float(row["cota_observada_alvo_cm"]) >= 800.0) for row in scored
    )
    summary["n"] = float(
        sum(
            1
            for row in scored
            if row["horizonte_horas"] in {"24", "48", "72"} and row["cota_observada_alvo_cm"]
        )
    )
    summary["alarm_pct"] = 100.0 * correct / len(scored)
    return summary


def historical_skill(root: Path, observations: list[tuple[datetime, float]], now: datetime) -> str | None:
    summary = reconcile(root, observations, now)
    if not summary:
        return None
    parts = []
    if "24" in summary:
        parts.append(f"MAE 24h = {summary['24']:.0f} cm")
    if "48" in summary:
        parts.append(f"MAE 48h = {summary['48']:.0f} cm")
    if "72" in summary:
        parts.append(f"MAE 72h = {summary['72']:.0f} cm")
    mae_text = " | ".join(parts) if parts else "sem MAE de 24 h ou 48 h"
    return f"Acurácia Histórica Observada: {mae_text} | Confiabilidade de Alarme = {summary['alarm_pct']:.0f}%"
