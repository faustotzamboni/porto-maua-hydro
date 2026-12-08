"""Arquivamento ao vivo das previsões de chuva por ensemble (Fase 1, tarefa 6).

Roda de 3 em 3 h (``.github/workflows/archive_live.yml``). Para cada modelo,
lê no ``meta.json`` do Open-Meteo a hora de inicialização da última rodada e só
baixa se essa rodada ainda não estiver no arquivo. Grava no passo nativo do modelo
(3 h), sem interpolação, para os pontos de ``data/processed/basins/grid_points.csv``.

Depois, procura as rodadas que faltam desde a primeira arquivada. As dos últimos
``RECOVER_DAYS`` dias são pedidas com ``run=``; o que a fonte não devolver vai ao
log como ``perdida``, uma vez só. Em 07/12/2026 a API de ensemble recusava ``run=``
para qualquer rodada (HTTP 400 "model run is not available"), então rodada não
arquivada enquanto era a mais recente está perdida de vez.

O índice do que já foi arquivado é o próprio log (linhas ``gravado`` e
``recuperado``) mais os arquivos presentes, para que a Action precise baixar só o log.

Cada arquivo parquet é a resposta da API reorganizada em formato longo, com os
valores intactos (inclusive os negativos que o ECMWF às vezes devolve).
``member`` 0 é o controle. ``valid_time`` e ``init_time`` estão em UTC.

Também registra, a cada execução, a última hora observada na ANA e no ONS, para
medir o atraso real de publicação de cada fonte (exigido na Fase 2).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from src.ingest.http import FetchError, fetch

ROOT = Path(__file__).resolve().parents[2]
GRID_CSV = ROOT / "data" / "processed" / "basins" / "grid_points.csv"
ENSEMBLE_URL = "https://ensemble-api.open-meteo.com/v1/ensemble"
META_URL = "https://ensemble-api.open-meteo.com/data/{name}/static/meta.json"
# modelo na API -> nome do meta.json
MODELS = {"ecmwf_ifs025": "ecmwf_ifs025_ensemble", "ncep_gefs025": "ncep_gefs025"}
FORECAST_DAYS = 7
RUN_STEP = timedelta(hours=6)
RECOVER_DAYS = 2
LOSS_ALERT = 0.30
ANA_URL = "https://www.ana.gov.br/telemetria1ws/ServiceANA.asmx/DadosHidrometeorologicos"
# A rota legada chegou a levar ~100 s por consulta em 06/12/2026; poucas estações e sem nova tentativa, para caber nos minutos da Action.
ANA_STATIONS = ("74720000", "74500000", "74329000")
ANA_TIMEOUT_S = 60
ONS_URL = "https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/dados_hidrologicos_ho/DADOS_HIDROLOGICOS_HO_{y}_{m:02d}.csv"
LOG_FIELDS = ["fetched_at_utc", "source", "item", "reference_time", "available_at_utc", "status", "rows", "bytes", "detail"]


def _utc(ts: float) -> datetime:
    return datetime.fromtimestamp(ts, tz=timezone.utc)


def _iso(dt: datetime | None) -> str:
    return "" if dt is None else dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def read_meta(name: str) -> dict:
    return json.loads(fetch(META_URL.format(name=name), timeout=60))


def ensemble_url(model: str, grid: pd.DataFrame, run: datetime | None = None) -> str:
    query = {
        "latitude": ",".join(f"{v:g}" for v in grid.lat),
        "longitude": ",".join(f"{v:g}" for v in grid.lon),
        "hourly": "precipitation",
        "models": model,
        "forecast_days": FORECAST_DAYS,
        # A série começa às 00 UTC do dia corrente; sem o dia anterior, a rodada das 12 UTC perde as primeiras horas.
        "past_days": 1,
        "timezone": "GMT",
        "temporal_resolution": "hourly_3",
    }
    if run is not None:
        query["run"] = f"{run:%Y-%m-%dT%H:%M}"
    return ENSEMBLE_URL + "?" + urlencode(query, safe=",:")


def parse_ensemble(payload: bytes, grid: pd.DataFrame) -> pd.DataFrame:
    data = json.loads(payload)
    if isinstance(data, dict):
        data = [data]
    if len(data) != len(grid):
        raise ValueError(f"API devolveu {len(data)} locais para {len(grid)} pontos pedidos")
    frames = []
    for point, loc in zip(grid.itertuples(index=False), data):
        hourly = loc["hourly"]
        times = pd.to_datetime(hourly["time"]).tz_localize("UTC")
        for key, values in hourly.items():
            if key == "time":
                continue
            member = 0 if key == "precipitation" else int(key.rsplit("member", 1)[1])
            frames.append(
                pd.DataFrame(
                    {
                        "point_id": point.point_id,
                        "lat_grid": float(loc["latitude"]),
                        "lon_grid": float(loc["longitude"]),
                        "valid_time": times,
                        "member": member,
                        "precipitation_mm": pd.array(values, dtype="Float32"),
                    }
                )
            )
    out = pd.concat(frames, ignore_index=True)
    out["point_id"] = out["point_id"].astype("category")
    out["member"] = out["member"].astype("int16")
    return out


def archive_path(out_dir: Path, model: str, init: datetime) -> Path:
    return out_dir / "ensemble" / model / f"{init:%Y}" / f"{init:%m}" / f"{model}_{init:%Y%m%dT%H}Z.parquet"


def write_parquet(df: pd.DataFrame, path: Path, metadata: dict) -> None:
    table = pa.Table.from_pandas(df, preserve_index=False)
    table = table.replace_schema_metadata({**(table.schema.metadata or {}), b"archive": json.dumps(metadata).encode()})
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".parquet.part")
    pq.write_table(table, tmp, compression="zstd")
    tmp.replace(path)


def read_log(out_dir: Path) -> list[dict]:
    rows: list[dict] = []
    for path in sorted((out_dir / "log").glob("archive_log_*.csv")):
        with path.open(newline="", encoding="utf-8") as handle:
            rows += list(csv.DictReader(handle))
    return rows


def _parse_iso(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def logged_inits(log: list[dict], model: str, statuses: tuple[str, ...]) -> set[datetime]:
    source = f"open-meteo:{model}"
    return {_parse_iso(r["reference_time"]) for r in log if r["source"] == source and r["status"] in statuses and r["reference_time"]}


def archived_inits(out_dir: Path, model: str, log: list[dict] | None = None) -> set[datetime]:
    log = read_log(out_dir) if log is None else log
    found = logged_inits(log, model, ("gravado", "recuperado"))
    for path in (out_dir / "ensemble" / model).glob("*/*/*.parquet"):
        found.add(datetime.strptime(path.stem.rsplit("_", 1)[1], "%Y%m%dT%HZ").replace(tzinfo=timezone.utc))
    return found


def archive_model(model: str, meta_name: str, grid: pd.DataFrame, out_dir: Path, now: datetime) -> dict:
    meta = read_meta(meta_name)
    init = _utc(meta["last_run_initialisation_time"])
    available = _utc(meta["last_run_availability_time"])
    path = archive_path(out_dir, model, init)
    row = {"source": f"open-meteo:{model}", "item": "ensemble", "reference_time": _iso(init), "available_at_utc": _iso(available)}
    if path.exists() or init in archived_inits(out_dir, model):
        return {**row, "status": "ja_arquivado", "rows": 0, "bytes": 0, "detail": path.name}
    url = ensemble_url(model, grid)
    for _ in range(2):
        payload = fetch(url, timeout=300)
        after = read_meta(meta_name)
        if after["last_run_initialisation_time"] == meta["last_run_initialisation_time"]:
            break
        meta = after
        init = _utc(meta["last_run_initialisation_time"])
        available = _utc(meta["last_run_availability_time"])
        path = archive_path(out_dir, model, init)
        row.update(reference_time=_iso(init), available_at_utc=_iso(available))
    df = parse_ensemble(payload, grid)
    write_parquet(
        df,
        path,
        {
            "model": model,
            "init_time_utc": _iso(init),
            "available_at_utc": _iso(available),
            "fetched_at_utc": _iso(now),
            "url": url,
            "sha256_response": hashlib.sha256(payload).hexdigest(),
            "temporal_resolution_seconds": meta.get("temporal_resolution_seconds"),
        },
    )
    return {**row, "status": "gravado", "rows": len(df), "bytes": path.stat().st_size, "detail": path.name}


def missing_inits(out_dir: Path, model: str, current: datetime) -> list[datetime]:
    """Rodadas entre a primeira arquivada e ``current`` que não estão no arquivo nem já foram dadas como perdidas."""
    log = read_log(out_dir)
    done = archived_inits(out_dir, model, log)
    if not done:
        return []
    known = done | logged_inits(log, model, ("perdida",))
    out, init = [], min(done)
    while init < current:
        if init not in known:
            out.append(init)
        init += RUN_STEP
    return out


def recover_missed(model: str, grid: pd.DataFrame, out_dir: Path, now: datetime, current: datetime) -> list[dict]:
    rows = []
    for init in missing_inits(out_dir, model, current):
        row = {"source": f"open-meteo:{model}", "item": "rodada_anterior", "reference_time": _iso(init), "available_at_utc": "", "rows": 0, "bytes": 0}
        if now - init > timedelta(days=RECOVER_DAYS):
            rows.append({**row, "status": "perdida", "detail": f"mais de {RECOVER_DAYS} dias; não arquivada enquanto era a mais recente"})
            continue
        url = ensemble_url(model, grid, run=init)
        try:
            payload = fetch(url, timeout=300, retries=1)
            df = parse_ensemble(payload, grid)
        except FetchError as error:
            refused = "HTTP 400" in str(error) or "HTTP 404" in str(error)
            rows.append({**row, "status": "perdida" if refused else "erro", "detail": ("fonte recusou run=: " if refused else "") + repr(error)[:200]})
            continue
        except (ValueError, KeyError) as error:
            rows.append({**row, "status": "erro", "detail": repr(error)[:300]})
            continue
        path = archive_path(out_dir, model, init)
        write_parquet(df, path, {"model": model, "init_time_utc": _iso(init), "fetched_at_utc": _iso(now), "url": url,
                                 "sha256_response": hashlib.sha256(payload).hexdigest(), "recovered_with_run_param": True})
        rows.append({**row, "status": "recuperado", "rows": len(df), "bytes": path.stat().st_size, "detail": path.name})
    return rows


def ensemble_job(model: str, meta_name: str, grid: pd.DataFrame, out_dir: Path, now: datetime) -> list[dict]:
    row = archive_model(model, meta_name, grid, out_dir, now)
    return [row, *recover_missed(model, grid, out_dir, now, _parse_iso(row["reference_time"]))]


def ana_last_observation(code: str, now: datetime) -> dict:
    local_today = (now - timedelta(hours=3)).date()
    query = {"codEstacao": code, "dataInicio": (local_today - timedelta(days=1)).strftime("%d/%m/%Y"), "dataFim": local_today.strftime("%d/%m/%Y")}
    payload = fetch(ANA_URL + "?" + urlencode(query), timeout=ANA_TIMEOUT_S, retries=0)
    text = payload.decode("utf-8", "replace")
    stamps = [chunk.split("</DataHora>", 1)[0].strip() for chunk in text.split("<DataHora>")[1:]]
    last = max(stamps) if stamps else ""
    return {"source": "ana:legado", "item": code, "reference_time": last, "available_at_utc": "",
            "status": "ok" if last else "vazio", "rows": len(stamps), "bytes": len(payload),
            "detail": "reference_time como a fonte devolve, sem fuso"}


def ons_last_observation(now: datetime) -> dict:
    payload = fetch(ONS_URL.format(y=now.year, m=now.month), timeout=300, retries=1)
    last = ""
    for line in payload.decode("utf-8-sig", "replace").splitlines()[1:]:
        parts = line.split(";")
        if len(parts) > 7 and parts[4].strip() == "RIUHFC" and parts[7] > last:
            last = parts[7]
    return {"source": "ons:dados_hidrologicos_ho", "item": "RIUHFC", "reference_time": last, "available_at_utc": "",
            "status": "ok" if last else "vazio", "rows": 0, "bytes": len(payload),
            "detail": "reference_time como a fonte devolve, sem fuso"}


def append_log(out_dir: Path, rows: list[dict], now: datetime) -> Path:
    path = out_dir / "log" / f"archive_log_{now:%Y}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=LOG_FIELDS)
        if new:
            writer.writeheader()
        for row in rows:
            writer.writerow({"fetched_at_utc": _iso(now), **row})
    return path


def run(out_dir: Path, now: datetime | None = None, with_latency: bool = True) -> list[dict]:
    now = now or datetime.now(timezone.utc).replace(microsecond=0)
    grid = pd.read_csv(GRID_CSV)
    rows: list[dict] = []
    jobs = [(f"open-meteo:{m}", lambda m=m, n=n: ensemble_job(m, n, grid, out_dir, now)) for m, n in MODELS.items()]
    if with_latency:
        jobs += [(f"ana:{c}", lambda c=c: ana_last_observation(c, now)) for c in ANA_STATIONS]
        jobs.append(("ons", lambda: ons_last_observation(now)))
    for name, job in jobs:
        try:
            result = job()
            rows += result if isinstance(result, list) else [result]
        except (FetchError, ValueError, KeyError, OSError) as error:
            rows.append({"source": name, "item": "", "reference_time": "", "available_at_utc": "", "status": "erro",
                         "rows": 0, "bytes": 0, "detail": repr(error)[:300]})
    append_log(out_dir, rows, now)
    return rows


def loss_by_month(log: list[dict]) -> pd.DataFrame:
    """Rodadas arquivadas e perdidas por modelo e mês de inicialização (decisão de 08/12/2026: acima de LOSS_ALERT, disparador externo)."""
    out = []
    for model in MODELS:
        kept, lost = logged_inits(log, model, ("gravado", "recuperado")), logged_inits(log, model, ("perdida",))
        lost -= kept
        for month in sorted({f"{d:%Y-%m}" for d in kept | lost}):
            k = sum(f"{d:%Y-%m}" == month for d in kept)
            n = sum(f"{d:%Y-%m}" == month for d in lost)
            out.append({"modelo": model, "mês": month, "arquivadas": k, "perdidas": n, "fração perdida": n / (k + n)})
    return pd.DataFrame(out, columns=["modelo", "mês", "arquivadas", "perdidas", "fração perdida"])


def read_log_git(ref: str = "origin/archive") -> list[dict]:
    import subprocess

    listing = subprocess.run(["git", "ls-tree", "-r", "--name-only", ref, "data/archive/log"], capture_output=True, text=True, cwd=ROOT, check=True).stdout
    rows: list[dict] = []
    for path in sorted(p for p in listing.splitlines() if p.endswith(".csv")):
        text = subprocess.run(["git", "show", f"{ref}:{path}"], capture_output=True, text=True, encoding="utf-8", cwd=ROOT, check=True).stdout
        rows += list(csv.DictReader(text.splitlines()))
    return rows


def print_losses(log: list[dict]) -> None:
    table = loss_by_month(log)
    for r in table.to_dict("records"):
        share = r["fração perdida"]
        line = f"{r['modelo']:<14} {r['mês']}  arquivadas {r['arquivadas']:3d}  perdidas {r['perdidas']:3d}  ({share:.0%})"
        print(f"::warning::{line}, acima de {LOSS_ALERT:.0%}" if share > LOSS_ALERT else line)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "archive")
    parser.add_argument("--no-latency", action="store_true")
    parser.add_argument("--perdas", action="store_true", help="só mostra as rodadas perdidas por mês, lendo o log do branch archive")
    args = parser.parse_args()
    if args.perdas:
        import subprocess

        subprocess.run(["git", "fetch", "--quiet", "origin", "archive"], cwd=ROOT)
        print_losses(read_log_git())
        return 0
    rows = run(args.out, with_latency=not args.no_latency)
    for row in rows:
        print(f"{row['status']:>12}  {row['source']:<28} {row['item']:<9} {row['reference_time']:<22} {row['detail']}")
    print_losses(read_log(args.out))
    ensemble_failed = [r for r in rows if r["source"].startswith("open-meteo") and r["item"] != "rodada_anterior" and r["status"] == "erro"]
    return 1 if len(ensemble_failed) == len(MODELS) else 0


if __name__ == "__main__":
    raise SystemExit(main())
