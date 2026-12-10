import numpy as np
import pandas as pd

from src.backtest.emos import crps_normal, fit_emos, location_scale, passes as emos_passes, quantiles_of, scale_of
from src.backtest.pico import apply_correction, fit_correction, passes as pico_passes
from src.product.ensemble_shadow import member_stages, quantiles, window_rain


def test_peak_passes_only_when_the_median_halves_and_the_mae_holds():
    mae = {str(h): 100.0 for h in (1, 3, 6, 12, 18, 24, 36, 48, 60, 72)}
    assert pico_passes(26.0, mae, mae) is True
    assert pico_passes(26.1, mae, mae) is False
    worse = dict(mae)
    worse["72"] = 102.1
    assert pico_passes(10.0, worse, mae) is False
    assert pico_passes(None, mae, mae) is False


def test_correction_adds_the_fitted_median_error():
    h0 = np.linspace(100.0, 800.0, 60)
    rise = np.zeros(60)
    error = np.full(60, 5.0)
    model = fit_correction(h0, rise, error)
    fixed = apply_correction(model, h0, rise, h0.copy())
    assert fixed == pytest_approx(h0 + 5.0, abs=0.5)


def pytest_approx(values, abs):
    import pytest

    return pytest.approx(values, abs=abs)


def test_emos_passes_only_inside_the_band_and_not_worse():
    def row(cov, crps, rel):
        return {"cobertura": cov, "crps_faixa": crps, "confiabilidade": rel}

    leads = [str(h) for h in (1, 3, 6, 12, 18, 24, 36, 48, 60, 72)]
    known = {lead: row(78.0, 10.0, 0.15 if lead in ("24", "48") else 0.2) for lead in leads}
    emos = {lead: row(80.0, 10.1, 0.14 if lead in ("24", "48") else 0.3) for lead in leads}
    assert emos_passes(emos, known) is True
    emos["48"]["cobertura"] = 76.9
    assert emos_passes(emos, known) is False
    emos["48"]["cobertura"] = 80.0
    emos["24"]["crps_faixa"] = 10.3
    assert emos_passes(emos, known) is False
    emos["24"]["crps_faixa"] = 10.0
    emos["24"]["confiabilidade"] = 0.16
    assert emos_passes(emos, known) is False


def test_emos_scale_and_quantiles_follow_the_normal():
    q = np.array([[0.0, 10.0, 40.0, 50.0, 60.0, 90.0, 100.0]])
    scale = scale_of(q)
    assert scale[0] > 0
    theta = np.array([0.0, 1.0, 0.0, 1.0])
    got = quantiles_of(theta, q)
    assert got[0, 3] == pytest_approx(50.0, abs=1e-6)
    mu, sigma = location_scale(theta, np.array([50.0]), scale)
    assert crps_normal(mu, sigma, np.array([50.0]))[0] < crps_normal(mu, sigma, np.array([200.0]))[0]
    fitted = fit_emos(np.linspace(10.0, 80.0, 60), np.full(60, 2.0), np.linspace(12.0, 82.0, 60))
    assert fitted is not None


def test_window_rain_uses_the_three_hour_step():
    times = pd.date_range("2026-12-10 03:00", periods=2, freq="3h", tz="UTC")
    # 3 mm no intervalo (00:00, 03:00] e 6 mm em (03:00, 06:00].
    total = window_rain(times, np.array([3.0, 6.0]), times[0] - pd.Timedelta(hours=3), times[1])
    assert total == pytest_approx(9.0, abs=1e-9)
    short = window_rain(times, np.array([3.0, np.nan]), times[0] - pd.Timedelta(hours=6), times[1])
    assert np.isnan(short)


def test_member_quantiles_need_twenty_stages():
    assert quantiles(np.arange(19, dtype=float)) is None
    got = quantiles(np.arange(21, dtype=float))
    assert got["membros"] == 21
    assert got["p10"] < got["p50"] < got["p90"]
    spec = {"columns": ["agua_z"], "fill": [0.0], "mean": [0.0], "scale": [1.0], "coef": [1.0, 0.0]}
    aguas = {i: pd.DataFrame({"agua_z": [float(i)]}) for i in range(4)}
    stages = member_stages(aguas, 100.0, pd.Series(dtype=float), spec)
    assert stages.tolist() == [100.0, 101.0, 102.0, 103.0]
