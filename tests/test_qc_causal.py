import numpy as np
import pandas as pd

from src.qc import causal, gauges, process

OBS = ("obs", "obs_vizinho")


def _native(n=400, seed=0):
    """Registros de 15 min com subida real, pico isolado, sensor oscilando, trecho travado e lacuna."""
    rng = np.random.default_rng(seed)
    t = pd.Series(pd.date_range("2024-05-01", periods=n, freq="15min", tz="UTC"))
    v = 300 + np.cumsum(rng.normal(0, 1, n))
    v[50:90] += np.linspace(0, 120, 40)
    v[90:] += 120
    v[120] += 80
    v[150:162] += np.tile([0, 60], 6)
    v[200:520] = v[199]
    v[300:310] = np.nan
    df = pd.DataFrame({"time_utc": t, "nivel_cm": v[:n], "vazao_m3s": np.nan, "chuva_mm": np.nan, "chuva_invalida": False})
    qc = process.StageQC(frozen_hours=24.0)
    df["fora_faixa"] = process.flags.out_of_range(df.nivel_cm, qc.low_cm, qc.high_cm)
    return df, qc


def _observed(native, qc):
    h = causal.hourly(native, qc).set_index("time_utc")
    return h.nivel_cm.where(h.origem.isin(OBS))


def test_causal_stage_qc_does_not_change_when_future_arrives():
    native, qc = _native()
    full = _observed(native, qc)
    for cut in (60, 121, 155, 230, 305, 399):
        T = native.time_utc[cut]
        part = _observed(native[native.time_utc <= T], qc)
        hours = part.index[part.index <= T - pd.Timedelta(hours=1)]
        pd.testing.assert_series_equal(part.reindex(hours), full.reindex(hours), check_names=False)


def test_causal_flags_frozen_only_after_limit_and_oscillation_only_after_flips():
    native, qc = _native()
    f = causal.native_flags(native, qc)
    frozen = f.travado.to_numpy()
    assert not frozen[200:296].any() and frozen[296:300].all() and frozen[310:400].all()
    assert not f.pico_isolado.any()
    osc = f.oscilacao.to_numpy()
    assert not osc[:153].any() and osc[153:162].all()


def test_causal_gauge_rules_do_not_look_ahead():
    v = np.array([0, 6, 6, 6, 6, 0, 1, 7, 7, 7], float)
    full = gauges.stuck_mask(v)
    live = gauges.stuck_mask(v, causal=True)
    assert full.tolist() == [False, True, True, True, True, False, False, True, True, True]
    assert live.tolist() == [False, False, False, True, True, False, False, False, False, True]
    for cut in range(1, len(v) + 1):
        assert gauges.stuck_mask(v[:cut], causal=True).tolist() == live[:cut].tolist()

    idx = pd.date_range("2024-05-01", periods=48, freq="1h", tz="UTC")
    rain = np.zeros((48, 1))
    rain[5:10, 0] = 60.0
    full_day = gauges.excessive_day(rain, idx)
    live_day = gauges.excessive_day(rain, idx, causal=True)
    assert full_day[:24, 0].all() and not full_day[24:, 0].any()
    assert not live_day[:9, 0].any() and live_day[9:24, 0].all() and not live_day[24:, 0].any()
    for cut in (7, 9, 12, 30):
        assert (gauges.excessive_day(rain[:cut], idx[:cut], causal=True) == live_day[:cut]).all()
