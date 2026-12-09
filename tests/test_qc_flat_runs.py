import threading
import time

import numpy as np
import pandas as pd

from src.ingest import http
from src.qc import flags


def _flat_runs_lambda(values: pd.Series, index: pd.DatetimeIndex, min_hours: float) -> pd.Series:
    """A versão anterior, com lambda por trecho (40 s por estação). A nova tem de dar o mesmo."""
    valid = values.dropna()
    if valid.empty:
        return pd.Series(False, index=values.index)
    run_id = (valid != valid.shift()).cumsum()
    times = pd.Series(index[values.notna().to_numpy()], index=valid.index)
    span = times.groupby(run_id).transform(lambda t: (t.max() - t.min()).total_seconds() / 3600)
    flagged = pd.Series(False, index=values.index)
    flagged.loc[valid.index] = span.to_numpy() > min_hours
    return flagged


def test_flat_runs_matches_the_per_run_lambda():
    rng = np.random.default_rng(7)
    n = 5000
    steps = rng.choice([5, 15, 60, 180], size=n)
    index = pd.DatetimeIndex(pd.Timestamp("2024-01-01", tz="UTC") + pd.to_timedelta(np.cumsum(steps), unit="min"))
    values = pd.Series(np.repeat(rng.integers(100, 110, size=n // 10), 10)[:n].astype(float))
    values[rng.random(n) < 0.1] = np.nan
    for hours in (0.5, 3, 12, 72):
        pd.testing.assert_series_equal(flags.flat_runs(values, index, hours), _flat_runs_lambda(values, index, hours))
    empty = pd.Series([np.nan, np.nan])
    assert not flags.flat_runs(empty, index[:2], 12).any()


def test_wait_turn_reserves_consecutive_slots():
    host = "slots.test"
    http._last_call.pop(host, None)
    sleeps = []
    for _ in range(4):
        http._wait_turn(host, 1.0, clock=lambda: 100.0, sleep=sleeps.append)
    assert sleeps == [1.0, 2.0, 3.0]


def test_wait_turn_spaces_requests_across_threads():
    host = "threads.test"
    http._last_call.pop(host, None)
    starts = []
    lock = threading.Lock()

    def call():
        http._wait_turn(host, 0.15)
        with lock:
            starts.append(time.monotonic())

    threads = [threading.Thread(target=call) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    gaps = np.diff(sorted(starts))
    assert len(gaps) == 4
    assert gaps.min() >= 0.1
