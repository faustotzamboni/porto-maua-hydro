"""Fase 1, tarefa 4: atraso montante -> Porto Mauá por faixa de vazão.

Janelas móveis de ``WINDOW_H`` horas, com passo de ``STEP_H``. Em cada janela, correlação
cruzada entre as variações de 3 h da série a montante e as de Porto Mauá, com atraso de 0 a
``MAX_LAG_H``. Variações, e não níveis, para que a tendência comum não infle a correlação.
Só entram janelas com dado nas duas séries em pelo menos 90% das horas, com sinal a montante
(desvio-padrão da variação acima do mínimo) e com correlação máxima >= ``MIN_R``.

A faixa de vazão da janela é a da cota mediana de Porto Mauá. A vazão de cada faixa vem dos
pares diários (cota, vazão) do HidroWeb consistido de Porto Mauá (2018-12 a 2023-12).
Saídas: ``data/processed/atrasos_por_vazao.csv`` e ``reports/atrasos_por_vazao.md``.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from src.report import md_table

ROOT = Path(__file__).resolve().parents[2]
SERIES_DIR = ROOT / "data" / "processed" / "series"
CSV_OUT = ROOT / "data" / "processed" / "atrasos_por_vazao.csv"
REPORT = ROOT / "reports" / "atrasos_por_vazao.md"
WINDOW_H = 120
STEP_H = 24
MAX_LAG_H = 60
MIN_R = 0.6
DIFF_H = 3
STAGE_BANDS = [0, 300, 500, 700, 900, 10_000]
# (nome, arquivo, coluna, desvio-padrão mínimo da variação de 3 h na janela)
UPSTREAM = [
    ("Alto Uruguai 74500000", "ana_74500000", "nivel_cm", 3.0),
    ("Itapiranga 74329000", "ana_74329000", "nivel_cm", 3.0),
    ("Iraí 74100000", "ana_74100000", "nivel_cm", 3.0),
    ("Foz do Chapecó defluência (ONS)", "ons_RIUHFC", "defluente_m3s", 50.0),
    ("Itá defluência (ONS)", "ons_RIITÁ", "defluente_m3s", 50.0),
]


def _hourly(name: str, column: str) -> pd.Series:
    path = SERIES_DIR / f"{name}_horario.parquet"
    df = pd.read_parquet(path, columns=["time_utc", column])
    return df.set_index("time_utc")[column]


def window_lags(up: pd.Series, down: pd.Series, min_std: float) -> pd.DataFrame:
    frame = pd.concat({"up": up, "down": down}, axis=1, sort=True)
    frame = frame.asfreq("1h")
    dup = frame.up.diff(DIFF_H)
    ddown = frame.down.diff(DIFF_H)
    rows = []
    start = frame.index.min().ceil("1D")
    end = frame.index.max() - pd.Timedelta(hours=WINDOW_H + MAX_LAG_H)
    for t0 in pd.date_range(start, end, freq=f"{STEP_H}h"):
        t1 = t0 + pd.Timedelta(hours=WINDOW_H)
        u = dup[t0:t1]
        if u.notna().mean() < 0.9 or u.std() < min_std:
            continue
        d_full = ddown[t0 : t1 + pd.Timedelta(hours=MAX_LAG_H)]
        if d_full.notna().mean() < 0.9:
            continue
        best_lag, best_r = None, -1.0
        for lag in range(0, MAX_LAG_H + 1):
            d = d_full.shift(-lag)[t0:t1]
            ok = u.notna() & d.notna()
            if ok.sum() < 0.8 * len(u) or d[ok].std() == 0:
                continue
            r = np.corrcoef(u[ok], d[ok])[0, 1]
            if r > best_r:
                best_lag, best_r = lag, r
        if best_lag is None or best_r < MIN_R:
            continue
        rows.append({"inicio_utc": t0, "lag_h": best_lag, "r": round(best_r, 3), "cota_pm_mediana": frame.down[t0:t1].median()})
    return pd.DataFrame(rows)


def band_discharge() -> pd.DataFrame:
    from src.ingest.ana_hidroserie import daily

    cota = daily("74720000", "1")
    vazao = daily("74720000", "3")
    c = cota[cota.NivelConsistencia == "2"].set_index("data").valor
    q = vazao[vazao.NivelConsistencia == "2"].set_index("data").valor
    pairs = pd.concat({"cota": c, "vazao": q}, axis=1).dropna()
    pairs["faixa"] = pd.cut(pairs.cota, STAGE_BANDS, right=False)
    return pairs.groupby("faixa", observed=True).vazao.agg(vazao_mediana_m3s="median", dias="count").reset_index()


def run() -> pd.DataFrame:
    down = _hourly("ana_74720000", "nivel_cm")
    all_rows = []
    for label, name, column, min_std in UPSTREAM:
        try:
            up = _hourly(name, column)
        except FileNotFoundError:
            continue
        lags = window_lags(up, down, min_std)
        if lags.empty:
            continue
        lags.insert(0, "montante", label)
        all_rows.append(lags)
    windows = pd.concat(all_rows, ignore_index=True)
    windows["faixa"] = pd.cut(windows.cota_pm_mediana, STAGE_BANDS, right=False)
    CSV_OUT.parent.mkdir(parents=True, exist_ok=True)
    windows.to_csv(CSV_OUT, index=False)

    summary = (
        windows.groupby(["montante", "faixa"], observed=True)
        .agg(janelas=("lag_h", "size"), lag_mediano_h=("lag_h", "median"),
             lag_p25_h=("lag_h", lambda x: x.quantile(0.25)), lag_p75_h=("lag_h", lambda x: x.quantile(0.75)),
             r_mediano=("r", "median"))
        .reset_index()
    )
    summary["faixa"] = summary.faixa.astype(str)
    overall = windows.groupby("montante").agg(janelas=("lag_h", "size"), lag_mediano_h=("lag_h", "median"),
                                              lag_p25_h=("lag_h", lambda x: x.quantile(0.25)),
                                              lag_p75_h=("lag_h", lambda x: x.quantile(0.75))).reset_index()
    q = band_discharge()
    q["faixa"] = q.faixa.astype(str)
    lines = [
        "# Atrasos a montante -> Porto Mauá por faixa de vazão (Fase 1, tarefa 4)",
        "",
        "Gerado por `python -m src.features.lag_by_flow` sobre `data/processed/series/*_horario.parquet` (UTC).",
        f"Janelas de {WINDOW_H} h com passo de {STEP_H} h; correlação das variações de {DIFF_H} h; atraso de 0 a {MAX_LAG_H} h;",
        f"só janelas com r máximo >= {MIN_R}. Faixa = cota mediana de Porto Mauá na janela.",
        "",
        "## Vazão de cada faixa de cota (HidroWeb consistido, 2018-12 a 2023-12, pares diários)",
        "",
        md_table(q),
        "",
        "## Todas as faixas",
        "",
        md_table(overall),
        "",
        "## Por faixa",
        "",
        md_table(summary),
        "",
        "## Leitura",
        "",
        "- O atraso cai com a vazão em todos os postos e se estabiliza a partir de ~500 cm em Porto Mauá. A faixa >= 900 cm tem",
        "  poucas janelas (3 a 10): use o valor de 700-900 cm como referência para cheias até haver mais eventos.",
        "- Itá chega quase junto com a Foz do Chapecó porque o reservatório da Foz, entre os dois, regula o sinal de Itá; as janelas",
        "  aceitas para Itá são as em que as duas usinas variam juntas. Para previsão, a Foz é o sinal útil do trecho regulado.",
        "- Cotas abaixo de 300 cm (vazão ~900 m³/s) misturam a operação de ponta das usinas com a propagação; o atraso ali é mais",
        "  disperso e menos relevante para a decisão da balsa (paralisação em 800 cm).",
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(run().to_string())
