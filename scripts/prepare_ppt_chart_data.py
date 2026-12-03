#!/usr/bin/env python3
"""Prepare clean, ready-to-plot datasets for the 5 presentation figures (Fig 1 -> Fig 5).

Figure order matches the 5-minute presentation speaking order:
  Fig 1: Demand Placement Map (Census block points vs. 6,451 OPA residential buildings)
  Fig 2: Study Area Base Map (698.8 km walk network + 17 active Vinted & 68 OSM shops)
  Fig 3: Routing Check & Detours (110-pair 0.000 m validation + 19,480 detours + Aldi 4.74x path)
  Fig 4: Siting Coverage Curve (k=1..20 curves, 999 random draws band, knees, in-boundary 7 vs 7)
  Fig 5: Observed vs. Optimized Siting Map (17 Vinted vs. 17 model shops, 0/17 overlap, 400 m walksheds)

Usage:
    python scripts/prepare_ppt_chart_data.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import LineString, Point

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pick import access, config, locate, routing  # noqa: E402


def _add_lonlat(df: pd.DataFrame, crs: str) -> pd.DataFrame:
    pts = gpd.GeoSeries.from_xy(df["x"], df["y"], crs=crs).to_crs(4326)
    out = df.copy()
    out["lon"] = pts.x.to_numpy()
    out["lat"] = pts.y.to_numpy()
    return out


def _classify_edge(row: pd.Series) -> str:
    fw = str(row.get("footway", "") or "")
    hw = str(row.get("highway", "") or "")
    if fw == "crossing":
        return "crossing"
    if fw == "sidewalk":
        return "sidewalk"
    if hw in {"footway", "path", "pedestrian", "steps"}:
        return "footway_other"
    return "street"


def main() -> None:
    cfg = config.load_config()
    crs = cfg["crs"]
    processed = cfg["paths"]["processed"]
    out = cfg["paths"]["outputs"] / "ppt_data"
    out.mkdir(parents=True, exist_ok=True)

    boundary = gpd.read_file(processed / "study_area.gpkg", layer="boundary", engine="pyogrio")
    network_area = gpd.read_file(processed / "study_area.gpkg", layer="network_area", engine="pyogrio")
    blocks_all = gpd.read_file(processed / "study_area.gpkg", layer="blocks", engine="pyogrio")
    blocks = blocks_all[blocks_all["in_study"]].copy()
    sites = pd.read_csv(processed / "sites.csv")
    demand = pd.read_csv(processed / "demand_points.csv")
    distances = access.Distances.load(processed)
    observed_csv = pd.read_csv(cfg["paths"]["outputs"] / "locate" / "observed_networks.csv")
    models_csv = pd.read_csv(cfg["paths"]["outputs"] / "locate" / "siting_models.csv")
    curves_csv = pd.read_csv(cfg["paths"]["outputs"] / "locate" / "coverage_curves.csv")
    random_csv = pd.read_csv(cfg["paths"]["outputs"] / "locate" / "random_null.csv")
    knees_csv = pd.read_csv(cfg["paths"]["outputs"] / "locate" / "k_selection.csv")
    stability_csv = pd.read_csv(cfg["paths"]["outputs"] / "locate" / "stability.csv")
    demand_summary = json.loads((processed / "demand_summary.json").read_text(encoding="utf-8"))
    network_summary = json.loads((processed / "network_summary.json").read_text(encoding="utf-8"))

    # ------------------------------------------------------------------
    # Fig 1: Demand Placement Map (Census block points vs OPA buildings)
    # ------------------------------------------------------------------
    block_pts = demand[demand["model"] == "block"][["geoid", "x", "y"]].rename(
        columns={"x": "block_x", "y": "block_y"}
    )
    parcel_counts = (
        demand[(demand["model"] == "parcel") & (demand["kind"] == "parcel")]
        .groupby("geoid")
        .agg(parcel_buildings=("point_id", "count"), parcel_pop=("weight", "sum"))
        .reset_index()
    )
    fallback_geoids = set(
        demand[(demand["model"] == "parcel") & (demand["fallback"].astype(bool))]["geoid"].astype(str)
    )
    fig1_blocks = blocks[["GEOID", "POP100", "group_quarters", "student_housing", "geometry"]].copy()
    fig1_blocks["GEOID"] = fig1_blocks["GEOID"].astype(str)
    block_pts["geoid"] = block_pts["geoid"].astype(str)
    parcel_counts["geoid"] = parcel_counts["geoid"].astype(str)
    fig1_blocks = fig1_blocks.merge(block_pts, left_on="GEOID", right_on="geoid", how="left").drop(columns="geoid")
    fig1_blocks = fig1_blocks.merge(parcel_counts, left_on="GEOID", right_on="geoid", how="left").drop(columns="geoid")
    fig1_blocks["parcel_buildings"] = fig1_blocks["parcel_buildings"].fillna(0).astype(int)
    fig1_blocks["parcel_pop"] = fig1_blocks["parcel_pop"].fillna(0.0)
    fig1_blocks["is_fallback"] = fig1_blocks["GEOID"].isin(fallback_geoids)
    fig1_blocks.to_crs(4326).to_file(out / "fig1_blocks.geojson", driver="GeoJSON")

    _add_lonlat(demand, crs).to_csv(out / "fig1_demand_points.csv", index=False)

    # Clean block vs parcel coverage reconciliation table (k=17 & full networks)
    comp_rows = []
    for net in ("vinted_go", "candidate_shops"):
        for model in ("block", "parcel"):
            r = observed_csv[(observed_csv["network"] == net) & (observed_csv["model"] == model) & (observed_csv["window"] == "any time")].iloc[0]
            comp_rows.append({"label": net, "model": model, "sites": int(r["sites"]),
                              "covered_400": float(r["covered_400"]), "covered_800": float(r["covered_800"]),
                              "median_m": float(r["median_m"])})
    for siting, th in (("kmeans_snapped", None), ("p_median", None), ("max_coverage", 400), ("exact_max_coverage", 400)):
        for model in ("block", "parcel"):
            sub = models_csv[(models_csv["model"] == model) & (models_csv["siting"] == siting) & (models_csv["k"] == 17) & (models_csv["window"] == "any time")]
            sub = sub[sub["threshold"].isna()] if th is None else sub[sub["threshold"] == th]
            r = sub.iloc[0]
            comp_rows.append({"label": f"{siting}_k17", "model": model, "sites": int(r["sites"]),
                              "covered_400": float(r["covered_400"]), "covered_800": float(r["covered_800"]),
                              "median_m": float(r["median_m"])})
    pd.DataFrame(comp_rows).to_csv(out / "fig1_model_comparison.csv", index=False)
    (out / "fig1_demand_summary.json").write_text(json.dumps(demand_summary, indent=2) + "\n", encoding="utf-8")

    # ------------------------------------------------------------------
    # Fig 2: Study Area Base Map (Walk network + Active Vinted + 68 Shops)
    # ------------------------------------------------------------------
    bounds_gdf = gpd.GeoDataFrame(
        {"layer": ["study_boundary", "network_buffer_800m"]},
        geometry=[boundary.geometry.union_all(), network_area.geometry.union_all()],
        crs=crs,
    ).to_crs(4326)
    bounds_gdf.to_file(out / "fig2_boundaries.geojson", driver="GeoJSON")

    edges = gpd.read_file(processed / "network_walk.gpkg", layer="edges", engine="pyogrio")
    edges_clean = edges[["highway", "footway", "length", "geometry"]].copy()
    edges_clean["edge_class"] = edges_clean.apply(_classify_edge, axis=1)
    edges_clean.to_crs(4326).to_file(out / "fig2_walk_edges.gpkg", layer="edges", driver="GPKG", engine="pyogrio")

    fig2_sites = sites[
        ((sites["source"] == "vinted") & sites["active"].astype(bool))
        | ((sites["source"] == "shop") & sites["active"].astype(bool))
    ][["site_id", "source", "name", "shop_type", "in_study", "hours_status", "lon", "lat", "x", "y"]].copy()
    fig2_sites.to_csv(out / "fig2_sites.csv", index=False)
    (out / "fig2_network_summary.json").write_text(json.dumps(network_summary, indent=2) + "\n", encoding="utf-8")

    # ------------------------------------------------------------------
    # Fig 3: Routing Check & Detours (0.000 m validation + detours + Aldi)
    # ------------------------------------------------------------------
    ref = pd.read_csv(cfg["paths"]["outputs"] / "validation" / "reference_check.csv")
    ref["abs_diff_m"] = (ref["engine_m"] - ref["reference_m"]).abs()
    ref.to_csv(out / "fig3_reference_check.csv", index=False)

    # Sample 20,000 finite pairs over real sites only (excluding synthetic k-means centers,
    # matching validate.py's 19,480-pair detour check with median 1.33x and Aldi 4.74x).
    site_snap = pd.read_csv(processed / "snapped_sites.csv")
    demand_snap = pd.read_csv(processed / "snapped_demand.csv")
    n_real = len(sites)
    site_xy = sites[["x", "y"]].to_numpy()
    demand_xy = demand[["x", "y"]].to_numpy()
    real_mat = distances.matrix[:n_real, :]
    finite_pairs = np.argwhere(np.isfinite(real_mat))
    rng_det = np.random.default_rng(0)
    sample = finite_pairs[rng_det.choice(len(finite_pairs), min(20000, len(finite_pairs)), replace=False)]
    straight = np.hypot(*(site_xy[sample[:, 0]] - demand_xy[sample[:, 1]]).T)
    net_d = real_mat[sample[:, 0], sample[:, 1]]
    keep = straight >= 100.0
    sample, straight, net_d = sample[keep], straight[keep], net_d[keep]
    ratio = net_d / straight
    detour_df = pd.DataFrame({
        "site_id": sites["site_id"].to_numpy()[sample[:, 0]],
        "site_name": sites["name"].fillna(sites["site_id"]).to_numpy()[sample[:, 0]],
        "point_id": demand["point_id"].to_numpy()[sample[:, 1]],
        "straight_m": np.round(straight, 2),
        "network_m": np.round(net_d, 2),
        "detour_ratio": np.round(ratio, 4),
    })
    detour_df.to_csv(out / "fig3_detour_distribution.csv", index=False)

    # Highlight Aldi worst detour: Aldi -> par:881214900 (109 m straight vs 518 m walk, 4.74x)
    graph = routing.load_graph(cfg)
    aldi_idx = sites.index[sites["name"].fillna("") == "Aldi"][0]
    par_idx = demand.index[demand["point_id"] == "par:881214900"][0]
    walk_geom = routing.route_line(graph, site_snap.iloc[aldi_idx], demand_snap.iloc[par_idx])
    straight_geom = LineString([(site_xy[aldi_idx, 0], site_xy[aldi_idx, 1]), (demand_xy[par_idx, 0], demand_xy[par_idx, 1])])
    aldi_gdf = gpd.GeoDataFrame(
        {
            "kind": ["walking_route", "straight_line", "site_aldi", "demand_parcel"],
            "label": ["Actual walk: 518 m (4.74x)", "Straight line: 109 m", "Aldi (candidate shop)", "Parcel par:881214900"],
            "meters": [round(float(real_mat[aldi_idx, par_idx]), 1), round(float(straight_geom.length), 1), 0.0, 0.0],
        },
        geometry=[
            walk_geom,
            straight_geom,
            Point(site_xy[aldi_idx, 0], site_xy[aldi_idx, 1]),
            Point(demand_xy[par_idx, 0], demand_xy[par_idx, 1]),
        ],
        crs=crs,
    ).to_crs(4326)
    aldi_gdf.to_file(out / "fig3_aldi_detour_route.geojson", driver="GeoJSON")

    # ------------------------------------------------------------------
    # Fig 4: Siting Coverage Curves (k=1..20) + 999 Random Draws + In-boundary 7 vs 7
    # ------------------------------------------------------------------
    # Compute 999-draw empirical p05/p95 alongside mean/sd for clean uncertainty bands
    rng_null = np.random.default_rng(cfg["locate"]["random_state"])
    all_open = access.available_sites(sites, "shop")
    draws = cfg["locate"]["random_null_draws"]
    band_rows = []
    for model, pts in demand.groupby("model"):
        pids = pts["point_id"].tolist()
        w = pts["weight"].to_numpy()
        total_w = w.sum()
        for threshold in (400, 800):
            reach = distances.submatrix(all_open, pids) <= threshold
            for k in range(1, cfg["locate"]["k_max"] + 1):
                samples = np.empty(draws)
                for d_i in range(draws):
                    sel = rng_null.choice(len(all_open), size=k, replace=False)
                    samples[d_i] = w[reach[sel].any(axis=0)].sum() / total_w
                band_rows.append({
                    "model": model, "threshold": threshold, "k": k, "draws": draws,
                    "mean": float(samples.mean()), "sd": float(samples.std()),
                    "p05": float(np.percentile(samples, 5)), "p50": float(np.percentile(samples, 50)),
                    "p95": float(np.percentile(samples, 95)),
                })
    pd.DataFrame(band_rows).to_csv(out / "fig4_random_band_999.csv", index=False)

    # Clean curve table (k=1..20, any time)
    any_models = models_csv[models_csv["window"] == "any time"].copy()
    keep_mask = (
        (any_models["siting"].isin(["kmeans_snapped", "p_median"]) & any_models["threshold"].isna())
        | (any_models["siting"].isin(["max_coverage", "exact_max_coverage"]) & any_models["threshold"].isin([400, 800]))
    )
    any_models.loc[keep_mask, ["model", "siting", "k", "threshold", "sites", "covered_400", "covered_800", "median_m"]].sort_values(
        ["model", "siting", "threshold", "k"]
    ).to_csv(out / "fig4_curves.csv", index=False)

    # Same-k benchmark summary: full network (k=17) AND strict in-boundary (k=7)
    parcel_pts = demand[demand["model"] == "parcel"]
    parcel_pids = parcel_pts["point_id"].tolist()
    parcel_w = parcel_pts["weight"].to_numpy()
    vinted_all_ids = access.available_sites(sites, "vinted")
    vinted_in_ids = sites[(sites["source"] == "vinted") & sites["active"].astype(bool) & sites["in_study"].astype(bool)]["site_id"].tolist()
    shops_in_ids = sites[(sites["source"] == "shop") & sites["active"].astype(bool) & sites["in_study"].astype(bool)]["site_id"].tolist()

    vinted_in_cov = access.coverage(distances, vinted_in_ids, parcel_pts, [400, 800])
    mc_in_7 = locate.max_coverage(distances, shops_in_ids, parcel_pids, parcel_w, 400, len(vinted_in_ids))
    mc_in_7_cov = access.coverage(distances, mc_in_7, parcel_pts, [400, 800])
    pm_in_7 = locate.p_median(distances, shops_in_ids, parcel_pids, parcel_w, len(vinted_in_ids), 1600)
    pm_in_7_cov = access.coverage(distances, pm_in_7, parcel_pts, [400, 800])
    rand_in_mean, rand_in_sd = locate.random_band(
        distances, shops_in_ids, parcel_pids, parcel_w, 400, len(vinted_in_ids), draws, np.random.default_rng(42)
    )
    rand_in_mean_800, rand_in_sd_800 = locate.random_band(
        distances, shops_in_ids, parcel_pids, parcel_w, 800, len(vinted_in_ids), draws, np.random.default_rng(42)
    )

    bench_rows = []
    for siting, th, label in (
        ("vinted_go", None, "Observed Vinted Go (17 active)"),
        ("kmeans_snapped", None, "k-means snapped (17 shops)"),
        ("p_median", None, "Walking p-median (17 shops)"),
        ("max_coverage", 400, "Greedy max-coverage (17 shops)"),
        ("exact_max_coverage", 400, "Exact MILP optimum (17 shops)"),
    ):
        sub = any_models[(any_models["model"] == "parcel") & (any_models["siting"] == siting) & (any_models["k"] == 17)]
        sub = sub[sub["threshold"].isna()] if th is None else sub[sub["threshold"] == th]
        r = sub.iloc[0]
        bench_rows.append({"scope": "full_network_k17", "label": label, "k": 17,
                           "covered_400": float(r["covered_400"]), "covered_800": float(r["covered_800"]), "sd_400": np.nan})
    r400 = random_csv[(random_csv["model"] == "parcel") & (random_csv["k"] == 17) & (random_csv["threshold"] == 400)].iloc[0]
    r800 = random_csv[(random_csv["model"] == "parcel") & (random_csv["k"] == 17) & (random_csv["threshold"] == 800)].iloc[0]
    bench_rows.append({"scope": "full_network_k17", "label": f"Random 17 shops ({draws} draws)", "k": 17,
                       "covered_400": float(r400["mean"]), "covered_800": float(r800["mean"]), "sd_400": float(r400["std"])})
    bench_rows.extend([
        {"scope": "in_boundary_k7", "label": "Observed Vinted Go (7 in-boundary)", "k": 7,
         "covered_400": float(vinted_in_cov["covered_400"]), "covered_800": float(vinted_in_cov["covered_800"]), "sd_400": np.nan},
        {"scope": "in_boundary_k7", "label": f"Random 7 in-boundary shops ({draws} draws)", "k": 7,
         "covered_400": float(rand_in_mean), "covered_800": float(rand_in_mean_800), "sd_400": float(rand_in_sd)},
        {"scope": "in_boundary_k7", "label": "Walking p-median (7 in-boundary)", "k": 7,
         "covered_400": float(pm_in_7_cov["covered_400"]), "covered_800": float(pm_in_7_cov["covered_800"]), "sd_400": np.nan},
        {"scope": "in_boundary_k7", "label": "Greedy max-coverage (7 in-boundary)", "k": 7,
         "covered_400": float(mc_in_7_cov["covered_400"]), "covered_800": float(mc_in_7_cov["covered_800"]), "sd_400": np.nan},
    ])
    pd.DataFrame(bench_rows).to_csv(out / "fig4_same_k_benchmarks.csv", index=False)
    knees_csv.to_csv(out / "fig4_knees.csv", index=False)
    stability_csv.to_csv(out / "fig4_stability.csv", index=False)

    # ------------------------------------------------------------------
    # Fig 5: Observed 17 Vinted vs. Walking-Optimized 17 Shops (0/17 overlap)
    # ------------------------------------------------------------------
    def _curve_sites(siting: str, th: float | None = None) -> list[str]:
        sub = curves_csv[(curves_csv["model"] == "parcel") & (curves_csv["siting"] == siting) & (curves_csv["k"] == 17)]
        sub = sub[sub["threshold"].isna()] if th is None else sub[sub["threshold"] == th]
        return sub["sites"].iloc[0].split(";")

    p_median_17 = _curve_sites("p_median", None)
    max_cov_17 = _curve_sites("max_coverage", 400.0)
    exact_17 = _curve_sites("exact_max_coverage", 400.0)

    site_lookup = sites.set_index("site_id")
    fig5_rows = []
    for group_name, ids in (
        ("vinted_observed_17", vinted_all_ids),
        ("p_median_17", p_median_17),
        ("max_coverage_400m_17", max_cov_17),
        ("exact_milp_400m_17", exact_17),
    ):
        for sid in ids:
            s = site_lookup.loc[sid]
            d_vec = distances.nearest([sid], parcel_pids)
            pop_400 = float(parcel_w[d_vec <= 400].sum())
            fig5_rows.append({
                "group": group_name, "site_id": sid, "name": s["name"], "shop_type": s["shop_type"],
                "in_study": bool(s["in_study"]), "lon": float(s["lon"]), "lat": float(s["lat"]),
                "x": float(s["x"]), "y": float(s["y"]), "residents_within_400m": round(pop_400, 1),
            })
    pd.DataFrame(fig5_rows).to_csv(out / "fig5_sites_comparison.csv", index=False)

    # Per-block 400 m coverage comparison (Vinted 17 vs p_median 17 vs max_coverage 17)
    blk_pts = demand[demand["model"] == "block"].copy()
    blk_pids = blk_pts["point_id"].tolist()
    blk_geoids = [p.removeprefix("blk:") for p in blk_pids]
    fig5_blocks = blocks[["GEOID", "POP100", "geometry"]].copy()
    fig5_blocks["GEOID"] = fig5_blocks["GEOID"].astype(str)
    for col, ids in (("vinted", vinted_all_ids), ("p_median", p_median_17), ("max_cov", max_cov_17)):
        near = pd.Series(distances.nearest(ids, blk_pids), index=blk_geoids)
        vals = fig5_blocks["GEOID"].map(near)
        fig5_blocks[f"{col}_within_400"] = vals <= 400
        fig5_blocks[f"{col}_nearest_m"] = vals.replace([np.inf, -np.inf], np.nan)
    fig5_blocks["gain_vs_vinted_p_median"] = np.where(
        fig5_blocks["vinted_within_400"] & fig5_blocks["p_median_within_400"], "covered_by_both",
        np.where(
            ~fig5_blocks["vinted_within_400"] & fig5_blocks["p_median_within_400"], "newly_covered_by_model",
            np.where(fig5_blocks["vinted_within_400"] & ~fig5_blocks["p_median_within_400"], "vinted_only", "uncovered_by_both"),
        ),
    )
    fig5_blocks.to_crs(4326).to_file(out / "fig5_block_comparison.geojson", driver="GeoJSON")

    # Actual 400 m walking service street segments for Vinted 17 vs p_median 17
    snap_idx = site_snap.set_index("site_id")
    ws_frames = []
    for label, ids in (("vinted_observed_17", vinted_all_ids), ("p_median_17", p_median_17)):
        rows = snap_idx.loc[ids].reset_index()
        sols = routing.solve_from(graph, rows, ids, 400.0)
        ws = routing.reachable_streets(graph, rows, sols, 400.0)
        ws["network"] = label
        ws_frames.append(ws[["network", "meters", "geometry"]])
    gpd.GeoDataFrame(pd.concat(ws_frames, ignore_index=True), crs=crs).to_crs(4326).to_file(
        out / "fig5_service_streets_400m.geojson", driver="GeoJSON"
    )

    # Write concise manifest README
    manifest = """# Presentation Chart Data (`outputs/ppt_data/`)

