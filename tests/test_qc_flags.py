import numpy as np
import pandas as pd

from src.qc import flags


def _idx(n, freq="1h"):
    return pd.date_range("2024-05-01", periods=n, freq=freq, tz="UTC")


def test_isolated_spike_flagged_but_real_rise_is_not():
    v = pd.Series([300, 301, 380, 302, 303, 310, 340, 370, 400, 430], dtype=float)
    spikes = flags.isolated_spikes(v, threshold=25)
    assert spikes.tolist() == [False, False, True] + [False] * 7


def test_out_of_range():
    v = pd.Series([50, 150, 4000, np.nan])
    assert flags.out_of_range(v, 100, 3000).tolist() == [True, False, True, False]


def test_flat_run_longer_than_12h():
    idx = _idx(30)
    v = pd.Series([200.0] * 14 + list(range(201, 217)))
    flagged = flags.flat_runs(v, idx, min_hours=12)
    assert flagged[:14].all() and not flagged[14:].any()


def test_flat_run_of_12h_exactly_is_not_flagged():
    idx = _idx(20)
    v = pd.Series([200.0] * 13 + list(range(201, 208)))
    assert not flags.flat_runs(v, idx, min_hours=12).any()


def test_datum_step_persistent_jump():
    v = pd.Series([300.0] * 10 + [380.0] * 10)
    steps = flags.datum_steps(v, jump=50, persist_steps=6, persist_shift=40)
    assert steps.tolist() == [False] * 10 + [True] + [False] * 9


def test_fill_short_gap_when_falling_or_flat():
    v = pd.Series([300, 298, np.nan, np.nan, 292, 290], dtype=float)
    filled, mask = flags.fill_short_gaps(v, max_fill=2, max_rise=5)
    assert mask.tolist() == [False, False, True, True, False, False]
    assert filled[2] == 296 and filled[3] == 294


def test_gap_in_rise_is_left_missing():
    v = pd.Series([300, 320, np.nan, np.nan, 380, 400], dtype=float)
    filled, mask = flags.fill_short_gaps(v, max_fill=2, max_rise=5)
    assert not mask.any()
    assert filled.isna().sum() == 2


def test_ons_2359_becomes_next_midnight():
    from src.qc.process import ons_instant

    t = ons_instant(pd.Series(["2024-05-01 23:00:00", "2024-05-01 23:59:00", "2024-05-02 01:00:00"]))
    assert t.dt.strftime("%Y-%m-%d %H:%M").tolist() == ["2024-05-01 23:00", "2024-05-02 00:00", "2024-05-02 01:00"]


def test_civil_time_handles_brazilian_dst():
    from src.qc.process import civil_to_utc

    stamps = pd.Series(["2018-06-01 12:00:00", "2018-12-01 12:00:00", "2019-02-16 23:30:00", "2026-12-01 12:00:00"])
    utc = civil_to_utc(stamps)
    assert utc[0].strftime("%H:%M") == "15:00"
    assert utc[1].strftime("%H:%M") == "14:00"
    assert pd.isna(utc[2])
    assert utc[3].strftime("%H:%M") == "15:00"


def test_ons_hour_ending_labels_follow_civil_time():
    from src.qc.process import ons_utc

    labels = pd.Series(["2018-06-01 12:00:00", "2018-12-01 12:00:00", "2017-10-15 01:00:00", "2017-10-15 02:00:00",
                        "2017-02-18 23:59:00", "2017-02-19 01:00:00"])
    utc = ons_utc(labels)
    assert utc[0].strftime("%d %H:%M") == "01 15:00"
    assert utc[1].strftime("%d %H:%M") == "01 14:00"
    assert pd.isna(utc[2])
    assert utc[3].strftime("%d %H:%M") == "15 04:00"
    assert pd.isna(utc[4])
    assert utc[5].strftime("%d %H:%M") == "19 04:00"


def test_datum_step_across_empty_records():
    v = pd.Series([260.0] * 10 + [np.nan] * 5 + [180.0] * 10)
    steps = flags.datum_steps(v, jump=50, persist_steps=6, persist_shift=40)
    assert steps.tolist() == [False] * 15 + [True] + [False] * 9


def test_oscillating_sensor_flagged_but_fast_rise_is_not():
    noisy = pd.Series([428, 441, 489, 588, 526, 587, 523, 485, 545, 595, 523, 606], dtype=float)
    assert flags.oscillation(noisy, amplitude=30).iloc[3:11].all()
    rise = pd.Series([300, 340, 380, 420, 460, 500, 540, 545, 547], dtype=float)
    assert not flags.oscillation(rise, amplitude=30).any()


def test_drift_offset_follows_reference_and_stops_at_gap():
    from src.qc.datum import drift_offsets

    days = pd.date_range("2020-01-01", periods=40, freq="D")
    ref = pd.Series(200.0, index=days)
    hours = pd.date_range("2020-01-01 03:00", periods=40 * 24, freq="1h", tz="UTC")
    stage = pd.Series(200.0, index=range(len(hours)))
    stage[: 20 * 24] = 240.0
    stage[20 * 24 : 20 * 24 + 8] = np.nan
    off = drift_offsets(pd.Series(hours), stage, ref)
    assert (off[: 19 * 24] == 40.0).all()
    assert (off[21 * 24 :] == 0.0).all()


def test_drift_below_threshold_is_not_corrected():
    from src.qc.datum import drift_offsets

    days = pd.date_range("2020-01-01", periods=30, freq="D")
    hours = pd.date_range("2020-01-01 03:00", periods=30 * 24, freq="1h", tz="UTC")
    stage = pd.Series(203.0, index=range(len(hours)))
    off = drift_offsets(pd.Series(hours), stage, pd.Series(200.0, index=days))
    assert (off == 0).all()


def test_long_gap_is_left_missing():
    v = pd.Series([300, np.nan, np.nan, np.nan, 300], dtype=float)
    filled, mask = flags.fill_short_gaps(v, max_fill=2, max_rise=5)
    assert not mask.any()
