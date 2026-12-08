"""Tests for the siting models: p-median, exact max coverage, and the random band."""
import unittest

import numpy as np
import pandas as pd

from pick import access, locate


def toy_cfg() -> dict:
    return {"costs": {"parcels": 100,
                      "bls_oes": {"mail_carrier_mean_hourly_usd": 30.0, "all_occupations_mean_hourly_usd": 40.0,
                                  "value_of_time_share_of_mean_wage": 0.5},
                      "doorstep_min_per_parcel": {"low": 1.0, "central": 2.0, "high": 3.0}},
            "thresholds_m": [400, 800],
            "metrics": {"walk_speed_m_per_s": 1.2}}


class PMedianTests(unittest.TestCase):
    def setUp(self):
        # s1 close to d1, s2 close to d2, s3 middling for everyone
        matrix = np.array([[10.0, 100.0, 100.0], [100.0, 10.0, 100.0], [90.0, 90.0, 90.0]])
        self.distances = access.Distances(matrix, sites=["s1", "s2", "s3"], demand=["d1", "d2", "d3"])
        self.weight = np.ones(3)

    def test_single_site_picks_a_population_centre(self):
        self.assertEqual(["s1"], locate.p_median(self.distances, ["s1", "s2", "s3"], ["d1", "d2", "d3"], self.weight, 1, 1600))

    def test_two_sites_split_the_demand(self):
        self.assertEqual({"s1", "s2"}, set(locate.p_median(self.distances, ["s1", "s2", "s3"], ["d1", "d2", "d3"], self.weight, 2, 1600)))

    def test_penalty_and_swap_fix_a_myopic_greedy_pick(self):
        # greedy grabs s4 (large early gains) even though it cannot reach d3; the swap phase
        # switches to s3 because unreachable demand costs the penalty
        matrix = np.array([[10.0, 10.0, np.inf], [90.0, 90.0, 90.0]])
        distances = access.Distances(matrix, sites=["s4", "s3"], demand=["d1", "d2", "d3"])
        chosen = locate.p_median(distances, ["s4", "s3"], ["d1", "d2", "d3"], np.ones(3), 1, 1600)
        self.assertEqual(["s3"], chosen)

    def test_empty_candidates(self):
        self.assertEqual([], locate.p_median(self.distances, [], ["d1"], np.ones(1), 1, 1600))


class ExactMaxCoverageTests(unittest.TestCase):
    def setUp(self):
        matrix = np.array([[5.0, np.inf, 8.0], [np.inf, 3.0, np.inf]])
        self.distances = access.Distances(matrix, sites=["s1", "s2"], demand=["d1", "d2", "d3"])
        self.weight = np.array([2.0, 1.0, 1.0])

    def test_optimum_picks_the_covering_site(self):
        chosen, optimum = locate.exact_max_coverage(self.distances, ["s1", "s2"], ["d1", "d2", "d3"], self.weight, 10, 1)
        self.assertEqual(["s1"], chosen)
        self.assertEqual(3.0, optimum)

    def test_second_site_covers_the_rest(self):
        chosen, optimum = locate.exact_max_coverage(self.distances, ["s1", "s2"], ["d1", "d2", "d3"], self.weight, 10, 2)
        self.assertEqual({"s1", "s2"}, set(chosen))
        self.assertEqual(4.0, optimum)

    def test_threshold_bounds_the_optimum(self):
        chosen, optimum = locate.exact_max_coverage(self.distances, ["s1", "s2"], ["d1", "d2", "d3"], self.weight, 4, 2)
        self.assertAlmostEqual(1.0, optimum)  # only d2 within 4 m of s2

    def test_no_reach_returns_empty(self):
        chosen, optimum = locate.exact_max_coverage(self.distances, ["s1"], ["d2"], self.weight[:1], 10, 1)
        self.assertEqual([], chosen)


