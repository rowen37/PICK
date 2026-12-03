"""Siting models, parameter selection, and comparison with the observed Vinted Go network.

Four models pick k sites from the existing shops. The k-means model clusters where people live
(population-weighted, Euclidean) and moves each centre to the nearest shop — the naive baseline.
The p-median model minimizes population-weighted walking distance on the network (the
objective-aligned version of k-means). The max-coverage model greedily maximizes the population
within a walking threshold, with an exact MILP solution for comparison and a random-selection
band to show what any spatial spread would achieve.
"""
from __future__ import annotations

import geopandas as gpd
import matplotlib
import numpy as np
import pandas as pd
from scipy import sparse
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.spatial import cKDTree
from sklearn.cluster import KMeans

from . import access, config, metrics

IDEAL_COLUMNS = ["site_id", "source", "name", "x", "y", "model", "k", "cluster", "weight", "nearest_shop_id", "nearest_shop_m"]


def build_ideal_points(cfg: dict) -> None:
    """Population-weighted k-means centres for k = 1..k_max under each demand model."""
    processed = cfg["paths"]["processed"]
    locate = cfg["locate"]
    demand = pd.read_csv(processed / "demand_points.csv")
    sites = pd.read_csv(processed / "sites.csv")
    shops = sites[(sites["source"] == "shop") & sites["active"].astype(bool)].reset_index(drop=True)
    tree = cKDTree(shops[["x", "y"]].to_numpy())
    rows = []
    for model, points in demand.groupby("model"):
        xy, weight = points[["x", "y"]].to_numpy(), points["weight"].to_numpy()
        for k in range(1, min(locate["k_max"], len(points)) + 1):
            labels = KMeans(n_clusters=k, n_init=locate["n_init"], random_state=locate["random_state"]).fit_predict(xy, sample_weight=weight)
            for cluster in range(k):
                member = labels == cluster
                if not member.any():
                    continue
                center = np.average(xy[member], axis=0, weights=weight[member])
                distance, nearest = tree.query(center)
                rows.append({"site_id": f"kmeans:{model}:{k}:{cluster}", "source": "kmeans", "name": f"k-means {model} k={k} #{cluster}",
                             "x": center[0], "y": center[1], "model": model, "k": k, "cluster": cluster, "weight": float(weight[member].sum()),
                             "nearest_shop_id": shops.loc[nearest, "site_id"], "nearest_shop_m": float(distance)})
    ideal = pd.DataFrame(rows, columns=IDEAL_COLUMNS)
    ideal.to_csv(processed / "ideal_points.csv", index=False)
    config.note(f"wrote {len(ideal)} k-means ideal points (k = 1..{locate['k_max']}, models: {sorted(demand['model'].unique())})")


def max_coverage(distances: access.Distances, candidates: list[str], point_ids: list[str], weight: np.ndarray,
                 threshold: float, k: int, fixed: list[str] | None = None) -> list[str]:
    """Choose k candidate sites covering the most weight within a threshold (greedy, then swaps)."""
    if not candidates or k <= 0:
        return []
    reach = distances._rows(candidates, point_ids) <= threshold  # one row per candidate site
    covered = {site: reach[index] for index, site in enumerate(candidates)}
    count = sum((covered[site].astype(int) for site in (fixed or [])), start=np.zeros(len(point_ids), dtype=int))
    chosen: list[str] = []

    def gain(count_, mask):
        return float(weight[(count_ == 0) & mask].sum())

    while len(chosen) < k:
        best = max((site for site in candidates if site not in chosen), key=lambda site: gain(count, covered[site]))
        chosen.append(best)
        count += covered[best]
    improved = True
    while improved:  # swap a chosen site for an unchosen one while that adds coverage
        improved = False
        for position, out in enumerate(chosen):
            without = count - covered[out]
            options = [site for site in candidates if site not in chosen]
            if not options:
                break  # every candidate is chosen; nothing left to swap in
            additions = [gain(without, covered[site]) for site in options]
            best = int(np.argmax(additions))
            if additions[best] > gain(without, covered[out]) + 1e-9:
                chosen[position] = options[best]
                count = without + covered[options[best]]
                improved = True
    return chosen


def snapped_shops(ideal: pd.DataFrame, model: str, k: int) -> list[str]:
    """Existing shops that host the k ideal points of one model, without duplicates."""
    return ideal[(ideal["model"] == model) & (ideal["k"] == k)]["nearest_shop_id"].drop_duplicates().tolist()


def snapped_shops_in(ideal: pd.DataFrame, model: str, k: int, available: list[str], sites: pd.DataFrame) -> list[str]:
    """Existing shops nearest to the k ideal points, restricted to a candidate pool.

    The any-time siting reads `nearest_shop_id` from ideal_points.csv; for a time window the
    pool is only the shops open then, so every centre re-snaps to its nearest open shop.
    """
    centers = ideal[(ideal["model"] == model) & (ideal["k"] == k)]
    shops = sites[sites["site_id"].isin(available)]
    if not len(centers) or not len(shops):
        return []
    tree = cKDTree(shops[["x", "y"]].to_numpy())
    return shops.iloc[tree.query(centers[["x", "y"]].to_numpy())[1]]["site_id"].drop_duplicates().tolist()


