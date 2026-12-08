"""Accounting identities and boundary cases for the standalone final model."""
from dataclasses import replace
import math
import unittest

from pick.costs_final import Network, Parameters, break_even, evaluate


class FinalCostTests(unittest.TestCase):
    def setUp(self):
        self.network = Network("example", "Example", 4, 0.5, 12, coverage_400=0.3)
        self.p = Parameters(carrier_wage=30, doorstep_min=4, pickup_stop_min=6,
                            carrier_batch=6, shop_wage=24, shop_handling_min=1,
                            shop_fee=0.7, value_time=18, walk_fraction=0.5,
                            resident_batch=2, collection_min=2, adoption=0.8,
                            fixed_daily=20, daily_parcels=1000)

    def test_hand_calculated_accounts_and_distinct_shop_treatments(self):
        r = evaluate(self.network, self.p)
        self.assertAlmostEqual(r["pickup_parcels"], 40)
        self.assertAlmostEqual(r["fallback_parcels"], 60)
        self.assertAlmostEqual(r["baseline"], 200)
        self.assertAlmostEqual(r["carrier_cost"], 140)
        self.assertAlmostEqual(r["resident_hours"], 160 / 60)
        self.assertAlmostEqual(r["resident_cost"], 48)
        self.assertAlmostEqual(r["shop_resource"], 16)
        self.assertAlmostEqual(r["shop_compensation"], 28)
        self.assertAlmostEqual(r["fixed_allocated"], 2)
        self.assertAlmostEqual(r["provider_cost"], 170)
        self.assertAlmostEqual(r["resource_cost"], 206)
        self.assertAlmostEqual(r["provider_savings"], 30)
        self.assertAlmostEqual(r["resource_savings"], -6)

    def test_shop_fee_is_a_transfer_not_a_second_resource_cost(self):
        first = evaluate(self.network, self.p)
        fee = evaluate(self.network, replace(self.p, shop_fee=1.7))
        self.assertAlmostEqual(fee["provider_cost"] - first["provider_cost"], 40)
        self.assertEqual(fee["resource_cost"], first["resource_cost"])
        labor = evaluate(self.network, replace(self.p, shop_handling_min=2))
        self.assertAlmostEqual(labor["resource_cost"] - first["resource_cost"], 16)
        self.assertEqual(labor["provider_cost"], first["provider_cost"])

    def test_zero_adoption_keeps_open_network_fixed_cost(self):
        r = evaluate(self.network, replace(self.p, adoption=0))
        self.assertEqual(r["pickup_parcels"], 0)
        self.assertEqual(r["resident_hours"], 0)
        self.assertEqual(r["provider_cost"], r["baseline"] + 2)
        self.assertEqual(r["resource_cost"], r["baseline"] + 2)

    def test_closed_network_exactly_matches_doorstep(self):
        r = evaluate(Network("none", "No pickup", 0, 0, 0), self.p)
        self.assertEqual(r["fixed_allocated"], 0)
        self.assertEqual(r["provider_cost"], r["baseline"])
        self.assertEqual(r["resource_cost"], r["baseline"])

    def test_full_coverage_and_adoption_remove_fallback(self):
        r = evaluate(replace(self.network, coverage=1), replace(self.p, adoption=1))
        self.assertEqual(r["fallback_parcels"], 0)
        self.assertEqual(r["fallback_carrier_cost"], 0)

    def test_parcel_normalization_scales_all_costs_and_hours(self):
        first = evaluate(self.network, self.p)
        doubled = evaluate(self.network, replace(self.p, parcels=200))
        for key, value in first.items():
            with self.subTest(key=key):
                factor = 1 if key == "pickup_share" else 2
                self.assertAlmostEqual(doubled[key], factor * value)

    def test_higher_daily_volume_reduces_only_fixed_allocation(self):
        first = evaluate(self.network, self.p)
        second = evaluate(self.network, replace(self.p, daily_parcels=2000))
        self.assertEqual(second["fixed_allocated"], 1)
        self.assertEqual(second["carrier_cost"], first["carrier_cost"])
        self.assertEqual(second["resident_cost"], first["resident_cost"])
        self.assertEqual(second["provider_cost"], first["provider_cost"] - 1)

    def test_resident_batching_does_not_reduce_carrier_or_shop_work(self):
        first = evaluate(self.network, self.p)
        second = evaluate(self.network, replace(self.p, resident_batch=4))
        self.assertAlmostEqual(second["resident_hours"], first["resident_hours"] / 2)
        for key in ("carrier_cost", "shop_resource", "shop_compensation", "fallback_parcels"):
            self.assertEqual(second[key], first[key])

    def test_fully_chained_trips_keep_collection_time(self):
        r = evaluate(self.network, replace(self.p, walk_fraction=0))
        self.assertAlmostEqual(r["resident_hours"], 40 * 2 / 2 / 60)

    def test_break_even_thresholds_reproduce_equality(self):
        b = break_even(self.network, self.p)
        cases = (("doorstep_min", "required_doorstep_min_resource", "resource_savings"),
                 ("walk_fraction", "max_walk_fraction_resource", "resource_savings"),
                 ("shop_fee", "max_shop_fee_provider", "provider_savings"),
                 ("daily_parcels", "minimum_daily_volume_provider", "provider_savings"),
                 ("adoption", "minimum_adoption_provider", "provider_savings"))
        for field, key, savings in cases:
            with self.subTest(threshold=key):
                r = evaluate(self.network, replace(self.p, **{field: b[key]}))
                self.assertAlmostEqual(r[savings], 0, places=10)

    def test_no_fixed_cost_has_no_positive_adoption_threshold(self):
        b = break_even(self.network, replace(self.p, fixed_daily=0))
        self.assertEqual(b["minimum_adoption_provider"], 0)
        self.assertEqual(b["minimum_daily_volume_provider"], 0)

    def test_infeasible_provider_break_even_is_explicit(self):
        expensive = break_even(self.network, replace(self.p, shop_fee=5))
        self.assertIsNone(expensive["minimum_daily_volume_provider"])
        self.assertIsNone(expensive["minimum_adoption_provider"])
        overhead = break_even(self.network, replace(self.p, fixed_daily=1000))
        self.assertIsNone(overhead["minimum_adoption_provider"])
        self.assertGreater(overhead["minimum_adoption_provider_raw"], 1)

    def test_raw_walking_limits_are_not_silently_clipped(self):
        low = break_even(self.network, replace(self.p, doorstep_min=0))
        high = break_even(self.network, replace(self.p, doorstep_min=20))
        self.assertLess(low["max_walk_fraction_resource"], 0)
        self.assertGreater(high["max_walk_fraction_resource"], 1)

    def test_undefined_thresholds_do_not_produce_infinity_or_nan(self):
        b = break_even(self.network, replace(self.p, adoption=0))
        self.assertIsNone(b["required_doorstep_min_resource"])
        self.assertIsNone(b["max_shop_fee_provider"])
        self.assertIsNone(b["minimum_daily_volume_provider"])
        self.assertIsNone(break_even(self.network, replace(self.p, value_time=0))["max_walk_fraction_resource"])
        for value in b.values():
            self.assertTrue(value is None or math.isfinite(value))

    def test_invalid_parameters_are_rejected(self):
        for field, value in (("parcels", 0), ("carrier_wage", 0), ("daily_parcels", 0),
                             ("resident_batch", 0.5), ("carrier_batch", 0),
                             ("walk_fraction", 1.01), ("adoption", -0.1),
                             ("shop_fee", -1), ("collection_min", float("nan")),
                             ("fixed_daily", float("inf")), ("shop_wage", True)):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                replace(self.p, **{field: value})

    def test_invalid_networks_are_rejected(self):
        for change in ({"coverage": 1.01}, {"coverage": float("nan")},
                       {"roundtrip_min": -1}, {"sites": 0}, {"sites": 1.5},
                       {"coverage_400": 0.8}, {"network": ""}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                replace(self.network, **change)


if __name__ == "__main__":
    unittest.main()
