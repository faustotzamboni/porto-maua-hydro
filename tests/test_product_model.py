import json

import numpy as np
import pandas as pd
import pytest

from src.backtest import config, folds as fl, holdout
from src.models import ladder, linear_quantile
from src.product import model


def test_rain_leads_stay_locked_to_the_holdout():
    assert model.RAIN_LEADS == holdout.RAIN_LEADS == (48, 60, 72)


def test_production_folds_include_the_former_holdout():
    first = pd.Timestamp("2018-12-22", tz="UTC")
    when = pd.DatetimeIndex([pd.Timestamp("2026-01-15", tz="UTC")])
    old = fl.build_folds(first)
    new = model.production_folds(first, pd.Timestamp("2026-12-08", tz="UTC"))
    assert fl.assign(when, old).iloc[0] is None
    assert fl.assign(when, new).iloc[0] == "ano_2025"


def test_fit_linear_matches_the_frozen_ladder_path():
    rng = np.random.default_rng(0)
    x = rng.normal(size=(80, 3))
    x[0, 0] = np.nan
    y = x[:, 1] * 2 + rng.normal(scale=0.1, size=80)
    w = np.ones(80)
    train = np.ones(80, dtype=bool)
    train[:10] = False
    rows = np.arange(10, 30)
    expected = ladder._fit_predict("linear", x, y, w, train, rows)
    got, _fill, _fitted = model.fit_linear(x, y, w, train, rows)
    assert got == pytest.approx(expected, abs=1e-6)


def test_rain_scenario_changes_only_the_forecast_rain_inputs():
    columns = ("au_h", "ita_h", "chuva_prev_ecmwf_inc", "chuva_prev_ecmwf_acima_foz", "tem_prev_ecmwf")
    coef = np.zeros((len(columns) + 1, len(config.QUANTILES)))
    coef[columns.index("chuva_prev_ecmwf_inc"), :] = 1.0
    fitted = model.Fitted(
        "ecmwf", 48, "au_ita", columns, np.zeros(len(columns)), np.ones(len(columns)), coef, np.zeros(len(columns)),
    )
    offsets = {None: np.zeros(len(config.QUANTILES))}
    bundle = model.Bundle({("ecmwf", 48, "au_ita"): fitted}, {("ecmwf", 48): offsets}, {})
    row = pd.Series({c: 0.0 for c in columns})
    row["au_h"] = 400.0
    row["ita_h"] = 500.0
    row["chuva_prev_ecmwf_inc"] = 12.0
    row["chuva_prev_ecmwf_acima_foz"] = 4.0
    row["tem_prev_ecmwf"] = 1.0
    with_rain = model.predict_quantiles(bundle, row, 600.0, "estavel", 48, "com_chuva")
    without = model.predict_quantiles(bundle, row, 600.0, "estavel", 48, "sem_chuva")
    assert with_rain == pytest.approx(np.full(len(config.QUANTILES), 612.0))
    assert without == pytest.approx(np.full(len(config.QUANTILES), 600.0))
    assert row["chuva_prev_ecmwf_inc"] == 12.0
    with pytest.raises(ValueError):
        model.predict_quantiles(bundle, row, 600.0, "estavel", 24, "com_chuva")


def test_predict_uses_the_known_band_offset_inside_600_to_1000():
    columns = ("au_h", "ita_h")
    coef = np.zeros((len(columns) + 1, len(config.QUANTILES)))
    fitted = model.Fitted(
        "base", 24, "au_ita", columns, np.zeros(len(columns)), np.ones(len(columns)), coef, np.zeros(len(columns)),
    )
    shift = np.array([-20.0, -20.0, -20.0, 0.0, 20.0, 20.0, 20.0])
    table = {None: np.zeros(len(config.QUANTILES)), 201: shift}
    bundle = model.Bundle({("base", 24, "au_ita"): fitted}, {("base", 24): table}, {})
    row = pd.Series({"au_h": 100.0, "ita_h": 100.0})
    inside = model.predict_quantiles(bundle, row, 700.0, "estavel", 24, "m1")
    outside = model.predict_quantiles(bundle, row, 200.0, "estavel", 24, "m1")
    assert inside[config.QUANTILES.index(0.10)] == pytest.approx(680.0)
    assert inside[config.QUANTILES.index(0.90)] == pytest.approx(720.0)
    assert inside[config.QUANTILES.index(0.50)] == pytest.approx(700.0)
    assert outside == pytest.approx(np.full(len(config.QUANTILES), 200.0))


def test_bundle_roundtrip(tmp_path):
    columns = ("au_h", "ita_h", "pm_h")
    coef = np.arange((len(columns) + 1) * len(config.QUANTILES), dtype=float).reshape(len(columns) + 1, len(config.QUANTILES))
    fitted = model.Fitted("base", 6, "au_ita", columns, np.array([1.0, 2.0, 3.0]), np.array([4.0, 5.0, 6.0]), coef, np.array([7.0, 8.0, 9.0]))
    offsets = {None: np.arange(len(config.QUANTILES), dtype=float), 3: np.ones(len(config.QUANTILES))}
    meta = {"desempenho_publicado": model.PUBLISHED, "nota": "teste"}
    bundle = model.Bundle({("base", 6, "au_ita"): fitted}, {("base", 6): offsets}, meta)
    npz, js = tmp_path / "m.npz", tmp_path / "m.json"
    model.save(bundle, npz, js)
    loaded = model.load(npz, js)
    back = loaded.fitted[("base", 6, "au_ita")]
    assert back.columns == columns
    assert back.coef == pytest.approx(coef)
    assert loaded.conformal[("base", 6)][None] == pytest.approx(offsets[None])
    assert loaded.conformal[("base", 6)][3] == pytest.approx(offsets[3])
    assert loaded.meta["quantis"] == list(config.QUANTILES)
    assert loaded.meta["l2"] == linear_quantile.L2
    assert json.loads(js.read_text(encoding="utf-8"))["desempenho_publicado"]["mae_faixa_cm"]["24"] == 43


def test_saved_production_model_is_the_frozen_procedure():
    bundle = model.load()
    assert bundle.meta["quantis"] == list(config.QUANTILES)
    assert bundle.meta["rain_leads"] == list(holdout.RAIN_LEADS)
    assert bundle.meta["l2"] == linear_quantile.L2
    assert bundle.meta["smooth_cm"] == linear_quantile.SMOOTH_CM
    assert bundle.meta["desempenho_publicado"]["fonte"] == "reports/holdout.md"
    assert bundle.meta["desempenho_publicado"]["mae_faixa_cm"]["24"] == 43
    ecmwf = {item["lead"] for item in bundle.meta["models"] if item["family"] == "ecmwf"}
    base = {item["lead"] for item in bundle.meta["models"] if item["family"] == "base"}
    assert ecmwf == set(model.RAIN_LEADS)
    assert base == set(config.LEADS)
    assert bundle.meta["sem_regra_de_cheia"] is True
    assert bundle.meta["sem_isotonica"] is True
    assert bundle.meta["calibracao_faixas"] == "faixa_conhecida"
    assert bundle.meta["prova_faixas"] == "ao vivo"
    assert any(g is not None and g >= 200 for table in bundle.conformal.values() for g in table)
    trained_until = pd.Timestamp(bundle.meta["treino_ultima_hora_utc"], tz="UTC")
    assert trained_until > config.HOLDOUT_START