def p_median(distances: access.Distances, candidates: list[str], point_ids: list[str], weight: np.ndarray,
             k: int, penalty_m: float) -> list[str]:
    """Greedy-then-swap k sites (existing shops) minimizing population-weighted walking distance.

    Pairs beyond the cutoff cost `penalty_m`, so shops that leave residents unreachable are
    avoided. This is the network-distance answer to the k-means objective mismatch.
    """
    if not candidates or k <= 0:
        return []
    matrix = distances.submatrix(candidates, point_ids)
    cost = np.where(np.isfinite(matrix), matrix, penalty_m)
    best = np.full(cost.shape[1], penalty_m, dtype=float)  # no sites chosen yet: unreachable everywhere
    chosen, remaining = [], list(range(len(candidates)))
    while len(chosen) < min(k, len(candidates)):
        gains = [(np.maximum(best - cost[i], 0) * weight).sum() for i in remaining]
        pick = remaining.pop(int(np.argmax(gains)))
        best = np.minimum(best, cost[pick])
        chosen.append(pick)
    improved = True
    while improved:  # swap one chosen site for an unchosen one while that lowers total cost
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


def exact_max_coverage(distances: access.Distances, candidates: list[str], point_ids: list[str],
                       weight: np.ndarray, threshold: float, k: int) -> tuple[list[str], float]:
    """Optimal k shops for threshold coverage, solved exactly with HiGHS (scipy.optimize.milp).

    Returns (chosen site ids, covered weight). Solves the certificate problem for the greedy
    result: how much of the population could k sites cover at best.
    """
    if not candidates or k <= 0:
        return [], 0.0
    reach = distances.submatrix(candidates, point_ids) <= threshold
    columns = np.flatnonzero(reach.any(axis=0))
    if not len(columns):
        return [], 0.0
    reach = reach[:, columns]
    covered_weight = weight[columns]
    # Collapse demand points covered by the exact same subset of candidate sites (mathematically identical MILP).
    unique_reach, inverse = np.unique(reach.T, axis=0, return_inverse=True)
    reach = unique_reach.T
    covered_weight = np.bincount(inverse, weights=covered_weight)
    n_sites, n_points = reach.shape
    k = min(k, n_sites)
    objective = np.concatenate([np.zeros(n_sites), -covered_weight])  # milp minimizes
    constraint_covered = LinearConstraint(
        sparse.hstack([sparse.csr_matrix((-reach.astype(float)).T), sparse.identity(n_points, format="csr")], format="csr"),
        np.full(n_points, -np.inf), np.zeros(n_points),
    )
    constraint_count = LinearConstraint(
        sparse.csr_matrix(np.concatenate([np.ones(n_sites), np.zeros(n_points)])[None, :]),
        [k], [k],
    )
    # Only site variables need integrality: for any binary x, maximizing positive-weighted y_j
    # subject to 0 <= y_j <= 1 and y_j <= sum_{i covers j} x_i forces every optimal y_j to {0, 1}.
    integrality = np.concatenate([np.ones(n_sites), np.zeros(n_points)])
    result = milp(objective, integrality=integrality, bounds=Bounds(0, 1),
                  constraints=[constraint_covered, constraint_count])
    if not result.success:
        raise RuntimeError(f"exact max-coverage MILP failed: {result.message}")
    chosen = [candidates[i] for i in np.flatnonzero(result.x[:n_sites] > 0.5)]
    return chosen, float(-result.fun)


def random_band(distances: access.Distances, candidates: list[str], point_ids: list[str], weight: np.ndarray,
                threshold: float, k: int, draws: int, rng) -> tuple[float, float]:
    """Mean and standard deviation of threshold coverage over random k-site selections."""
    if not candidates or k <= 0:
        return 0.0, 0.0
    reach = distances.submatrix(candidates, point_ids) <= threshold
    samples = np.empty(draws)
    for draw in range(draws):
        selected = rng.choice(len(candidates), size=min(k, len(candidates)), replace=False)
        samples[draw] = weight[reach[selected].any(axis=0)].sum() / weight.sum()
    return float(samples.mean()), float(samples.std())


