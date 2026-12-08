"""Atualiza a hora aberta das fontes que a previsão usa, com os coletores que já existem.

O mês fechado não é baixado de novo. O parcial de hoje é refeito se tiver mais de 2 h,
porque o coletor guarda o arquivo do dia e, sem isso, a tarde usaria a leitura da manhã.
A chuva dos pluviômetros não entra nesta rodada: são dezenas de postos, e a idade dela
vai no JSON.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

import pandas as pd

from src.backtest import data
from src.features import rain, table
from src.ingest import ana, ons, openmeteo
from src.ingest.http import FetchError, fetch
from src.qc import causal, gauges, process

CODES = [table.STATIONS[name] for name in ("pm", "au", "ita", "irai", "chapeco")]
REFRESH_AFTER_S = 2 * 3600


def _reuse_or_drop(path) -> None:
    if path.exists() and time.time() - path.stat().st_mtime > REFRESH_AFTER_S:
        path.unlink()


def refresh(log=print) -> list[str]:
    today = datetime.now(timezone.utc).date()
    notes = []
    for code in CODES:
        _reuse_or_drop(ana.partial_path(code, today.year, today.month, today))
        try:
            _path, how = ana.fetch_month(code, today.year, today.month, today)
            notes.append(f"ana {code} {how}")
        except Exception as error:  # noqa: BLE001 - a previsão segue com o que já está no disco
            notes.append(f"ana {code} erro: {error!r}"[:200])
    _reuse_or_drop(ons.partial_path(today.year, today.month, today))
    try:
        _path, how = ons.fetch_month(today.year, today.month, today)
        notes.append(f"ons {how}")
    except Exception as error:  # noqa: BLE001
        notes.append(f"ons erro: {error!r}"[:200])
    notes.append(update_recent_ecmwf(log=log))
    try:
        for code in CODES:
            process.process_ana(code)
            causal.process_ana(code)
        raw = ons.load_all()
        for reservoir in table.PLANTS.values():
            out, _stats = process.process_ons(raw, reservoir)
            out.to_parquet(process.OUT_DIR / f"ons_{reservoir}_horario.parquet", index=False, compression="zstd")
        notes.append("qc ok")
    except Exception as error:  # noqa: BLE001
        notes.append(f"qc erro: {error!r}"[:200])
    zone_path = gauges.outputs(True)[1]
    if not zone_path.exists():
        try:
            gauges.build(causal=True)
            notes.append("pluviômetros gerados")
        except Exception as error:  # noqa: BLE001
            notes.append(f"pluviômetros erro: {error!r}"[:200])
    data.ana_observed.cache_clear()
    data.ons_observed.cache_clear()
    for note in notes:
        log(note)
    return notes


def update_recent_ecmwf(days: int = 8, log=print) -> str:
    """Acrescenta os últimos dias da chuva prevista ECMWF no cache por zona.

    O ano inteiro, no Previous Runs, não voltou em 20 min em 08/12/2026. Oito dias
    cobrem o previous_day5 e as 72 h à frente. Se um lote falha, o cache antigo fica.
    """
    product = openmeteo.PRODUCTS["prev_ecmwf_ifs025"]
    today = datetime.now(timezone.utc).date()
    # O horizonte de 72 h cai em horas válidas futuras. A API devolve essas horas
    # quando o fim do pedido passa de hoje; o atraso de 1 dia do arquivo histórico não vale aqui.
    end = today + timedelta(days=5)
    start = today - timedelta(days=days)
    grid = pd.read_csv(openmeteo.GRID_CSV)
    weights = rain.point_weights()
    frames = []
    for offset in range(0, len(grid), openmeteo.BATCH):
        points = grid.iloc[offset : offset + openmeteo.BATCH]
        url = openmeteo.request_url(product, points, start, end)
        try:
            payload = fetch(url, timeout=45, retries=0)
        except (FetchError, TimeoutError, OSError) as error:
            log(f"ecmwf lote {offset} não veio: {error!r}"[:180])
            return "ecmwf sem atualização"
        frames.append(openmeteo.parse(payload, points))
    long = pd.concat(frames, ignore_index=True)
    for col in rain.PREV_COLUMNS:
        fresh = rain.zone_means(long[["point_id", "time", col]], col, weights).sort_index()
        path = rain.CACHE_DIR / f"chuva_zona_{product.name}_{col}.parquet"
        if path.exists():
            old = pd.read_parquet(path)
            old = old[old.index < fresh.index.min()]
            fresh = pd.concat([old, fresh.astype("float32")])
        path.parent.mkdir(parents=True, exist_ok=True)
        fresh.to_parquet(path, compression="zstd")
    return f"ecmwf {start.isoformat()}..{end.isoformat()}"
