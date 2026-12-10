"""Pós-processador do erro do M1, por antecedência. O holdout não entra.

``python -m src.backtest.pico``

Critério pré-registrado antes de rodar (revisão do Claude, 10/12/2026). Não mudar
depois de ver o número.

O ponto de partida é a mediana fora da amostra do produto: M1 de 1 a 36 h e
M1 + ECMWF de 48 a 72 h (``src.backtest.calibracao``). Em cada fold, a regressão
quantílica linear do erro (observado − mediana), no quantil 0,5, usa só a cota
publicada e a variação de 6 h dessa cota. O ajuste vê as previsões aninhadas das
outras folds, como o conformal. Weerts, Winsemius e Verkade (2011, HESS) ajustam
o erro por antecedência; aqui os dois preditores são os da emissão, não a previsão.

A altura e a hora do pico são as de ``fase4b.peak_errors``: maior mediana com hora
válida no evento ± 24 h, eventos ≥ 800 cm cujo pico cai num fold.

Aceite, as duas juntas:
1. em 24 h, a mediana do erro do pico (previsão − observado) fica em no máximo
   +26 cm, a metade dos +52 cm da Fase 4b;
2. em cada uma das 10 antecedências, o MAE na faixa 600–1000 cm (observação, cota
   na emissão ou mediana do M1; agregado sem a cheia de mai/2024) não passa de
   2% acima do MAE da mediana sem correção.

Se passar, a correção soma em todos os quantis publicados. Se o EMOS também passar,
a posição fica com esta correção e a forma da faixa fica com o EMOS
(``src.backtest.emos``). Se não passar, o painel não recebe a correção.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from src.backtest import config, emissions, folds as fl, methods
from src.backtest.calibracao import MAY, QUANTILES, RAIN_LEADS, predictions
from src.backtest.fase4b import band_stats, peak_errors, peak_summary
from src.backtest.scorecard import first_observation
from src.models import linear_quantile

PEAK_MAX_CM = 26.0
MAE_SLACK = 0.02
REPORT_NAME = "pico.md"


def rise_of(base: pd.DataFrame) -> np.ndarray:
    """Variação da cota publicada em 6 h, em cm. É a taxa de subida na emissão."""
    return (base.h0 - base.h_prev6).to_numpy(float)


def fit_correction(h0: np.ndarray, rise: np.ndarray, error: np.ndarray) -> linear_quantile.LinearQuantile | None:
    ok = np.isfinite(h0) & np.isfinite(rise) & np.isfinite(error)
    if int(ok.sum()) < 50:
        return None
    x = np.column_stack([h0[ok], rise[ok]])
    return linear_quantile.fit(x, error[ok], (0.5,))


def apply_correction(model: linear_quantile.LinearQuantile | None, h0: np.ndarray, rise: np.ndarray,
                     point: np.ndarray) -> np.ndarray:
    out = np.asarray(point, float).copy()
    if model is None:
        return out
    ok = np.isfinite(h0) & np.isfinite(rise) & np.isfinite(out)
    if not ok.any():
        return out
    x = np.column_stack([h0[ok], rise[ok]])
    out[ok] = out[ok] + model.predict(x)[:, 0]
    return out


def corrected_points(h0, rise, outer, nested, y, labels, names) -> tuple[np.ndarray, np.ndarray, dict]:
    """Mediana crua e mediana corrigida, fora da amostra. O coeficiente de cada fold não viu o fold."""
    med = QUANTILES.index(0.5)
    raw = h0 + outer[:, med]
    fixed = np.full(len(h0), np.nan)
    coefs = {}
    for name in names:
        test = (labels == name) & np.isfinite(outer).all(axis=1)
        cal = (labels != name) & pd.notna(labels) & np.isfinite(nested[name]).all(axis=1) & np.isfinite(y)
        model = fit_correction(h0[cal], rise[cal], y[cal] - (h0[cal] + nested[name][cal, med]))
        fixed[test] = apply_correction(model, h0[test], rise[test], raw[test])
        if model is not None:
            coefs[name] = model
    return raw, fixed, coefs


def passes(peak_cm: float | None, mae_new: dict, mae_ref: dict) -> bool:
    """As duas condições do aceite. Mediana ausente não passa."""
    if peak_cm is None or not np.isfinite(peak_cm) or peak_cm > PEAK_MAX_CM:
        return False
    for lead, ref in mae_ref.items():
        new = mae_new.get(lead)
        if not np.isfinite(ref) or ref <= 0 or not np.isfinite(new):
            return False
        if new > (1.0 + MAE_SLACK) * ref:
            return False
    return True


def _mae(point, y, h0, m1, labels, names) -> dict:
    stats = band_stats(point, y, h0, m1, labels, names)
    return {name: stats["por_fold"].get(name) for name in ()} | {"mae": stats["mae"], "n": stats["n"]}


def run(n_jobs: int = -1, log=print) -> dict:
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    first = first_observation()
    folds = fl.build_folds(first)
    base = emissions.build(first, config.HOLDOUT_START)
    if base.index.max() >= config.HOLDOUT_START:
        raise RuntimeError("emissão do holdout entrou no experimento")
    labels = fl.assign(base.index, folds).to_numpy()
    names = [f.name for f in folds if (labels == f.name).any()]
    h0 = base.h0.to_numpy(float)
    rise = rise_of(base)
    log(f"emissões {len(base)} até {base.index.max():%Y-%m-%d %H} UTC")
    preds = predictions(base, folds, methods.foz_dq(base), n_jobs, log)
    events = {}
    mae = {}
    pooled = {}
    for lead in config.LEADS:
        block = preds[lead]
        y = base[f"y_{lead}"].to_numpy(float)
        use = np.ones(len(base), bool) if lead not in RAIN_LEADS else np.asarray(base.index >= config.FORECAST_RAIN_START)
        raw, fixed, _coefs = corrected_points(h0, rise, block["outer"], block["nested"], y, labels, names)
        # Fora da janela da chuva prevista a correção não existe: fica a mediana crua.
        fixed = np.where(use, fixed, raw)
        m1 = raw
        ref = _mae(raw, y, h0, m1, labels, names)
        new = _mae(fixed, y, h0, m1, labels, names)
        mae[str(lead)] = {"m1": ref["mae"], "corrigido": new["mae"], "n": ref["n"]}
        if lead == 24:
            events = {
                "m1": peak_errors(base.index, raw, folds),
                "corrigido": peak_errors(base.index, fixed, folds),
            }
        # Coeficiente de produção: um ajuste em todas as medianas fora da amostra.
        med = QUANTILES.index(0.5)
        seen = pd.notna(labels) & use & np.isfinite(block["outer"]).all(axis=1) & np.isfinite(y)
        model = fit_correction(h0[seen], rise[seen], y[seen] - (h0[seen] + block["outer"][seen, med]))
        if model is not None:
            pooled[str(lead)] = {
                "mean": model.mean.tolist(),
                "scale": model.scale.tolist(),
                "coef": model.coef[:, 0].tolist(),
            }
        log(f"  {lead:>2} h MAE {ref['mae']} → {new['mae']}")
    base_peak = peak_summary(events["m1"])
    new_peak = peak_summary(events["corrigido"])
    mae_ref = {lead: row["m1"] for lead, row in mae.items()}
    mae_new = {lead: row["corrigido"] for lead, row in mae.items()}
    ok = passes(new_peak["mediana_cm"], mae_new, mae_ref)
    payload = {
        "comando": "python -m src.backtest.pico",
        "criterio": "mediana do pico em 24 h <= +26 cm e MAE na faixa no máximo 2% pior em cada antecedência",
        "pico_m1_cm": base_peak["mediana_cm"],
        "pico_corrigido_cm": new_peak["mediana_cm"],
        "n_eventos": base_peak["n"],
        "mae": mae,
        "passa": ok,
        "eventos_m1": events["m1"],
        "eventos_corrigido": events["corrigido"],
        "coeficientes": pooled,
    }
    (root / "reports" / "pico_numeros.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (root / "reports" / REPORT_NAME).write_text(render(payload), encoding="utf-8")
    log(f"pico {base_peak['mediana_cm']} → {new_peak['mediana_cm']} cm; passa={ok}")
    return payload


def render(payload: dict) -> str:
    def fmt(value):
        return "—" if value is None or not np.isfinite(value) else f"{value:.1f}"

    lines = [
        "# Pico: altura, hora e correção do erro",
        "",
        f"Comando: `{payload['comando']}`. Holdout não aberto. Critério, escrito antes de rodar: {payload['criterio']}.",
        "",
        f"Mediana do erro do pico em 24 h, {payload['n_eventos']} eventos ≥ 800 cm: "
        f"M1 {fmt(payload['pico_m1_cm'])} cm, corrigido {fmt(payload['pico_corrigido_cm'])} cm. "
        f"{'Passa.' if payload['passa'] else 'Não passa.'}",
        "",
        "| prazo | MAE M1 | MAE corrigido | n |",
        "|---|---:|---:|---:|",
    ]
    for lead, row in payload["mae"].items():
        lines.append(f"| {lead} h | {fmt(row['m1'])} | {fmt(row['corrigido'])} | {row['n']} |")
    lines += ["", "## Altura e hora do pico, M1, 24 h", "",
              "| evento | fold | pico obs (cm) | altura prevista (cm) | hora prevista | erro (cm) | atraso (h) |",
              "|---|---|---:|---:|---|---:|---:|"]
    for row in payload["eventos_m1"]:
        lines.append(
            f"| {row['pico']} | {row['fold']} | {row['obs_cm']:.0f} | {row['altura_cm']:.0f} | {row['hora']} | "
            f"{row['erro_cm']:+.0f} | {row['atraso_h']:+.0f} |"
        )
    lines += ["", "## O mesmo evento com a correção", "",
              "| evento | altura (cm) | hora | erro (cm) | atraso (h) |",
              "|---|---:|---|---:|---:|"]
    for row in payload["eventos_corrigido"]:
        lines.append(
            f"| {row['pico']} | {row['altura_cm']:.0f} | {row['hora']} | {row['erro_cm']:+.0f} | {row['atraso_h']:+.0f} |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    run(log=lambda msg: print(msg, flush=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
