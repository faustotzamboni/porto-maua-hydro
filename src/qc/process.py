"""Processamento das séries brutas: fuso -> UTC, flags de QC e série horária com origem.

Saídas em ``data/processed/series/``:
- ``ana_<codigo>_nativo.parquet``: cada registro da ANA em UTC, com as flags.
- ``ana_<codigo>_horario.parquet``: grade horária UTC. ``nivel_cm_bruto`` é a leitura
  escolhida para a hora sem QC; ``nivel_cm`` é a série limpa; ``origem`` diz de onde veio
  (``obs``, ``obs_vizinho`` = leitura a até 15 min da hora cheia, ``interp`` = lacuna curta
  preenchida, ``faltante``).
- ``ons_<id>_horario.parquet``: vazões e nível de montante por reservatório, em UTC.

Fusos (``reports/fuso_horario.md``, tarefa 2):
- ANA legado: UTC-3 fixo. Dentro do horário de verão a ANA fica 1 h atrás do ONS e a
  defasagem Foz -> Iraí (ANA x ANA) não muda; as falhas da ANA nas noites de transição são
  registros perdidos, não troca de relógio.
- ONS: hora civil de Brasília COM horário de verão (até fev/2019), rotulada pelo fim da hora.
  Nos dias de entrada a hora 00-01 não existe (valor ausente ou parcial) e na saída a hora
  23-24 se repete: as duas ficam sem hora UTC (``hora_ambigua``) e fora da série limpa.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from src.ingest import ana, ons
from src.qc import datum, flags

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "data" / "processed" / "series"
ANA_UTC_OFFSET_H = 3
ONS_TZ = "America/Sao_Paulo"


@dataclass(frozen=True)
class StageQC:
    low_cm: float = 1.0
    high_cm: float = 3000.0
    spike_cm: float = 25.0
    flat_hours: float = 12.0
    step_jump_cm: float = 50.0
    step_shift_cm: float = 40.0
    max_fill_h: int = 2
    max_rise_fill_cm: float = 5.0
    oscillation_cm: float = 30.0
    # mesmo valor por mais que isso: sensor travado (Porto Mauá, 2025-05-30..06-11: 279 h em 397 cm
    # com a régua diária indo de 277 a 448 cm). Os trechos de 12-20 h à noite seguem só marcados.
    frozen_hours: float = 72.0


STAGE_QC: dict[str, StageQC] = {}
# Estações com cota diária consistida no HidroWeb, usada para corrigir a deriva do sensor (src/qc/datum.py).
DRIFT_REFERENCE = ("74720000",)


def to_utc(naive: pd.Series, offset_h: int) -> pd.Series:
    return (pd.to_datetime(naive) + pd.Timedelta(hours=offset_h)).dt.tz_localize("UTC")


def civil_to_utc(naive: pd.Series, tz: str = ONS_TZ) -> pd.Series:
    """Hora civil local -> UTC. Hora ambígua (saída do horário de verão) e inexistente viram NaT."""
    local = pd.to_datetime(naive).dt.tz_localize(tz, ambiguous="NaT", nonexistent="NaT")
    return local.dt.tz_convert("UTC")


def ons_instant(din_instante: pd.Series) -> pd.Series:
    """O ONS rotula a hora pelo fim (01:00 a 23:00) e grava a 24ª hora como ``23:59``: vira 00:00 do dia seguinte."""
    t = pd.to_datetime(din_instante)
    return t.where(t.dt.minute != 59, t.dt.ceil("1h"))


def ons_utc(din_instante: pd.Series) -> pd.Series:
    """Fim da hora em UTC. A hora vale pelo seu início: se o início não existe ou se repete no relógio civil, NaT."""
    start = civil_to_utc(ons_instant(din_instante) - pd.Timedelta(hours=1))
    return start + pd.Timedelta(hours=1)


def ana_native(code: str, qc: StageQC) -> pd.DataFrame:
    raw = ana.load_station(code)
    utc = to_utc(raw.data_hora, ANA_UTC_OFFSET_H)
    df = pd.DataFrame(
        {
            "time_utc": utc,
            "nivel_cm": raw.nivel.astype(float),
            "vazao_m3s": raw.vazao.astype(float),
            "chuva_mm": raw.chuva.astype(float),
            "arquivo": raw.arquivo,
        }
    )
    conflicts = df.groupby("time_utc").nivel_cm.transform("nunique") > 1
    df["duplicado_conflito"] = conflicts
    df = df.sort_values("time_utc", kind="stable").drop_duplicates("time_utc", keep="first").reset_index(drop=True)
    stage = df.nivel_cm
    df["fora_faixa"] = flags.out_of_range(stage, qc.low_cm, qc.high_cm)
    valid = stage.where(~df.fora_faixa)
    df["pico_isolado"] = flags.isolated_spikes(valid, qc.spike_cm)
    df["oscilacao"] = flags.oscillation(valid.where(~df.pico_isolado), qc.oscillation_cm)
    df["parado"] = flags.flat_runs(valid, pd.DatetimeIndex(df.time_utc), qc.flat_hours)
    df["travado"] = flags.flat_runs(valid, pd.DatetimeIndex(df.time_utc), qc.frozen_hours)
    clean = valid.where(~df.pico_isolado & ~df.oscilacao & ~df.travado)
    df["degrau"] = flags.datum_steps(clean, qc.step_jump_cm, persist_steps=24, persist_shift=qc.step_shift_cm)
    df["chuva_invalida"] = df.chuva_mm.notna() & ((df.chuva_mm < 0) | (df.chuva_mm > 100))
    return df


def ana_hourly(native: pd.DataFrame, qc: StageQC, daily_ref: pd.Series | None = None) -> pd.DataFrame:
    """``daily_ref``: cota diária consistida (dia local) para corrigir a deriva do sensor."""
    bad = native.fora_faixa | native.pico_isolado | native.oscilacao | native.travado
    usable = native.loc[~bad & native.nivel_cm.notna(), ["time_utc", "nivel_cm"]]
    start = native.time_utc.min().ceil("1h")
    end = native.time_utc.max().floor("1h")
    grid = pd.DataFrame({"time_utc": pd.date_range(start, end, freq="1h")})

    exact = native.loc[native.nivel_cm.notna(), ["time_utc", "nivel_cm"]].rename(columns={"nivel_cm": "nivel_cm_bruto"})
    out = grid.merge(exact, on="time_utc", how="left")
    near = pd.merge_asof(grid, usable.sort_values("time_utc"), on="time_utc", direction="nearest", tolerance=pd.Timedelta("15min"))
    on_hour = grid.merge(usable, on="time_utc", how="left").nivel_cm
    out["nivel_cm"] = on_hour
    out["origem"] = np.where(on_hour.notna(), "obs", "faltante")
    use_near = on_hour.isna() & near.nivel_cm.notna()
    out.loc[use_near, "nivel_cm"] = near.nivel_cm[use_near]
    out.loc[use_near, "origem"] = "obs_vizinho"

    out["nivel_cm_sem_correcao"] = out.nivel_cm
    if daily_ref is not None:
        out["correcao_cm"] = datum.drift_offsets(out.time_utc, out.nivel_cm, daily_ref)
    else:
        out["correcao_cm"] = 0.0
    out["nivel_cm"] = out.nivel_cm - out.correcao_cm

    filled, mask = flags.fill_short_gaps(out.nivel_cm, qc.max_fill_h, qc.max_rise_fill_cm)
    out["nivel_cm"] = filled
    out.loc[mask, "origem"] = "interp"

    native_idx = native.set_index("time_utc")
    hour_key = native_idx.index.ceil("1h")
    for col in ("fora_faixa", "pico_isolado", "oscilacao", "parado", "travado", "degrau"):
        hit = native_idx[col].groupby(hour_key).any()
        out[col] = out.time_utc.map(hit).fillna(False).astype(bool)
    rain = native_idx.chuva_mm.where(~native_idx.chuva_invalida)
    rain_h = rain.groupby(hour_key).sum(min_count=1)
    out["chuva_mm_h"] = out.time_utc.map(rain_h)
    vazao = native_idx.vazao_m3s.dropna()
    out["vazao_m3s_ana"] = out.time_utc.map(vazao[vazao.index.minute == 0])
    return out


def process_ana(code: str) -> dict:
    qc = STAGE_QC.get(code, StageQC())
    native = ana_native(code, qc)
    hourly = ana_hourly(native, qc, consistent_daily(code) if code in DRIFT_REFERENCE else None)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    native.drop(columns=["arquivo"]).to_parquet(OUT_DIR / f"ana_{code}_nativo.parquet", index=False, compression="zstd")
    hourly.to_parquet(OUT_DIR / f"ana_{code}_horario.parquet", index=False, compression="zstd")
    return {
        "serie": f"ana_{code}",
        "registros": len(native),
        "horas": len(hourly),
        "obs": int((hourly.origem == "obs").sum()),
        "obs_vizinho": int((hourly.origem == "obs_vizinho").sum()),
        "interp": int((hourly.origem == "interp").sum()),
        "faltante": int((hourly.origem == "faltante").sum()),
        "fora_faixa": int(native.fora_faixa.sum()),
        "pico_isolado": int(native.pico_isolado.sum()),
        "oscilacao": int(native.oscilacao.sum()),
        "parado_registros": int(native.parado.sum()),
        "travado_registros": int(native.travado.sum()),
        "degrau": int(native.degrau.sum()),
        "duplicado_conflito": int(native.duplicado_conflito.sum()),
        "hora_ambigua": 0,
        "horas_corrigidas": int((hourly.correcao_cm != 0).sum()),
    }


def consistent_daily(code: str) -> pd.Series:
    """Cota diária consistida (NivelConsistencia 2) do HidroWeb, indexada pelo dia local."""
    from src.ingest.ana_hidroserie import daily

    d = daily(code, "1")
    d = d[d.NivelConsistencia == "2"].drop_duplicates("data", keep="last")
    return d.set_index("data").valor


ONS_COLUMNS = {
    "val_vazaodefluente": "defluente_m3s",
    "val_vazaoafluente": "afluente_m3s",
    "val_vazaoturbinada": "turbinada_m3s",
    "val_vazaovertida": "vertida_m3s",
    "val_nivelmontante": "nivel_montante_m",
}
ONS_FLOW_MAX = 60000.0


def process_ons(raw: pd.DataFrame, reservoir: str) -> tuple[pd.DataFrame, dict]:
    df = raw[raw.id_reservatorio.str.strip() == reservoir].copy()
    df["time_utc"] = ons_utc(df.din_instante)
    ambiguous = int(df.time_utc.isna().sum())
    df = df[df.time_utc.notna()]
    for src, dst in ONS_COLUMNS.items():
        df[dst] = pd.to_numeric(df[src].str.strip().str.replace(",", "."), errors="coerce")
    df["duplicado_conflito"] = df.groupby("time_utc").defluente_m3s.transform("nunique") > 1
    df = df.sort_values("time_utc", kind="stable").drop_duplicates("time_utc", keep="first")
    grid = pd.DataFrame({"time_utc": pd.date_range(df.time_utc.min(), df.time_utc.max(), freq="1h")})
    out = grid.merge(df[["time_utc", "duplicado_conflito", *ONS_COLUMNS.values()]], on="time_utc", how="left")
    out["duplicado_conflito"] = out.duplicado_conflito.fillna(False).astype(bool)
    flow = out.defluente_m3s
    out["fora_faixa"] = flags.out_of_range(flow, 0, ONS_FLOW_MAX) | flags.out_of_range(out.afluente_m3s, -5000, ONS_FLOW_MAX)
    out["parado"] = flags.flat_runs(flow.where(~out.fora_faixa), pd.DatetimeIndex(out.time_utc), 12)
    out["defluente_m3s_bruto"] = flow
    clean = flow.where(~out.fora_faixa)
    filled, mask = flags.fill_short_gaps(clean, 2, max_rise=100.0)
    out["defluente_m3s"] = filled
    out["origem"] = np.where(clean.notna(), "obs", np.where(mask, "interp", "faltante"))
    stats = {
        "serie": f"ons_{reservoir}",
        "registros": len(df),
        "horas": len(out),
        "obs": int((out.origem == "obs").sum()),
        "obs_vizinho": 0,
        "interp": int(mask.sum()),
        "faltante": int((out.origem == "faltante").sum()),
        "fora_faixa": int(out.fora_faixa.sum()),
        "pico_isolado": 0,
        "parado_registros": int(out.parado.sum()),
        "degrau": 0,
        "duplicado_conflito": int(df.duplicado_conflito.sum()),
        "hora_ambigua": ambiguous,
    }
    return out, stats


def run(codes: list[str] | None = None) -> pd.DataFrame:
    rows = []
    for code in codes or list(ana.STATIONS):
        if not (ana.RAW_DIR / code).exists():
            continue
        rows.append(process_ana(code))
        print(rows[-1], flush=True)
    raw = ons.load_all()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for reservoir in sorted(raw.id_reservatorio.str.strip().unique()):
        out, stats = process_ons(raw, reservoir)
        out.to_parquet(OUT_DIR / f"ons_{reservoir}_horario.parquet", index=False, compression="zstd")
        rows.append(stats)
        print(stats, flush=True)
    summary = pd.DataFrame(rows)
    path = OUT_DIR / "resumo_qc.csv"
    if codes is not None and path.exists():
        previous = pd.read_csv(path, dtype={"serie": str})
        kept = previous[~previous.serie.isin(summary.serie)]
        summary = pd.concat([summary, kept], ignore_index=True)
    summary.to_csv(path, index=False)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="QC e série horária UTC das fontes ANA e ONS")
    parser.add_argument("codes", nargs="*")
    args = parser.parse_args()
    run(args.codes or None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
