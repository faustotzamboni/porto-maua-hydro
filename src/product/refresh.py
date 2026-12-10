"""Atualiza a hora aberta das fontes que a previsão usa, com os coletores que já existem.

O mês fechado não é baixado de novo. O mês aberto é sempre pedido de novo (``force``),
e o arquivo anterior só é substituído quando a resposta chega inteira. Na execução
48444643542 (10/12/2026 01:00 UTC) o passo passou de 25 min e foi cancelado; o normal
é cerca de 7 min (execução 48326314698, 6 min 43 s). Cada fonte tem um teto, e a rede
toda tem 12 min. O que estoura é pulado: a emissão segue com a reserva treinada sem
essa fonte. Porto Mauá não tem reserva; se a régua não responde, fica a leitura que
já está no disco.

Teto de cada fonte, em segundos, a partir da rodada boa 48326314698 (ANA+ONS 7 s,
pluviômetros 324 s, QC 15 s), da atualização local do ECMWF (14 s, STATUS 08/12) e
da latência da ANA de 3 a 18 s por pedido (09/12):

- estação da ANA: 45
- ONS: 60
- ECMWF: 90
- GFS: 90
- umidade ERA5-Land: 240 (o handshake TLS passou de 40 s em 10/12/2026 15:00 UTC)
- pluviômetros: 480 (8 min; a rodada boa usou 324 s)
- QC, local: 60, fora do orçamento de rede
- rede, no total: 720 (12 min)
"""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone

import pandas as pd

from src.backtest import data
from src.features import rain, table
from src.ingest import ana, ons, openmeteo
from src.ingest.http import FetchError, fetch
from src.qc import causal, gauges, process

# (grupo, fonte). A ordem é a da coleta. "pm" não entra na reserva.
ORDER = (
    ("ana", "pm"),
    ("ana", "au"),
    ("ana", "ita"),
    ("ana", "irai"),
    ("ana", "chapeco"),
    ("ons", "ons"),
    ("ecmwf", "ecmwf"),
    ("gfs", "gfs"),
    ("solo", "solo"),
    ("pluviometros", "pluviometros"),
    ("qc", "qc"),
)
RESERVE_SOURCES = frozenset({"au", "ita", "irai", "chapeco", "ons", "ecmwf", "pluviometros"})
LIMIT_S = {
    "ana": 45.0, "ons": 60.0, "ecmwf": 90.0, "gfs": 90.0, "solo": 240.0,
    "pluviometros": 8 * 60.0, "qc": 60.0,
    # O handshake TLS da API de arquivo passou de 40 s em 10/12/2026 15:00 UTC.
    # 4 min cabem 8 lotes com uma repetição, e a rede toda continua em 12 min.
}
NETWORK_BUDGET_S = 12 * 60.0
GAUGE_WORKERS = 6
_HTTP_CAP_S = 20.0


def call_within(fn, seconds: float):
    """Roda ``fn`` numa thread daemon. Se passar de ``seconds``, desiste e segue.

    A thread pode terminar depois e gravar o arquivo; a emissão que estourou o
    tempo não espera por ela. No encerramento do processo a thread daemon morre.
    """
    if seconds <= 0:
        raise TimeoutError("sem orçamento")
    box: dict = {}

    def run() -> None:
        try:
            box["value"] = fn()
        except Exception as exc:  # noqa: BLE001 - o chamador decide se é falha ou tempo
            box["error"] = exc

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(seconds)
    if thread.is_alive():
        raise TimeoutError(f"passou de {seconds:.0f} s")
    if "error" in box:
        raise box["error"]
    return box.get("value")


def run_with_budget(invoke, *, total_s: float = NETWORK_BUDGET_S, limits: dict | None = None,
                    clock=time.monotonic, order=ORDER, log=lambda _message: None):
    """Chama cada fonte com o menor entre o teto dela e o que resta do orçamento de rede.

    ``TimeoutError`` pula a fonte. As que têm reserva entram em ``skipped``. Uma falha
    rápida (HTTP, parse) não pula: vale o arquivo que já está no disco, e a idade
    máxima das features decide se a leitura ainda serve. O QC é local e sempre roda,
    com o teto próprio, mesmo sem orçamento de rede.
    """
    limits = LIMIT_S if limits is None else limits
    start = clock()
    notes: list[str] = []
    skipped: set[str] = set()
    for group, source in order:
        if group == "qc":
            seconds = float(limits["qc"])
        else:
            seconds = min(float(limits[group]), total_s - (clock() - start))
        if group != "qc" and seconds <= 0:
            notes.append(f"pulada {source}: sem orçamento")
            log(notes[-1])
            if source in RESERVE_SOURCES:
                skipped.add(source)
            continue
        log(f"fonte {source}: até {seconds:.0f} s")
        try:
            notes.append(str(invoke(group, source, seconds)))
        except TimeoutError as exc:
            if source == "pm":
                notes.append(
                    f"pulada pm: {exc}. A leitura que já está no disco continua; não há reserva sem Porto Mauá."
                )
            else:
                notes.append(f"pulada {source}: {exc}")
            log(notes[-1])
            if source in RESERVE_SOURCES:
                skipped.add(source)
            continue
        except Exception as exc:  # noqa: BLE001
            notes.append(f"{source} erro: {exc!r}"[:200])
            log(notes[-1])
            continue
        log(notes[-1])
    return notes, frozenset(skipped)


