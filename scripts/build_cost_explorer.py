#!/usr/bin/env python3
"""Build the offline, editable cost explorer from the exact saved inputs.

Run: python scripts/build_cost_explorer.py [--recomputed]
The HTML embeds its data, styles, calculations, and Python-model reference checks.
No browser libraries, network requests, or package installations are required.
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, replace
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from pick.costs_final import Network, Parameters, evaluate, break_even

NETWORK_KEYS = [
    "vinted_go", "kmeans_snapped_k_ref", "candidate_shops",
    "vinted_go@wed_noon", "vinted_go@wed_evening", "vinted_go@sat_noon",
]
LABELS = {
    "vinted_go": "Observed Vinted Go · 17 sites · any time",
    "kmeans_snapped_k_ref": "Modeled K-means shops · 17 sites",
    "candidate_shops": "All candidate shops · 68 sites",
    "vinted_go@wed_noon": "Observed Vinted Go · Wednesday noon",
    "vinted_go@wed_evening": "Observed Vinted Go · Wednesday 6 pm",
    "vinted_go@sat_noon": "Observed Vinted Go · Saturday noon",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recomputed", action="store_true", help="Use the refreshed matrix-based public-data results")
    args = parser.parse_args()
    out = ROOT / ("outputs/costs_recomputed" if args.recomputed else "outputs/costs_final")
    input_path = out / "network_inputs.csv"
    config_path = ROOT / "configs/cost_scenarios.json"
    provenance = json.loads((out / ("provenance.json" if args.recomputed else "input_provenance.json")).read_text())
    input_hash = hashlib.sha256(input_path.read_bytes()).hexdigest()
    expected_hash = provenance["outputs"]["network_inputs.csv"]["sha256"] if args.recomputed else provenance["output"]["sha256"]
    if input_hash != expected_hash:
        raise ValueError("Network input hash differs from its provenance record; rebuild the inputs first")
    config = json.loads(config_path.read_text())
    if config["base_year"] != 2023:
        raise ValueError("Review explorer labels before changing the 2023 monetary base")
    defaults = Parameters(**{k: v["value"] for k, v in config["parameters"].items()})
    if defaults.parcels != 100:
        raise ValueError("Explorer presentation is normalized to 100 parcels")
    with input_path.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    networks = []
    network_meta = {}
    if args.recomputed:
        if config != provenance["cost_configuration"]:
            raise ValueError("Cost settings differ from the recomputed run; rebuild the cost results first")
        names = {"vinted_go": "Observed Vinted Go", "p_median_k_ref": "Modeled p-median shops", "kmeans_snapped_k_ref": "Modeled K-means shops", "candidate_shops": "All candidate shops"}
        windows = {"any time": "any time", "wed_noon": "Wed noon", "wed_evening": "Wed 6 pm", "sat_noon": "Sat noon"}
        selected = []
        for source in names:
            for threshold in (800, 400):
                matches = [r for r in rows if r["network"] == source and r["model"] == "parcel" and r["window"] == "any time" and r["hours_policy"] == "not_applied" and int(r["threshold_m"]) == threshold]
                if len(matches) != 1:
                    raise ValueError(f"Expected one parcel-model row: {source}/{threshold}")
                selected.extend(matches)
        for window in ("wed_noon", "wed_evening", "sat_noon"):
            matches = [r for r in rows if r["network"] == "vinted_go" and r["model"] == "parcel" and r["window"] == window and r["hours_policy"] == "unknown_hours_open" and int(r["threshold_m"]) == 800]
            if len(matches) != 1:
                raise ValueError(f"Expected one Vinted window row: {window}")
            selected.extend(matches)
        for row in selected:
            source, threshold, window = row["network"], int(row["threshold_m"]), row["window"]
            key = f"{source}@{threshold}m@{window.replace(' ', '_')}"
            sites = int(row["sites"])
            label = f"{names[source]} · {sites} sites · {threshold} m · {windows[window]}"
            network = Network(network=key, label=label, sites=sites, coverage=float(row["coverage"]), roundtrip_min=float(row["roundtrip_min"]), window=window)
            if row["source_quality"] != "exact_recomputed_matrix":
                raise ValueError(f"Unexpected source quality for {key}")
            if len(set(json.loads(row["selected_sites"]))) != sites:
                raise ValueError(f"Selected-site count mismatch for {key}")
            if not math.isclose(network.roundtrip_min, 2 * float(row["mean_oneway_m"]) / (60 * provenance["walk_speed_m_per_s"]), abs_tol=1e-9):
                raise ValueError(f"Walking means do not reconcile for {key}")
            if not math.isclose(network.coverage, float(row["covered_population"]) / float(row["population_total"]), abs_tol=1e-12):
                raise ValueError(f"Coverage does not reconcile for {key}")
            networks.append(network)
            network_meta[key] = {"source_network": source, "threshold_m": threshold, "model": "parcel", "hours_policy": row["hours_policy"], "nominal_k": int(row["nominal_k"]) if row["nominal_k"] else None}
        run_date = datetime.fromisoformat(provenance["run_utc"]).astimezone(ZoneInfo("America/New_York")).strftime("%d %b %Y")
        presentation = {
            "basis": "Recomputed public data", "badge": f"Recomputed public data | {run_date}",
            "report": "PICK_Cost_Recomputed_Report.pdf", "default_network": networks[0].network,
            "spatial_note": "Coverage is access, not observed adoption. These parcel-population results were recalculated from the rebuilt pedestrian distance matrix and residential weights at 1.2 m/s. Each option uses its stated 400 m or 800 m one-way cutoff; the embedded calculator uses those exact saved summaries and does not reroute trips or move sites. Time-window options treat unknown hours as open. Any-time options do not imply continuous opening. Candidate, p-median, and K-means shop networks are hypothetical. K-means uses 16 unique shops after snapping 18 centers; p-median uses 18 shops and is a heuristic, not a proof of global or cost optimality.",
        }
    else:
        if len({row["network"] for row in rows}) != len(rows):
            raise ValueError("Network identifiers must be unique")
        by_id = {row["network"]: row for row in rows}
        for key in NETWORK_KEYS:
            row = by_id[key]
            network = Network(network=key, label=LABELS[key], sites=int(row["sites"]), coverage=float(row["coverage"]), coverage_400=float(row["coverage_400"]), roundtrip_min=float(row["roundtrip_min"]), window=row["window"])
            if row["source_quality"] != "legacy_population_weighted_800m_aggregate":
                raise ValueError(f"Unexpected source quality for {key}")
            reconstructed = network.coverage * network.roundtrip_min * 100 * 16.32 / 60
            if not math.isclose(reconstructed, float(row["legacy_resident_cost_usd"]), abs_tol=1e-9):
                raise ValueError(f"Walking input does not reconcile for {key}")
            networks.append(network)
            network_meta[key] = {"source_network": key.split("@")[0], "threshold_m": 800, "model": "parcel", "hours_policy": "historical_unknown_hours_open"}
        presentation = {
            "basis": "Published snapshot · 17-site benchmark", "badge": "Historical 17-site snapshot",
            "report": "PICK_Cost_Final_Report.pdf", "default_network": "vinted_go",
            "spatial_note": "Coverage is access, not observed adoption. This historical 17-site Vinted benchmark retains the published population-weighted 800 m summaries at 1.2 m/s. Its point-level distance matrix is not part of this snapshot; walking means were recovered from saved totals. This calculator cannot change the cutoff or site locations, reroute trips, or measure neighborhood-level equity. Unknown hours were treated as open. Candidate and K-means shops are hypothetical. Refreshed matrix-based results dated 29 November 2026 are supplied in the separate recomputed explorer; they do not replace this frozen benchmark.",
        }
    presets = [s for s in config["scenarios"] if s["id"] in ("dedicated", "linked", "linked_batched")]
    if {s["id"] for s in presets} != {"dedicated", "linked", "linked_batched"}:
        raise ValueError("Three trip-pattern presets are required")
    checks = []
    checks_overrides = [s["overrides"] for s in presets] + [
        {"adoption": .25, "fixed_daily": 30, "daily_parcels": 100},
        {"doorstep_min": 6, "walk_fraction": 0, "resident_batch": 2,
         "value_time": 32.64, "carrier_batch": 20, "shop_fee": 1, "shop_handling_min": 1.5},
    ]
    for network in networks:
        for overrides in checks_overrides:
            p = replace(defaults, **overrides)
            checks.append({"network": network.network, "parameters": asdict(p),
                           "expected": evaluate(network, p), "break_even": break_even(network, p)})
    payload = {
        "base_year": config["base_year"], "defaults": asdict(defaults),
        "parameters": config["parameters"], "networks": [{**asdict(n), **network_meta[n.network]} for n in networks],
        "presentation": presentation,
        "presets": presets, "checks": checks,
        "provenance": {"network_input_sha256": input_hash,
                       "configuration_sha256": hashlib.sha256(config_path.read_bytes()).hexdigest(),
                       "coverage_thresholds_m": [400, 800] if args.recomputed else [800], "walk_speed_m_s": 1.2,
                       "point_level_distance_matrix_used": args.recomputed,
                       "run_utc": provenance.get("run_utc"),
                       "source_quality": "exact_recomputed_matrix" if args.recomputed else "legacy_population_weighted_800m_aggregate"},
    }
    template = (ROOT / "scripts/cost_explorer_template.html").read_text()
    if template.count("__PICK_DATA__") != 1:
        raise ValueError("Expected exactly one data placeholder")
    embedded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    embedded = embedded.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    html = template.replace("__PICK_DATA__", embedded)
    if len(html.encode()) >= 1_000_000:
        raise ValueError("Explorer must remain below 1 MB")
    destination = out / "Cost_Explorer.html"
    destination.write_text(html, encoding="utf-8")
    print(f"Built {destination} ({len(html.encode()):,} bytes)")
    print(f"Validated {len(networks)} networks; embedded {len(checks)} exact Python-model checks.")


if __name__ == "__main__":
    main()