def kmeans_stability(cfg: dict, distances: access.Distances, demand: pd.DataFrame, shops: pd.DataFrame, thresholds) -> pd.DataFrame:
    """Coverage spread of the snapped k-means siting across seeds and n_init values.

    This is the evidence behind the n_init and random_state choices: if coverage barely moves
    across seeds, the reported k-means numbers are not an artifact of one lucky initialization.
    """
    locate = cfg["locate"]
    raw_seeds = locate["stability_seeds"]
    seeds = list(raw_seeds) if isinstance(raw_seeds, (list, tuple)) else list(range(int(raw_seeds)))
    shops = shops.reset_index(drop=True)
    tree = cKDTree(shops[["x", "y"]].to_numpy())
    rows = []
    for model, points in demand.groupby("model"):
        xy, weight = points[["x", "y"]].to_numpy(), points["weight"].to_numpy()
        point_ids = points["point_id"].tolist()
        for k in locate["stability_k_values"]:
            for seed in seeds:
                labels = KMeans(n_clusters=k, n_init=locate["n_init"], random_state=seed).fit_predict(xy, sample_weight=weight)
                centers = np.array([np.average(xy[labels == cluster], axis=0, weights=weight[labels == cluster]) for cluster in range(k)])
                shops_k = shops.loc[tree.query(centers)[1], "site_id"].drop_duplicates().tolist()
                stats = access.coverage(distances, shops_k, points, thresholds)
                rows.append({"model": model, "k": k, "seed": seed, "n_init": locate["n_init"], "effective_sites": len(shops_k), **stats})
        for n_init in locate["n_init_values"]:  # does a heavier search change the answer?
            for seed in seeds:
                labels = KMeans(n_clusters=locate["stability_k_values"][-1], n_init=n_init, random_state=seed).fit_predict(xy, sample_weight=weight)
                centers = np.array([np.average(xy[labels == cluster], axis=0, weights=weight[labels == cluster]) for cluster in range(labels.max() + 1)])
                shops_k = shops.loc[tree.query(centers)[1], "site_id"].drop_duplicates().tolist()
                stats = access.coverage(distances, shops_k, points, thresholds)
                rows.append({"model": model, "k": locate["stability_k_values"][-1], "seed": seed, "n_init": n_init, "effective_sites": len(shops_k), **stats})
    return pd.DataFrame(rows)


