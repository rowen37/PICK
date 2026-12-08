"""Route validation: connectivity, snapping, an independent distance check, and baseline coverage."""
from __future__ import annotations

import json

import networkx as nx
import numpy as np
import pandas as pd

from . import access, config, routing

FLAG_OFFSET_M = 30.0
SAMPLE_PAIRS = 80
DETOUR_PAIRS = 20000
DETOUR_RATIO_FLAG = 2.0


def split_edges(graph: nx.MultiDiGraph, locations: pd.DataFrame) -> None:
    """Replace each sampled edge by a chain of nodes at the sampled positions (the reference method).

    This is a different algorithm from the engine's along-edge interpolation: the points become
    real nodes, so plain shortest paths give reference distances.
    """
    for (u, v, key), group in locations.groupby(["u", "v", "key"]):
        u, v, key = int(u), int(v), int(key)
        if u == v:
            continue
        length = graph.edges[u, v, key]["length"]
        order = group.sort_values("along")
        chain = [u] + [("at", label) for label in order.index] + [v]
        positions = [0.0] + [min(max(float(value), 0.0), length) for value in order["along"]] + [length]
        graph.remove_edges_from([(u, v, key), (v, u, key)])
        for a, b, start, end in zip(chain, chain[1:], positions, positions[1:]):
            graph.add_edge(a, b, key=0, length=end - start)
            graph.add_edge(b, a, key=0, length=end - start)
    for label, row in locations.iterrows():
        graph.add_edge(("at", label), ("door", label), key=0, length=float(row["offset"]))
        graph.add_edge(("door", label), ("at", label), key=0, length=float(row["offset"]))


def reference_check(graph: nx.MultiDiGraph, matrix: np.ndarray, site_rows: pd.DataFrame, demand_rows: pd.DataFrame,
                   rng, cutoff: float) -> pd.DataFrame:
    """Compare engine distances with split-edge shortest paths for random, same-edge, and far pairs.

    `matrix` is aligned with `site_rows` (rows) and `demand_rows` (columns). The reference runs
    without a cutoff, so a pair the engine reports as unreachable is consistent when the
    reference distance exceeds `cutoff`.
    """
    def shared_pairs():
        return [(a, int(b)) for a, site in site_rows.iterrows() for b in np.flatnonzero(routing.same_edge(site, demand_rows))]

    def draw(candidates, size):
        return [tuple(pair) for pair in candidates[rng.choice(len(candidates), min(size, len(candidates)), replace=False)]] if len(candidates) else []

    finite, unreachable = np.argwhere(np.isfinite(matrix)), np.argwhere(~np.isfinite(matrix))
    shared = shared_pairs()
    pairs = list(dict.fromkeys(
        draw(finite, SAMPLE_PAIRS) + [shared[i] for i in rng.choice(len(shared), min(30, len(shared)), replace=False)] + draw(unreachable, 20)
    ))
    used_sites, used_demand = sorted({a for a, _ in pairs}), sorted({b for _, b in pairs})
    locations = pd.concat([
        site_rows.iloc[used_sites].assign(label=[("site", a) for a in used_sites]),
        demand_rows.iloc[used_demand].assign(label=[("demand", b) for b in used_demand]),
    ]).set_index("label")
    reference_graph = graph.copy()
    split_edges(reference_graph, locations)

    rows = []
    for a, b in pairs:
        door_a, door_b = ("door", ("site", a)), ("door", ("demand", b))
        reference = nx.shortest_path_length(reference_graph, door_a, door_b, weight="length") if nx.has_path(reference_graph, door_a, door_b) else np.inf
        rows.append({"site": site_rows["site_id"].iloc[a], "point": demand_rows["point_id"].iloc[b], "engine_m": matrix[a, b], "reference_m": reference,
                     "same_edge": bool(routing.same_edge(site_rows.iloc[a], demand_rows.iloc[b]))})
    return pd.DataFrame(rows)