class RandomBandTests(unittest.TestCase):
    def test_band_is_a_distribution(self):
        matrix = np.array([[5.0, np.inf], [np.inf, 3.0], [8.0, 8.0]])
        distances = access.Distances(matrix, sites=["s1", "s2", "s3"], demand=["d1", "d2"])
        weight = np.array([1.0, 1.0])
        rng = np.random.default_rng(0)
        mean, std = locate.random_band(distances, ["s1", "s2", "s3"], ["d1", "d2"], weight, 10, 1, 200, rng)
        self.assertTrue(0.0 < mean < 1.0)
        self.assertGreaterEqual(std, 0.0)

    def test_k_equal_to_pool_covers_the_same_thing_every_draw(self):
        matrix = np.array([[5.0, np.inf], [np.inf, 3.0]])
        distances = access.Distances(matrix, sites=["s1", "s2"], demand=["d1", "d2"])
        mean, std = locate.random_band(distances, ["s1", "s2"], ["d1", "d2"], np.ones(2), 10, 2, 50, np.random.default_rng(0))
        self.assertAlmostEqual(1.0, mean)
        self.assertAlmostEqual(0.0, std)


class CostTests(unittest.TestCase):
    def test_value_of_time_is_half_the_regional_wage(self):
        vot = __import__("pick.costs", fromlist=["value_of_time"]).value_of_time(toy_cfg())
        self.assertEqual({"low": 10.0, "central": 20.0, "high": 30.0}, vot)

    def test_doorstep_table_arithmetic(self):
        costs = __import__("pick.costs", fromlist=["doorstep_table"])
        table = costs.doorstep_table(toy_cfg())
        central = table[table["scenario"] == "central"].iloc[0]
        self.assertAlmostEqual(3.33, central["labour_hours"], places=2)  # 100 parcels x 2 min
        self.assertAlmostEqual(100.0, central["cost_usd"], places=1)  # 3.33 h x $30

    def test_pickup_splits_walking_and_residual_doorstep(self):
        costs = __import__("pick.costs", fromlist=["pickup_table"])
        matrix = np.array([[300.0, np.inf]])
        distances = access.Distances(matrix, sites=["s1"], demand=["d1", "d2"])
        demand = pd.DataFrame({"point_id": ["d1", "d2"], "weight": [100.0, 100.0]})
        table = costs.pickup_table(toy_cfg(), distances, demand, {"net": ["s1"]}, {"low": 10.0, "central": 20.0, "high": 30.0})
        row = table[table["network"] == "net"].iloc[0]
        self.assertAlmostEqual(0.5, row["parcel_share_walk"])
        # d1 walks 600 m round trip at 1.2 m/s = 8.33 min, for its 50 parcels: 6.94 h x $20
        self.assertAlmostEqual(138.89, row["walk_cost_usd_central"], places=1)
        # the other half keeps doorstep labour: 50 parcels x 2 min x $30
        self.assertAlmostEqual(50.0, row["doorstep_labour_cost_usd"], places=1)
        self.assertAlmostEqual(188.89, row["total_cost_usd_central"], places=1)


class SnappedShopsTests(unittest.TestCase):
    def setUp(self):
        self.ideal = pd.DataFrame({
            "site_id": ["c1", "c2"], "model": "parcel", "k": 2,
            "x": [0.0, 10.0], "y": [0.0, 0.0], "nearest_shop_id": ["s1", "s2"],
        })
        self.sites = pd.DataFrame({
            "site_id": ["s1", "s2", "s3"], "x": [1.0, 9.0, 100.0], "y": [0.0, 0.0, 100.0],
        })

    def test_any_time_pool_snaps_like_the_precomputed_columns(self):
        self.assertEqual(["s1", "s2"], locate.snapped_shops_in(self.ideal, "parcel", 2, ["s1", "s2", "s3"], self.sites))

    def test_restricted_pool_resnaps_to_nearest_open_shop(self):
        # the nearest shop of cluster 2 is closed in this window: its centre moves to s1
        self.assertEqual(["s1"], locate.snapped_shops_in(self.ideal, "parcel", 2, ["s1"], self.sites))

    def test_far_away_shop_host_both_centres_once(self):
        self.assertEqual(["s3"], locate.snapped_shops_in(self.ideal, "parcel", 2, ["s3"], self.sites))

    def test_empty_pool_or_missing_centres(self):
        self.assertEqual([], locate.snapped_shops_in(self.ideal, "parcel", 2, [], self.sites))
        self.assertEqual([], locate.snapped_shops_in(self.ideal, "parcel", 3, ["s1"], self.sites))


if __name__ == "__main__":
    unittest.main()