def compare(cfg: dict) -> None:
    """Compare observed networks with the four siting models, with the parameter evidence.

    The siting models solve once on all active candidate shops (the "any time" rows) and again
    for each configured time window on the shops open at that moment, so `siting_models.csv`,
    `coverage_curves.csv`, and `random_null_windows.csv` carry a window column.
    """
    processed = cfg["paths"]["processed"]
    out = cfg["paths"]["outputs"] / "locate"
    out.mkdir(parents=True, exist_ok=True)
    thresholds = cfg["thresholds_m"]
    locate = cfg["locate"]
    rng = np.random.default_rng(locate["random_state"])
    rng_windows = np.random.default_rng(locate["random_state"] + 1)  # separate stream: any-time band stays reproducible
    sites = pd.read_csv(processed / "sites.csv")
    ideal = pd.read_csv(processed / "ideal_points.csv")
    demand = pd.read_csv(processed / "demand_points.csv")
    distances = access.Distances.load(processed)

    observed = {
        "usps": access.windows_for(sites, "usps", cfg),
        "vinted_go": access.windows_for(sites, "vinted", cfg),
        "candidate_shops": access.windows_for(sites, "shop", cfg),
    }
    observed["usps+vinted_go"] = {w: observed["usps"][w] + observed["vinted_go"][w] for w in observed["usps"]}
    observed["usps+candidate_shops"] = {w: observed["usps"][w] + observed["candidate_shops"][w] for w in observed["usps"]}
    table = access.network_table(distances, sites, demand, observed, thresholds, cfg["time_windows"])
    table.to_csv(out / "observed_networks.csv", index=False)

    k_ref = len(observed["vinted_go"][None])
    config.note(f"comparing siting models with the {k_ref} active Vinted Go points")

    config.note("computing the richer network metrics (choice, decay, weekly open hours, USPS deltas)")
    rich = _rich_metrics(cfg, distances, sites, demand, observed)
    rich.to_csv(out / "network_metrics.csv", index=False)

    all_open = access.available_sites(sites, "shop")
    model_rows, random_rows, curve_rows, window_random_rows, p_median_by_model = [], [], [], [], {}
    windows = [None] + cfg["time_windows"]
    for model, points in demand.groupby("model"):
        point_ids = points["point_id"].tolist()
        weight = points["weight"].to_numpy()
        config.note(f"siting models for population model {model!r}")
        for k in range(1, locate["k_max"] + 1):
            for window in windows:
                window_id = window["id"] if window else None
                open_shops = access.available_sites(sites, "shop", window_id)
                window_label = window["id"] if window else "any time"
                # each model re-solves on the shops open at this moment, so a window with
                # earlier closing times can relocate the network, not just shrink it
                p_median_ids = p_median(distances, open_shops, point_ids, weight, k, 2 * max(thresholds))
                if window is None:
                    p_median_by_model.setdefault(model, {})[k] = p_median_ids
                snapped = snapped_shops(ideal, model, k) if window is None else snapped_shops_in(ideal, model, k, open_shops, sites)
                choices = (
                    ("kmeans_snapped", snapped),
                    ("kmeans_ideal", ideal[(ideal["model"] == model) & (ideal["k"] == k)]["site_id"].tolist()),
                    ("p_median", p_median_ids),
                )
                for name, site_ids in choices:
                    stats = access.coverage(distances, site_ids, points, thresholds)
                    row = {"model": model, "siting": name, "k": k, "threshold": None, "window": window_label, **stats}
                    model_rows.append(row)
                    curve_rows.append({**row, "sites": ";".join(site_ids)})
                for threshold in thresholds:
                    best = max_coverage(distances, open_shops, point_ids, weight, threshold, min(k, len(open_shops)))
                    stats = access.coverage(distances, best, points, thresholds)
                    row = {"model": model, "siting": "max_coverage", "k": k, "threshold": threshold, "window": window_label, **stats}
                    model_rows.append(row)
                    curve_rows.append({**row, "sites": ";".join(best)})
                if window is not None and k == k_ref:
                    # the window-conditional random null at the comparison k; kept in its own
                    # file so the any-time band (random_null.csv) keeps its original schema
                    for threshold in thresholds:
                        mean, std = random_band(distances, open_shops, point_ids, weight, threshold, k, locate["random_null_draws"], rng_windows)
                        window_random_rows.append({"model": model, "k": k, "threshold": threshold, "window": window_label, "mean": mean, "std": std})
            for threshold in thresholds:
                mean, std = random_band(distances, all_open, point_ids, weight, threshold, k, locate["random_null_draws"], rng)
                random_rows.append({"model": model, "k": k, "threshold": threshold, "mean": mean, "std": std})
        exact_ks = range(1, locate["k_max"] + 1) if model == "parcel" else [k_ref]
        for window in windows:
            window_id = window["id"] if window else None
            window_shops = all_open if window is None else access.available_sites(sites, "shop", window_id)
            window_label = window["id"] if window else "any time"
            for threshold in thresholds:
                for ke in (exact_ks if window is None else [k_ref]):
                    chosen, optimum = exact_max_coverage(distances, window_shops, point_ids, weight, threshold, ke)
                    stats = access.coverage(distances, chosen, points, thresholds)
                    row = {"model": model, "siting": "exact_max_coverage", "k": ke, "threshold": threshold, "window": window_label,
                           **stats, "optimum_weight": optimum}
                    model_rows.append(row)
                    curve_rows.append({**row, "sites": ";".join(chosen)})
        for window in windows:
            window_id = window["id"] if window else None
            stats = access.coverage(distances, observed["vinted_go"][window_id], points, thresholds)
            model_rows.append({"model": model, "siting": "vinted_go", "k": k_ref, "threshold": None,
                               "window": window_id or "any time", **stats})

    models = pd.DataFrame(model_rows)
    # rows without a threshold objective carry None, which would force the column to float and
    # break the covered_{threshold} column lookups; keep it integer
    models["threshold"] = models["threshold"].astype("Int64")
    models.to_csv(out / "siting_models.csv", index=False)
    pd.DataFrame(curve_rows).to_csv(out / "coverage_curves.csv", index=False)
    randoms = pd.DataFrame(random_rows)
    randoms.to_csv(out / "random_null.csv", index=False)
    pd.DataFrame(window_random_rows).to_csv(out / "random_null_windows.csv", index=False)

    config.note("finding knees on the coverage curves")
    knees = _knee_table(models, thresholds)
    knees.to_csv(out / "k_selection.csv", index=False)

    config.note("running the k-means seed and n_init stability experiment")
    shops = sites[(sites["source"] == "shop") & sites["active"].astype(bool)]
    stability = kmeans_stability(cfg, distances, demand, shops, thresholds)
    stability.to_csv(out / "stability.csv", index=False)

    config.note("writing the block-level coverage table and change map")
    _block_outputs(cfg, distances, sites, ideal, demand, observed, p_median_by_model, k_ref, out)

    _point_comparison(distances, sites, ideal, demand, k_ref).to_csv(out / "vinted_points_vs_model.csv", index=False)
    _map_figure(cfg, sites, ideal, demand, k_ref, out / "vinted_vs_kmeans.png")
    _curve_figure(models, randoms, table, k_ref, out / "coverage_curves.png", max(thresholds))
    window_randoms = pd.read_csv(out / "random_null_windows.csv")
    _summary(cfg, table, rich, models, randoms, window_randoms, knees, stability, k_ref, out / "summary.md")


def _rich_metrics(cfg, distances, sites, demand, observed) -> pd.DataFrame:
    """Choice, decay, weekly open hours, and deltas against the USPS baseline, per network."""
    thresholds = cfg["thresholds_m"]
    beta = cfg["metrics"]["decay_betas_per_m"][1]  # the central decay rate
    rows = []
    for model, points in demand.groupby("model"):
        for name, by_window in observed.items():
            for window, ids in by_window.items():
                row = {"model": model, "network": name, "window": window or "any time"}
                for threshold in thresholds:
                    row[f"choice2_{threshold}"] = round(metrics.choice_share(distances, ids, points, threshold), 4)
                row.update(metrics.baseline_delta(distances, observed["usps"][window], ids, points, thresholds))
                row[f"decay_beta_{beta}"] = round(metrics.decay_access(distances, ids, points, beta), 3)
                if window is None and model == "parcel":
                    for threshold in (400, 800):
                        confirmed = metrics.weekly_open_hours(distances, sites, ids, points, threshold)
                        optimistic = metrics.weekly_open_hours(distances, sites, ids, points, threshold, unknown_open=True)
                        row[f"weekly_hours_{threshold}_median"] = round(float(metrics.weighted_median(confirmed, points["weight"])), 1)
                        row[f"weekly_hours_{threshold}_median_unknown_open"] = round(float(metrics.weighted_median(optimistic, points["weight"])), 1)
                rows.append(row)
    frame = pd.DataFrame(rows)
    for column in frame.columns:
        if column.startswith(("newly_covered", "median_saved")):
            frame[column] = frame[column].round(1)
    return frame


