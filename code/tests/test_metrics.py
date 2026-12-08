"""Tests for the access metrics: choice, baseline deltas, decay, weekly hours, knee."""
import unittest

import numpy as np
import pandas as pd

from pick import access, hours, metrics


def toy_distances() -> access.Distances:
    return access.Distances(
        np.array([[5.0, np.inf], [7.0, 3.0]]), sites=["s1", "s2"], demand=["d1", "d2"]
    )


def toy_demand(weights=(100.0, 300.0)) -> pd.DataFrame:
    return pd.DataFrame({"point_id": ["d1", "d2"], "weight": list(weights)})


class ChoiceTests(unittest.TestCase):
    def setUp(self):
        self.distances = toy_distances()
        self.demand = toy_demand()

    def test_choice_needs_two_sites(self):
        self.assertEqual(0.0, metrics.choice_share(self.distances, ["s1"], self.demand, 10))

    def test_choice_counts_points_with_two_reachable_sites(self):
        # d1 reaches both sites, d2 only s2: 100 of 400 residents have a choice
        self.assertAlmostEqual(0.25, metrics.choice_share(self.distances, ["s1", "s2"], self.demand, 10))


class BaselineDeltaTests(unittest.TestCase):
    def setUp(self):
        self.distances = toy_distances()
        self.demand = toy_demand()

    def test_newly_covered_and_savings(self):
        delta = metrics.baseline_delta(self.distances, ["s1"], ["s1", "s2"], self.demand, [5])
        self.assertEqual(300.0, delta["newly_covered_5"])  # d2 was unreachable, now 3 m away
        self.assertEqual(0.0, delta["median_saved_m_5"])  # d1 gains nothing

    def test_no_regression_when_baseline_is_the_network(self):
        delta = metrics.baseline_delta(self.distances, ["s1"], ["s1"], self.demand, [5])
        self.assertEqual(0.0, delta["newly_covered_5"])


class DecayTests(unittest.TestCase):
    def test_population_weighted_decay(self):
        distances = toy_distances()
        demand = toy_demand((100.0, 300.0))
        # d1: e^{-0.5} + e^{-0.7}; d2: e^{-0.3}; weighted by population
        expected = (100 * (np.exp(-0.5) + np.exp(-0.7)) + 300 * np.exp(-0.3)) / 400
        self.assertAlmostEqual(expected, metrics.decay_access(distances, ["s1", "s2"], demand, 0.1), places=9)

    def test_unreachable_sites_do_not_explode(self):
        distances = toy_distances()
        self.assertTrue(np.isfinite(metrics.decay_access(distances, ["s1"], toy_demand(), 0.1)))


class WeeklyHoursTests(unittest.TestCase):
    def setUp(self):
        self.distances = access.Distances(np.array([[10.0, np.inf]]), sites=["s1"], demand=["d1", "d2"])
        self.demand = toy_demand()
        self.sites = pd.DataFrame({
            "site_id": ["s1"],
            "hours_json": [hours.to_json({0: [(540, 1020)]})],  # Monday 09:00-17:00
        })

    def test_hours_reach_only_points_within_threshold(self):
        per_point = metrics.weekly_open_hours(self.distances, self.sites, ["s1"], self.demand, 20)
        self.assertAlmostEqual(8.0, per_point[0])
        self.assertEqual(0.0, per_point[1])

    def test_unknown_open_counts_always_open(self):
        sites = pd.DataFrame({"site_id": ["s1"], "hours_json": [""]})
        per_point = metrics.weekly_open_hours(self.distances, sites, ["s1"], self.demand, 20, unknown_open=True)
        self.assertAlmostEqual(168.0, per_point[0])

    def test_confirmed_only_ignores_unknown_hours(self):
        sites = pd.DataFrame({"site_id": ["s1"], "hours_json": [""]})
        per_point = metrics.weekly_open_hours(self.distances, sites, ["s1"], self.demand, 20)
        self.assertEqual(0.0, per_point.sum())


class WeightedMedianTests(unittest.TestCase):
    def test_weighted_median(self):
        self.assertEqual(2.0, metrics.weighted_median([1, 2, 3], [1, 1, 2]))
        self.assertEqual(1.0, metrics.weighted_median([1, 2], [3, 1]))


if __name__ == "__main__":
    unittest.main()
