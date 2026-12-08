#!/usr/bin/env python3
"""Reproducible cost accounting scenarios using the PICK cost model (stdlib only)."""
from __future__ import annotations

import csv
from dataclasses import asdict, replace
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from pick.costs_final import Network, Parameters, evaluate, break_even

OUT = ROOT / "outputs" / "costs_final"
KEYS = ["vinted_go", "kmeans_snapped_k_ref", "candidate_shops"]


def read_inputs():
    with (OUT / "network_inputs.csv").open() as f:
        rows = list(csv.DictReader(f))
    networks = [Network(network=r["network"], label=r["label"], sites=int(r["sites"]),
                        coverage=float(r["coverage"]), roundtrip_min=float(r["roundtrip_min"]),
                        window=r["window"], coverage_400=float(r["coverage_400"])) for r in rows]
    return networks, rows


def write_csv(name, rows):
    if not rows:
        return
    with (OUT / name).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    config = json.loads((ROOT / "configs/cost_scenarios.json").read_text())
    p0 = Parameters(**{k: v["value"] for k, v in config["parameters"].items()})
    nets, source_rows = read_inputs()
    quality = {r["network"]: r["source_quality"] for r in source_rows}
    main = [next(n for n in nets if n.network == k) for k in KEYS]
    rows, be = [], []
    for n in nets:
        for scenario in config["scenarios"]:
            sid, label, overrides = scenario["id"], scenario["label"], scenario["overrides"]
            p = replace(p0, **overrides)
            rows.append({"network": n.network, "label": n.label, "source_quality": quality[n.network], "scenario": sid, "scenario_label": label,
                         "sites": n.sites, "coverage": n.coverage, "window": n.window,
                         **asdict(p), **evaluate(n, p)})
            be.append({"network": n.network, "label": n.label, "source_quality": quality[n.network], "scenario": sid, **break_even(n, p)})
    write_csv("scenario_results.csv", rows)
    write_csv("break_even.csv", be)
    grid = []
    for n in main:
        for td in [1, 2, 3, 5]:
            for vot in [8.16, 16.32, 24.48, 32.64]:
                for alpha in [0, .1, .25, .5, 1]:
                    for batch in [1, 2]:
                        p = replace(p0, doorstep_min=td, value_time=vot, walk_fraction=alpha, resident_batch=batch)
                        grid.append({"network": n.network, "doorstep_min": td, "value_time": vot,
                                     "walk_fraction": alpha, "resident_batch": batch, **evaluate(n, p)})
    write_csv("behavior_sensitivity.csv", grid)
    supply = []
    for n in main:
        for carrier_batch in [5, 10, 20]:
            for shop_fee in [0, .25, .5, .75, 1]:
                for shop_min in [.25, .75, 1.5]:
                    p = replace(p0, walk_fraction=.25, resident_batch=2, carrier_batch=carrier_batch,
                                shop_fee=shop_fee, shop_handling_min=shop_min)
                    supply.append({"network": n.network, "carrier_batch": carrier_batch,
                                   "shop_fee": shop_fee, "shop_handling_min": shop_min, **evaluate(n, p)})
    write_csv("supply_sensitivity.csv", supply)
    overhead = []
    for n in main:
        for daily in [100, 250, 500, 1000, 2000]:
            for adoption in [.25, .5, .75, 1]:
                p = replace(p0, fixed_daily=30, daily_parcels=daily, adoption=adoption)
                overhead.append({"network": n.network, "daily_parcels": daily, "adoption": adoption,
                                 "fixed_daily": 30, **evaluate(n, p), **break_even(n, p)})
    write_csv("fixed_overhead_sensitivity.csv", overhead)
    checks = []
    for n, s in zip(nets, source_rows):
        legacy = replace(p0, pickup_stop_min=0, shop_handling_min=0, shop_fee=0,
                         collection_min=0, walk_fraction=1, resident_batch=1)
        out = evaluate(n, legacy)
        checks.append({"network": n.network, "reconstructed_legacy_total": out["resource_cost"],
                       "published_legacy_total": float(s["legacy_total_usd"]),
                       "difference_usd": out["resource_cost"] - float(s["legacy_total_usd"])})
    write_csv("legacy_reconciliation.csv", checks)
    assert max(abs(r["difference_usd"]) for r in checks) < .011
    write_csv("parameter_register.csv", [{"parameter": k, **v} for k, v in config["parameters"].items()])
    metadata = {"base_year": config["base_year"], "normalization_parcels": p0.parcels,
                "spatial_basis": "Published parcel-population summaries; 800 m one-way cutoff; 1.2 m/s",
                "scenario_count": len(rows), "behavior_grid_rows": len(grid), "supply_grid_rows": len(supply),
                "fixed_cost_grid_rows": len(overhead),
                "max_legacy_reconciliation_error_usd": max(abs(r["difference_usd"]) for r in checks),
                "raw_distance_matrix_used": False,
                "interpretation": "Illustrative partial last-mile model; neither actual prices nor a demand forecast."}
    (OUT / "run_summary.json").write_text(json.dumps(metadata, indent=2) + "\n")
    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    run()
