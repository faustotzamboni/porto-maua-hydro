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


def test_long_leads_use_the_72_h_row(monkeypatch):
    from types import SimpleNamespace

    from src.backtest import fase4b
    from src.product.shadow import emission_line

    monkeypatch.setattr(fase4b, "wetness", lambda index: pd.DataFrame({"z": [0.5]}, index=index))
    monkeypatch.setattr(fase4b, "forecast_generated", lambda index, prev, wet, lead: pd.DataFrame({"agua_z": [10.0]}, index=index))
    fitted = {"columns": ["x", "agua_z"], "fill": [0.0, 0.0], "mean": [0.0, 0.0], "scale": [1.0, 1.0], "coef": [1.0, 0.5, 2.0]}
    spec = {"modelos": {"ecmwf": {"72": dict(fitted), "96": dict(fitted, linha=72)}}}
    src = SimpleNamespace(prev={"ecmwf": {0: pd.DataFrame({"z": [1.0]})}})
    when = pd.Timestamp("2026-12-10 18:00", tz="UTC")
    line = emission_line(when, 300.0, src, {72: pd.Series({"x": 4.0})}, spec)
    # 4·1 + 10·0,5 + 2 = 11 cm, nos dois prazos, com a mesma linha de 72 h.
    assert line["prazos_cm"]["ecmwf"] == {"72": 311.0, "96": 311.0}
    assert line["motivos"]["ecmwf"] is None


def test_update_time_round_trips_and_the_age_is_recorded(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from src.features import rain
    from src.product.shadow import source_ages

    monkeypatch.setattr(rain, "CACHE_DIR", tmp_path)
    assert rain.last_update("prev_gfs_seamless") is None
    rain.mark_updated("prev_gfs_seamless", "2026-12-02..2026-12-15", now=pd.Timestamp("2026-12-10 06:10", tz="UTC"))
    assert rain.last_update("prev_gfs_seamless") == pd.Timestamp("2026-12-10 06:10", tz="UTC")
    future = pd.DataFrame({"z": [1.0, np.nan]}, index=pd.date_range("2026-12-15 22:00", periods=2, freq="h", tz="UTC"))
    src = SimpleNamespace(prev={"ecmwf": {0: future}, "gfs": {0: future}})
    ages = source_ages(src, pd.Timestamp("2026-12-10 18:04", tz="UTC"))
    assert ages["gfs"] == {"baixado_em": "2026-12-10T06:10:00Z", "idade_h": 11.9, "dado_ate": "2026-12-15T22:00:00Z"}
    # ECMWF sem a hora gravada (cache refeito do bruto): idade desconhecida, mas a última hora com dado aparece.
    assert ages["ecmwf"]["baixado_em"] is None and ages["ecmwf"]["idade_h"] is None
    assert ages["ecmwf"]["dado_ate"] == "2026-12-15T22:00:00Z"
    assert ages["solo"]["dado_ate"] is None


def test_future_rain_uses_the_soil_known_at_emission():
    from src.backtest.fase4b import LAG_H, forecast_generated

    zone = "altouruguai_portomaua"
    emitted = pd.Timestamp("2026-01-10", tz="UTC")
    hours = pd.date_range(emitted - pd.Timedelta(hours=200), periods=400, freq="h", tz="UTC")
    prev = {day: pd.DataFrame({zone: np.ones(len(hours))}, index=hours) for day in range(6)}
    wet = pd.DataFrame({zone: np.where(hours <= emitted, 0.0, 9.0)}, index=hours)
    agua = forecast_generated(pd.DatetimeIndex([emitted]), prev, wet, LAG_H[zone] + 24)
    assert agua.iloc[0, 0] == 0.0


def test_covered_sum_drops_a_window_below_80_percent():
    values = np.array([[1.0, 1.0, 1.0, 1.0, np.nan], [1.0, np.nan, np.nan, np.nan, np.nan]])
    out = covered_sum(values)
    assert out[0] == 4.0
    assert np.isnan(out[1])
