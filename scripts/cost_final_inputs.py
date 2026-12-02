"""Build traceable aggregate cost inputs without downloading or altering source data.

Run with ``python scripts/cost_final_inputs.py``. The historical monetary totals
encode population-weighted walking time more accurately than the separately
rounded mean-trip column. They do not recover individual walking distances.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import subprocess


REPO = Path(__file__).resolve().parents[1]
LEGACY_PARCELS = 100
LEGACY_VOT_USD_HOUR = 16.32
LEGACY_WALK_SPEED_M_S = 1.2
LEGACY_COST_HALF_QUANTUM_USD = 0.005
FIELDS = [
    "network", "label", "sites", "window", "coverage", "coverage_400",
    "roundtrip_min", "source_quality", "legacy_resident_cost_usd",
    "legacy_total_usd", "mean_oneway_m_400_lower_bound",
    "mean_oneway_m_400_upper_bound", "roundtrip_min_400_lower_bound",
    "roundtrip_min_400_upper_bound",
]
SOURCE_PATHS = {
    "legacy_costs": "outputs/costs/pickup_scenarios.csv",
    "observed_coverage": "outputs/locate/observed_networks.csv",
    "model_coverage": "outputs/locate/siting_models.csv",
    "legacy_configuration": "configs/study_area.json",
    "legacy_cost_implementation": "src/pick/costs.py",
    "coverage_implementation": "src/pick/access.py",
    "population_and_scope_notes": "HANDOFF.md",
}


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_commit(repo: Path) -> str | None:
    try:
        return subprocess.check_output(
            ["git", "-C", str(repo), "rev-parse", "HEAD"], text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def unique_match(rows: list[dict[str, str]], criteria: dict[str, str]) -> dict[str, str]:
    matches = [row for row in rows if all(row.get(key) == value for key, value in criteria.items())]
    if len(matches) != 1:
        raise ValueError(f"Expected one coverage match for {criteria}; found {len(matches)}")
    return matches[0]


def build_inputs(repo: Path = REPO) -> tuple[Path, Path]:
    """Join saved coverage to saved walking totals, retaining their limitations."""
    paths = {name: repo / relative for name, relative in SOURCE_PATHS.items()}
    legacy = read_rows(paths["legacy_costs"])
    observed = read_rows(paths["observed_coverage"])
    models = read_rows(paths["model_coverage"])
    configuration = json.loads(paths["legacy_configuration"].read_text(encoding="utf-8"))
    costs = configuration["costs"]
    wage = costs["bls_oes"]
    # Historical amounts must never be interpreted using a new configuration.
    actual_parameters = (
        costs["parcels"],
        round(wage["all_occupations_mean_hourly_usd"] * wage["value_of_time_share_of_mean_wage"], 2),
        configuration["metrics"]["walk_speed_m_per_s"],
        max(configuration["thresholds_m"]),
    )
    if actual_parameters != (100, 16.32, 1.2, 800):
        raise ValueError("Legacy source configuration changed; review its historical provenance before rebuilding")
    expected = {
        f"{network}{suffix}"
        for network in ("usps", "vinted_go", "candidate_shops")
        for suffix in ("", "@wed_noon", "@wed_evening", "@sat_noon")
    } | {"usps+vinted_go", "kmeans_snapped_k_ref"}
    if len(legacy) != 14 or {row["network"] for row in legacy} != expected:
        raise ValueError("The bridge expects the 14 original historical network/window rows")

    output_rows, row_provenance = [], []
    weighted_minutes_error = LEGACY_COST_HALF_QUANTUM_USD * 60 / (LEGACY_PARCELS * LEGACY_VOT_USD_HOUR)
    minutes_to_oneway_m = LEGACY_WALK_SPEED_M_S * 60 / 2
    weighted_distance_error = weighted_minutes_error * minutes_to_oneway_m
    labels = {
        "usps": "USPS/UPS bootstrap baseline (unverified)",
        "vinted_go": "Vinted Go observed network",
        "candidate_shops": "All candidate shops",
        "usps+vinted_go": "USPS/UPS bootstrap baseline + Vinted Go (baseline unverified)",
        "kmeans_snapped_k_ref": "K-means shops",
    }
    for source_row in legacy:
        name, window = source_row["network"], source_row["window"]
        network = name.split("@", 1)[0]
        if network == "kmeans_snapped_k_ref":
            criteria = {"model": "parcel", "siting": "kmeans_snapped", "k": "17", "window": "any time", "threshold": ""}
            matched = unique_match(models, criteria)
            coverage_source = SOURCE_PATHS["model_coverage"]
        else:
            criteria = {"network": network, "model": "parcel", "window": window}
            matched = unique_match(observed, criteria)
            coverage_source = SOURCE_PATHS["observed_coverage"]
        sites = int(source_row["sites"])
        if sites != int(matched["sites"]):
            raise ValueError(f"Site count mismatch for {name}")
        coverage = float(matched["covered_800"])
        coverage_400 = float(matched["covered_400"])
        legacy_coverage = float(source_row["parcel_share_walk"])
        if not 0 <= coverage_400 <= coverage <= 1 or coverage == 0:
            raise ValueError(f"Invalid coverage for {name}")
        if abs(coverage - legacy_coverage) > 0.00005 + 1e-12:
            raise ValueError(f"Saved coverage and legacy rounded coverage disagree for {name}")
        resident_cost = float(source_row["walk_cost_usd_central"])
        total_cost = float(source_row["total_cost_usd_central"])
        weighted_minutes = resident_cost * 60 / (LEGACY_PARCELS * LEGACY_VOT_USD_HOUR)
        roundtrip_min = weighted_minutes / coverage
        roundtrip_error = weighted_minutes_error / coverage
        if not math.isfinite(roundtrip_min) or roundtrip_min < 0:
            raise ValueError(f"Invalid recovered walking moment for {name}")
        if abs(roundtrip_min - float(source_row["mean_walk_min_per_trip"])) > 0.05 + roundtrip_error + 1e-12:
            raise ValueError(f"Recovered moment disagrees with rounded mean for {name}")
        if abs(total_cost - resident_cost - float(source_row["doorstep_labour_cost_usd"])) > 0.0100001:
            raise ValueError(f"Legacy total does not reconcile for {name}")

        # Let D800 = E[distance * I(distance <= 800)], and let b be
        # the population share in (400, 800]. Then its distance moment
        # lies between 400*b and 800*b. Expand both ends for monetary
        # rounding before deriving conditional means for the <=400 group.
        d800 = weighted_minutes * minutes_to_oneway_m
        b = coverage - coverage_400
        if d800 + weighted_distance_error < 400 * b or d800 - weighted_distance_error > 400 * coverage_400 + 800 * b:
            raise ValueError(f"Walking moment is inconsistent with the coverage partitions for {name}")
        if coverage_400:
            lower = max(0.0, d800 - weighted_distance_error - 800 * b) / coverage_400
            upper = min(400 * coverage_400, d800 + weighted_distance_error - 400 * b) / coverage_400
            if lower > upper + 1e-9:
                raise ValueError(f"Inconsistent 400 m mean bounds for {name}")
            bounds = [lower, upper, lower / minutes_to_oneway_m, upper / minutes_to_oneway_m]
        else:
            bounds = [None] * 4
        quality = "legacy_population_weighted_800m_aggregate"
        if "usps" in network:
            quality += ";unverified_mixed_baseline"
        output_rows.append(dict(zip(FIELDS, [
            name, f"{labels[network]} ({sites} sites)", sites, window, coverage,
            coverage_400, roundtrip_min, quality, resident_cost, total_cost, *bounds,
        ])))
        row_provenance.append({
            "network": name, "window": window,
            "coverage_source": coverage_source, "coverage_join": criteria,
            "legacy_cost_join": {"network": name, "window": window},
            "sites_match": True,
            "roundtrip_min_max_absolute_quantization_error": roundtrip_error,
            "mean_oneway_m_max_absolute_quantization_error": roundtrip_error * minutes_to_oneway_m,
            "source_quality": quality,
        })

    out = repo / "outputs" / "costs_final"
    out.mkdir(parents=True, exist_ok=True)
    table_path = out / "network_inputs.csv"
    with table_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(output_rows)
    provenance = {
        "schema_version": 1,
        "description": "Historical aggregate bridge; no new routing, field observation, or raw-data download.",
        "git_commit": git_commit(repo),
        "reproduce": "python scripts/cost_final_inputs.py",
        "generator": {"path": "scripts/cost_final_inputs.py", "sha256": sha256(repo / "scripts/cost_final_inputs.py")},
        "sources": {key: {"path": relative, "sha256": sha256(paths[key])} for key, relative in SOURCE_PATHS.items()},
        "output": {"path": "outputs/costs_final/network_inputs.csv", "sha256": sha256(table_path), "rows": len(output_rows), "columns": FIELDS},
        "historical_parameters": {
            "population_model": "parcel", "population_total": 53323,
            "coverage_threshold_m": 800, "parcels": LEGACY_PARCELS,
            "resident_value_of_time_usd_per_hour": LEGACY_VOT_USD_HOUR,
            "walking_speed_m_per_s": LEGACY_WALK_SPEED_M_S,
            "roundtrip": True, "parcels_per_collection": 1,
            "population_total_source": "HANDOFF.md (not recomputed from absent demand data)",
        },
        "recovery": {
            "formula": "roundtrip_min = legacy_resident_cost_usd * 60 / (100 * 16.32 * coverage)",
            "coverage": "Unrounded population shares as stored in the source coverage CSV; not recomputed from demand points.",
            "weighting": "Population-weighted mean conditional on being within 800 m; source costs allocate parcels proportional to population.",
            "do_not_substitute": "Source median_m is an unweighted median, not a population-weighted mean.",
        },
        "quantization": {
            "legacy_cost_quantum_usd": 0.01,
            "legacy_cost_max_absolute_rounding_error_usd": LEGACY_COST_HALF_QUANTUM_USD,
            "weighted_roundtrip_minutes_per_allocated_parcel_max_absolute_error": weighted_minutes_error,
            "weighted_oneway_meters_per_resident_max_absolute_error": weighted_distance_error,
            "interpretation": "Only legacy monetary rounding is bounded here; input/model uncertainty is not estimated. Coverage uses source CSV precision.",
        },
        "bounds_400m": {
            "status": "Analytical lower and upper bounds only; not a point estimate, observed mean, or confidence interval.",
            "definitions": "c800=coverage; c400=coverage_400; b=c800-c400; D800=c800*roundtrip_min*1.2*60/2; e=weighted distance rounding bound.",
            "lower_formula": "max(0, D800-e-800*b)/c400",
            "upper_formula": "min(400*c400, D800+e-400*b)/c400",
            "assumptions": "Same population, network, window, nearest walking distance and 800 m cutoff in all joined inputs; nonnegative distance; the 400-800 m population lies in (400,800].",
            "roundtrip_conversion": "mean_oneway_m * 2 / (1.2*60)",
            "zero_coverage": "Bounds are blank if c400 is zero because its conditional mean is undefined.",
        },
        "limitations": [
            "These inputs retain the original 800 m routing cutoff, parcel population model and saved network/window memberships.",
            "No point-level distances or weights are present; arbitrary thresholds, sites, population models, correlations and equity analyses cannot be recovered.",
            "USPS and USPS+Vinted rows retain an unverified bootstrap baseline containing two known UPS Stores; eligibility and hours are not verified.",
            "Unknown opening hours were treated as open in the historical scenario selection.",
            "Candidate shops and k-means shops are hypothetical pickup networks; their demand and access inputs are modeled.",
            "Historical cost totals omit merchant compensation, merchant handling and carrier delivery to pickup sites.",
        ],
        "joins": {"expected_rows": 14, "matched_rows": len(row_provenance), "unmatched_rows": 0, "rows": row_provenance},
    }
    provenance_path = out / "input_provenance.json"
    provenance_path.write_text(json.dumps(provenance, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return table_path, provenance_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=REPO, help="PICK checkout containing the historical outputs")
    args = parser.parse_args()
    table, provenance = build_inputs(args.repo.resolve())
    print(f"Wrote 14 matched rows: {table}")
    print(f"Wrote source hashes and assumptions: {provenance}")


if __name__ == "__main__":
    main()
