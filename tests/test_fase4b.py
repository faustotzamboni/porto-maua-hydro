import numpy as np
import pandas as pd

from src.backtest.fase4b import arrival_sum, discharge_of, fit_rating, stage_of, wins_margin


def test_rating_curve_recovers_a_power_law():
    h0, a, b = 50.0, 0.02, 1.6
    stage = np.linspace(80, 1500, 400)
    flow = a * (stage - h0) ** b
    fit_h0, fit_a, fit_b = fit_rating(stage, flow)
    assert fit_h0 == h0
    back = stage_of(discharge_of(stage, fit_h0, fit_a, fit_b), fit_h0, fit_a, fit_b)
    assert np.nanmax(np.abs(back - stage)) < 1.0


def test_arrival_sum_is_the_open_closed_window():
    index = pd.date_range("2020-01-01", periods=6, freq="h", tz="UTC")
    cumulative = pd.Series(np.arange(1, 7), index=index, dtype=float).cumsum()
    # horas 0..5 valem 1..6; cumulativa 1, 3, 6, 10, 15, 21
    when = pd.DatetimeIndex([index[2]])
    # atraso 1, antecedência 2: (t-1, t+1] = horas 2 e 3 = 3+4 = 7
    assert arrival_sum(cumulative, when, lag_h=1, lead_h=2)[0] == 7


def test_margin_needs_five_percent_in_the_aggregate_and_in_four_folds():
    weak = {f"ano_{y}": 99.0 for y in range(2019, 2024)}
    ref = {name: 100.0 for name in weak}
    pairs = {name: 40 for name in weak}
    pairs["cheia_2024_05"] = 80
    assert wins_margin(94, 100, weak, ref, pairs)["passa"] is False
    close = {name: 94.0 for name in weak}
    assert wins_margin(94, 100, close, ref, pairs)["passa"] is True
    three = dict(close)
    three["ano_2019"] = 100.0
    three["ano_2020"] = 100.0
    assert wins_margin(94, 100, three, ref, pairs)["passa"] is False
