"""Modelo de produção: o M1 congelado da Fase 4 e, em 48, 60 e 72 h, o da água gerada (família ``agua``), só aplicados.

O ajuste (quais variáveis, quais quantis, conformal, chuva prevista só em 48/60/72 h) é o de
``src.backtest.holdout``. Os coeficientes é que são refeitos com todos os dados até a última
hora. O desempenho que se publica é o do holdout (``reports/holdout.md``), não o erro do
ajuste novo.

Nada aqui retreina. ``python -m src.product.train`` grava o artefato; este módulo só lê e
multiplica.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from src.backtest import config
from src.models import calibration, linear_quantile
from src.models.ladder import CASCADE, ECMWF, PATTERNS, TREND_CODE

ROOT = Path(__file__).resolve().parents[2]
DIR = ROOT / "data" / "product"
NPZ_PATH = DIR / "m1_producao.npz"
JSON_PATH = DIR / "m1_producao.json"

# Igual a src.backtest.holdout.RAIN_LEADS. O teste exige que os dois continuem iguais.
RAIN_LEADS = (48, 60, 72)
SCENARIOS = ("m1", "com_chuva", "sem_chuva")
# Em 48, 60 e 72 h, desde 30/12/2026: a sombra da Fase 4b, com chuva prevista × umidade por sub-bacia.
# Sem a umidade do solo, vale a família "ecmwf" (o M1 com ECMWF), que era a do painel até ali.
WATER = "agua"
WATER_PREFIX = "agua_"
DRY_PREFIX = "seco_"

# Texto do painel, nas palavras pedidas para a Fase 5. A fonte do padrão está no holdout.
LIMITACOES = (
    "Pico de cheia tende a sair alto.",
    "Subida repentina por chuva forte pode chegar sem aviso.",
)

# Números do holdout aberto uma vez (reports/holdout.md, python -m src.backtest.holdout).
# Não recalcular a partir do ajuste de produção.
PUBLISHED = {
    "fonte": "reports/holdout.md",
    "comando": "python -m src.backtest.holdout",
    "gerado_em_utc": "2026-12-08 04:38",
    "janela_utc": "2025-12-07 00:00 a 2026-12-06 23:00",
    "emissoes": 8741,
    "mae_faixa_cm": {"24": 43, "72": 137},
    "mae_faixa_persistencia_cm": {"24": 153, "72": 247},
    "mae_faixa_tendencia_cm": {"24": 128, "72": 252},
    "crps_faixa_cm": {"24": 33},
    "bss_800": {"24": 0.78, "48": 0.33, "72": 0.05},
    "cobertura_p10_p90_faixa_conhecida_pct": {"1": 77, "24": 76, "36": 73, "48": 72, "60": 70, "72": 74},
    "cobertura_alvo_pct": [75, 85],
    "confiabilidade_media_bins": {"24": 0.13, "48": 0.10},
    "falhas": [
        "Cobertura P10-P90 abaixo de 75% em 36, 48, 60 e 72 h.",
        "Confiabilidade de P(cota >= 800) fora de 0,10 em 24 h (0,13) e em 48 h (0,10 no relatório; 0,103 no STATUS).",
    ],
}

# Desempenho do modelo de 48 a 72 h, nos folds. O holdout foi aberto uma vez, para o M1, e não foi reaberto.
LONG_RANGE = {
    "fonte": "reports/atraso.md",
    "comando": "python -m src.backtest.atraso",
    "janela_utc": "2024-02-06 a 2025-12-06, cada ano previsto sem ele no treino, sem a cheia de mai/2024",
    "mae_faixa_cm": {"48": 96, "72": 110},
    "mae_faixa_persistencia_cm": {"48": 206, "72": 234},
    "mae_faixa_modelo_anterior_cm": {"48": 109, "72": 130},
    "atraso_mediano_h": {"48": 22, "72": 26},
    "cobertura_p10_p90_faixa_conhecida_pct": {"48": 74.8, "60": 75.4, "72": 76.9},
}


@dataclass
class Fitted:
    family: str
    lead: int
    pattern: str
    columns: tuple[str, ...]
    mean: np.ndarray
    scale: np.ndarray
    coef: np.ndarray
    fill: np.ndarray


@dataclass
class Bundle:
    fitted: dict[tuple[str, int, str], Fitted]
    conformal: dict[tuple[str, int], dict]
    meta: dict

    def families_for(self, lead: int) -> tuple[str, ...]:
        found = {fam for (fam, L, _pat) in self.fitted if L == lead}
        return tuple(sorted(found))


def production_folds(first: pd.Timestamp, through: pd.Timestamp):
    """Os mesmos folds do backtest, com a fronteira do holdout empurrada para depois de ``through``.

    ``through`` é exclusivo, como ``Fold.end``. Assim as emissões cujo alvo de 72 h já foi
    observado entram num fold e podem treinar. O código de ``src.backtest.folds`` não muda.
    """
    from src.backtest import folds as fl

    return fl.build_folds(first, holdout_start=through)


def scenario_family(scenario: str, lead: int) -> str:
    if scenario in ("com_chuva", "sem_chuva"):
        if lead not in RAIN_LEADS:
            raise ValueError(f"chuva prevista só entra em {list(RAIN_LEADS)} h, não em {lead} h")
        return "ecmwf"
    if scenario != "m1":
        raise ValueError(f"cenário desconhecido: {scenario}")
    return "base"


def apply_scenario(row: pd.Series, scenario: str) -> pd.Series:
    """``sem_chuva`` é o mesmo M1+ECMWF com acumulado previsto 0 e a previsão presente.

    Não é o caso de previsão ausente (aí o indicador fica 0 e a chuva foi preenchida com 0
    no treino). ``com_chuva`` e ``m1`` usam a linha como está. As colunas da água gerada viram as
    que ``forecast.lead_rows`` calculou com zero de chuva depois da emissão.
    """
    if scenario in ("m1", "com_chuva"):
        return row
    if scenario != "sem_chuva":
        raise ValueError(f"cenário desconhecido: {scenario}")
    out = row.copy()
    for col in ECMWF:
        out[col] = 1.0 if col == "tem_prev_ecmwf" else 0.0
    for col in [c for c in row.index if str(c).startswith(WATER_PREFIX)]:
        out[col] = row[DRY_PREFIX + col]
    return out


def pattern_of(row: pd.Series) -> str:
    has_au = bool(np.isfinite(row[CASCADE["au"]]))
    has_ita = bool(np.isfinite(row[CASCADE["ita"]]))
    return PATTERNS[(has_au, has_ita)]


def _delta(fitted: Fitted, row: pd.Series) -> np.ndarray:
    x = np.array([row[c] if c in row.index else np.nan for c in fitted.columns], dtype=float)
    x = np.where(np.isnan(x), fitted.fill, x)
    return linear_quantile.LinearQuantile(fitted.mean, fitted.scale, fitted.coef, config.QUANTILES).predict(x.reshape(1, -1))[0]


def predict_quantiles(bundle: Bundle, row: pd.Series, h0: float, trend: str, lead: int, scenario: str,
                      family: str | None = None) -> np.ndarray:
    """Sete quantis de cota (cm), já ordenados e com o conformal do artefato.

    ``family`` troca o conjunto de colunas (a reserva sem ONS) sem mudar o cenário de chuva.
    """
    family = family or scenario_family(scenario, lead)
    row = apply_scenario(row, scenario)
    pattern = pattern_of(row)
    key = (family, int(lead), pattern)
    if key not in bundle.fitted:
        raise KeyError(f"sem modelo {family} {lead} h padrão {pattern}")
    delta = _delta(bundle.fitted[key], row)
    q = calibration.sort_quantiles((float(h0) + delta).reshape(1, -1))
    code = TREND_CODE[trend]
    table = bundle.conformal[(family, int(lead))]
    return calibration.apply_faixa_conhecida(q, np.array([float(h0)]), np.array([code]), table)[0]


def exceedance(q: np.ndarray, threshold: float) -> float:
    return float(calibration.exceedance(q.reshape(1, -1), config.QUANTILES, threshold)[0])


def fit_job(X: np.ndarray, y: np.ndarray, w: np.ndarray, train_idx: np.ndarray, pred_idx: np.ndarray, keep: bool) -> dict:
    """Um ajuste linear. Função de módulo para o joblib no Windows achar o import."""
    train = np.zeros(len(y), dtype=bool)
    train[train_idx] = True
    pred, fill, model = fit_linear(X, y, w, train, pred_idx)
    if not np.isfinite(model.coef).all():
        raise RuntimeError("coeficiente não finito")
    out = {"pred": pred}
    if keep:
        out.update(fill=fill, mean=model.mean, scale=model.scale, coef=model.coef)
    return out


def fit_linear(X: np.ndarray, y: np.ndarray, w: np.ndarray, train: np.ndarray, rows: np.ndarray):
    """O mesmo preenchimento e o mesmo ajuste de ``src.models.ladder._fit_predict`` para o M1.

    Devolve (previsão nas ``rows``, mediana de preenchimento, modelo). A mediana sai só das
    linhas de treino; no uso, o NaN vira essa mediana e entra na padronização gravada no modelo.
    """
    train_idx = np.flatnonzero(train)
    fill = np.nanmedian(X[train_idx], axis=0)
    fill = np.where(np.isfinite(fill), fill, 0.0)
    filled = np.where(np.isnan(X), fill, X)
    model = linear_quantile.fit(filled[train_idx], y[train_idx], config.QUANTILES, w[train_idx])
    pred = model.predict(filled[rows]) if len(rows) else np.zeros((0, len(config.QUANTILES)))
    return pred, fill, model


def _key(family: str, lead: int, pattern: str) -> str:
    return f"{family}__{lead:02d}__{pattern}"


def _table_arrays(table: dict) -> tuple[np.ndarray, np.ndarray]:
    keys = sorted(table, key=lambda g: -1 if g is None else int(g))
    ids = np.array([-1 if g is None else int(g) for g in keys], dtype=np.int16)
    offsets = np.vstack([np.asarray(table[g], float) for g in keys])
    return ids, offsets


def _table_from_arrays(ids: np.ndarray, offsets: np.ndarray) -> dict:
    out = {}
    for i, g in enumerate(ids):
        out[None if int(g) < 0 else int(g)] = np.asarray(offsets[i], float)
    return out


def save(bundle: Bundle, npz_path: Path = NPZ_PATH, json_path: Path = JSON_PATH) -> None:
    npz_path.parent.mkdir(parents=True, exist_ok=True)
    arrays = {}
    models = []
    for (family, lead, pattern), fitted in sorted(bundle.fitted.items()):
        key = _key(family, lead, pattern)
        arrays[f"{key}__mean"] = fitted.mean
        arrays[f"{key}__scale"] = fitted.scale
        arrays[f"{key}__coef"] = fitted.coef
        arrays[f"{key}__fill"] = fitted.fill
        models.append({"family": family, "lead": int(lead), "pattern": pattern, "columns": list(fitted.columns)})
    conformal = []
    for (family, lead), table in sorted(bundle.conformal.items()):
        key = f"{family}__{lead:02d}"
        ids, offsets = _table_arrays(table)
        arrays[f"{key}__groups"] = ids
        arrays[f"{key}__offsets"] = offsets
        conformal.append({"family": family, "lead": int(lead)})
    np.savez_compressed(npz_path, **arrays)
    meta = dict(bundle.meta)
    meta["models"] = models
    meta["conformal"] = conformal
    meta["quantis"] = list(config.QUANTILES)
    meta["rain_leads"] = list(RAIN_LEADS)
    meta["l2"] = linear_quantile.L2
    meta["smooth_cm"] = linear_quantile.SMOOTH_CM
    meta["ecmwf_columns"] = list(ECMWF)
    json_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


def load(npz_path: Path = NPZ_PATH, json_path: Path = JSON_PATH) -> Bundle:
    meta = json.loads(json_path.read_text(encoding="utf-8"))
    z = np.load(npz_path)
    fitted = {}
    for spec in meta["models"]:
        key = _key(spec["family"], spec["lead"], spec["pattern"])
        fitted[(spec["family"], int(spec["lead"]), spec["pattern"])] = Fitted(
            spec["family"], int(spec["lead"]), spec["pattern"], tuple(spec["columns"]),
            z[f"{key}__mean"], z[f"{key}__scale"], z[f"{key}__coef"], z[f"{key}__fill"],
        )
    conformal = {}
    for spec in meta["conformal"]:
        key = f"{spec['family']}__{int(spec['lead']):02d}"
        conformal[(spec["family"], int(spec["lead"]))] = _table_from_arrays(z[f"{key}__groups"], z[f"{key}__offsets"])
    return Bundle(fitted, conformal, meta)
