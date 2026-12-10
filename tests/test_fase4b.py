import numpy as np
import pandas as pd

from src.backtest.fase4b import arrival_sum, blend_mean, blend_switch, covered_sum, discharge_of, fit_rating, stage_of, wins_margin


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
    two = {"ano_2024": 90.0, "ano_2025": 90.0}
    two_ref = {"ano_2024": 100.0, "ano_2025": 100.0}
    two_n = {"ano_2024": 40, "ano_2025": 40}
    assert wins_margin(90, 100, two, two_ref, two_n, min_folds=2)["passa"] is True
    assert wins_margin(90, 100, two, two_ref, two_n, min_folds=4)["passa"] is False


def test_blend_rules_average_and_switch_at_800():
    m1 = np.array([700.0, 900.0, np.nan])
    curve = np.array([600.0, 800.0, 500.0])
    assert blend_mean(m1, curve).tolist()[:2] == [650.0, 850.0]
    switched = blend_switch(m1, curve)
    assert switched[0] == 700.0
    assert switched[1] == 800.0
    assert np.isnan(switched[2])


def test_shadow_log_appends_and_keeps_the_previous_line(tmp_path):
    import json

    from src.product.shadow import append_line

    path = tmp_path / "sombra.jsonl"
    append_line(path, {"emitido_em": "2026-12-10T14:00:00Z", "h0_cm": 1})
    append_line(path, {"emitido_em": "2026-12-10T15:00:00Z", "h0_cm": 2})
    lines = [json.loads(item) for item in path.read_text(encoding="utf-8").splitlines()]
    assert [item["emitido_em"] for item in lines] == ["2026-12-10T14:00:00Z", "2026-12-10T15:00:00Z"]
    assert path.read_text(encoding="utf-8").count("\n") == 2


def test_missing_source_note_is_kept():
    from src.product.shadow import _note_for

    notes = ["ana 74720000 baixado", "pulada solo: passou de 90 s", "prev_gfs_seamless sem atualização"]
    assert _note_for(notes, "solo").startswith("pulada solo")
    assert "gfs" in _note_for(notes, "gfs")
    assert _note_for(notes, "ecmwf") is None


def test_shadow_delta_uses_the_saved_line():
    from src.product.shadow import predict_delta

    spec = {"columns": ["x"], "fill": [0.0], "mean": [0.0], "scale": [1.0], "coef": [2.0, 3.0]}
    assert predict_delta(spec, pd.Series({"x": 4.0}), pd.DataFrame({"outra": [1.0]})) == 11.0


def test_covered_sum_drops_a_window_below_80_percent():
    values = np.array([[1.0, 1.0, 1.0, 1.0, np.nan], [1.0, np.nan, np.nan, np.nan, np.nan]])
    out = covered_sum(values)
    assert out[0] == 4.0
    assert np.isnan(out[1])
