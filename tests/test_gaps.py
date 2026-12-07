import unittest
from datetime import datetime, timedelta

from src.data.gaps import fill_short_gaps, regularize
from src.data.hourly import hourly_mean
from src.features.travel_lag import estimate_lag, rising_mask


class GapFillTest(unittest.TestCase):
    def test_short_gap_is_filled_and_long_gap_is_not(self) -> None:
        start = datetime(2026, 11, 1, 0, 0)
        step = timedelta(minutes=15)
        observed = []
        for index, value in enumerate([0.0, 10.0, 20.0, 30.0]):
            observed.append((start + index * step, value))
        # Buraco de 45 min entre 00:45 e 01:30.
        observed.append((start + timedelta(minutes=90), 60.0))
        observed.append((start + timedelta(minutes=105), 70.0))
        observed.append((start + timedelta(minutes=120), 80.0))
        observed.append((start + timedelta(minutes=135), 90.0))
        # Buraco de 3 h depois do último ponto acima.
        observed.append((start + timedelta(hours=6, minutes=15), 100.0))
        observed.append((start + timedelta(hours=6, minutes=30), 110.0))
        grid = regularize(observed, step)
        filled = fill_short_gaps(grid, step)
        by_time = {point.timestamp: point for point in filled}
        short = by_time[start + timedelta(minutes=60)]
        self.assertEqual(short.origin, "spline")
        self.assertIsNotNone(short.value)
        long_gap = by_time[start + timedelta(hours=4)]
        self.assertEqual(long_gap.origin, "missing")
        self.assertIsNone(long_gap.value)

    def test_hourly_mean_ignores_spline(self) -> None:
        start = datetime(2026, 11, 1, 0, 0)
        step = timedelta(minutes=15)
        observed = [(start, 10.0), (start + step, 30.0), (start + timedelta(hours=2), 100.0), (start + timedelta(hours=2, minutes=15), 100.0)]
        # Suporte insuficiente para spline no meio; a hora 01:00 fica vazia.
        grid = regularize(observed, step)
        hours = hourly_mean(fill_short_gaps(grid, step), observed_only=True)
        by_hour = {item.timestamp: item for item in hours}
        self.assertEqual(by_hour[start].value, 20.0)
        self.assertIsNone(by_hour[start + timedelta(hours=1)].value)


class LagPlateauTest(unittest.TestCase):
    def test_flat_peak_is_reported_as_a_plateau(self) -> None:
        upstream = [float(index % 5) for index in range(80)]
        downstream = [None, None] + upstream[:-2]
        estimate = estimate_lag(upstream, downstream, max_lag_hours=6, min_pairs=40, plateau_tolerance=0.0)
        self.assertIsNotNone(estimate.best)
        assert estimate.best is not None
        self.assertEqual(estimate.best.lag_steps, 2)
        self.assertEqual(estimate.plateau[0].lag_steps, 2)

    def test_rising_mask_requires_five_centimetres(self) -> None:
        series = [100.0, 101.0, 101.0, 104.0, 106.0]
        mask = rising_mask(series, lookback_hours=3, minimum_rise_cm=5.0)
        self.assertEqual(mask, [False, False, False, False, True])


if __name__ == "__main__":
    unittest.main()
