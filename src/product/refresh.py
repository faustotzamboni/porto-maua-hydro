"""Atualiza a hora aberta das fontes que a previsão usa, com os coletores que já existem.

O mês fechado não é baixado de novo. O parcial de hoje é refeito se tiver mais de 2 h,
porque o coletor guarda o arquivo do dia e, sem isso, a tarde usaria a leitura da manhã.
O mês aberto é sempre baixado de novo. No Actions a data do arquivo é a do checkout,
então um parcial velho parecia recente e a régua ficava horas atrás do ClimaRS.
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pandas as pd

from src.backtest import data
from src.features import rain, table
from src.ingest import ana, ons, openmeteo
from src.ingest.http import FetchError, fetch
from src.qc import causal, gauges, process

CODES = [table.STATIONS[name] for name in ("pm", "au", "ita", "irai", "chapeco")]
GAUGE_WORKERS = 3


def _drop_partial(path) -> None:
    """Apaga o parcial do mês aberto para a próxima consulta ir à fonte.

    No GitHub Actions o checkout grava o arquivo com data de agora. Olhar essa data
    fazia a rodada pular o download e ficar com a cota da manhã.
    """
    if path.exists():
        path.unlink()


def refresh(log=print) -> list[str]:
    today = datetime.now(timezone.utc).date()
    notes = []
    clock = time.perf_counter()

    def lap(name: str) -> None:
        nonlocal clock
        now = time.perf_counter()
        notes.append(f"tempo {name}: {now - clock:.0f} s")
        clock = now

    for code in CODES:
        _drop_partial(ana.partial_path(code, today.year, today.month, today))
        try:
            _path, how = ana.fetch_month(code, today.year, today.month, today)
            notes.append(f"ana {code} {how}")
        except Exception as error:  # noqa: BLE001 - a previsão segue com o que já está no disco
            notes.append(f"ana {code} erro: {error!r}"[:200])
    _drop_partial(ons.partial_path(today.year, today.month, today))
    try:
        _path, how = ons.fetch_month(today.year, today.month, today)
        notes.append(f"ons {how}")
    except Exception as error:  # noqa: BLE001
        notes.append(f"ons erro: {error!r}"[:200])
    lap("ana e ons")
    notes.append(update_recent_ecmwf(log=log))
    lap("ecmwf")
    notes.append(refresh_gauges(today, log))
    lap("pluviômetros")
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
    lap("qc")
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


def refresh_gauges(today, log=print) -> str:
    """Baixa o mês aberto de cada pluviômetro e refaz a chuva por zona.

    Os pedidos vão em GAUGE_WORKERS threads, mas o intervalo mínimo por host do ``fetch``
    vale entre todas elas: a ANA não recebe mais de um pedido por segundo, como antes.
    """
    codes = pd.read_csv(gauges.GAUGES_CSV).codigo.astype(str).tolist()

    def one(code: str) -> bool:
        _drop_partial(ana.partial_path(code, today.year, today.month, today))
        try:
            ana.fetch_month(code, today.year, today.month, today)
            return True
        except Exception as error:  # noqa: BLE001
            log(f"pluv {code} {error!r}"[:160])
            return False

    with ThreadPoolExecutor(max_workers=GAUGE_WORKERS) as pool:
        ok = sum(pool.map(one, codes))
    try:
        gauges.build(causal=True)
    except Exception as error:  # noqa: BLE001
        return f"pluviômetros {ok}/{len(codes)} sem zona: {error!r}"[:200]
    return f"pluviômetros {ok}/{len(codes)}"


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