def _knee_table(models: pd.DataFrame, thresholds) -> pd.DataFrame:
    """Knee k on the any-time coverage curve of each siting model, per population model.

    Only sitings with a full k-sweep enter: the observed network and the k-reference rows
    cover a single k each, and a one-point curve has no knee.
    """
    rows = []
    sweep = models[(models["window"] == "any time")].drop_duplicates(["model", "siting", "k", "threshold"])
    for (model, siting), group in sweep.groupby(["model", "siting"]):
        group = group[group["threshold"].isna()].sort_values("k").drop_duplicates("k")
        if len(group) < 5:
            continue
        for threshold in thresholds:
            k_knee = metrics.knee(group[f"covered_{threshold}"].to_numpy())
            rows.append({"model": model, "siting": siting, "threshold": threshold, "k_knee": k_knee,
                         "covered_at_knee": float(group.loc[group["k"] == k_knee, f"covered_{threshold}"].iloc[0])})
    threshold_based = sweep[sweep["threshold"].notna() & (sweep["siting"] == "max_coverage")]
    for (model, threshold), group in threshold_based.groupby(["model", "threshold"]):
        group = group.sort_values("k").drop_duplicates("k")
        if len(group) < 5:
            continue
        k_knee = metrics.knee(group[f"covered_{threshold}"].to_numpy())
        rows.append({"model": model, "siting": "max_coverage", "threshold": threshold, "k_knee": k_knee,
                     "covered_at_knee": float(group.loc[group["k"] == k_knee, f"covered_{threshold}"].iloc[0])})
    return pd.DataFrame(rows).sort_values(["model", "threshold", "siting"])


def _block_outputs(cfg, distances, sites, ideal, demand, observed, p_median_by_model, k_ref, out) -> None:
    """Per-block coverage table and the map of what the Vinted Go layer adds over USPS."""
    blocks = gpd.read_file(cfg["paths"]["processed"] / "study_area.gpkg", layer="blocks", engine="pyogrio")
    blocks = blocks[blocks["in_study"]].copy()
    points = demand[demand["model"] == "block"].set_index("point_id")
    networks = {
        "usps": observed["usps"][None], "vinted_go": observed["vinted_go"][None],
        "usps+vinted_go": observed["usps+vinted_go"][None], "candidate_shops": observed["candidate_shops"][None],
        "kmeans_snapped_k_ref": snapped_shops(ideal, "block", k_ref), "p_median_k_ref": p_median_by_model["block"][k_ref],
    }
    table = blocks[["GEOID", "POP100"]].copy()
    point_ids = points.index.tolist()
    for name, ids in networks.items():
        # walking distance per block, matched by GEOID rather than by row order
        by_geoid = pd.Series(distances.nearest(ids, point_ids), index=[p.removeprefix("blk:") for p in point_ids])
        table[f"{name}_nearest_m"] = table["GEOID"].map(by_geoid)
        for threshold in (400, 800):
            table[f"{name}_within_{threshold}"] = table[f"{name}_nearest_m"] <= threshold
    table.to_csv(out / "block_coverage.csv", index=False)

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    joined = blocks.merge(table[["GEOID", "usps_within_400", "usps+vinted_go_within_400"]], on="GEOID")
    joined["added"] = np.where(~joined["usps+vinted_go_within_400"], "beyond 400 m of both",
                               np.where(joined["usps_within_400"], "already within USPS range", "newly covered by Vinted Go"))
    fig, ax = plt.subplots(figsize=(10, 9))
    joined.plot(ax=ax, column="added", categorical=True, cmap="OrRd", linewidth=0.2, edgecolor="lightgray",
                legend=True, legend_kwds={"loc": "lower left", "fontsize": 8}, missing_kwds={"color": "lightgray"})
    for source, color, marker in (("usps", "blue", "P"), ("vinted", "red", "*")):
        part = sites[(sites["source"] == source) & sites["active"].astype(bool) & sites["in_study"]]
        ax.scatter(part["x"], part["y"], s=70, c=color, marker=marker, edgecolor="black", linewidth=0.4, zorder=3, label=f"{source} (active, in study)")
    ax.legend(loc="lower left", fontsize=8)
    ax.set_title("What the Vinted Go layer adds over USPS at 400 m walking")
    ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(out / "fig_block_change.png", dpi=150)
    plt.close(fig)


