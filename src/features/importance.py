"""Importância preliminar das features (Fase 3): correlação de Spearman com a variação da cota por antecedência.

Usa só emissões antes do holdout, com leitura de Porto Mauá publicada e alvo observado. Colunas de
chuva prevista (``chuva_prev_``) e o teto (``teto_``) também são medidos só no período com chuva
prevista (scorecard b), porque só ali a comparação entre eles vale. Correlação não é ganho de
modelo: a Fase 4 decide pelo scorecard.

Gera ``reports/importancia_features.md`` e ``reports/importancia_features.csv``
(``python -m src.features.importance``).
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from src.backtest import config
from src.backtest.scorecard import md_table
from src.features import table

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "reports" / "importancia_features.md"
CSV = ROOT / "reports" / "importancia_features.csv"
SHOW_LEADS = (1, 6, 12, 24, 48, 72)
TOP = 15
MIN_N = 200
RAIN_COLS = ("chuva_prev_", "teto_")


def spearman(x: np.ndarray, y: np.ndarray) -> tuple[float, int]:
    m = np.isfinite(x) & np.isfinite(y)
    n = int(m.sum())
    if n < MIN_N:
        return np.nan, n
    rx = pd.Series(x[m]).rank().to_numpy()
    ry = pd.Series(y[m]).rank().to_numpy()
    if rx.std() == 0:
        return np.nan, n
    return float(np.corrcoef(rx, ry)[0, 1]), n


def group(col: str) -> str:
    for prefix, name in (("teto_", "chuva perfeita (teto)"), ("chuva_prev_", "chuva prevista"), ("chuva_", "chuva observada (pluviômetros)"),
                         ("api_", "chuva observada (pluviômetros)"), ("um", "umidade do solo (ERA5-Land, 6 dias)"),
                         ("foz_musk", "Foz propagada (Muskingum)"), ("pm_", "Porto Mauá"), ("sazon", "sazonalidade")):
        if col.startswith(prefix):
            return name
    if col.split("_")[0] in table.STATIONS:
        return "cotas a montante"
    return "usinas (ONS)"


def compute() -> pd.DataFrame:
    rows = []
    base = table.load()
    for L in config.LEADS:
        df = base.join(pd.read_parquet(table.OUT_DIR / f"lead_{L:02d}.parquet"))
        ok = (df.index < config.HOLDOUT_START) & df.pm_h.notna().to_numpy() & df.alvo_dh.notna().to_numpy()
        df = df[ok]
        y = df.alvo_dh.to_numpy(float)
        band = ((df.pm_h.between(*config.DECISION_BAND)) | (df.alvo_h.between(*config.DECISION_BAND))).to_numpy()
        period_b = np.asarray(df.index >= config.FORECAST_RAIN_START)
        for col in df.columns:
            if col.startswith("alvo_"):
                continue
            x = df[col].to_numpy(float)
            rain_col = col.startswith(RAIN_COLS)
            rec = {"antecedência (h)": L, "feature": col, "grupo": group(col)}
            for name, mask in (("todo", np.ones(len(df), bool)), ("faixa", band), ("b_todo", period_b), ("b_faixa", period_b & band)):
                if rain_col and not name.startswith("b_") and col.startswith("chuva_prev_"):
                    rho, n = np.nan, 0
                else:
                    rho, n = spearman(x[mask], y[mask])
                rec[f"rho_{name}"], rec[f"n_{name}"] = rho, n
            rec["cobertura"] = float(np.isfinite(x).mean())
            rows.append(rec)
    return pd.DataFrame(rows)


def fmt(v: float) -> str:
    return "" if not np.isfinite(v) else f"{v:+.2f}"


def report(imp: pd.DataFrame) -> str:
    now = datetime.now(timezone.utc)
    lines = [
        "# Importância preliminar das features (Fase 3)", "",
        f"Gerado em {now:%Y-%m-%d %H:%M} UTC por `python -m src.features.importance`, a partir de `data/processed/features/` "
        "(`python -m src.features.table`).", "",
        "- Medida: correlação de Spearman (ρ) entre a feature e a variação da cota ΔH(L) = H(t+L) − H publicada em t.",
        f"- Emissões de {table.START:%Y-%m-%d} até o holdout ({config.HOLDOUT_START:%Y-%m-%d}), com leitura de Porto Mauá publicada "
        "e alvo observado. O holdout não entra.",
        f"- Faixa de decisão: cota publicada ou observada em t+L entre {config.DECISION_BAND[0]:.0f} e {config.DECISION_BAND[1]:.0f} cm.",
        f"- Chuva prevista só no período b ({config.FORECAST_RAIN_START:%Y-%m-%d} em diante). Colunas `teto_` são chuva ERA5 observada "
        "entre t e t+L: **chuva perfeita (teto)**, não é previsão.",
        "- Correlação alta não garante ganho no modelo (as features se repetem entre si). Quem decide é o scorecard da Fase 4.", "",
        "## Mais correlacionadas com ΔH na faixa de decisão, por antecedência", "",
        "Sem chuva prevista e sem teto (essas estão na seção seguinte, no período b).", "",
    ]
    for L in SHOW_LEADS:
        sub = imp[(imp["antecedência (h)"] == L) & ~imp.feature.str.startswith(RAIN_COLS)].copy()
        sub = sub.reindex(sub.rho_faixa.abs().sort_values(ascending=False).index).head(TOP)
        t = pd.DataFrame({"feature": sub.feature, "grupo": sub.grupo, "ρ faixa": sub.rho_faixa.map(fmt),
                          "n faixa": sub.n_faixa, "ρ todo o período": sub.rho_todo.map(fmt), "cobertura": (sub.cobertura * 100).round(0).astype(int)})
        lines += [f"### {L} h", "", md_table(t), ""]

    lines += ["## Melhor feature de cada grupo (|ρ| na faixa de decisão)", ""]
    best = []
    for L in SHOW_LEADS:
        sub = imp[(imp["antecedência (h)"] == L) & ~imp.feature.str.startswith(RAIN_COLS)]
        rec = {"antecedência": f"{L} h"}
        for g, gs in sub.groupby("grupo"):
            k = gs.rho_faixa.abs().idxmax() if gs.rho_faixa.notna().any() else None
            rec[g] = "" if k is None else f"{gs.loc[k, 'feature']} ({fmt(gs.loc[k, 'rho_faixa'])})"
        best.append(rec)
    lines += [md_table(pd.DataFrame(best)), ""]

    lines += ["## Chuva prevista x chuva perfeita (teto), período b", "",
              "Soma ponderada por área das zonas incrementais (`_inc`) e da zona acima da Foz. ρ com ΔH no período b.", ""]
    rows = []
    for L in config.LEADS:
        sub = imp[imp["antecedência (h)"] == L].set_index("feature")
        rec = {"antecedência": f"{L} h"}
        for col, label in (("chuva_prev_ecmwf_inc", "ECMWF incremental"), ("chuva_prev_gfs_inc", "GFS incremental"),
                           ("teto_chuva_era5_inc", "teto incremental"), ("chuva_prev_ecmwf_acima_foz", "ECMWF acima da Foz"),
                           ("teto_chuva_era5_acima_foz", "teto acima da Foz"), ("chuva_inc_72h", "observada 72 h (pluviômetros)")):
            if col in sub.index:
                rec[f"{label}: ρ todo"] = fmt(sub.loc[col, "rho_b_todo"])
                rec[f"{label}: ρ faixa"] = fmt(sub.loc[col, "rho_b_faixa"])
        rows.append(rec)
    nb = imp.loc[imp.feature == "chuva_prev_ecmwf_inc", ["antecedência (h)", "n_b_todo", "n_b_faixa"]]
    lines += [md_table(pd.DataFrame(rows)), "",
              "Pares no período b (ECMWF incremental): " + ", ".join(f"{int(r['antecedência (h)'])} h: {int(r.n_b_todo)} ({int(r.n_b_faixa)} na faixa)"
                                                                     for _, r in nb.iterrows()), ""]

    cov = imp[imp["antecedência (h)"] == 24].groupby("grupo").agg(features=("feature", "count"), cobertura_media=("cobertura", "mean"))
    cov["cobertura_media"] = (cov.cobertura_media * 100).round(0).astype(int)
    lines += ["## Cobertura por grupo (emissões válidas antes do holdout, 24 h)", "", md_table(cov.reset_index()), "",
              "A cobertura da chuva prevista é baixa porque ela só existe desde 2024-01/02 (Previous Runs).", "",
              "Tabela completa: `reports/importancia_features.csv`.", ""]
    return "\n".join(lines)


def main() -> int:
    argparse.ArgumentParser(description=__doc__).parse_args()
    imp = compute()
    CSV.parent.mkdir(parents=True, exist_ok=True)
    imp.round(4).to_csv(CSV, index=False)
    REPORT.write_text(report(imp), encoding="utf-8")
    print(f"gravado {REPORT.relative_to(ROOT)} e {CSV.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
