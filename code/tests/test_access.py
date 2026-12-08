"""Tests for the distance-matrix layer and site-availability filters."""
import unittest

import numpy as np
import pandas as pd

from pick import access


def sites_frame(rows):
    return pd.DataFrame(rows, columns=["site_id", "source", "active", "open_wed_noon", "weight_x"])


class DistancesTests(unittest.TestCase):
    def setUp(self):
        self.distances = access.Distances(
            np.array([[5.0, np.inf], [7.0, 3.0]]), sites=["s1", "s2"], demand=["d1", "d2"]
        )

    def test_nearest_single_site(self):
        np.testing.assert_allclose([5.0, np.inf], self.distances.nearest(["s1"], ["d1", "d2"]))

    def test_nearest_across_sites(self):
        np.testing.assert_allclose([5.0, 3.0], self.distances.nearest(["s1", "s2"], ["d1", "d2"]))

    def test_nearest_with_no_sites_is_unreachable(self):
        np.testing.assert_allclose([np.inf, np.inf], self.distances.nearest([], ["d1", "d2"]))

    def test_nearest_site_labels(self):
        self.assertEqual(["s1", "s2"], self.distances.nearest_site(["s1", "s2"], ["d1", "d2"]))
        self.assertEqual([None], self.distances.nearest_site(["s1"], ["d2"]))
        self.assertEqual([None, None], self.distances.nearest_site([], ["d1", "d2"]))

    def test_within_counts_reachable_sites(self):
        np.testing.assert_array_equal([0, 1], self.distances.within(["s1", "s2"], ["d1", "d2"], 4.0))
        np.testing.assert_array_equal([1, 1], self.distances.within(["s1", "s2"], ["d1", "d2"], 6.0))
        np.testing.assert_array_equal([2, 1], self.distances.within(["s1", "s2"], ["d1", "d2"], 8.0))


class AvailabilityTests(unittest.TestCase):
    def setUp(self):
        self.sites = pd.DataFrame({
            "site_id": ["u1", "u2", "v1", "s1", "s2", "x1"],
            "source": ["usps", "usps", "vinted", "shop", "shop", "shop"],
            "active": [True, False, True, True, True, False],
            "open_wed_noon": [np.nan, True, True, True, np.nan, True],
            "open_wed_evening": [np.nan, True, False, np.nan, np.nan, False],
        })

    def test_any_time_takes_active_sites(self):
        self.assertEqual(["u1"], access.available_sites(self.sites, "usps"))

    def test_window_keeps_open_or_unknown_sites(self):
        self.assertEqual(["s1", "s2"], access.available_sites(self.sites, "shop", "wed_noon"))

    def test_window_with_confirmed_hours_only(self):
        kept = access.available_sites(self.sites, "shop", "wed_noon", unknown_open=False)
        self.assertEqual(["s1"], kept)

    def test_windows_for_builds_every_window(self):
        cfg = {"time_windows": [{"id": "wed_noon", "weekday": 2, "minute": 720}]}
        windows = access.windows_for(self.sites, "shop", cfg)
        self.assertEqual(["s1", "s2"], windows[None])
        # unknown hours count as open unless the caller asks for confirmed hours only
        self.assertEqual(["s1", "s2"], windows["wed_noon"])

    def test_windows_for_confirmed_hours_only(self):
        cfg = {"time_windows": [{"id": "wed_noon", "weekday": 2, "minute": 720}]}
        windows = access.windows_for(self.sites, "shop", cfg, unknown_open=False)
        self.assertEqual(["s1"], windows["wed_noon"])


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.distances = access.Distances(
            np.array([[5.0, np.inf], [250.0, 900.0]]), sites=["s1", "s2"], demand=["d1", "d2"]
        )
        self.demand = pd.DataFrame({"point_id": ["d1", "d2"], "weight": [100.0, 300.0]})

    def test_coverage_weights_the_population(self):
        stats = access.coverage(self.distances, ["s1"], self.demand, [400])
        self.assertEqual(1, stats["sites"])
        self.assertAlmostEqual(0.25, stats["covered_400"])
        self.assertAlmostEqual(0.25, stats["reached_share"])
        self.assertEqual(5.0, stats["median_m"])

    def test_empty_network_covers_nothing(self):
        stats = access.coverage(self.distances, [], self.demand, [400, 800])
        self.assertEqual(0.0, stats["covered_400"])
        self.assertEqual(0.0, stats["covered_800"])
        self.assertTrue(np.isnan(stats["median_m"]))


if __name__ == "__main__":
    unittest.main()