def validate(cfg: dict) -> None:
    out = cfg["paths"]["outputs"] / "validation"
    out.mkdir(parents=True, exist_ok=True)
    processed = cfg["paths"]["processed"]
    rng = np.random.default_rng(cfg["locate"]["random_state"])
    graph = routing.load_graph(cfg)
    sites = pd.read_csv(processed / "sites.csv")
    demand = pd.read_csv(processed / "demand_points.csv")
    site_snap = pd.read_csv(processed / "snapped_sites.csv")
    site_snap = site_snap[site_snap["site_id"].isin(sites["site_id"])].reset_index(drop=True)
    site_snap = pd.concat([sites[["site_id", "name", "source"]].reset_index(drop=True), site_snap.drop(columns=["site_id", "source", "name"])], axis=1)
    demand_snap = pd.concat([demand[["point_id"]].reset_index(drop=True),
                             pd.read_csv(processed / "snapped_demand.csv").drop(columns=["point_id", "model"])], axis=1)
    distances = access.Distances.load(processed)
    matrix = distances.matrix[np.ix_(sites["site_id"].map(distances.site_index), range(len(demand)))]

    # 1. engine distances against the split-edge reference
    config.note("checking engine distances against the split-edge reference")
    reference = reference_check(graph, matrix, site_snap, demand_snap, rng, max(cfg["thresholds_m"]))
    finite = np.isfinite(reference["engine_m"]) & np.isfinite(reference["reference_m"])
    gap = (reference.loc[finite, "engine_m"] - reference.loc[finite, "reference_m"]).abs()
    reference_ok = bool((gap < 0.01).all())
    inf_rows = ~np.isfinite(reference["engine_m"])
    beyond_ok = bool((reference.loc[inf_rows, "reference_m"] > max(cfg["thresholds_m"])).all()) if inf_rows.any() else True
    reference.to_csv(out / "reference_check.csv", index=False)

    # 2. detour ratios on random site-demand pairs
    finite_pairs = np.argwhere(np.isfinite(matrix))
    sample = finite_pairs[rng.choice(len(finite_pairs), min(DETOUR_PAIRS, len(finite_pairs)), replace=False)]
    site_xy, demand_xy = sites[["x", "y"]].to_numpy(), demand[["x", "y"]].to_numpy()
    straight = np.hypot(*(site_xy[sample[:, 0]] - demand_xy[sample[:, 1]]).T)
    net = matrix[sample[:, 0], sample[:, 1]]
    sample, straight, net = sample[straight >= 100], straight[straight >= 100], net[straight >= 100]
    ratio = net / straight
    worst = np.argsort(-ratio)[:10]
    detours = pd.DataFrame({"site": sites["name"].fillna(sites["site_id"]).to_numpy()[sample[worst, 0]], "point": demand["point_id"].to_numpy()[sample[worst, 1]],
                            "network_m": net[worst].round(0), "straight_m": straight[worst].round(0), "ratio": ratio[worst].round(2)})
    detours.to_csv(out / "detours.csv", index=False)

    # 3. baseline coverage of the observed networks
    networks = {name: access.windows_for(sites, source, cfg) for name, source in (("usps", "usps"), ("vinted_go", "vinted"), ("candidate_shops", "shop"))}
    for name, (left, right) in (("usps+vinted_go", ("usps", "vinted_go")), ("usps+candidate_shops", ("usps", "candidate_shops"))):
        networks[name] = {window: networks[left][window] + networks[right][window] for window in networks[left]}
    baseline = access.network_table(distances, sites, demand, networks, cfg["thresholds_m"], cfg["time_windows"])
    baseline.to_csv(out / "baseline_coverage.csv", index=False)

    summary = {
        "reference_identical_within_1cm": reference_ok,
        "beyond_cutoff_consistent": beyond_ok,
        "max_abs_diff_m": float(gap.max()) if len(gap) else 0.0,
        "detour_ratio_median": float(np.median(ratio)) if len(ratio) else None,
        "detour_ratio_p90": float(np.quantile(ratio, 0.9)) if len(ratio) else None,
        "detour_ratio_p99": float(np.quantile(ratio, 0.99)) if len(ratio) else None,
        "sites_flagged_offset_m_gt_30": int((site_snap["offset"] > FLAG_OFFSET_M).sum()),
    }
    (out / "validation_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    config.note(f"validation: reference identical={reference_ok}, beyond-cutoff agree={beyond_ok}")
