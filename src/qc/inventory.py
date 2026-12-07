"""Fase 1, tarefa 5: relatório de inventário em ``reports/inventario_dados.md``.

Lê só ``data/raw/`` (para contar o que a fonte devolveu) e ``data/processed/series/``.
Rodar depois de ``python -m src.qc.process``.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from src.ingest import ana, openmeteo
from src.qc import events as ev
from src.report import md_table

ROOT = Path(__file__).resolve().parents[2]
SERIES_DIR = ROOT / "data" / "processed" / "series"
REPORT = ROOT / "reports" / "inventario_dados.md"
EVENTS_CSV = ROOT / "data" / "processed" / "eventos_porto_maua.csv"

ANA_SERIES = {code: name for code, (name, _) in ana.STATIONS.items()}
ONS_SERIES = {"RIUHFC": "Foz do Chapecó", "RIITÁ": "Itá", "RIUHMA": "Machadinho", "RIUHBG": "Barra Grande", "RIUHCN": "Campos Novos",
              "RIUQQX": "Quebra Queixo", "PFPFUN": "Passo Fundo", "RIUHMO": "Monjolinho", "RIUHSR": "São Roque", "RIGAR": "Garibaldi"}


def _series_row(label: str, df: pd.DataFrame, column: str, raw_records: int, note: str = "") -> dict:
    valid = df[df[column].notna()]
    if valid.empty:
        return {"série": label, "início (UTC)": "", "fim (UTC)": "", "registros brutos": raw_records, "horas válidas": 0,
                "lacuna %": 100.0, "nota": note}
    first, last = valid.time_utc.min(), valid.time_utc.max()
    span = df[(df.time_utc >= first) & (df.time_utc <= last)]
    return {
        "série": label,
        "início (UTC)": f"{first:%Y-%m-%d}",
        "fim (UTC)": f"{last:%Y-%m-%d %H:%M}",
        "registros brutos": raw_records,
        "horas válidas": int(span[column].notna().sum()),
        "lacuna %": round(100 * span[column].isna().mean(), 1),
        "nota": note,
    }


def _yearly(df: pd.DataFrame, column: str) -> pd.Series:
    years = df.time_utc.dt.year
    return (100 * df[column].notna().groupby(years).sum() / df.groupby(years).size()).round(0)


def series_tables() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    rows, yearly = [], {}
    qc = pd.read_csv(SERIES_DIR / "resumo_qc.csv")
    steps = []
    for code, name in ANA_SERIES.items():
        path = SERIES_DIR / f"ana_{code}_horario.parquet"
        if not path.exists():
            continue
        df = pd.read_parquet(path)
        native = pd.read_parquet(SERIES_DIR / f"ana_{code}_nativo.parquet", columns=["time_utc", "nivel_cm"])
        n_raw = len(native)
        stage = native.dropna(subset=["nivel_cm"])
        step = stage.time_utc.diff().dt.total_seconds().div(60).median()
        steps.append({"série": f"ANA {code} {name} (cota)", "passo mediano (min)": step})
        rows.append(_series_row(f"ANA {code} {name} (cota)", df, "nivel_cm", n_raw))
        yearly[f"ANA {code} {name}"] = _yearly(df, "nivel_cm")
    for rid, name in ONS_SERIES.items():
        path = SERIES_DIR / f"ons_{rid}_horario.parquet"
        if not path.exists():
            continue
        df = pd.read_parquet(path)
        n_raw = int(qc.loc[qc.serie == f"ons_{rid}", "registros"].iloc[0])
        steps.append({"série": f"ONS {rid} {name} (defluência)", "passo mediano (min)": 60.0})
        rows.append(_series_row(f"ONS {rid} {name} (defluência)", df, "defluente_m3s", n_raw))
        yearly[f"ONS {rid} {name}"] = _yearly(df, "defluente_m3s")
    table = pd.DataFrame(rows).merge(pd.DataFrame(steps), on="série", how="left")
    cover = pd.DataFrame(yearly).T.fillna(0).astype(int)
    cover.columns = [str(c) for c in cover.columns]
    cover = cover.reset_index().rename(columns={"index": "série"})
    return table, cover, qc


def meteo_table() -> pd.DataFrame:
    rows = []
    grid = pd.read_csv(openmeteo.GRID_CSV)
    for product, column in (("era5", "precipitation"), ("era5_land", "soil_moisture_0_to_7cm"), ("era5_land", "soil_moisture_7_to_28cm"),
                            ("prev_ecmwf_ifs025", "precipitation_previous_day1"), ("prev_gfs_seamless", "precipitation_previous_day1")):
        files = sorted((openmeteo.RAW_DIR / product).glob(f"{product}_*.parquet"))
        if not files:
            rows.append({"produto": product, "variável": column, "pontos": 0, "início (UTC)": "", "fim (UTC)": "", "valores não nulos %": "",
                         "arquivos": 0})
            continue
        df = openmeteo.load(product)
        if column not in df.columns:
            continue
        values = pd.to_numeric(df[column], errors="coerce")
        ok = df.loc[values.notna(), "time"]
        rows.append({
            "produto": product,
            "variável": column,
            "pontos": f"{df.point_id.nunique()}/{len(grid)}",
            "início (UTC)": f"{ok.min():%Y-%m-%d}" if len(ok) else "",
            "fim (UTC)": f"{ok.max():%Y-%m-%d %H:%M}" if len(ok) else "",
            "valores não nulos %": round(100 * values.notna().mean(), 1),
            "arquivos": len(files),
        })
    return pd.DataFrame(rows)


def gauges_table() -> pd.DataFrame:
    path = ROOT / "data" / "processed" / "basins" / "ana_pluviometros.csv"
    if not path.exists():
        return pd.DataFrame()
    gauges = pd.read_csv(path, dtype={"codigo": str})
    rows = []
    for g in gauges.itertuples():
        folder = ana.RAW_DIR / g.codigo
        if not folder.exists():
            continue
        df = ana.load_station(g.codigo)
        rain = df.chuva.notna()
        stamps = pd.to_datetime(df.data_hora[rain]) if rain.any() else pd.Series(dtype="datetime64[ns]")
        rows.append({"zona": g.zona, "codigo": g.codigo, "registros com chuva": int(rain.sum()),
                     "primeiro": f"{stamps.min():%Y-%m}" if len(stamps) else "", "último": f"{stamps.max():%Y-%m}" if len(stamps) else ""})
    return pd.DataFrame(rows)


def ensemble_table() -> pd.DataFrame:
    import subprocess

    subprocess.run(["git", "fetch", "--quiet", "origin", "archive"], capture_output=True, cwd=ROOT)
    try:
        listing = subprocess.run(["git", "ls-tree", "-r", "-l", "origin/archive"], capture_output=True, text=True, cwd=ROOT, check=True).stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        return pd.DataFrame()
    rows, logs = [], []
    for line in listing.splitlines():
        meta, path = line.split("\t", 1)
        if path.startswith("data/archive/log/archive_log_"):
            logs.append(path)
        if path.endswith(".parquet"):
            model = path.split("/")[3]
            rows.append({"modelo": model, "arquivo": path.rsplit("/", 1)[1], "bytes": int(meta.split()[3])})
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    out = df.groupby("modelo").agg(rodadas=("arquivo", "count"), primeira=("arquivo", "min"), última=("arquivo", "max"),
                                   MB=("bytes", lambda b: round(b.sum() / 1e6, 2))).reset_index()
    lost: dict[str, list[str]] = {}
    for log_path in logs:
        text = subprocess.run(["git", "show", f"origin/archive:{log_path}"], capture_output=True, text=True, cwd=ROOT).stdout
        for r in csv.DictReader(io.StringIO(text)):
            if r["status"] == "perdida":
                lost.setdefault(r["source"].split(":", 1)[1], []).append(r["reference_time"][:13].replace("T", " ") + "Z")
    out["perdidas"] = out["modelo"].map(lambda m: ", ".join(sorted(lost.get(m, []))) or "nenhuma")
    return out


def plan_table(meteo: pd.DataFrame, gauges: pd.DataFrame, ens: pd.DataFrame) -> pd.DataFrame:
    """Cada linha da tabela de fontes da Fase 1 no PLANO_MESTRE e o que aconteceu com ela."""
    from src.ingest import sgb

    sgb_files = sorted(sgb.RAW_DIR.glob("porto_maua_grafico_*.js"))
    limits = sgb.thresholds(sgb_files[-1].read_text(encoding="utf-8")) if sgb_files else {}
    limits_text = ", ".join(f"{k.replace('Cota de ', '')} {v:.0f} cm" for k, v in limits.items()) or "não lidos"
    prev = meteo[meteo["produto"].str.startswith("prev_")].to_dict("records") if "produto" in meteo else []
    prev_text = "; ".join(f"{r['produto']} {r['início (UTC)'][:7]}..{r['fim (UTC)'][:7]}" for r in prev if r["início (UTC)"]) or "não baixadas"
    gauges_with_rain = int((gauges["registros com chuva"] > 0).sum()) if not gauges.empty else 0
    rows = [
        ("Cota de Porto Mauá 74720000 (ANA telemetria)", "baixada", "seções 1-4; desde 2018-12-21"),
        ("Cota e vazão consistidas de Porto Mauá (HidroWeb)", "baixada (cota e vazão diárias)",
         "HidroSerieHistorica: consistido 2018-12..2023-12, bruto até 2026-06 (`src/ingest/ana_hidroserie.py`)"),
        ("Medições de descarga e curva-chave de Porto Mauá", "pendente: credencial",
         "a API de documentos do HidroWeb devolve 401 sem login; o HidroWebService exige ANA_HIDRO_ID/ANA_HIDRO_SENHA"),
        ("Alto Uruguai, Itapiranga, Iraí, Foz Jusante, Barra do Chapecó (ANA)", "baixadas", "seções 1-3"),
        ("Porto Lucena 74800000 (ANA)", "baixada", "seções 1-3"),
        ("ONS: Foz do Chapecó, Itá, Machadinho, Barra Grande, Campos Novos (e demais da bacia)", "baixadas", "2010-01..hoje, seções 1-3"),
        ("Chuva horária em grade (ERA5) e umidade do solo (ERA5-Land)", "baixadas", "seção 5; a chuva do ERA5-Land vem nula, por isso a chuva é do ERA5"),
        ("Pluviômetros telemétricos da ANA", f"{len(gauges)} plataformas sondadas, {gauges_with_rain} com chuva",
         "seção 7; na rota legada a chuva sai pelo código fluviométrico da plataforma (os códigos pluviométricos respondem "
         "'Sem dados'); só a área incremental (acima da Foz a afluência já vem do ONS), desde 2018-09"),
        ("Previsões de chuva arquivadas (Previous Runs)", "baixadas", prev_text + ". A Historical Forecast API não foi baixada: costura só os primeiros prazos de cada rodada"),
        ("Previsões ao vivo do ensemble (tarefa 6)", f"arquivando: {int(ens.rodadas.sum()) if not ens.empty else 0} rodadas",
         "seção 6; workflow `archive_live.yml` de 3 em 3 h, branch `archive`; rodadas perdidas na coluna `perdidas`"),
        ("Cotas de alerta do SGB e previsões oficiais", f"cotas lidas: {limits_text}",
         "gráfico do SACE (`python -m src.ingest.sgb`); o SGB não publica previsão numérica para Porto Mauá no painel público"),
        ("Datas reais de paralisação da balsa", "pendente: sem fonte pública estruturada", "precisa do operador, da prefeitura ou de registro próprio"),
    ]
    return pd.DataFrame(rows, columns=["série do plano", "situação", "detalhe"])


def _fmt_events(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in ("inicio_utc", "fim_utc", "hora_pico_utc"):
        out[col] = out[col].dt.strftime("%Y-%m-%d %H:%M")
    return out


def run() -> str:
    table, cover, qc = series_tables()
    events = {thr: ev.events_with_coverage(thr) for thr in ev.THRESHOLDS}
    pd.concat(events.values(), ignore_index=True).to_csv(EVENTS_CSV, index=False)
    daily = {thr: ev.daily_consistent_events(thr) for thr in ev.THRESHOLDS}
    meteo = meteo_table()
    gauges = gauges_table()
    ens = ensemble_table()

    summary_rows = []
    for thr in ev.THRESHOLDS:
        e = events[thr]
        d = daily[thr]
        summary_rows.append({
            "limiar (cm)": thr,
            "eventos na telemetria horária": len(e),
            "completos (PM + Itapiranga ou Alto Uruguai + Foz, >= 90%)": int(e.completo.sum()) if len(e) else 0,
            "eventos na cota diária HidroWeb": len(d),
            "maior pico horário (cm)": e.pico_cm.max() if len(e) else np.nan,
        })
    summary = pd.DataFrame(summary_rows)
    by_year = pd.concat(
        {f">= {thr} cm": events[thr].groupby(events[thr].inicio_utc.dt.year).size() for thr in ev.THRESHOLDS if len(events[thr])}, axis=1
    ).fillna(0).astype(int)
    by_year_daily = pd.concat(
        {f">= {thr} cm (diária)": daily[thr].groupby(pd.to_datetime(daily[thr].inicio).dt.year).size() for thr in ev.THRESHOLDS if len(daily[thr])},
        axis=1,
    ).fillna(0).astype(int)
    by_year = by_year.join(by_year_daily, how="outer").fillna(0).astype(int).reset_index().rename(columns={"index": "ano", "inicio_utc": "ano"})

    now = datetime.now(timezone.utc)
    gauge_summary = ""
    if not gauges.empty:
        gs = gauges.groupby("zona").agg(postos=("codigo", "count"), com_chuva=("registros com chuva", lambda x: int((x > 0).sum()))).reset_index()
        gauge_summary = md_table(gs)
    lines = [
        "# Inventário de dados (Fase 1, tarefa 5)",
        "",
        f"Gerado em {now:%Y-%m-%d %H:%M} UTC por `python -m src.qc.inventory`, depois de `python -m src.qc.process`.",
        "Todas as horas em UTC. \"Lacuna %\" = horas sem valor limpo entre o primeiro e o último valor válido da série.",
        "",
        "## 1. Séries hidrológicas (ANA telemetria e ONS)",
        "",
        md_table(table),
        "",
        "## 2. Cobertura por ano (% das horas do ano com valor limpo)",
        "",
        "Anos parciais (início e fim de cada série) aparecem com cobertura menor.",
        "",
        md_table(cover),
        "",
        "## 3. Controle de qualidade",
        "",
        "Contagens de `data/processed/series/resumo_qc.csv`. `fora_faixa`, `pico_isolado`, `oscilacao` (sensor subindo e descendo",
        "mais de 30 cm em minutos) e `travado_registros` (mesmo valor por mais de 72 h) saem da série limpa;",
        "`parado` (mesmo valor por mais de 12 h) e `degrau` só são marcados. `interp` = horas preenchidas em lacunas de até 2 h fora de subida.",
        "`horas_corrigidas` = horas de Porto Mauá corrigidas pela deriva do sensor contra a cota diária consistida do HidroWeb",
        "(`src/qc/datum.py`; coluna `correcao_cm`, valor original em `nivel_cm_sem_correcao`).",
        "",
        md_table(qc),
        "",
        "## 4. Eventos em Porto Mauá",
        "",
        f"Evento = horas com cota limpa >= limiar; trechos separados por até {ev.MERGE_GAP_H} h viram um evento. Completude medida na janela",
        f"[início - {ev.PRE_WINDOW_H} h, fim]. A cota diária do HidroWeb (consistida até 2023-12) serve de conferência dos anos com lacuna na telemetria.",
        "",
        md_table(summary),
        "",
        "### Eventos por ano",
        "",
        md_table(by_year),
        "",
    ]
    for thr in ev.THRESHOLDS:
        if len(events[thr]):
            lines += [f"### Eventos >= {thr} cm (telemetria horária)", "", md_table(_fmt_events(events[thr]).drop(columns=["limiar_cm"])), ""]
    lines += [
        "## 5. Chuva e umidade do solo (Open-Meteo, grade de 77 pontos)",
        "",
        md_table(meteo),
        "",
        "## 6. Previsões de chuva arquivadas ao vivo (branch `archive`)",
        "",
        md_table(ens) if not ens.empty else "(ainda sem rodadas)",
        "",
        "## 7. Pluviômetros telemétricos da ANA na área incremental",
        "",
        "Plataformas fluviométricas telemétricas dentro dos polígonos (`python -m src.ingest.ana_gauges --download`). `postos` = sondadas",
        "(mês 2026-10 no cache bruto); `com_chuva` = com algum registro de chuva, baixadas desde 2018-09. Inclui as estações principais.",
        "",
        gauge_summary or "(não baixados)",
        "",
        "## 8. Séries da tabela do plano",
        "",
        md_table(plan_table(meteo, gauges, ens)),
        "",
    ]
    text = "\n".join(lines)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(text, encoding="utf-8")
    return text


if __name__ == "__main__":
    print(run())
