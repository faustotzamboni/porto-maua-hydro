import numpy as np

from src.backtest.isotonica import passes


def test_acceptance_is_reliability_at_24h_and_brier_not_worse():
    assert passes(0.10, [0.01, 0.02], [0.01, 0.02])
    assert passes(0.09, [0.01], [0.02])
    assert not passes(0.11, [0.01], [0.01])
    assert not passes(0.10, [0.021], [0.020])
    assert not passes(float("nan"), [0.01], [0.01])
    assert not passes(0.10, [np.nan], [0.01])
