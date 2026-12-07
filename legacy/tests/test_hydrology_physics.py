"""Checagens algébricas do motor físico. Não usam série observada."""

import math
import unittest

from legacy.models.hydrology_physics import (
    adjust_curve_number,
    convolve_hydrograph,
    cumulative_effective_rainfall_mm,
    kirpich_tc_hours,
    large_basin_time_to_peak_hours,
    manning_depth_m,
    muskingum_cunge,
    outlet_discharge,
    potential_retention_mm,
    route_muskingum,
    RatingCurve,
    floodplain_width_m,
    foz_release_forecast,
    stage_from_discharge_cm,
    nudge_stage,
    staff_stage_cm,
    discharge_from_stage_m3s,
    triangular_unit_hydrograph,
)


class ScsTest(unittest.TestCase):
    def test_retention_at_cn_75(self) -> None:
        self.assertAlmostEqual(potential_retention_mm(75), 25400 / 75 - 254)

    def test_hourly_pulse_below_initial_abstraction_produces_no_runoff(self) -> None:
        retention = potential_retention_mm(75)
        hourly = [10.0, 10.0, 10.0]
        effective = cumulative_effective_rainfall_mm(hourly, retention)
        self.assertEqual(effective[0], 0.0)
        self.assertGreater(effective[2], effective[1])
        self.assertLess(sum(effective), sum(hourly))

    def test_wet_antecedent_raises_the_curve_number(self) -> None:
        self.assertGreater(adjust_curve_number(75, 80), 75)
        self.assertLess(adjust_curve_number(75, 0), 75)
        self.assertEqual(adjust_curve_number(75, 40), 75)


class UnitHydrographTest(unittest.TestCase):
    def test_one_millimetre_conserves_volume(self) -> None:
        area = 100.0
        ordinates = triangular_unit_hydrograph(area, time_to_peak_h=6.0)
        volume = sum(ordinates) * 3600.0
        self.assertAlmostEqual(volume, area * 1000.0, delta=1.0)

    def test_kirpich_uses_metres_and_returns_minutes_over_sixty(self) -> None:
        slope = 0.01
        length_m = 1_000.0
        expected_minutes = 0.0195 * length_m**0.77 * slope**-0.385
        self.assertAlmostEqual(kirpich_tc_hours(length_m, slope) * 60.0, expected_minutes)
        self.assertGreater(expected_minutes, 15.0)
        self.assertLess(expected_minutes, 40.0)

    def test_large_basins_use_the_specified_peak_time_bands(self) -> None:
        self.assertGreater(kirpich_tc_hours(280_000.0, 0.00025), 60.0)
        chapeco = large_basin_time_to_peak_hours(8_240.0)
        self.assertGreaterEqual(chapeco, 24.0)
        self.assertLessEqual(chapeco, 36.0)
        for area in (5_340.0, 3_200.0, 2_020.0, 1_540.0):
            peak = large_basin_time_to_peak_hours(area)
            self.assertGreaterEqual(peak, 12.0)
            self.assertLessEqual(peak, 24.0)
        self.assertLess(large_basin_time_to_peak_hours(1_540.0), large_basin_time_to_peak_hours(5_340.0))

    def test_convolution_of_a_unit_pulse_matches_the_hydrograph(self) -> None:
        ordinates = triangular_unit_hydrograph(10.0, time_to_peak_h=2.0)
        routed = convolve_hydrograph([1.0, 0.0, 0.0], ordinates, horizon=len(ordinates))
        for left, right in zip(routed, ordinates):
            self.assertAlmostEqual(left, right)