def refresh(log=print) -> tuple[list[str], frozenset[str]]:
    today = datetime.now(timezone.utc).date()

    def invoke(group: str, source: str, seconds: float) -> str:
        if group == "ana":
            code = table.STATIONS[source]
            _path, how = call_within(
                lambda: ana.fetch_month(
                    code, today.year, today.month, today, force=True, timeout=min(_HTTP_CAP_S, seconds), retries=0,
                ),
                seconds,
            )
            return f"ana {code} {how}"
        if group == "ons":
            _path, how = call_within(
                lambda: ons.fetch_month(
                    today.year, today.month, today, force=True, timeout=min(45.0, seconds), retries=0,
                ),
                seconds,
            )
            return f"ons {how}"
        if group == "ecmwf":
            # Folga de 5 s para o aviso interno de tempo chegar antes do corte da thread.
            return call_within(lambda: update_recent_ecmwf(seconds=seconds, log=log), seconds + 5)
        if group == "gfs":
            return call_within(lambda: update_recent_gfs(seconds=seconds, log=log), seconds + 5)
        if group == "solo":
            return call_within(lambda: update_recent_soil(seconds=seconds, log=log), seconds + 5)
        if group == "pluviometros":
            return refresh_gauges(today, seconds, log)
        if group == "qc":
            call_within(_qc, seconds)
            data.ana_observed.cache_clear()
            data.ons_observed.cache_clear()
            return "qc ok"
        raise ValueError(group)

    notes, skipped = run_with_budget(invoke, log=log)
    if skipped:
        log("reservas nesta emissão: " + ", ".join(sorted(skipped)))
    return notes, skipped


def _qc() -> None:
    for name in ("pm", "au", "ita", "irai", "chapeco"):
        code = table.STATIONS[name]
        process.process_ana(code)
        causal.process_ana(code)
    raw = ons.load_all()
    for reservoir in table.PLANTS.values():
        out, _stats = process.process_ons(raw, reservoir)
        out.to_parquet(process.OUT_DIR / f"ons_{reservoir}_horario.parquet", index=False, compression="zstd")


def refresh_gauges(today, seconds: float, log=print) -> str:
    """Baixa o mês aberto de cada pluviômetro e refaz a chuva por zona.

    Os pedidos vão em GAUGE_WORKERS threads. O intervalo mínimo por host do ``fetch``
    vale entre todas elas: a ANA não recebe mais de um pedido por segundo. Se o
    grupo passa de ``seconds``, o que ainda não começou é cancelado e a fonte fica
    de fora desta emissão. Cada pedido tem no máximo 20 s.
    """
    if seconds <= 0:
        raise TimeoutError("sem orçamento")
    codes = pd.read_csv(gauges.GAUGES_CSV).codigo.astype(str).tolist()
    deadline = time.monotonic() + seconds

    def one(code: str) -> bool:
        remain = deadline - time.monotonic()
        if remain <= 1:
            return False
        try:
            ana.fetch_month(
                code, today.year, today.month, today, force=True, timeout=min(_HTTP_CAP_S, remain), retries=0,
            )
            return True
        except Exception as error:  # noqa: BLE001
            log(f"pluv {code} {error!r}"[:160])
            return False

    pool = ThreadPoolExecutor(max_workers=GAUGE_WORKERS)
    futures = [pool.submit(one, code) for code in codes]
    ok = 0
    timed_out = False
    try:
        for fut in as_completed(futures, timeout=seconds):
            if fut.result():
                ok += 1
    except TimeoutError:
        timed_out = True
        for fut in futures:
            fut.cancel()
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    if timed_out:
        raise TimeoutError(f"passou de {seconds:.0f} s ({ok}/{len(codes)})")
    try:
        gauges.build(causal=True)
    except Exception as error:  # noqa: BLE001
        return f"pluviômetros {ok}/{len(codes)} sem zona: {error!r}"[:200]
    return f"pluviômetros {ok}/{len(codes)}"


