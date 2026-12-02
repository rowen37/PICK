#!/usr/bin/env python3
"""Recompute pickup costs directly from processed walking distances and demand.

Example (run from the main PICK checkout):
    python scripts/costs_from_processed.py --processed ../PICK_rebuild/data/processed

Only numpy and pandas are needed beyond the standard library. This script does
not rebuild routes or import the geospatial siting modules. Published-snapshot
outputs are protected; rebuilt results default to outputs/costs_recomputed.
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, replace
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from pick.costs_final import Network, Parameters, evaluate

MODELS = ("block", "parcel")
BEHAVIORS = ("dedicated", "linked", "linked_batched")
FILES = ("distances.npz", "distances_index.json", "demand_points.csv", "sites.csv", "ideal_points.csv")
SOURCE_QUALITY = "exact_recomputed_matrix"


def _required(frame: pd.DataFrame, columns: list[str], name: str) -> None:
    missing = set(columns).difference(frame.columns)
    if missing:
        raise ValueError(f"{name} is missing columns: {sorted(missing)}")


def _identifiers(values, name: str) -> list[str]:
    result = []
    for value in values:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} contains a missing/non-string identifier")
        result.append(value)
    return result


def _flag(value, name: str, unknown: bool = False) -> bool | None:
    if pd.isna(value):
        if unknown:
            return None
        raise ValueError(f"{name} contains an unknown active flag")
    text = str(value).strip().lower()
    if text in ("true", "1", "1.0"):
        return True
    if text in ("false", "0", "0.0"):
        return False
    raise ValueError(f"{name} has an invalid boolean value: {value!r}")


def _matrix_index(ids: list[str], matrix: np.ndarray, axis: int, name: str) -> dict[str, int]:
    """Allow repeated shared point IDs only when their matrix slices agree.

    PICK uses the same block-point ID in both population models. Those points
    share coordinates, but their model-specific population weights differ.
    """
    index = {}
    for position, identifier in enumerate(ids):
        if identifier in index:
            if not np.array_equal(np.take(matrix, index[identifier], axis=axis),
                                  np.take(matrix, position, axis=axis)):
                raise ValueError(f"Conflicting duplicate {name} ID in matrix: {identifier}")
        else:
            index[identifier] = position
    return index


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _p_median(matrix: np.ndarray, candidates: list[str], weight: np.ndarray,
              k: int, penalty_m: float) -> list[str]:
    """Original PICK greedy-plus-swap heuristic, without geospatial imports.

    Adapted from src/pick/locate.py:p_median. Unreachable distances receive
    penalty_m; this is a population-weighted distance heuristic, not a global
    optimum or cost optimization. The empty-remaining guard also handles
    selecting every candidate, which the original swap loop did not handle.
    """
    if not candidates or k <= 0:
        return []
    cost = np.where(np.isfinite(matrix), matrix, penalty_m)
    best = np.full(cost.shape[1], penalty_m, dtype=float)
    chosen, remaining = [], list(range(len(candidates)))
    while len(chosen) < min(k, len(candidates)):
        gains = [(np.maximum(best - cost[i], 0) * weight).sum() for i in remaining]
        pick = remaining.pop(int(np.argmax(gains)))
        best = np.minimum(best, cost[pick])
        chosen.append(pick)
    improved = True
    while improved and remaining:
        improved = False
        for position in range(len(chosen)):
            others = chosen[:position] + chosen[position + 1:]
            base = np.minimum.reduce(cost[others]) if others else np.full_like(best, penalty_m)
            current = float((best * weight).sum())
            options = [float((np.minimum(base, cost[i]) * weight).sum()) for i in remaining]
            best_option = int(np.argmin(options))
            if options[best_option] < current - 1e-6:
                swapped_out = chosen[position]
                chosen[position] = remaining.pop(best_option)
                best = np.minimum(base, cost[chosen[position]])
                remaining.append(swapped_out)
                improved = True
    return [candidates[i] for i in chosen]


def build_costs(processed: Path, output: Path = ROOT / "outputs/costs_recomputed", *,
                config_path: Path = ROOT / "configs/cost_scenarios.json",
                study_config_path: Path = ROOT / "configs/study_area.json",
                thresholds: tuple[float, ...] = (400, 800),
                include_pmedian: bool = True) -> dict:
    """Write exact weighted spatial moments, three cost patterns and provenance."""
    processed, output = Path(processed).resolve(), Path(output).resolve()
    config_path, study_config_path = Path(config_path).resolve(), Path(study_config_path).resolve()
    protected = {processed, (ROOT / "outputs/costs").resolve(), (ROOT / "outputs/costs_final").resolve()}
    if output in protected:
        raise ValueError("Output must be separate from processed inputs and published-snapshot costs")
    source_paths = {name: processed / name for name in FILES}
    for path in source_paths.values():
        if not path.is_file():
            raise FileNotFoundError(f"Required processed input is missing: {path}")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    study = json.loads(study_config_path.read_text(encoding="utf-8"))
    p0 = Parameters(**{key: entry["value"] for key, entry in config["parameters"].items()})
    behavior = {}
    for name in BEHAVIORS:
        matches = [scenario for scenario in config["scenarios"] if scenario["id"] == name]
        if len(matches) != 1:
            raise ValueError(f"Expected exactly one configured scenario: {name}")
        scenario = matches[0]
        behavior[name] = (scenario["label"], replace(p0, **scenario["overrides"]))
    speed = float(study["metrics"]["walk_speed_m_per_s"])
    if not math.isfinite(speed) or speed <= 0:
        raise ValueError("Walking speed must be finite and positive")
    windows = [entry["id"] for entry in study["time_windows"]]
    if len(windows) != len(set(windows)) or any(not isinstance(w, str) or not w for w in windows):
        raise ValueError("Configured time windows must have distinct nonempty IDs")

    metadata = json.loads(source_paths["distances_index.json"].read_text(encoding="utf-8"))
    cutoff = metadata.get("cutoff_m")
    if isinstance(cutoff, bool) or not isinstance(cutoff, (int, float)) or not math.isfinite(cutoff) or cutoff <= 0:
        raise ValueError("distances_index.json must record a finite positive cutoff_m")
    if not thresholds or len(set(thresholds)) != len(thresholds):
        raise ValueError("Thresholds must be nonempty and distinct")
    if any(not math.isfinite(t) or t <= 0 or t > cutoff for t in thresholds):
        raise ValueError(f"Every requested threshold must be positive and <= matrix cutoff {cutoff} m")
    with np.load(source_paths["distances.npz"], allow_pickle=False) as stored:
        matrix = np.asarray(stored["matrix"], dtype=float)
    site_ids = _identifiers(metadata["sites"], "Matrix site IDs")
    point_ids = _identifiers(metadata["demand"], "Matrix demand IDs")
    if matrix.shape != (len(site_ids), len(point_ids)):
        raise ValueError("Distance matrix shape does not match its site/demand index")
    if np.isnan(matrix).any() or (matrix < 0).any():
        raise ValueError("Distances must be nonnegative finite values or positive infinity")
    if (matrix[np.isfinite(matrix)] > cutoff + 1e-8).any():
        raise ValueError("Finite matrix distances exceed the declared routing cutoff")
    site_index = _matrix_index(site_ids, matrix, 0, "site")
    point_index = _matrix_index(point_ids, matrix, 1, "demand")

    demand = pd.read_csv(source_paths["demand_points.csv"], dtype={"point_id": str, "model": str})
    sites = pd.read_csv(source_paths["sites.csv"], dtype={"site_id": str, "source": str})
    ideal = pd.read_csv(source_paths["ideal_points.csv"], dtype={"nearest_shop_id": str, "model": str})
    _required(demand, ["point_id", "model", "weight"], "demand_points.csv")
    _required(sites, ["site_id", "source", "active"] + [f"open_{w}" for w in windows], "sites.csv")
    _required(ideal, ["model", "k", "nearest_shop_id"], "ideal_points.csv")
    _identifiers(demand["point_id"], "Demand point IDs")
    if set(demand["model"]) != set(MODELS):
        raise ValueError("Demand must contain exactly the block and parcel models")
    if demand.duplicated(["model", "point_id"]).any():
        raise ValueError("Duplicate demand point IDs within a population model")
    weights = pd.to_numeric(demand["weight"], errors="raise").to_numpy(dtype=float)
    if not np.isfinite(weights).all() or (weights < 0).any():
        raise ValueError("Demand weights must be finite and nonnegative")
    demand["weight"] = weights
    missing_points = set(demand["point_id"]).difference(point_index)
    if missing_points:
        raise ValueError(f"Demand point IDs are absent from the matrix: {sorted(missing_points)[:5]}")
    totals = {model: float(demand.loc[demand["model"] == model, "weight"].sum()) for model in MODELS}
    if any(not math.isfinite(total) or total <= 0 for total in totals.values()):
        raise ValueError("Each population model must have a finite positive total weight")
    if not math.isclose(totals["block"], totals["parcel"], rel_tol=1e-9, abs_tol=1e-7):
        raise ValueError("Block and parcel model population totals do not reconcile")

    _identifiers(sites["site_id"], "Site IDs")
    relevant = sites.loc[sites["source"].isin(["vinted", "shop"])].copy()
    relevant["active"] = [_flag(v, "active") for v in relevant["active"]]
    for window in windows:
        column = f"open_{window}"
        relevant[column] = [_flag(v, column, unknown=True) for v in relevant[column]]
    compare_columns = ["source", "active"] + [f"open_{w}" for w in windows]
    for identifier, rows in relevant.groupby("site_id"):
        if len(rows[compare_columns].drop_duplicates()) > 1:
            raise ValueError(f"Conflicting duplicate site metadata: {identifier}")
    duplicate_site_rows = len(relevant) - relevant["site_id"].nunique()
    relevant = relevant.drop_duplicates("site_id")
    active = relevant.loc[relevant["active"]].copy()
    missing_sites = set(active["site_id"]).difference(site_index)
    if missing_sites:
        raise ValueError(f"Active site IDs are absent from the matrix: {sorted(missing_sites)[:5]}")
    vinted = active.loc[active["source"] == "vinted", "site_id"].tolist()
    candidates = active.loc[active["source"] == "shop", "site_id"].tolist()
    k_ref = len(vinted)
    active_by_id = active.set_index("site_id")
    all_shop_ids = set(relevant.loc[relevant["source"] == "shop", "site_id"])
    candidate_set = set(candidates)
    ideal["k"] = pd.to_numeric(ideal["k"], errors="raise")
    inputs, results, model_selection = [], [], {}
    for model in MODELS:
        points = demand.loc[demand["model"] == model]
        columns = [point_index[identifier] for identifier in points["point_id"]]
        weight = points["weight"].to_numpy(dtype=float)
        selected_ideal = ideal.loc[(ideal["model"] == model) & (ideal["k"] == k_ref)]
        if k_ref and selected_ideal.empty:
            raise ValueError(f"No ideal points for model={model}, nominal k={k_ref}")
        snapped = list(dict.fromkeys(_identifiers(selected_ideal["nearest_shop_id"], "Snapped shop IDs"))) if k_ref else []
        missing = set(snapped).difference(all_shop_ids)
        if missing:
            raise ValueError(f"Snapped IDs are absent from candidate-shop metadata: {sorted(missing)[:5]}")
        snapped_active = [identifier for identifier in snapped if identifier in candidate_set]
        model_selection[model] = {"nominal_k": k_ref, "ideal_centers": len(selected_ideal),
                                  "unique_snapped_shops": len(snapped), "active_unique_shops": len(snapped_active)}
        networks = {"vinted_go": vinted, "candidate_shops": candidates, "kmeans_snapped_k_ref": snapped_active}
        if include_pmedian:
            candidate_matrix = matrix[np.ix_([site_index[s] for s in candidates], columns)]
            selected_pmedian = _p_median(candidate_matrix, candidates, weight, k_ref, 2 * cutoff)
            networks["p_median_k_ref"] = selected_pmedian
            model_selection[model]["p_median_unique_shops"] = len(selected_pmedian)
        for name, base_ids in networks.items():
            combinations = [("any time", "not_applied")]
            combinations += [(window, policy) for window in windows
                             for policy in ("unknown_hours_open", "confirmed_only")]
            for window, policy in combinations:
                selected = base_ids if window == "any time" else [
                    identifier for identifier in base_ids
                    if (_flag(active_by_id.at[identifier, f"open_{window}"], f"open_{window}", unknown=True) is True
                        or (policy == "unknown_hours_open" and pd.isna(active_by_id.at[identifier, f"open_{window}"])))
                ]
                nearest = (matrix[np.ix_([site_index[s] for s in selected], columns)].min(axis=0)
                           if selected else np.full(len(columns), np.inf))
                for threshold in thresholds:
                    covered = np.isfinite(nearest) & (nearest <= threshold)
                    covered_weight = float(weight[covered].sum())
                    coverage = covered_weight / totals[model]
                    mean = float(np.dot(nearest[covered], weight[covered]) / covered_weight) if covered_weight > 0 else 0.0
                    roundtrip = 2 * mean / (60 * speed)
                    row = {"network": name, "model": model, "window": window, "hours_policy": policy,
                           "threshold_m": threshold, "sites": len(selected),
                           "selected_sites": json.dumps(selected, separators=(",", ":")),
                           "coverage": coverage, "roundtrip_min": roundtrip, "mean_oneway_m": mean,
                           "nominal_k": k_ref if name in ("kmeans_snapped_k_ref", "p_median_k_ref") else "",
                           "population_total": totals[model], "covered_population": covered_weight,
                           "source_quality": SOURCE_QUALITY}
                    inputs.append(row)
                    network = Network(name, name, len(selected), coverage, roundtrip, window=window)
                    for sid, (label, parameters) in behavior.items():
                        results.append({**row, "scenario": sid, "scenario_label": label,
                                        **asdict(parameters), **evaluate(network, parameters)})

    source_paths.update({"cost_configuration": config_path, "study_configuration": study_config_path,
                         "cost_model": ROOT / "src/pick/costs_final.py", "generator": Path(__file__).resolve()})
    if include_pmedian:
        source_paths["original_p_median_implementation"] = ROOT / "src/pick/locate.py"
    provenance = {
        "run_utc": datetime.now(timezone.utc).isoformat(), "source_quality": SOURCE_QUALITY,
        "processed_directory": str(processed), "raw_cutoff_m": cutoff,
        "thresholds_m": list(thresholds), "walk_speed_m_per_s": speed,
        "matrix_shape": list(matrix.shape), "population_total_by_model": totals,
        "models_evaluated_separately": True, "nominal_reference_k": k_ref,
        "include_pmedian": include_pmedian, "p_median_penalty_m": 2 * cutoff if include_pmedian else None,
        "model_site_selection": model_selection, "deduplicated_site_rows": int(duplicate_site_rows),
        "network_input_rows": len(inputs), "scenario_rows": len(results),
        "cost_configuration": config, "time_windows": study["time_windows"],
        "sources": {name: {"path": str(path), "sha256": _sha256(path)} for name, path in source_paths.items()},
        "method": {
            "coverage": "sum(weight for finite nearest distance <= threshold) / total weight of that population model",
            "mean_oneway_m": "sum(weight * nearest distance among covered points) / covered weight; zero if no positive covered weight",
            "roundtrip_min": "2 * mean_oneway_m / (60 * walk_speed_m_per_s)",
            "selection": "Active Vinted and candidate shops; k-means nearest_shop_id for each model at k=all active Vinted sites, deduplicated and filtered to active candidate shops. Window restrictions applied after fixed selection.",
            "p_median": "Optional original PICK population-weighted greedy-plus-swap distance heuristic over active candidate shops, k=active Vinted count, unreachable-distance penalty=2*cutoff. One fixed any-time subset per model, then restricted by opening windows; no window-specific re-siting. No global or cost-optimality claim.",
            "hours": "One any-time row (hours not applied); each time window has unknown-hours-open and confirmed-only variants. Unknown includes missing schedule flags.",
            "duplicates": "Site IDs deduplicated; shared block-point IDs across models are allowed only when their matrix columns agree. Each model is costed separately.",
        },
        "limitations": [
            "Exact means refer to this processed distance matrix and population weights, not observed parcel demand or verified field travel times.",
            "Cost assumptions remain illustrative; stationary delivery service excludes driving routes and full system costs.",
            "Nominal k may exceed unique snapped shops; sites and selected_sites record the actual available set.",
            "Confirmed-only availability may understate access when schedules are unknown; any-time does not imply continuous opening.",
            "No USPS network is included in this cost comparison.",
        ],
    }
    output.mkdir(parents=True, exist_ok=True)
    _write_csv(output / "network_inputs.csv", inputs)
    _write_csv(output / "scenario_results.csv", results)
    provenance["outputs"] = {name: {"path": str(output / name), "sha256": _sha256(output / name)}
                             for name in ("network_inputs.csv", "scenario_results.csv")}
    (output / "provenance.json").write_text(json.dumps(provenance, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return provenance


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processed", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "outputs/costs_recomputed")
    parser.add_argument("--config", type=Path, default=ROOT / "configs/cost_scenarios.json")
    parser.add_argument("--study-config", type=Path, default=ROOT / "configs/study_area.json")
    parser.add_argument("--include-pmedian", action=argparse.BooleanOptionalAction, default=True,
                        help="Include the original PICK walking-distance heuristic (default: enabled)")
    args = parser.parse_args()
    result = build_costs(args.processed, args.output, config_path=args.config, study_config_path=args.study_config,
                         include_pmedian=args.include_pmedian)
    print(json.dumps({key: result[key] for key in ("source_quality", "raw_cutoff_m", "nominal_reference_k",
                                                  "network_input_rows", "scenario_rows", "population_total_by_model")}, indent=2))
    print(f"Recomputed costs written to {args.output.resolve()}")


if __name__ == "__main__":
    main()