def _point_comparison(distances, sites, ideal, demand, k_ref) -> pd.DataFrame:
    """For each Vinted Go point: what kind of shop it is, and how far the models put their nearest site."""
    reference_model = "parcel"
    points = demand[demand["model"] == reference_model]
    vinted = sites[sites["source"] == "vinted"].reset_index(drop=True)
    active_vinted_ids = vinted.loc[vinted["active"].astype(bool), "site_id"].tolist()
    chosen = snapped_shops(ideal, reference_model, k_ref)
    centers = ideal[(ideal["model"] == reference_model) & (ideal["k"] == k_ref)]
    nearest_vinted = pd.Series(distances.nearest_site(active_vinted_ids, points["point_id"].tolist()), index=points.index)
    nearest_model = pd.Series(distances.nearest_site(chosen, points["point_id"].tolist()), index=points.index)
    weight = points["weight"].to_numpy()
    tree_shop, tree_center = cKDTree(sites.loc[sites["site_id"].isin(chosen), ["x", "y"]].to_numpy()), cKDTree(centers[["x", "y"]].to_numpy())
    rows = []
    for _, site in vinted.iterrows():
        served_by = (nearest_vinted == site["site_id"]).to_numpy()
        same = served_by & (nearest_model == site["site_id"]).to_numpy()
        rows.append({"site_id": site["site_id"], "name": site["name"], "in_study": bool(site["in_study"]), "active": bool(site["active"]),
                     "hours_wed_noon": site["open_wed_noon"], "hours_wed_evening": site["open_wed_evening"], "hours_sat_noon": site["open_sat_noon"],
                     "osm_type": site["shop_type"], "osm_match": site["match_quality"],
                     "population_served": float(weight[served_by].sum()), "share_of_nearest_kept": float(weight[same].sum() / weight[served_by].sum()) if served_by.any() else float("nan"),
                     "m_to_nearest_kmeans_shop": float(tree_shop.query([site["x"], site["y"]])[0]),
                     "m_to_nearest_kmeans_center": float(tree_center.query([site["x"], site["y"]])[0])})
    return pd.DataFrame(rows)