Generated from real processed PICK data by `scripts/prepare_ppt_chart_data.py`.
All GeoJSON / GeoPackage files are exported in WGS84 (`EPSG:4326`); CSV point files include both `EPSG:26918` (`x`, `y`) and WGS84 (`lon`, `lat`).

| Figure (Speaking Order) | Files | What It Plots |
| --- | --- | --- |
| **Fig 1 — Demand Placement Map** | `fig1_blocks.geojson`, `fig1_demand_points.csv`, `fig1_model_comparison.csv`, `fig1_demand_summary.json` | 399 Census blocks vs. 6,451 OPA residential buildings (77.2% on parcels, 19.8% dorms isolated, total 53,323) + block vs. parcel coverage check |
| **Fig 2 — Study Area Base Map** | `fig2_boundaries.geojson`, `fig2_walk_edges.gpkg`, `fig2_sites.csv`, `fig2_network_summary.json` | UCD boundary & 800 m buffer, 698.8 km walk network (sidewalks, crossings, streets), 17 active Vinted points & 68 OSM candidate shops |
| **Fig 3 — Routing Check & Detours** | `fig3_reference_check.csv`, `fig3_detour_distribution.csv`, `fig3_aldi_detour_route.geojson` | 110-pair 0.000 m split-edge validation, ~19.5k real detour ratios (median 1.33x), and the Aldi 109 m vs. 518 m (4.74x) actual path |
| **Fig 4 — Siting Coverage Curve** | `fig4_curves.csv`, `fig4_random_band_999.csv`, `fig4_same_k_benchmarks.csv`, `fig4_knees.csv`, `fig4_stability.csv` | k=1..20 curves for 4 siting models, 999-draw random band (mean, sd, p05/p95), full k=17 & in-boundary k=7 benchmarks, knees (k*=10–12), seeds 41/42/43 stability |
| **Fig 5 — Observed vs. Optimized Map** | `fig5_sites_comparison.csv`, `fig5_block_comparison.geojson`, `fig5_service_streets_400m.geojson` | 17 active Vinted Go points vs. 17 model-picked shops (0/17 overlap), per-block 400 m coverage gain map, and true 400 m street walksheds |
"""
    (out / "README.md").write_text(manifest, encoding="utf-8")
    print(f"Prepared all 5 figure datasets in {out}")


if __name__ == "__main__":
    main()
