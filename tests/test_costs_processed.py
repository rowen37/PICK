"""Small matrix fixtures verify weighted means, availability and input guards."""
import csv
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
import pandas as pd

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/costs_from_processed.py"
spec = importlib.util.spec_from_file_location("costs_from_processed", SCRIPT)
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


class ProcessedCostTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.processed = self.root / "processed"
        self.processed.mkdir()
        self.output = self.root / "output"
        # Shared point ID is repeated across models, with identical matrix
        # columns but deliberately different model-specific population weights.
        self.ids = ["shared", "b2", "shared", "p2"]
        self.site_ids = ["v1", "v2", "s1", "s2", "inactive"]
        self.matrix = np.array([[400, 800, 400, np.inf],
                                [np.inf, np.inf, np.inf, 800],
                                [100, 600, 100, 400],
                                [300, 300, 300, 300],
                                [0, 0, 0, 0]], dtype=float)
        self.write_matrix()
        pd.DataFrame({"point_id": self.ids, "model": ["block", "block", "parcel", "parcel"],
                      "weight": [1, 3, 3, 1]}).to_csv(self.processed / "demand_points.csv", index=False)
        self.sites = pd.DataFrame({"site_id": self.site_ids, "source": ["vinted", "vinted", "shop", "shop", "shop"],
                                  "active": ["True", "True", "True", "True", "False"],
                                  "open_wed_noon": ["True", None, None, "False", "True"],
                                  "open_wed_evening": ["True", "True", "True", "True", "True"],
                                  "open_sat_noon": ["False", "False", "False", "False", "True"]})
        # Duplicate candidate metadata must not inflate actual site counts.
        pd.concat([self.sites, self.sites.iloc[[2]]]).to_csv(self.processed / "sites.csv", index=False)
        pd.DataFrame({"model": ["block", "block", "parcel", "parcel"], "k": [2, 2, 2, 2],
                      "nearest_shop_id": ["s1", "s1", "s2", "s2"]}).to_csv(self.processed / "ideal_points.csv", index=False)

    def write_matrix(self, cutoff=800):
        np.savez_compressed(self.processed / "distances.npz", matrix=self.matrix)
        (self.processed / "distances_index.json").write_text(json.dumps(
            {"sites": self.site_ids, "demand": self.ids, "cutoff_m": cutoff}))

    def run_adapter(self, **kwargs):
        provenance = adapter.build_costs(self.processed, self.output, **kwargs)
        with (self.output / "network_inputs.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        return provenance, rows

    def row(self, rows, network="vinted_go", model="block", threshold=400, window="any time", policy="not_applied"):
        matches = [r for r in rows if r["network"] == network and r["model"] == model
                   and float(r["threshold_m"]) == threshold and r["window"] == window and r["hours_policy"] == policy]
        self.assertEqual(len(matches), 1)
        return matches[0]

    def test_inclusive_boundaries_and_weighted_conditional_means(self):
        provenance, rows = self.run_adapter()
        inner = self.row(rows)
        outer = self.row(rows, threshold=800)
        self.assertAlmostEqual(float(inner["coverage"]), 0.25)
        self.assertAlmostEqual(float(inner["mean_oneway_m"]), 400)
        self.assertAlmostEqual(float(outer["coverage"]), 1)
        self.assertAlmostEqual(float(outer["mean_oneway_m"]), 700)
        self.assertAlmostEqual(float(outer["roundtrip_min"]), 1400 / 72)
        self.assertEqual(provenance["population_total_by_model"], {"block": 4, "parcel": 4})
        self.assertEqual(provenance["network_input_rows"], 2 * 4 * 7 * 2)
        self.assertEqual(provenance["scenario_rows"], 2 * 4 * 7 * 2 * 3)

    def test_pmedian_matches_original_heuristic_and_keeps_a_fixed_subset(self):
        matrix = np.array([[10, 100, 100], [100, 10, 100], [90, 90, 90]], dtype=float)
        self.assertEqual(adapter._p_median(matrix, ["s1", "s2", "s3"], np.ones(3), 1, 1600), ["s1"])
        self.assertEqual(set(adapter._p_median(matrix, ["s1", "s2", "s3"], np.ones(3), 2, 1600)), {"s1", "s2"})
        _, rows = self.run_adapter()
        selected = self.row(rows, network="p_median_k_ref", threshold=800)
        confirmed = self.row(rows, network="p_median_k_ref", threshold=800,
                             window="wed_noon", policy="confirmed_only")
        self.assertEqual(selected["sites"], "2")
        self.assertEqual(set(json.loads(selected["selected_sites"])), {"s1", "s2"})
        self.assertEqual(confirmed["sites"], "0")
        self.assertEqual(confirmed["nominal_k"], "2")

    def test_population_models_use_their_own_weights_and_sites(self):
        _, rows = self.run_adapter()
        parcel = self.row(rows, model="parcel", threshold=800)
        self.assertAlmostEqual(float(parcel["mean_oneway_m"]), 500)
        block_shop = self.row(rows, network="kmeans_snapped_k_ref", threshold=800)
        parcel_shop = self.row(rows, network="kmeans_snapped_k_ref", model="parcel", threshold=800)
        self.assertAlmostEqual(float(block_shop["mean_oneway_m"]), 475)
        self.assertAlmostEqual(float(parcel_shop["mean_oneway_m"]), 300)
        self.assertEqual(json.loads(block_shop["selected_sites"]), ["s1"])
        self.assertEqual(block_shop["sites"], "1")
        self.assertEqual(block_shop["nominal_k"], "2")

    def test_unknown_hours_policy_and_closed_network_fallback(self):
        _, rows = self.run_adapter()
        optimistic = self.row(rows, model="parcel", threshold=800, window="wed_noon", policy="unknown_hours_open")
        confirmed = self.row(rows, model="parcel", threshold=800, window="wed_noon", policy="confirmed_only")
        self.assertEqual(float(optimistic["coverage"]), 1)
        self.assertEqual(float(confirmed["coverage"]), 0.75)
        self.assertEqual(confirmed["sites"], "1")
        closed = self.row(rows, threshold=800, window="sat_noon", policy="confirmed_only")
        self.assertEqual(float(closed["coverage"]), 0)
        self.assertEqual(float(closed["mean_oneway_m"]), 0)
        with (self.output / "scenario_results.csv").open() as stream:
            result = next(r for r in csv.DictReader(stream) if r["network"] == "vinted_go"
                          and r["model"] == "block" and r["window"] == "sat_noon")
        self.assertEqual(float(result["provider_cost"]), float(result["baseline"]))
        self.assertEqual(float(result["resident_hours"]), 0)

    def test_active_false_is_not_truthy_and_duplicates_do_not_inflate_counts(self):
        provenance, rows = self.run_adapter()
        candidates = self.row(rows, network="candidate_shops", threshold=800)
        self.assertEqual(candidates["sites"], "2")
        self.assertNotIn("inactive", json.loads(candidates["selected_sites"]))
        self.assertEqual(provenance["deduplicated_site_rows"], 1)
        self.assertEqual(candidates["source_quality"], "exact_recomputed_matrix")

    def test_parameters_and_provenance_follow_configuration(self):
        config = json.loads((adapter.ROOT / "configs/cost_scenarios.json").read_text())
        config["parameters"]["parcels"]["value"] = 200
        for s in config["scenarios"]:
            if s["id"] == "linked":
                s["overrides"]["walk_fraction"] = 0.4
        path = self.root / "costs.json"
        path.write_text(json.dumps(config))
        provenance, _ = self.run_adapter(config_path=path)
        with (self.output / "scenario_results.csv").open() as stream:
            row = next(r for r in csv.DictReader(stream) if r["scenario"] == "linked")
        self.assertEqual(float(row["parcels"]), 200)
        self.assertEqual(float(row["walk_fraction"]), 0.4)
        self.assertEqual(len(provenance["sources"]["distances.npz"]["sha256"]), 64)
        self.assertTrue(provenance["run_utc"].endswith("+00:00"))

    def test_threshold_beyond_raw_cutoff_is_rejected_before_outputs(self):
        self.write_matrix(cutoff=400)
        with self.assertRaisesRegex(ValueError, "threshold.*cutoff"):
            self.run_adapter()
        self.assertFalse(self.output.exists())

    def test_duplicate_shared_id_with_different_distances_is_rejected(self):
        self.matrix[0, 2] = 399
        self.write_matrix()
        with self.assertRaisesRegex(ValueError, "Conflicting duplicate demand"):
            self.run_adapter()

    def test_missing_demand_id_and_nonpositive_model_total_are_rejected(self):
        path = self.processed / "demand_points.csv"
        data = pd.read_csv(path)
        data.loc[0, "point_id"] = "missing"
        data.to_csv(path, index=False)
        with self.assertRaisesRegex(ValueError, "absent from the matrix"):
            self.run_adapter()
        data.loc[0, "point_id"] = "shared"
        data.loc[data["model"] == "block", "weight"] = 0
        data.to_csv(path, index=False)
        with self.assertRaisesRegex(ValueError, "positive total weight"):
            self.run_adapter()

    def test_negative_weights_and_within_model_duplicates_are_rejected(self):
        path = self.processed / "demand_points.csv"
        data = pd.read_csv(path)
        data.loc[0, "weight"] = -1
        data.to_csv(path, index=False)
        with self.assertRaisesRegex(ValueError, "nonnegative"):
            self.run_adapter()
        data.loc[0, "weight"] = 1
        data.loc[1, "point_id"] = "shared"
        data.to_csv(path, index=False)
        with self.assertRaisesRegex(ValueError, "within a population model"):
            self.run_adapter()

    def test_missing_selected_shop_and_invalid_matrix_values_are_rejected(self):
        path = self.processed / "ideal_points.csv"
        data = pd.read_csv(path)
        data.loc[0, "nearest_shop_id"] = "missing"
        data.to_csv(path, index=False)
        with self.assertRaisesRegex(ValueError, "candidate-shop metadata"):
            self.run_adapter()
        data.loc[0, "nearest_shop_id"] = "s1"
        data.to_csv(path, index=False)
        self.matrix[0, 0] = np.nan
        self.write_matrix()
        with self.assertRaisesRegex(ValueError, "nonnegative finite"):
            self.run_adapter()


if __name__ == "__main__":
    unittest.main()
