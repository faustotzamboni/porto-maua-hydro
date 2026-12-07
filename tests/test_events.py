import numpy as np
import pandas as pd

from src.qc.events import coverage, find_events


def _series(values):
    idx = pd.date_range("2024-05-01", periods=len(values), freq="1h", tz="UTC")
    return pd.Series(values, index=idx, dtype=float)


def test_two_runs_close_together_are_one_event():
    s = _series([700, 810, 820, 790, 795, 830, 700])
    ev = find_events(s, 800, merge_gap_h=2)
    assert len(ev) == 1
    assert ev.iloc[0].duracao_h == 5
    assert ev.iloc[0].horas_acima == 3
    assert ev.iloc[0].pico_cm == 830


def test_runs_far_apart_are_separate():
    s = _series([810] + [700] * 30 + [805])
    ev = find_events(s, 800, merge_gap_h=24)
    assert len(ev) == 2


def test_missing_hours_inside_event_are_counted():
    s = _series([810, np.nan, 820])
    ev = find_events(s, 800, merge_gap_h=24)
    assert len(ev) == 1 and ev.iloc[0].horas_sem_dado == 1


def test_coverage_fraction():
    t = pd.date_range("2024-05-01", periods=10, freq="1h", tz="UTC")
    df = pd.DataFrame({"time_utc": t, "v": [1, 2, np.nan, 4, 5, 6, 7, 8, 9, 10]})
    assert coverage(df, t[0], t[-1], "v") == 0.9