def _map_figure(cfg, sites, ideal, demand, k_ref, path) -> None:
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    model = "parcel"
    points = demand[demand["model"] == model]
    chosen = set(snapped_shops(ideal, model, k_ref))
    centers = ideal[(ideal["model"] == model) & (ideal["k"] == k_ref)]
    shops = sites[sites["source"] == "shop"]
    vinted = sites[(sites["source"] == "vinted") & sites["active"].astype(bool)]
    boundary = gpd.read_file(cfg["paths"]["processed"] / "study_area.gpkg", layer="boundary", engine="pyogrio")
    fig, ax = plt.subplots(figsize=(10, 9))
    boundary.boundary.plot(ax=ax, color="black", linewidth=1)
    ax.scatter(points["x"], points["y"], s=2, c="lightgray", label="residential demand (parcel model)")
    ax.scatter(shops["x"], shops["y"], s=12, c="tab:blue", alpha=0.5, label="candidate shops (OSM)")
    ax.scatter(sites.loc[sites["site_id"].isin(chosen), "x"], sites.loc[sites["site_id"].isin(chosen), "y"], s=60, c="tab:green", marker="s", edgecolor="black", label=f"k-means snapped to shops (k={k_ref})")
    ax.scatter(centers["x"], centers["y"], s=90, c="tab:orange", marker="X", label=f"k-means ideal points (k={k_ref})")
    ax.scatter(vinted["x"], vinted["y"], s=80, c="tab:red", marker="*", label=f"Vinted Go points, active ({len(vinted)})")
    ax.set_aspect("equal")
    ax.legend(loc="lower left", fontsize=8)
    ax.set_title("Observed Vinted Go network against k-means siting, University City")
    ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _curve_figure(models: pd.DataFrame, randoms: pd.DataFrame, table: pd.DataFrame, k_ref: int,
                  path, threshold: float) -> None:
    """Coverage against k: heuristic and exact siting models, the random band, and the observed network."""
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    anytime = models[(models["window"] == "any time") & models["threshold"].isna()]
    per_threshold = models[(models["window"] == "any time") & (models["threshold"] == threshold)]
    band = randoms[randoms["threshold"] == threshold]
    observed = table[(table["network"] == "vinted_go") & (table["window"] == "any time")]

    fig, axes = plt.subplots(1, observed["model"].nunique(), figsize=(12, 4.8), sharey=True)
    for ax, model in zip(np.atleast_1d(axes), observed["model"].unique()):
        for siting, color in (("kmeans_snapped", "tab:green"), ("kmeans_ideal", "tab:orange"), ("p_median", "tab:purple")):
            part = anytime[(anytime["model"] == model) & (anytime["siting"] == siting)].sort_values("k")
            ax.plot(part["k"], part[f"covered_{threshold}"], marker="o", markersize=3, color=color, label=siting)
        part = per_threshold[(per_threshold["model"] == model) & (per_threshold["siting"] == "max_coverage")].sort_values("k")
        ax.plot(part["k"], part[f"covered_{threshold}"], marker="o", markersize=3, color="tab:blue", label="max_coverage (greedy)")
        part = per_threshold[(per_threshold["model"] == model) & (per_threshold["siting"] == "exact_max_coverage")].sort_values("k")
        ax.scatter(part["k"], part[f"covered_{threshold}"], marker="*", s=70, color="black", label="exact optimum", zorder=3)
        part = band[band["model"] == model].sort_values("k")
        ax.fill_between(part["k"], part["mean"] - part["std"], part["mean"] + part["std"], alpha=0.25, color="gray", label="random selection ±1 sd")
        vinted = observed[observed["model"] == model]
        if len(vinted):
            ax.scatter([k_ref], [vinted[f"covered_{threshold}"].iloc[0]], marker="^", s=90, color="tab:red", zorder=4, label="Vinted Go (observed)")
        ax.set_title(f"population model: {model}")
        ax.set_xlabel("k (sites)")
        ax.grid(alpha=0.3)
    np.atleast_1d(axes)[0].set_ylabel(f"share of population within {threshold:.0f} m walking")
    np.atleast_1d(axes)[0].legend(fontsize=7)
    fig.suptitle(f"Coverage against the number of sites, any time, {threshold:.0f} m walking")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _summary(cfg, table, rich, models, randoms, window_randoms, knees, stability, k_ref, path) -> None:
    """Compact markdown comparison with the parameter evidence behind the siting models."""
    thresholds = cfg["thresholds_m"]
    anchor = [t for t in thresholds if t >= 400]
    lines = [
        "# Observed networks against siting models", "",
        f"All numbers are population shares under identical walking distances. k = {k_ref} matches the active "
        f"Vinted Go network for like-for-like comparison; knees on the coverage curves (`k_selection.csv`) answer "
        "how many sites the coverage objective itself would ask for.", "",
        "## 1. Observed networks", "",
    ]
    for model in ("block", "parcel"):
        part = table[table["model"] == model]
        lines += [f"### Population model: {model}", "",
                  "| Network (window) | Sites | " + " | ".join(f"within {t} m" for t in anchor) + " | Median m |",
                  "| --- | ---: | " + " ---: |" * len(anchor) + " ---: |"]
        for _, row in part.iterrows():
            lines.append(f"| {row['network']} ({row['window']}) | {row['sites']} | "
                         + " | ".join(f"{row[f'covered_{t}']:.1%}" for t in anchor) + f" | {row['median_m']:.0f} |")
        lines.append("")

    lines += ["## 2. Same k, any time: four siting models against the observed network", ""]
    same_k = models[(models["k"] == k_ref) & (models["window"] == "any time")]
    free = same_k[same_k["threshold"].isna()].set_index(["model", "siting"])
    fixed = same_k[same_k["threshold"].notna()].set_index(["model", "siting", "threshold"])
    band = randoms[randoms["k"] == k_ref]
    lines += ["| Siting model | Population model | Sites | " + " | ".join(f"within {t} m" for t in anchor) + " |",
              "| --- | --- | ---: | " + " ---: |" * len(anchor)]
    for model in ("block", "parcel"):
        for siting in ("vinted_go", "kmeans_snapped", "kmeans_ideal", "p_median"):
            row = free.loc[(model, siting)]
            lines.append(f"| {siting} | {model} | {row['sites']} | " + " | ".join(f"{row[f'covered_{t}']:.1%}" for t in anchor) + " |")
        for threshold in anchor:
            for siting in ("max_coverage", "exact_max_coverage"):
                row = fixed.loc[(model, siting, threshold)]
                lines.append(f"| {siting} (objective {threshold:.0f} m) | {model} | {row['sites']} | "
                             + " | ".join(f"{row[f'covered_{t}']:.1%}" for t in anchor) + " |")
        cells = [f"{band[(band['model'] == model) & (band['threshold'] == t)]['mean'].iloc[0]:.1%}"
                 f" ± {band[(band['model'] == model) & (band['threshold'] == t)]['std'].iloc[0]:.1%}"
                 for t in anchor]
        lines.append(f"| random selection ({cfg['locate']['random_null_draws']} draws) | {model} | {k_ref} | " + " | ".join(cells) + " |")
    lines += [""]

    lines += ["## 3. Same k, re-solved for each time window", "",
              f"The siting models pick their k = {k_ref} shops again from the candidates open at that moment "
              "(opening hours completed from official store pages and public listings; OSM hours stay authoritative "
              "where they parse), so the network can move to different shops when closing times bite. The observed "
              "networks keep their own hours, and the `candidate_shops` row of section 1 shows how many shops stay "
              "open in each window. Shops whose hours could not be verified still count as open.", ""]
    window_labels = [("any time", "any time")] + [(w["id"], w["label"]) for w in cfg["time_windows"]]
    for model in ("block", "parcel"):
        same_k = models[(models["model"] == model) & (models["k"] == k_ref)]
        free = same_k[same_k["threshold"].isna()].set_index(["siting", "window"])
        fixed = same_k[same_k["threshold"].notna()].set_index(["siting", "window", "threshold"])
        open_counts = table[(table["model"] == model) & (table["network"] == "candidate_shops")].set_index("window")["sites"]
        lines += [f"### Population model: {model}", "",
                  "| Window | Candidate shops open | Vinted Go (observed) | k-means | p-median | max coverage 400 m | exact optimum 400 m | random selection |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
        for window_id, window_label in window_labels:
            if window_id == "any time":
                draw = randoms[(randoms["model"] == model) & (randoms["k"] == k_ref) & (randoms["threshold"] == 400)]
            else:
                draw = window_randoms[(window_randoms["model"] == model) & (window_randoms["k"] == k_ref)
                                      & (window_randoms["window"] == window_id) & (window_randoms["threshold"] == 400)]
            cells = [
                f"{int(open_counts.get(window_id, 0))}",
                f"{free.loc[('vinted_go', window_id), 'covered_400']:.1%}",
                f"{free.loc[('kmeans_snapped', window_id), 'covered_400']:.1%}",
                f"{free.loc[('p_median', window_id), 'covered_400']:.1%}",
                f"{fixed.loc[('max_coverage', window_id, 400), 'covered_400']:.1%}",
                f"{fixed.loc[('exact_max_coverage', window_id, 400), 'covered_400']:.1%}",
                f"{draw['mean'].iloc[0]:.1%} ± {draw['std'].iloc[0]:.1%}",
            ]
            lines.append(f"| {window_label} | " + " | ".join(cells) + " |")
        lines += [""]

    lines += ["## 4. How many sites would the coverage objective ask for (knees on the k-sweep)", ""]
    for model in ("block", "parcel"):
        part = knees[knees["model"] == model]
        lines += [f"### Population model: {model}", "", "| Siting model | " + " | ".join(f"k* at {t} m" for t in anchor) + " |",
                  "| --- | " + " ---: |" * len(anchor)]
        for siting in ("kmeans_snapped", "p_median", "max_coverage"):
            row = part[part["siting"] == siting].set_index("threshold")["k_knee"]
            lines.append(f"| {siting} | " + " | ".join(str(row.get(t, "—")) for t in anchor) + " |")
        lines.append("")

    raw_seeds = cfg["locate"]["stability_seeds"]
    seed_desc = ", ".join(map(str, raw_seeds)) if isinstance(raw_seeds, (list, tuple)) else f"0..{int(raw_seeds) - 1}"
    lines += ["## 5. k-means parameter evidence", "",
              f"Coverage of the snapped k-means siting across initialization seeds ({seed_desc}; fixed n_init = "
              f"{cfg['locate']['n_init']}), and across n_init values (same seeds). If the spread is small, the "
              "reported k-means numbers are not an initialization artifact.", ""]
    seed_rows = stability[stability["n_init"] == cfg["locate"]["n_init"]]
    spread = seed_rows.groupby(["model", "k"]).agg(covered_400_mean=("covered_400", "mean"), covered_400_sd=("covered_400", "std"),
                                                   covered_800_mean=("covered_800", "mean"), covered_800_sd=("covered_800", "std"),
                                                   effective_sites_mean=("effective_sites", "mean")).reset_index()
    lines += ["| Population model | k | effective sites | within 400 m | within 800 m |", "| --- | ---: | ---: | --- | --- |"]
    for _, row in spread.iterrows():
        lines.append(f"| {row['model']} | {row['k']:.0f} | {row['effective_sites_mean']:.1f} | "
                     f"{row['covered_400_mean']:.1%} ± {row['covered_400_sd']:.1%} | {row['covered_800_mean']:.1%} ± {row['covered_800_sd']:.1%} |")
    n_init_k = cfg["locate"]["stability_k_values"][-1]
    n_init_spread = (
        stability[stability["k"] == n_init_k]
        .drop_duplicates(["model", "k", "seed", "n_init"])
        .groupby(["model", "n_init"])["covered_400"].mean()
        .groupby("model").agg(["min", "max"])
    )
    lines += ["", f"Mean within-400 m coverage at k = {n_init_k} by n_init (seeds {seed_desc}): "
              + "; ".join(f"{model}: {row['min']:.1%}–{row['max']:.1%}" for model, row in n_init_spread.iterrows()) + ".", ""]

    lines += ["## 6. Richer network metrics (parcel model, any time)", "",
              "Choice is the share with at least two sites in range; newly covered is relative to the USPS baseline; "
              "weekly hours count how long per week an open site stands within range (parsed schedules only, and with "
              "unknown hours assumed open in brackets).", "",
              "| Network | Choice 400 m | Newly covered 400 m | Median saved m | Weekly open hours 400 m | Decay access |",
              "| --- | ---: | ---: | ---: | ---: | ---: |"]
    part = rich[(rich["model"] == "parcel") & (rich["window"] == "any time")]
    beta_column = f"decay_beta_{cfg['metrics']['decay_betas_per_m'][1]}"
    for _, row in part.iterrows():
        weekly = f"{row.get('weekly_hours_400_median', float('nan')):.0f} ({row.get('weekly_hours_400_median_unknown_open', float('nan')):.0f})"
        lines.append(f"| {row['network']} | {row['choice2_400']:.1%} | {row['newly_covered_400']:.0f} | "
                     f"{row['median_saved_m_400']:.0f} | {weekly} | {row[beta_column]:.2f} |")
    lines.append("")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
