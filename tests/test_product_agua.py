import numpy as np
import pandas as pd
import pytest

from src.backtest import config, fase4b
from src.models import ladder
from src.product import forecast, model, panel, shadow

LEADS = model.RAIN_LEADS
ZERO = np.zeros(len(config.QUANTILES))


def _fit(family, lead, columns, value):
    coef = np.zeros((len(columns) + 1, len(config.QUANTILES)))
    coef[0, :] = value
    return model.Fitted(family, lead, "au_ita", columns, np.zeros(len(columns)), np.ones(len(columns)), coef, np.zeros(len(columns)))


def _case(water=True, soil=1.0):
    fitted, conformal = {}, {}
    for lead in config.LEADS:
        fitted[("base", lead, "au_ita")] = _fit("base", lead, ("um",), 10.0)
        conformal[("base", lead)] = {None: ZERO}
    for lead in LEADS:
        fitted[("ecmwf", lead, "au_ita")] = _fit("ecmwf", lead, ("chuva_prev_ecmwf_inc",), 1.0)
        conformal[("ecmwf", lead)] = {None: ZERO}
        if water:
            fitted[(model.WATER, lead, "au_ita")] = _fit(model.WATER, lead, ("agua_turvo",), 2.0)
            conformal[(model.WATER, lead)] = {None: ZERO}
    row = pd.Series({"um": 1.0, "au_h": 400.0, "ita_h": 500.0, "tem_prev_ecmwf": 1.0, "chuva_prev_ecmwf_inc": 30.0,
                     "chuva_prev_ecmwf_acima_foz": 0.0, "agua_turvo": 50.0, "seco_agua_turvo": 5.0, "tem_agua": soil})
    return model.Bundle(fitted, conformal, {}), {lead: row.copy() for lead in config.LEADS}


def test_the_new_model_answers_from_48_hours_and_the_dry_line_uses_no_future_rain():
    bundle, rows = _case()
    hours, rain_ok, reserva = forecast.hourly(bundle, rows, 500.0, "estavel")
    assert rain_ok and reserva == ""
    assert hours[48]["p50"] == pytest.approx(600.0) and hours[72]["p50"] == pytest.approx(600.0)
    assert hours[48]["sem_chuva"]["p50"] == pytest.approx(510.0)
    assert hours[36]["p50"] == pytest.approx(510.0)


def test_without_soil_moisture_the_previous_model_takes_over_and_says_so():
    bundle, rows = _case(soil=0.0)
    hours, rain_ok, reserva = forecast.hourly(bundle, rows, 500.0, "estavel")
    assert rain_ok and reserva == "reserva sem umidade do solo"
    assert hours[48]["p50"] == pytest.approx(530.0)
    assert forecast.hourly(*_case(water=False), 500.0, "estavel")[2] == ""


def test_the_previous_model_is_still_recorded_next_to_the_new_one(monkeypatch):
    bundle, rows = _case()
    monkeypatch.setattr(model, "load", lambda: bundle)
    assert shadow.previous_product(rows, 500.0) == {"48": 530.0, "60": 530.0, "72": 530.0}


def test_dry_water_keeps_the_rain_that_already_fell():
    index = pd.DatetimeIndex([pd.Timestamp("2025-06-10", tz="UTC")])
    hourly = pd.date_range("2025-06-01", "2025-06-20", freq="h", tz="UTC")
    prev = {n: pd.DataFrame({z: 1.0 for z in fase4b.LAG_H}, index=hourly) for n in range(6)}
    wet = pd.DataFrame({z: 1.0 for z in fase4b.LAG_H}, index=hourly)
    rain = fase4b.forecast_generated(index, prev, wet, 48).iloc[0]
    dry = fase4b.forecast_generated(index, prev, wet, 48, dry=True).iloc[0]
    for zone, lag in fase4b.LAG_H.items():
        assert rain[f"agua_{zone}"] == pytest.approx(48.0)
        assert dry[f"agua_{zone}"] == pytest.approx(min(48.0, lag))


def test_the_artifact_has_the_new_model_with_a_range():
    bundle = model.load()
    for lead in LEADS:
        assert {(model.WATER, lead, p) for p in ladder.PATTERNS.values()} <= set(bundle.fitted)
        assert None in bundle.conformal[(model.WATER, lead)]
        assert sum(c.startswith(model.WATER_PREFIX) for c in bundle.fitted[(model.WATER, lead, "au_ita")].columns) == len(fase4b.LAG_H)


def test_the_page_tells_which_numbers_belong_to_the_long_range():
    text = panel._about_section({"limitacoes": []})
    assert "96 cm em 48 h e 110 cm em 72 h" in text and "206 e 234 cm" in text
    assert "137" not in text