class RoutingTest(unittest.TestCase):
    def test_coefficients_sum_to_one_and_preserve_a_constant(self) -> None:
        scheme = muskingum_cunge(100_000.0, 2_000.0, 500.0, 0.035, 0.00025)
        self.assertAlmostEqual(scheme.c0 + scheme.c1 + scheme.c2, 1.0)
        self.assertGreaterEqual(scheme.c0, 0.0)
        outflow = route_muskingum([2_000.0] * 12, scheme)
        for value in outflow:
            self.assertAlmostEqual(value, 2_000.0, delta=1e-6)

    def test_continuity_adds_a_tributary_once(self) -> None:
        combined = outlet_discharge([10.0, 10.0], [[1.0, 2.0], [3.0, 4.0]])
        self.assertEqual(combined, [14.0, 16.0])

    def test_rating_curve_roundtrip_and_floodplain_growth(self) -> None:
        rating = RatingCurve(a=80.0, b=1.8, h0_cm=100.0)
        for stage in (400.0, 800.0, 1_500.0):
            discharge = discharge_from_stage_m3s(stage, rating)
            self.assertAlmostEqual(stage_from_discharge_cm(discharge, rating), stage, places=4)
        low = stage_from_discharge_cm(2_000.0, rating)
        high = stage_from_discharge_cm(20_000.0, rating)
        self.assertLess(high - low, 2_000.0)
        self.assertEqual(floodplain_width_m(700.0), 500.0)
        self.assertGreater(floodplain_width_m(1_000.0), 500.0)

    def test_ita_release_persists_when_the_next_day_is_dry(self) -> None:
        from datetime import datetime, timedelta

        from legacy.models.hydrology_physics import foz_release_from_upstream

        origin = datetime(2026, 11, 5, 23, 0)
        foz = [(origin - timedelta(hours=hour), 11_000.0) for hour in range(48, 0, -1)]
        ita = [(origin - timedelta(hours=hour), 10_000.0) for hour in range(72, 0, -1)]
        path = foz_release_from_upstream(foz, ita, origin, 72, lag_hours=12)
        self.assertGreater(path[71], 9_000.0)
        self.assertLess(path[0], 13_000.0)

    def test_ita_rise_still_in_transit_arrives_before_persistence(self) -> None:
        from datetime import datetime, timedelta

        from legacy.models.hydrology_physics import foz_release_from_upstream

        origin = datetime(2026, 11, 5, 23, 0)
        foz = [(origin - timedelta(hours=1), 9_000.0)]
        ita = []
        for hour in range(36, 0, -1):
            stamp = origin - timedelta(hours=hour)
            ita.append((stamp, 8_000.0 if hour > 6 else 12_000.0))
        path = foz_release_from_upstream(foz, ita, origin, 24, lag_hours=12)
        self.assertLess(path[0], path[10])
        self.assertAlmostEqual(path[20], path[23], delta=1.0)

    def test_itapiranga_rise_is_gone_after_two_travel_times(self) -> None:
        from datetime import datetime, timedelta

        from legacy.models.hydrology_physics import stage_arrival_cm

        now = datetime(2026, 11, 5, 22, 0)
        series = [
            (now - timedelta(hours=13), 700.0),
            (now, 800.0),
        ]
        correction = stage_arrival_cm(series, now, 72, lag_hours=13, gain=0.5)
        self.assertAlmostEqual(correction[0], 0.5 * 100.0 / 13.0)
        self.assertAlmostEqual(correction[12], 50.0)
        self.assertEqual(correction[40], 0.0)

    def test_dry_upstream_rain_recedes_toward_turbine_capacity(self) -> None:
        path = foz_release_forecast(12_000.0, 0.0, 0.05, 48, 75.0)
        self.assertAlmostEqual(path[0], 12_000.0)
        self.assertLess(path[-1], path[0])
        self.assertGreater(path[-1], 2_100.0)

    def test_nudge_starts_on_the_gauge_and_fades(self) -> None:
        corrected = nudge_stage([570.0, 580.0, 700.0], residual_cm=122.0, lead_hours=[0.0, 18.0, 180.0])
        self.assertAlmostEqual(corrected[0], 692.0)
        self.assertAlmostEqual(corrected[1], 580.0 + 122.0 * math.exp(-1.0))
        self.assertAlmostEqual(corrected[2], 700.0, delta=0.1)

    def test_zero_discharge_lands_on_the_gauge_zero(self) -> None:
        rating = RatingCurve(a=356.689591, b=1.586085, h0_cm=62.831)
        stages = staff_stage_cm([0.0, 1e-6], rating)
        self.assertAlmostEqual(stages[0], 62.831)
        self.assertGreater(stages[1], rating.h0_cm)
        self.assertTrue(all(isinstance(stage, float) and stage == stage for stage in stages))

    def test_muskingum_coefficients_stay_non_negative_below_and_above_bankfull(self) -> None:
        rating = RatingCurve(a=356.689591, b=1.586085, h0_cm=62.831)
        self.assertLess(stage_from_discharge_cm(2_000.0, rating), 800.0)
        self.assertGreater(stage_from_discharge_cm(20_000.0, rating), 800.0)
        for discharge in (2_000.0, 20_000.0):
            for length in (100_000.0, 160_000.0):
                scheme = muskingum_cunge(length, discharge, 500.0, 0.057925, 0.00025, rating=rating)
                self.assertAlmostEqual(scheme.c0 + scheme.c1 + scheme.c2, 1.0)
                self.assertGreaterEqual(scheme.c0, 0.0)
                self.assertGreaterEqual(scheme.c1, 0.0)
                self.assertGreaterEqual(scheme.c2, 0.0)

    def test_higher_roughness_and_floodplain_slow_the_wave(self) -> None:
        fast = muskingum_cunge(100_000.0, 12_000.0, 500.0, 0.035, 0.00025)
        slow = muskingum_cunge(100_000.0, 12_000.0, 500.0, 0.055, 0.00025)
        fast_travel = fast.cells * fast.storage_s
        slow_travel = slow.cells * slow.storage_s
        self.assertGreater(slow_travel, fast_travel)
        flooded = muskingum_cunge(
            100_000.0,
            12_000.0,
            500.0,
            0.055,
            0.00025,
            rating=RatingCurve(a=80.0, b=1.6, h0_cm=0.0),
        )
        self.assertGreater(flooded.cells * flooded.storage_s, slow_travel)

    def test_manning_depth_grows_with_discharge(self) -> None:
        low = manning_depth_m(500.0, 500.0, 0.035, 0.00025)
        high = manning_depth_m(5_000.0, 500.0, 0.035, 0.00025)
        self.assertGreater(high, low)
        self.assertGreater(low, 0.0)


if __name__ == "__main__":
    unittest.main()