def update_recent_zones(product_name: str, columns: tuple[str, ...], *, days: int, end_offset_days: int,
                        seconds: float | None, log=print, timeout_cap: float = 40.0) -> str:
    """Acrescenta os últimos dias de um produto Open-Meteo no cache por zona.

    Se um lote falha depressa, o cache antigo fica. Se ``seconds`` acaba, levanta
    ``TimeoutError``. O ano inteiro do Previous Runs não voltou em 20 min em 08/12/2026.
    """
    product = openmeteo.PRODUCTS[product_name]
    today = datetime.now(timezone.utc).date()
    end = today + timedelta(days=end_offset_days)
    start = today - timedelta(days=days)
    deadline = None if seconds is None else time.monotonic() + seconds
    grid = pd.read_csv(openmeteo.GRID_CSV)
    weights = rain.point_weights()
    frames = []
    for offset in range(0, len(grid), openmeteo.BATCH):
        remain = None if deadline is None else deadline - time.monotonic()
        if remain is not None and remain <= 1:
            raise TimeoutError(f"passou de {seconds:.0f} s")
        points = grid.iloc[offset : offset + openmeteo.BATCH]
        url = openmeteo.request_url(product, points, start, end)
        timeout = 45.0 if remain is None else min(timeout_cap, remain)
        try:
            payload = fetch(url, timeout=timeout, retries=0)
        except (FetchError, TimeoutError, OSError) as error:
            # A causa fica no fim da mensagem; a URL, no começo. Um lote que falha
            # uma vez é pedido de novo enquanto ainda há tempo (o ERA5-Land falhou
            # no lote 20 em 10/12/2026 14:00 UTC e a sombra ficou sem número).
            log(f"{product_name} lote {offset} não veio: {repr(error)[-160:]}")
            remain = None if deadline is None else deadline - time.monotonic()
            if remain is not None and remain < 15:
                if remain <= 1:
                    raise TimeoutError(f"passou de {seconds:.0f} s") from error
                return f"{product_name} sem atualização"
            try:
                payload = fetch(url, timeout=timeout_cap if remain is None else min(timeout_cap, remain), retries=0)
            except (FetchError, TimeoutError, OSError) as again:
                log(f"{product_name} lote {offset} de novo: {repr(again)[-160:]}")
                return f"{product_name} sem atualização"
        frames.append(openmeteo.parse(payload, points))
    long = pd.concat(frames, ignore_index=True)
    for col in columns:
        if col not in long.columns:
            continue
        fresh = rain.zone_means(long[["point_id", "time", col]], col, weights).sort_index()
        path = rain.CACHE_DIR / f"chuva_zona_{product.name}_{col}.parquet"
        if path.exists():
            old = pd.read_parquet(path)
            old = old[old.index < fresh.index.min()]
            fresh = pd.concat([old, fresh.astype("float32")])
        path.parent.mkdir(parents=True, exist_ok=True)
        fresh.to_parquet(path, compression="zstd")
    window = f"{start.isoformat()}..{end.isoformat()}"
    rain.mark_updated(product.name, window)
    return f"{product_name} {window}"


def update_recent_ecmwf(days: int = 8, log=print, seconds: float | None = None) -> str:
    """Últimos dias da chuva prevista ECMWF. Oito dias cobrem o previous_day5 e as 72 h à frente."""
    return update_recent_zones(
        "prev_ecmwf_ifs025", rain.PREV_COLUMNS, days=days, end_offset_days=5, seconds=seconds, log=log,
    )


def update_recent_gfs(days: int = 8, log=print, seconds: float | None = None) -> str:
    """Igual ao ECMWF, para o GFS que também entra na sombra."""
    return update_recent_zones(
        "prev_gfs_seamless", rain.PREV_COLUMNS, days=days, end_offset_days=5, seconds=seconds, log=log,
    )


def update_recent_soil(days: int = 10, log=print, seconds: float | None = None) -> str:
    """Umidade ERA5-Land recente. A fonte atrasa cerca de 6 dias; 10 dias cobrem o cache velho.

    O pedido espera até 70 s. Em 10/12/2026 15:00 UTC o handshake TLS da API de arquivo
    estourou os 40 s e a sombra ficou sem número.
    """
    return update_recent_zones(
        "era5_land", ("soil_moisture_0_to_7cm", "soil_moisture_7_to_28cm"),
        days=days, end_offset_days=0, seconds=seconds, log=log, timeout_cap=70.0,
    )
