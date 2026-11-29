"""Siting models and their comparison with the observed Vinted Go network.

Two models pick k sites. The k-means model clusters where people live (population-weighted) and
then moves each cluster centre to the nearest existing shop; the max-coverage model picks the k
shops that cover the most population within a walking threshold. Both are evaluated with the
same walking distances as the real network.
"""
from __future__ import annotations

import geopandas as gpd
import matplotlib
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from sklearn.cluster import KMeans

from . import access, config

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


def compare(cfg: dict) -> None:
    """Compare observed networks with both siting models under identical walking distances."""
    processed = cfg["paths"]["processed"]
    out = cfg["paths"]["outputs"] / "locate"
    out.mkdir(parents=True, exist_ok=True)
    thresholds = cfg["thresholds_m"]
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

    # the real network sets the comparison size: k = number of active Vinted Go shops
    k_ref = len(observed["vinted_go"][None])
    config.note(f"comparing siting models with the {k_ref} active Vinted Go points")

    model_rows, curve_rows = [], []
    for model, points in demand.groupby("model"):
        point_ids, weight = points["point_id"].tolist(), points["weight"].to_numpy()
        for threshold in thresholds:
            for window in [None] + cfg["time_windows"]:
                open_shops = access.available_sites(sites, "shop", window["id"] if window else None)
                for k in range(1, cfg["locate"]["k_max"] + 1):
                    shops_k = [site for site in snapped_shops(ideal, model, k) if site in open_shops]
                    best = max_coverage(distances, open_shops, point_ids, weight, threshold, min(k, len(open_shops)))
                    ideal_ids = ideal[(ideal["model"] == model) & (ideal["k"] == k)]["site_id"].tolist()
                    for name, site_ids in (("kmeans_snapped", shops_k), ("kmeans_ideal", ideal_ids), ("max_coverage", best)):
                        stats = access.coverage(distances, site_ids, points, thresholds)
                        row = {"model": model, "siting": name, "k": k, "threshold": threshold, "window": window["id"] if window else "any time", **stats}
                        model_rows.append(row)
                        if threshold == max(thresholds) and window is None:
                            curve_rows.append({**row, "sites": ";".join(site_ids)})
        for window in [None] + cfg["time_windows"]:
            window_id = window["id"] if window else None
            for name, site_ids in (("vinted_go", observed["vinted_go"][window_id]), ("kmeans_snapped", snapped_shops(ideal, model, k_ref)),
                                   ("kmeans_ideal", ideal[(ideal["model"] == model) & (ideal["k"] == k_ref)]["site_id"].tolist())):
                stats = access.coverage(distances, site_ids, points, thresholds)
                model_rows.append({"model": model, "siting": name, "k": k_ref, "threshold": None, "window": window_id or "any time", **stats})
    models = pd.DataFrame(model_rows)
    models.to_csv(out / "siting_models.csv", index=False)
    curves = pd.DataFrame(curve_rows)
    curves.to_csv(out / "coverage_curves.csv", index=False)
    vinted_curve = table[(table["network"] == "vinted_go") & (table["window"] == "any time")].copy()
    vinted_curve["k"] = k_ref
    plot_threshold = max(thresholds)
    pd.concat([curves[curves["siting"] != "max_coverage"], vinted_curve.assign(siting="vinted_go", threshold=plot_threshold)],
              ignore_index=True).to_csv(out / "coverage_curve_plot.csv", index=False)

    _point_comparison(distances, sites, ideal, demand, k_ref).to_csv(out / "vinted_points_vs_model.csv", index=False)
    curves_plot = pd.read_csv(out / "coverage_curve_plot.csv")
    _map_figure(cfg, sites, ideal, demand, k_ref, out / "vinted_vs_kmeans.png")
    _curve_figure(curves_plot, out / "coverage_curves.png", plot_threshold)
    _summary(cfg, table, models, k_ref, out / "summary.md")


def _point_comparison(distances, sites, ideal, demand, k_ref) -> pd.DataFrame:
    """For each Vinted Go point: what kind of shop it is, and how far the models put their nearest site."""
    reference_model = "parcel"
    points = demand[demand["model"] == reference_model]
    vinted = sites[sites["source"] == "vinted"].reset_index(drop=True)
    chosen = snapped_shops(ideal, reference_model, k_ref)
    centers = ideal[(ideal["model"] == reference_model) & (ideal["k"] == k_ref)]
    nearest_vinted = pd.Series(distances.nearest_site(vinted["site_id"].tolist(), points["point_id"].tolist()), index=points.index)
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


def _curve_figure(curves: pd.DataFrame, path, threshold: float) -> None:
    """Coverage against k for both siting models, with the observed network at its own k."""
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    curves = curves[curves["threshold"] == threshold]
    fig, axes = plt.subplots(1, curves["model"].nunique(), figsize=(11, 4.5), sharey=True)
    for ax, (model, group) in zip(np.atleast_1d(axes), curves.groupby("model")):
        for siting, part in group.groupby("siting"):
            ax.plot(part["k"], part[f"covered_{threshold}"], marker="o", label=siting)
        ax.set_title(f"population model: {model}")
        ax.set_xlabel("k (sites)")
        ax.grid(alpha=0.3)
    np.atleast_1d(axes)[0].set_ylabel("share of population within walking threshold")
    np.atleast_1d(axes)[0].legend(fontsize=8)
    fig.suptitle(f"Population within {threshold:.0f} m walking, any time")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _summary(cfg, table, models, k_ref, path) -> None:
    """Compact markdown comparison at the real network's size."""
    thresholds = cfg["thresholds_m"]
    lines = ["# Observed networks against siting models", "", f"All numbers are shares of population under identical walking distances; k = {k_ref} matches the active Vinted Go network.", ""]
    for model in ("block", "parcel"):
        lines += [f"## Population model: {model}", "", "| Network | Sites | " + " | ".join(f"within {t} m" for t in thresholds) + " | Median m |", "| --- | ---: | " + " ---: |" * len(thresholds) + " ---: |"]
        for _, row in table[table["model"] == model].iterrows():
            lines.append(f"| {row['network']} ({row['window']}) | {row['sites']} | " + " | ".join(f"{row[f'covered_{t}']:.1%}" for t in thresholds) + f" | {row['median_m']:.0f} |")
        lines.append("")
    lines += [f"## Same k ({k_ref} active Vinted Go points), any time", "",
              "| Siting model | Population model | Sites | " + " | ".join(f"within {t} m" for t in thresholds) + " |",
              "| --- | --- | ---: | " + " ---: |" * len(thresholds)]
    same_k = models[(models["k"] == k_ref) & (models["window"] == "any time")]
    # one row per siting model: the k-reference rows carry no threshold; max_coverage appears
    # once per threshold because it optimizes for a different one
    base = same_k[same_k["threshold"].isna()]
    max_cov = same_k[(same_k["siting"] == "max_coverage") & same_k["threshold"].notna()]
    for _, row in pd.concat([base, max_cov]).iterrows():
        label = row["siting"] if row["siting"] != "max_coverage" else f"{row['siting']} (chosen for {row['threshold']:.0f} m)"
        lines.append(f"| {label} | {row['model']} | {row['sites']} | " + " | ".join(f"{row[f'covered_{t}']:.1%}" for t in thresholds) + " |")
    lines.append("")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
