"""Route validation: connectivity, snapping, an independent distance check, and baseline coverage."""
from __future__ import annotations

import json
import math

import geopandas as gpd
import matplotlib
import networkx as nx
import numpy as np
import pandas as pd

from . import access, config, routing

FLAG_OFFSET_M = 30.0
SAMPLE_PAIRS = 80
DETOUR_PAIRS = 20000
DETOUR_RATIO_FLAG = 2.0


def _table(frame: pd.DataFrame, digits: int = 2) -> str:
    def cell(value):
        if isinstance(value, (float, np.floating)):
            return "" if math.isnan(value) else f"{value:.{digits}f}"
        return str(value)

    header = "| " + " | ".join(map(str, frame.columns)) + " |"
    rule = "| " + " | ".join("---" for _ in frame.columns) + " |"
    return "\n".join([header, rule] + ["| " + " | ".join(cell(value) for value in row) + " |" for row in frame.itertuples(index=False)])


def _kind(frame: pd.DataFrame) -> pd.Series:
    if "footway" not in frame:
        return frame["highway"].astype(str)
    return frame["highway"].astype(str) + ":" + frame["footway"].fillna("-").astype(str)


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
    edges = gpd.read_file(processed / "network_walk.gpkg", layer="edges", engine="pyogrio")
    study = gpd.read_file(processed / "study_area.gpkg", layer="boundary", engine="pyogrio")
    buffer = gpd.read_file(processed / "study_area.gpkg", layer="network_area", engine="pyogrio")
    dropped_path = processed / "network_dropped.gpkg"
    dropped = gpd.read_file(dropped_path, layer="edges", engine="pyogrio") if dropped_path.exists() else edges.iloc[:0]
    sites = pd.read_csv(processed / "sites.csv")
    demand = pd.read_csv(processed / "demand_points.csv")
    # the snap tables also carry k-means points; keep the rows of the real sites, in table order
    site_snap = pd.read_csv(processed / "snapped_sites.csv")
    site_snap = site_snap[site_snap["site_id"].isin(sites["site_id"])].reset_index(drop=True)
    site_snap = pd.concat([sites[["site_id", "name", "source"]].reset_index(drop=True), site_snap.drop(columns=["site_id", "source", "name"])], axis=1)
    demand_snap = pd.concat([demand[["point_id"]].reset_index(drop=True),
                             pd.read_csv(processed / "snapped_demand.csv").drop(columns=["point_id", "model"])], axis=1)
    distances = access.Distances.load(processed)
    # the matrix also carries k-means points; keep the rows of the real sites, in table order
    matrix = distances.matrix[np.ix_(sites["site_id"].map(distances.site_index), range(len(demand)))]
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    def base_map(ax, title):
        buffer.boundary.plot(ax=ax, color="lightgray", linewidth=0.8)
        study.boundary.plot(ax=ax, color="black", linewidth=1)
        ax.set_title(title)
        ax.set_aspect("equal")
        ax.set_axis_off()

    # 1. network inventory: what was kept and what was dropped
    summary = json.loads((processed / "network_summary.json").read_text(encoding="utf-8"))
    on_structure = lambda frame: frame["bridge"].fillna("no").astype(str).ne("no") | frame["tunnel"].fillna("no").astype(str).ne("no")  # noqa: E731
    crossings = edges[on_structure(edges)].groupby("name", dropna=False).agg(edges=("length", "size"), meters=("length", "sum")).reset_index()
    crossings.columns = ["name", "edges", "meters"]
    lost = dropped[on_structure(dropped)] if len(dropped) else dropped
    dropped_kinds = dropped.assign(kind=_kind(dropped)).groupby("kind")["length"].agg(["size", "sum"]).reset_index() if len(dropped) else pd.DataFrame()

    # 2. snapping quality
    flagged = site_snap.assign(name=sites["name"].fillna(sites["site_id"]), in_study=sites["in_study"], offset_m=site_snap["offset"].round(1), edge=_kind(site_snap))
    flagged = flagged.loc[flagged["offset_m"] > FLAG_OFFSET_M, ["name", "source", "in_study", "offset_m", "edge"]].sort_values("offset_m", ascending=False)

    # 3. engine distances against the split-edge reference
    config.note("checking engine distances against the split-edge reference")
    reference = reference_check(graph, matrix, site_snap, demand_snap, rng, max(cfg["thresholds_m"]))
    finite = np.isfinite(reference["engine_m"]) & np.isfinite(reference["reference_m"])
    gap = (reference.loc[finite, "engine_m"] - reference.loc[finite, "reference_m"]).abs()
    reference_ok = bool((gap < 0.01).all())
    # a pair the engine reports as beyond the cutoff is consistent when the reference walk
    # is also longer than the cutoff
    inf_rows = ~np.isfinite(reference["engine_m"])
    beyond_ok = bool((reference.loc[inf_rows, "reference_m"] > max(cfg["thresholds_m"])).all()) if inf_rows.any() else True
    reference.to_csv(out / "reference_check.csv", index=False)

    # 4. detour ratios on random site-demand pairs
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

    # 5. baseline coverage of the observed networks
    networks = {name: access.windows_for(sites, source, cfg) for name, source in (("usps", "usps"), ("vinted_go", "vinted"), ("candidate_shops", "shop"))}
    for name, (left, right) in (("usps+vinted_go", ("usps", "vinted_go")), ("usps+candidate_shops", ("usps", "candidate_shops"))):
        networks[name] = {window: networks[left][window] + networks[right][window] for window in networks[left]}
    baseline = access.network_table(distances, sites, demand, networks, cfg["thresholds_m"], cfg["time_windows"])
    baseline.to_csv(out / "baseline_coverage.csv", index=False)
    anytime = baseline[baseline["window"] == "any time"]
    shown = anytime[["network", "model", "sites", "median_m"]].copy()
    for threshold in cfg["thresholds_m"]:
        shown[f"within {threshold} m"] = anytime[f"covered_{threshold}"].map(lambda share: f"{share:.1%}")

    # figures
    fig, ax = plt.subplots(figsize=(10, 9))
    base_map(ax, "Walk network and disconnected pieces")
    edges.plot(ax=ax, color="lightsteelblue", linewidth=0.4)
    if len(dropped):
        dropped.plot(ax=ax, color="red", linewidth=1.2, label=f"dropped ({len(dropped)} edges)")
        ax.legend(loc="lower left")
    fig.tight_layout()
    fig.savefig(out / "fig_network.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 9))
    base_map(ax, "Pickup sites")
    edges.plot(ax=ax, color="lightgray", linewidth=0.4)
    for source, color, marker, size in (("usps", "blue", "P", 70), ("vinted", "red", "*", 90), ("shop", "tab:green", ".", 16), ("locker", "purple", "^", 50)):
        part = sites[sites["source"] == source]
        ax.scatter(part["x"], part["y"], s=size, c=color, marker=marker, label=f"{source} ({len(part)})", zorder=3)
    ax.legend(loc="lower left")
    fig.tight_layout()
    fig.savefig(out / "fig_sites.png", dpi=150)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    axes[0].hist(demand_snap["offset"].clip(upper=100), bins=50)
    axes[0].set_title("Demand points: gap to the nearest walkable edge")
    axes[1].hist(site_snap["offset"].clip(upper=100), bins=50)
    axes[1].axvline(FLAG_OFFSET_M, color="red", linestyle="--")
    axes[1].set_title("Sites: gap to the nearest walkable edge")
    for ax in axes:
        ax.set_xlabel("metres")
    fig.tight_layout()
    fig.savefig(out / "fig_snap_offsets.png", dpi=150)
    plt.close(fig)

    fig, axes = plt.subplots(2, len(cfg["thresholds_m"]), figsize=(4.5 * len(cfg["thresholds_m"]), 12))
    for row_axes, (title, source) in zip(axes, (("USPS", "usps"), ("Vinted Go", "vinted"))):
        ids = access.available_sites(sites, source)
        rows = site_snap.set_index("site_id").loc[ids].reset_index()
        solutions = routing.solve_from(graph, rows, ids, max(cfg["thresholds_m"]))
        for ax, threshold in zip(row_axes, cfg["thresholds_m"]):
            base_map(ax, f"{title}: streets within {threshold} m walking ({len(ids)} sites)")
            edges.plot(ax=ax, color="#eeeeee", linewidth=0.4)
            routing.reachable_streets(graph, rows, solutions, threshold).plot(ax=ax, color="darkorange", linewidth=1.2)
    fig.tight_layout()
    fig.savefig(out / "fig_service_areas.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 9))
    base_map(ax, "Five longest detours among sampled site-demand pairs")
    edges.plot(ax=ax, color="#eeeeee", linewidth=0.4)
    for a, b in sample[worst[:5]]:
        line = routing.route_line(graph, site_snap.iloc[a], demand_snap.iloc[b])
        ax.plot(line.xy[0], line.xy[1], color="tab:red", linewidth=1.5)
        ax.plot([site_xy[a, 0], demand_xy[b, 0]], [site_xy[a, 1], demand_xy[b, 1]], color="black", linestyle=":", linewidth=0.8)
    fig.tight_layout()
    fig.savefig(out / "fig_detours.png", dpi=150)
    plt.close(fig)

    # report
    kinds = pd.DataFrame({"kind": summary["length_km_by_kind"].keys(), "km": summary["length_km_by_kind"].values()})
    report = [
        "# Route validation", "",
        "## 1. Network", "",
        f"- {summary['nodes']:,} nodes and {summary['street_length_km']} km of walkable streets after keeping the largest connected piece.",
        f"- {summary['components_before'] - 1} disconnected pieces dropped ({summary['nodes_dropped']} nodes, {summary['street_length_km_dropped']} km).",
        f"- {summary['indoor_edges_dropped']} indoor edges (corridors, elevators) removed.", "",
        "Length by kind:", "", _table(kinds), "",
        "Dropped pieces by kind:", "",
        _table(dropped_kinds.rename(columns={"kind": "kind", "size": "edges", "sum": "meters"}), 0) if len(dropped_kinds) else "_Nothing was dropped._", "",
        "Bridges and tunnels in the network:", "", _table(crossings, 0), "",
        "Bridges and tunnels dropped:", "",
        _table(lost[["name", "highway", "length"]].rename(columns={"length": "meters"}), 0) if len(lost) else "_None._", "",
        "## 2. Snapping", "",
        f"- Demand points: median gap {demand_snap['offset'].median():.1f} m, 90th percentile {demand_snap['offset'].quantile(0.9):.1f} m, max {demand_snap['offset'].max():.1f} m.",
        f"- Sites: median gap {site_snap['offset'].median():.1f} m, 90th percentile {site_snap['offset'].quantile(0.9):.1f} m, max {site_snap['offset'].max():.1f} m.",
        f"- Sites more than {FLAG_OFFSET_M:.0f} m from the network ({len(flagged)}, of which {int((~flagged['in_study']).sum())} lie outside the study boundary):", "",
        _table(flagged, 1) if len(flagged) else "_None._", "",
        "## 3. Engine distances against the split-edge reference", "",
        f"- {int(finite.sum())} sampled pairs are reachable by both methods; largest absolute difference {float(gap.max()) if len(gap) else 0:.3f} m; identical within 1 cm: **{reference_ok}**.",
        f"- Pairs the engine reports beyond the {max(cfg['thresholds_m']):.0f} m cutoff: {int((~np.isfinite(reference['engine_m'])).sum())}; the reference agrees the walk is longer than the cutoff: **{beyond_ok}**.",
        f"- Sampled pairs that stand on the same edge (they meet along the edge): {int(reference['same_edge'].sum())}.", "",
        "## 4. Detours", "",
        f"- {len(ratio):,} sampled pairs at least 100 m apart: network / straight-line ratio median {np.median(ratio):.2f}, 90th percentile {np.quantile(ratio, 0.9):.2f}, 99th percentile {np.quantile(ratio, 0.99):.2f}.",
        f"- {int((ratio > DETOUR_RATIO_FLAG).sum())} pairs ({(ratio > DETOUR_RATIO_FLAG).mean():.1%}) exceed {DETOUR_RATIO_FLAG:.1f}; the five longest are drawn in `fig_detours.png`.", "",
        _table(detours), "",
        "## 5. Baseline coverage of the observed networks", "",
        "Share of population within a walking threshold, any time. Time windows are in `baseline_coverage.csv`.", "",
        _table(shown, 0), "",
    ]
    (out / "report.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    config.note(f"validation: reference identical={reference_ok}, beyond-cutoff agree={beyond_ok}; report in outputs/validation/report.md")
