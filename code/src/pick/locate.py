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

    config.note("writing the block-level coverage table")
    _block_outputs(cfg, distances, sites, ideal, demand, observed, p_median_by_model, k_ref, out)

    _point_comparison(distances, sites, ideal, demand, k_ref).to_csv(out / "vinted_points_vs_model.csv", index=False)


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
    """Per-block coverage table across observed and modelled networks."""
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
