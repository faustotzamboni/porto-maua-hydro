import unittest

from src.evaluation import kling_gupta, nash_sutcliffe, quantile


class ScoreTest(unittest.TestCase):
    def test_perfect_series_scores_one(self) -> None:
        series = [1.0, 2.0, 4.0, 8.0, 5.0]
        self.assertAlmostEqual(nash_sutcliffe(series, series), 1.0)
        self.assertAlmostEqual(kling_gupta(series, series), 1.0)

    def test_quantile_of_fifty_points(self) -> None:
        sample = [float(index) for index in range(50)]
        self.assertAlmostEqual(quantile(sample, 0.5), 24.5)
        self.assertAlmostEqual(quantile(sample, 0.1), 4.9)


if __name__ == "__main__":
    unittest.main()
