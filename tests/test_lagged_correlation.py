import unittest

from src.features.lagged_correlation import best_lag, lagged_pearson


class LaggedCorrelationTest(unittest.TestCase):
    def test_peak_sits_on_the_known_shift(self) -> None:
        # Série irregular: uma reta deslocada tem correlação 1 em qualquer atraso.
        base = [0.0, 3.0, 1.0, 4.0, 1.0, 5.0, 9.0, 2.0, 6.0, 5.0, 3.0, 5.0]
        shift = 4
        upstream: list[float | None] = base + [None] * shift
        downstream: list[float | None] = [None] * shift + base
        results = lagged_pearson(upstream, downstream, lags=range(0, 8))
        chosen = best_lag(results)
        self.assertIsNotNone(chosen)
        assert chosen is not None
        self.assertEqual(chosen.lag_steps, shift)
        self.assertAlmostEqual(chosen.r, 1.0)

    def test_gap_is_excluded_from_the_pair_count(self) -> None:
        upstream: list[float | None] = [1, None, 3, 4, 5, 6, 7, 8]
        downstream: list[float | None] = [1, 2, 3, 4, 5, 6, 7, 8]
        results = lagged_pearson(upstream, downstream, lags=[0])
        self.assertEqual(results[0].n, 7)

    def test_flat_series_has_no_coefficient(self) -> None:
        results = lagged_pearson([2, 2, 2, 2, 2], [1, 2, 3, 4, 5], lags=[0])
        self.assertEqual(results, [])

    def test_negative_lag_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            lagged_pearson([1, 2, 3, 4], [1, 2, 3, 4], lags=[-1, 0])


if __name__ == "__main__":
    unittest.main()
