"""Evaluation: why the observed Vinted Go network covers fewer residents than the siting models.

Run after the pipeline has produced data/processed (or after unpacking the shared release):

    python scripts/evaluate.py

Writes outputs/evaluate/: summary.md, CSV tables, and figures. Everything is a lookup on the
stored walking-distance matrix, so the script runs in seconds and never touches the graph.

Sections
  A. Reproduction check of the headline numbers in outputs/locate/summary.md.
  B. Where Vinted Go points sit: residents vs commercial activity around each site, compared with
     the 68 candidate shops and the 17 shops the siting models pick (Mann-Whitney tests).
  C. Gap decomposition: the in-boundary core, what the outside points add, redundancy, and what a
     planner would add on top of the existing in-boundary core.
  D. Reverse k-sweep: how many model-chosen or random shops match the observed network.
  E. Robustness grid: population model x time window x unknown-hours rule x threshold, each
     against its own random band (same k, same open-shop pool).
  F. Block map of who the Vinted Go layer adds over USPS, and the distance change for residents
     USPS already covers.
"""
from __future__ import annotations

import json
import sqlite3
import struct
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pick import access, metrics  # noqa: E402
from pick.locate import max_coverage, p_median, snapped_shops  # noqa: E402

PROCESSED = ROOT / "data" / "processed"
OUT = ROOT / "outputs" / "evaluate"
CONFIG = json.loads((ROOT / "configs" / "study_area.json").read_text(encoding="utf-8"))
THRESHOLDS = CONFIG["thresholds_m"]
WINDOWS = [None] + [w["id"] for w in CONFIG["time_windows"]]
WINDOW_LABEL = {None: "any time", **{w["id"]: w["label"] for w in CONFIG["time_windows"]}}
DRAWS = 2000
COMMERCIAL_RADIUS_M = 300  # straight-line radius for counting commercial POIs around a site
CATCHMENT_M = 400          # walking radius for residents around a site
rng = np.random.default_rng(0)


# --------------------------------------------------------------------------- helpers

def load():
    sites = pd.read_csv(PROCESSED / "sites.csv")
    demand = pd.read_csv(PROCESSED / "demand_points.csv")
    ideal = pd.read_csv(PROCESSED / "ideal_points.csv")
    pois = pd.read_csv(PROCESSED / "osm_pois.csv")
    distances = access.Distances.load(PROCESSED)
    return sites, demand, ideal, pois, distances


def covered_share(distances, ids, points, threshold) -> float:
    if not ids:
        return 0.0
    near = distances.nearest(ids, points["point_id"].tolist())
    w = points["weight"].to_numpy()
    return float(w[near <= threshold].sum() / w.sum())


def random_band(distances, pool, points, threshold, k, draws=DRAWS):
    """Coverage of k shops drawn at random from `pool`: all draws, so percentiles are available."""
    k = min(k, len(pool))
    reach = distances.submatrix(pool, points["point_id"].tolist()) <= threshold
    w = points["weight"].to_numpy()
    total = w.sum()
    out = np.empty(draws)
    for i in range(draws):
        pick = rng.choice(len(pool), size=k, replace=False)
        out[i] = w[reach[pick].any(axis=0)].sum() / total
    return out


def lonlat_to_xy(sites: pd.DataFrame):
    """Affine lon/lat -> EPSG:26918 fit on the sites table (sub-metre over a few km; no pyproj needed)."""
    a = np.column_stack([sites["lon"], sites["lat"], np.ones(len(sites))])
    coef_x, *_ = np.linalg.lstsq(a, sites["x"], rcond=None)
    coef_y, *_ = np.linalg.lstsq(a, sites["y"], rcond=None)
    resid = np.hypot(a @ coef_x - sites["x"], a @ coef_y - sites["y"]).max()
    return (lambda lon, lat: (np.column_stack([lon, lat, np.ones(len(lon))]) @ coef_x,
                              np.column_stack([lon, lat, np.ones(len(lon))]) @ coef_y)), float(resid)


def fmt(x, pct=True):
    return f"{100 * x:.1f}%" if pct else f"{x:,.0f}"


def md_table(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    for _, row in df.iterrows():
        lines.append("| " + " | ".join(str(row[c]) for c in cols) + " |")
    return "\n".join(lines)


# --------------------------------------------------------------------------- A. reproduction

def section_a(sites, demand, distances):
    rows = []
    for model, points in demand.groupby("model"):
        vin = access.available_sites(sites, "vinted")
        for t in (400, 800):
            rows.append({"model": model, "threshold": t, "vinted_active": covered_share(distances, vin, points, t)})
    table = pd.DataFrame(rows)
    ref = pd.read_csv(ROOT / "outputs" / "locate" / "observed_networks.csv")
    ref = ref[(ref.network == "vinted_go") & (ref.window == "any time")].set_index("model")
    table["outputs_locate"] = [ref.loc[r.model, f"covered_{r.threshold}"] for r in table.itertuples()]
    table["abs_diff"] = (table.vinted_active - table.outputs_locate).abs()
    return table


# --------------------------------------------------------------------------- B. where the points sit

def section_b(sites, demand, ideal, pois, distances):
    """Residents within 400 m walking vs commercial POIs within 300 m, for three groups of sites."""
    to_xy, fit_resid = lonlat_to_xy(sites)
    px, py = to_xy(pois["route_lon"].to_numpy(), pois["route_lat"].to_numpy())
    commercial = pois["kind"].isin(["commercial", "candidate"]).to_numpy()
    cx, cy = px[commercial], py[commercial]

    parcel = demand[demand.model == "parcel"]
    pid, w = parcel["point_id"].tolist(), parcel["weight"].to_numpy()

    chosen_kmeans = set(snapped_shops(ideal, "parcel", 17))
    rows = []
    for _, s in sites[sites.source.isin(["vinted", "shop"])].iterrows():
        if not bool(s.active):
            continue
        group = "Vinted Go (active)" if s.source == "vinted" else "candidate shop"
        d = distances.submatrix([s.site_id], pid)[0]
        n_comm = int((np.hypot(cx - s.x, cy - s.y) <= COMMERCIAL_RADIUS_M).sum())
        rows.append({"site_id": s.site_id, "name": s["name"], "group": group, "in_study": bool(s.in_study),
                     "residents_400m": float(w[d <= CATCHMENT_M].sum()),
                     "commercial_pois_300m": n_comm,
                     "kmeans_chosen": s.site_id in chosen_kmeans})
    df = pd.DataFrame(rows)
    # the two Vinted shops that also appear as OSM candidates would be counted twice in the shop group
    dup = []
    for _, v in df[df.group.str.startswith("Vinted")].iterrows():
        vs = sites.loc[sites.site_id == v.site_id].iloc[0]
        shops = sites[(sites.source == "shop")]
        dist = np.hypot(shops.x - vs.x, shops.y - vs.y)
        if dist.min() < 50:
            dup.append(shops.loc[dist.idxmin(), "site_id"])
    df["also_vinted"] = df.site_id.isin(dup)

    groups = {
        "Vinted Go (active)": df[df.group.str.startswith("Vinted")],
        "candidate shops (all 68)": df[df.group == "candidate shop"],
        "k-means picks (k=17)": df[df.kmeans_chosen],
    }
    summary = pd.DataFrame([{
        "group": g, "n": len(x),
        "in boundary": f"{int(x.in_study.sum())}/{len(x)}",
        "median residents within 400 m": fmt(x.residents_400m.median(), False),
        "median commercial POIs within 300 m": f"{x.commercial_pois_300m.median():.0f}",
    } for g, x in groups.items()])

    groups["Vinted Go (active, in boundary)"] = df[df.group.str.startswith("Vinted") & df.in_study]
    groups["candidate shops (in boundary)"] = df[(df.group == "candidate shop") & df.in_study]
    summary = pd.DataFrame([{
        "group": g, "n": len(x),
        "in boundary": f"{int(x.in_study.sum())}/{len(x)}",
        "median residents within 400 m": fmt(x.residents_400m.median(), False),
        "median commercial POIs within 300 m": f"{x.commercial_pois_300m.median():.0f}",
    } for g, x in groups.items()])

    test_rows = []
    for scope, (vin, shops) in {"all": (groups["Vinted Go (active)"], groups["candidate shops (all 68)"]),
                                "in boundary": (groups["Vinted Go (active, in boundary)"], groups["candidate shops (in boundary)"])}.items():
        for m in ("residents_400m", "commercial_pois_300m"):
            test = mannwhitneyu(vin[m], shops[m])
            test_rows.append({"scope": scope, "measure": m, "n Vinted / shops": f"{len(vin)} / {len(shops)}",
                              "Vinted median": f"{vin[m].median():,.0f}", "shops median": f"{shops[m].median():,.0f}",
                              "Mann-Whitney U": f"{test.statistic:.0f}", "p (two-sided)": f"{test.pvalue:.3f}"})
    tests = pd.DataFrame(test_rows)

    # residents per commercial POI: high = residential place, low = commercial corridor
    df["residents_per_poi"] = df.residents_400m / (df.commercial_pois_300m + 1)
    return df, summary, tests, fit_resid


# --------------------------------------------------------------------------- C. gap decomposition

def section_c(sites, demand, distances):
    parcel = demand[demand.model == "parcel"]
    pid, w = parcel["point_id"].tolist(), parcel["weight"].to_numpy()
    vin = sites[(sites.source == "vinted") & sites.active.astype(bool)]
    inside, outside = vin[vin.in_study].site_id.tolist(), vin[~vin.in_study].site_id.tolist()
    shops = access.available_sites(sites, "shop")
    k = len(vin)

    rows = []

    def add(label, ids, note=""):
        rows.append({"network": label, "sites": len(ids),
                     **{f"within {t} m": fmt(covered_share(distances, ids, parcel, t)) for t in (400, 800)}, "note": note})

    add("Vinted Go, all active", vin.site_id.tolist())
    add("Vinted Go, in-boundary only", inside, "the outside points' contribution is the difference")
    add("Vinted Go, outside-boundary only", outside)
    # greedy additions on top of the fixed in-boundary core (locate.max_coverage needs fixed sites
    # to be candidates too, so the small greedy is written out here)
    reach_shops = distances.submatrix(shops, pid) <= 400
    covered = (distances.submatrix(inside, pid) <= 400).any(axis=0)
    best = []
    for _ in range(k - len(inside)):
        gains = [(-1.0 if shops[i] in best else float(w[reach_shops[i] & ~covered].sum())) for i in range(len(shops))]
        pick = int(np.argmax(gains))
        best.append(shops[pick])
        covered |= reach_shops[pick]
    add(f"in-boundary Vinted + {k - len(inside)} planner-chosen shops", inside + best,
        "same k: keep the real in-boundary core, re-site the rest")
    add(f"{k} planner-chosen shops (greedy, 400 m)", max_coverage(distances, shops, pid, w, 400, k))
    shops_in = [x for x in shops if bool(sites.set_index("site_id").loc[x, "in_study"])]
    add(f"{len(inside)} planner-chosen in-boundary shops (greedy, 400 m)",
        max_coverage(distances, shops_in, pid, w, 400, len(inside)), "same k as the in-boundary Vinted core")
    band = random_band(distances, shops_in, parcel, 400, len(inside))
    rows.append({"network": f"{len(inside)} random in-boundary shops (mean of {DRAWS})", "sites": len(inside),
                 "within 400 m": fmt(band.mean()), "within 800 m": fmt(random_band(distances, shops_in, parcel, 800, len(inside)).mean()),
                 "note": f"Vinted in-boundary core sits at the {100 * (band < covered_share(distances, inside, parcel, 400)).mean():.0f}th percentile"})

    # redundancy: how much the active points overlap one another at 400 m
    reach = distances.submatrix(vin.site_id.tolist(), pid) <= 400
    individual = (reach * w).sum(axis=1)
    union = w[reach.any(axis=0)].sum()
    unique = np.array([w[reach[i] & (reach.sum(axis=0) == 1)].sum() for i in range(len(vin))])
    per_point = pd.DataFrame({"site_id": vin.site_id.values, "name": vin["name"].values, "in_study": vin.in_study.values,
                              "residents_within_400m": individual.round(0), "only_this_point_400m": unique.round(0)})
    per_point = per_point.sort_values("residents_within_400m", ascending=False)
    redundancy = {"sum_of_catchments": float(individual.sum()), "union": float(union),
                  "overlap_ratio": float(individual.sum() / union) if union else float("nan"),
                  "points_reaching_nobody_400": int((individual == 0).sum())}
    return pd.DataFrame(rows), per_point, redundancy


# --------------------------------------------------------------------------- D. reverse k-sweep

def section_d(sites, demand, ideal, distances):
    shops = access.available_sites(sites, "shop")
    vin = access.available_sites(sites, "vinted")
    rows = []
    for model, points in demand.groupby("model"):
        pid, w = points["point_id"].tolist(), points["weight"].to_numpy()
        penalty = 2 * max(THRESHOLDS)
        for t in (400, 800):
            target = covered_share(distances, vin, points, t)
            row = {"model": model, "threshold": t, "Vinted (17 sites)": fmt(target)}
            for name, chooser in {
                "greedy max-coverage": lambda k: max_coverage(distances, shops, pid, w, t, k),
                "p-median": lambda k: p_median(distances, shops, pid, w, k, penalty),
                "k-means snapped": lambda k: snapped_shops(ideal, model, k),
            }.items():
                need = next((k for k in range(1, 21) if covered_share(distances, chooser(k), points, t) >= target), None)
                row[f"{name}: k to match"] = need if need else ">20"
            need = next((k for k in range(1, 21) if random_band(distances, shops, points, t, k, 300).mean() >= target), None)
            row["random shops (mean): k to match"] = need if need else ">20"
            rows.append(row)
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- E. robustness grid

def section_e(sites, demand, distances):
    rows = []
    for model, points in demand.groupby("model"):
        for window in WINDOWS:
            for unknown_open in (True, False):
                vin = access.available_sites(sites, "vinted", window, unknown_open)
                pool = access.available_sites(sites, "shop", window, unknown_open)
                for t in THRESHOLDS:
                    obs = covered_share(distances, vin, points, t)
                    band = random_band(distances, pool, points, t, len(vin))
                    rows.append({"model": model, "window": WINDOW_LABEL[window],
                                 "unknown hours": "open" if unknown_open else "closed",
                                 "threshold": t, "vinted_sites": len(vin), "shop_pool": len(pool),
                                 "vinted": obs, "random_mean": band.mean(), "random_p05": np.quantile(band, 0.05),
                                 "random_p95": np.quantile(band, 0.95), "percentile_vs_random": float((band < obs).mean()),
                                 "scope": "full network"})
                # in-boundary variant: Vinted points inside the boundary vs the same number of in-boundary shops
                vin_in = [s for s in vin if bool(sites.set_index("site_id").loc[s, "in_study"])]
                pool_in = [s for s in pool if bool(sites.set_index("site_id").loc[s, "in_study"])]
                for t in THRESHOLDS:
                    obs = covered_share(distances, vin_in, points, t)
                    band = random_band(distances, pool_in, points, t, len(vin_in))
                    rows.append({"model": model, "window": WINDOW_LABEL[window],
                                 "unknown hours": "open" if unknown_open else "closed",
                                 "threshold": t, "vinted_sites": len(vin_in), "shop_pool": len(pool_in),
                                 "vinted": obs, "random_mean": band.mean(), "random_p05": np.quantile(band, 0.05),
                                 "random_p95": np.quantile(band, 0.95), "percentile_vs_random": float((band < obs).mean()),
                                 "scope": "in-boundary only"})
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- F. block map

def _gpkg_polygons(blob: bytes):
    """Minimal GeoPackage geometry reader for (Multi)Polygon: returns a list of rings (Nx2 arrays)."""
    flags = blob[3]
    env = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[(flags >> 1) & 7]
    wkb = memoryview(blob)[8 + env:]
    rings, pos = [], 0

    def read(fmt_, n):
        nonlocal pos
        v = struct.unpack_from(fmt_, wkb, pos)
        pos += n
        return v

    def geom():
        bo = "<" if read("B", 1)[0] == 1 else ">"
        gtype = read(bo + "I", 4)[0] % 1000
        if gtype == 3:
            for _ in range(read(bo + "I", 4)[0]):
                n = read(bo + "I", 4)[0]
                rings.append(np.array(read(bo + f"{2 * n}d", 16 * n)).reshape(n, 2))
        elif gtype == 6:
            for _ in range(read(bo + "I", 4)[0]):
                geom()
    geom()
    return rings


def section_f(sites, demand, distances):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import PolyCollection

    con = sqlite3.connect(PROCESSED / "study_area.gpkg")
    blocks = pd.read_sql("select GEOID, POP100, in_study, geom from blocks", con)
    boundary = _gpkg_polygons(con.execute("select geom from boundary").fetchone()[0])
    blocks = blocks[blocks.in_study.astype(bool)].copy()

    points = demand[demand.model == "block"].copy()
    pid = points["point_id"].tolist()
    usps = access.available_sites(sites, "usps")
    vin = access.available_sites(sites, "vinted")
    d_usps = pd.Series(distances.nearest(usps, pid), index=[p.removeprefix("blk:") for p in pid])
    d_both = pd.Series(distances.nearest(usps + vin, pid), index=d_usps.index)
    d_vin = pd.Series(distances.nearest(vin, pid), index=d_usps.index)
    blocks["usps_m"] = blocks.GEOID.map(d_usps)
    blocks["both_m"] = blocks.GEOID.map(d_both)
    blocks["vinted_m"] = blocks.GEOID.map(d_vin)

    def category(r):
        if r.both_m > 400:
            return "beyond 400 m of both"
        return "already within 400 m of USPS" if r.usps_m <= 400 else "newly within 400 m (Vinted Go)"
    blocks["category"] = blocks.apply(category, axis=1)

    table = blocks.groupby("category").agg(blocks=("GEOID", "size"), residents=("POP100", "sum")).reset_index()
    already = blocks[blocks.usps_m <= 400]
    closer = already[already.vinted_m < already.usps_m]
    shift = {"residents_already_covered": int(already.POP100.sum()),
             "of_whom_vinted_is_closer": int(closer.POP100.sum()),
             "median_saving_m_if_closer": float((closer.usps_m - closer.vinted_m).median()) if len(closer) else float("nan")}

    colors = {"beyond 400 m of both": "#d9d9d9", "already within 400 m of USPS": "#9ecae1",
              "newly within 400 m (Vinted Go)": "#fd8d3c"}
    fig, ax = plt.subplots(figsize=(9, 9))
    for cat, color in colors.items():
        polys = [ring for g in blocks.loc[blocks.category == cat, "geom"] for ring in _gpkg_polygons(g)]
        ax.add_collection(PolyCollection(polys, facecolors=color, edgecolors="white", linewidths=0.3,
                                         label=f"{cat} ({fmt(blocks.loc[blocks.category == cat, 'POP100'].sum(), False)} residents)"))
    for ring in boundary:
        ax.plot(ring[:, 0], ring[:, 1], color="black", linewidth=1)
    for source, color, marker, label in (("usps", "#08519c", "P", "USPS"), ("vinted", "#a50f15", "*", "Vinted Go (active)")):
        part = sites[(sites.source == source) & sites.active.astype(bool)]
        ax.scatter(part.x, part.y, s=90, c=color, marker=marker, edgecolor="black", linewidth=0.4, zorder=3, label=label)
    xs = np.concatenate([r[:, 0] for r in boundary]); ys = np.concatenate([r[:, 1] for r in boundary])
    ax.set_xlim(xs.min() - 900, xs.max() + 900); ax.set_ylim(ys.min() - 900, ys.max() + 900)
    ax.set_aspect("equal"); ax.set_axis_off()
    ax.legend(loc="lower left", fontsize=8, frameon=True)
    ax.set_title("What the Vinted Go layer adds over USPS (400 m walk, block model)")
    fig.tight_layout(); fig.savefig(OUT / "fig_block_change.png", dpi=150); plt.close(fig)
    blocks.drop(columns="geom").to_csv(OUT / "block_change.csv", index=False)
    return table, shift


def fig_where(df):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 5))
    shops = df[df.group == "candidate shop"]
    ax.scatter(shops.commercial_pois_300m, shops.residents_400m, s=25, c="#bdbdbd", label="candidate shops (68)")
    km = df[df.kmeans_chosen]
    ax.scatter(km.commercial_pois_300m, km.residents_400m, s=40, facecolors="none", edgecolors="#2171b5", linewidths=1.2,
               label="k-means picks (17)")
    vin = df[df.group.str.startswith("Vinted")]
    ax.scatter(vin.commercial_pois_300m, vin.residents_400m, s=90, marker="*", c=np.where(vin.in_study, "#a50f15", "#fc9272"),
               edgecolors="black", linewidths=0.4, label="Vinted Go (dark = in boundary)")
    ax.set_xlabel(f"commercial POIs within {COMMERCIAL_RADIUS_M} m (straight line)")
    ax.set_ylabel(f"residents within {CATCHMENT_M} m walk (parcel model)")
    ax.set_title("Where pickup points sit: people vs. commerce")
    ax.legend(fontsize=8); fig.tight_layout(); fig.savefig(OUT / "fig_people_vs_commerce.png", dpi=150); plt.close(fig)


def fig_robustness(grid):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    sub = grid[(grid.model == "parcel") & (grid["unknown hours"] == "open") & (grid.threshold == 400)]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), sharey=True)
    for ax, scope in zip(axes, ("full network", "in-boundary only")):
        s = sub[sub.scope == scope].reset_index(drop=True)
        x = np.arange(len(s))
        ax.vlines(x, s.random_p05 * 100, s.random_p95 * 100, color="#bdbdbd", linewidth=8, label="random 5–95%")
        ax.scatter(x, s.random_mean * 100, c="#636363", s=20, zorder=3, label="random mean")
        ax.scatter(x, s.vinted * 100, c="#a50f15", marker="*", s=120, zorder=4, label="Vinted Go")
        ax.set_xticks(x, s.window, rotation=20)
        ax.set_title(f"{scope} (k = {', '.join(map(str, s.vinted_sites.unique()))})")
    axes[0].set_ylabel("residents within 400 m (%)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=3, fontsize=8, frameon=False)
    fig.suptitle("Observed Vinted Go vs. random shops of the same number (parcel model)")
    fig.tight_layout(rect=(0, 0.06, 1, 1)); fig.savefig(OUT / "fig_robustness.png", dpi=150); plt.close(fig)


# --------------------------------------------------------------------------- G. fixes to the draft's metrics

def section_g(sites, demand, distances):
    """Corrected nearest-shop attribution, the USPS comparison split, weekly hours among covered residents,
    the boundary-vs-distance collinearity behind the per-point regression, and the in-boundary supply."""
    vin, usps = access.available_sites(sites, "vinted"), access.available_sites(sites, "usps")
    shops = access.available_sites(sites, "shop")
    s = sites.set_index("site_id")
    shops_in = [x for x in shops if bool(s.loc[x, "in_study"])]
    rows, attribution = [], []
    for model, pts in demand.groupby("model"):
        pid, w = pts["point_id"].tolist(), pts["weight"].to_numpy()
        total = w.sum()
        nearest = pd.Series(distances.nearest_site(vin, pid))
        att = pd.Series(w).groupby(nearest).sum().reindex(vin).fillna(0)
        for sid, v in att.items():
            attribution.append({"model": model, "site_id": sid, "name": s.loc[sid, "name"], "in_study": bool(s.loc[sid, "in_study"]),
                                "residents_nearest_active": round(float(v))})
        d_usps, d_vin = distances.nearest(usps, pid), distances.nearest(vin, pid)
        for t in (400, 800):
            cov = d_usps <= t
            closer = cov & (d_vin < d_usps)
            hours_ = metrics.weekly_open_hours(distances, sites, vin, pts, t)
            reached = d_vin <= t
            order = np.argsort(hours_[reached])
            cum = np.cumsum(w[reached][order])
            weighted_median = float(hours_[reached][order][np.searchsorted(cum, cum[-1] / 2)]) if reached.any() else float("nan")
            rows.append({
                "model": model, "threshold": t,
                "usps_covered": w[cov].sum(),
                "vinted_closer": w[closer].sum(),
                "vinted_closer_median_saving_m": float(np.median(d_usps[closer] - d_vin[closer])) if closer.any() else float("nan"),
                "vinted_farther": w[cov & np.isfinite(d_vin) & (d_vin >= d_usps)].sum(),
                "vinted_unreachable": w[cov & ~np.isfinite(d_vin)].sum(),
                "both_layers_within": w[cov & reached].sum(),
                "choice2_usps": metrics.choice_share(distances, usps, pts, t),
                "choice2_usps_vinted": metrics.choice_share(distances, usps + vin, pts, t),
                "weekly_open_hours_median_covered": weighted_median,
                "covered_share_under_60h": float(w[reached & (hours_ < 60)].sum() / w[reached].sum()) if reached.any() else float("nan"),
                "in_boundary_shops_cover": float(w[distances.nearest(shops_in, pid) <= t].sum() / total),
                "all_shops_cover": float(w[distances.nearest(shops, pid) <= t].sum() / total),
            })
    v = pd.read_csv(ROOT / "outputs" / "locate" / "vinted_points_vs_model.csv")
    v = v[v.active.astype(bool)]
    y = v.population_served.to_numpy()
    def r2(cols):
        x = np.column_stack([np.ones(len(v))] + [v[c].astype(float) for c in cols])
        b, *_ = np.linalg.lstsq(x, y, rcond=None)
        return 1 - ((y - x @ b) ** 2).sum() / ((y - y.mean()) ** 2).sum()
    v["osm_matched"] = v.osm_match.notna()
    collin = {"r2_full": r2(["m_to_nearest_kmeans_center", "in_study", "osm_matched"]), "r2_in_study_only": r2(["in_study"]),
              "corr_distance_in_study": float(np.corrcoef(v.m_to_nearest_kmeans_center, v.in_study.astype(float))[0, 1])}
    return pd.DataFrame(rows), pd.DataFrame(attribution), collin


# --------------------------------------------------------------------------- H. which gains persist

def section_h(sites, demand, distances):
    """Block-level gains over USPS that hold across both population models and all four windows.

    A block counts as gaining in one scenario when at least half of its residents are newly within
    the threshold (block model: the block point; parcel model: the parcel points of that block).
    """
    usps = access.available_sites(sites, "usps")
    out_rows, block_rows = [], []
    layers = {"vinted_go": "vinted", "candidate_shops": "shop"}
    for layer, source in layers.items():
        for t in (200, 400, 800):
            per_block = {}
            for model, pts in demand.groupby("model"):
                pid, w = pts["point_id"].tolist(), pts["weight"].to_numpy()
                geoid = pts["geoid"].astype(str).str.removesuffix(".0").to_numpy()
                d0 = distances.nearest(usps, pid)
                for window in WINDOWS:
                    for unknown_open in (True, False):
                        ids = access.available_sites(sites, source, window, unknown_open)
                        d1 = distances.nearest(usps + ids, pid)
                        newly = (d0 > t) & (d1 <= t)
                        frame = pd.DataFrame({"geoid": geoid, "w": w, "nw": w * newly})
                        agg = frame.groupby("geoid").sum()
                        share = (agg.nw / agg.w.replace(0, np.nan)).fillna(0)
                        per_block[(model, WINDOW_LABEL[window], unknown_open)] = share >= 0.5
                        out_rows.append({"layer": layer, "threshold": t, "model": model, "window": WINDOW_LABEL[window],
                                         "unknown hours": "open" if unknown_open else "closed",
                                         "newly_covered_residents": float((w * newly).sum())})
            table = pd.DataFrame(per_block).fillna(False)
            n = table.shape[1]
            count = table.sum(axis=1)
            for g, c in count.items():
                block_rows.append({"layer": layer, "threshold": t, "geoid": g, "scenarios_gaining": int(c), "scenarios": n,
                                   "class": "robust" if c == n else ("conditional" if c > 0 else "none")})
    blocks = pd.DataFrame(block_rows)
    pop = demand[demand.model == "block"].assign(geoid=lambda x: x.geoid.astype(str).str.removesuffix(".0")).set_index("geoid")["weight"]
    blocks["residents"] = blocks.geoid.map(pop).fillna(0)
    summary = blocks.groupby(["layer", "threshold", "class"]).agg(blocks=("geoid", "size"), residents=("residents", "sum")).reset_index()
    return pd.DataFrame(out_rows), blocks, summary


def fig_robust_gain(blocks_h, sites):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import PolyCollection
    con = sqlite3.connect(PROCESSED / "study_area.gpkg")
    geo = pd.read_sql("select GEOID, in_study, geom from blocks", con)
    geo = geo[geo.in_study.astype(bool)]
    boundary = _gpkg_polygons(con.execute("select geom from boundary").fetchone()[0])
    colors = {"robust": "#d94801", "conditional": "#fdae6b", "none": "#e5e5e5"}
    fig, axes = plt.subplots(1, 2, figsize=(13, 7.2))
    for ax, layer, title in zip(axes, ("vinted_go", "candidate_shops"), ("USPS + Vinted Go", "USPS + all candidate shops")):
        sub = blocks_h[(blocks_h.layer == layer) & (blocks_h.threshold == 400)].set_index("geoid")
        cls = geo.GEOID.map(sub["class"]).fillna("none")
        res = geo.GEOID.map(sub["residents"]).fillna(0)
        for c, color in colors.items():
            polys = [r for g in geo.loc[cls == c, "geom"] for r in _gpkg_polygons(g)]
            label = {"robust": "gain in all 16 scenarios", "conditional": "gain in some scenarios", "none": "no gain over USPS"}[c]
            ax.add_collection(PolyCollection(polys, facecolors=color, edgecolors="white", linewidths=0.3,
                                             label=f"{label} ({res[cls == c].sum():,.0f} residents)"))
        for ring in boundary:
            ax.plot(ring[:, 0], ring[:, 1], color="black", linewidth=0.8)
        xs = np.concatenate([r[:, 0] for r in boundary]); ys = np.concatenate([r[:, 1] for r in boundary])
        ax.set_xlim(xs.min() - 150, xs.max() + 150); ax.set_ylim(ys.min() - 150, ys.max() + 150)
        ax.set_aspect("equal"); ax.set_axis_off(); ax.set_title(title)
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.01), fontsize=8, ncol=1, frameon=False)
    fig.suptitle("Blocks newly within 400 m of a pickup point, beyond USPS\n(16 scenarios: 2 population models x 4 time windows x 2 unknown-hours rules)")
    fig.tight_layout(); fig.savefig(OUT / "fig_robust_gain.png", dpi=150); plt.close(fig)


def fig_report_extras(sites, demand, distances):
    """Same-k bars, the reverse-k curves, and the opening-hours effect, for the written evaluation."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    models = pd.read_csv(ROOT / "outputs" / "locate" / "siting_models.csv")
    rnd = pd.read_csv(ROOT / "outputs" / "locate" / "random_null.csv")
    m = models[(models.model == "parcel") & (models.window == "any time")]
    parcel = demand[demand.model == "parcel"]
    vin = access.available_sites(sites, "vinted")
    s = sites.set_index("site_id")
    vin_in = [x for x in vin if bool(s.loc[x, "in_study"])]

    # same k bars
    def at(siting, k, t, thr=None):
        sub = m[(m.siting == siting) & (m.k == k)]
        if thr is not None:
            sub = sub[sub.threshold == thr]
        return float(sub[f"covered_{t}"].iloc[0])
    names = ["Vinted Go\n(observed)", "random 17\n(mean)", "k-means\nsnapped", "p-median", "greedy\nmax-coverage"]
    v400 = [covered_share(distances, vin, parcel, 400), float(rnd[(rnd.model == "parcel") & (rnd.k == 17) & (rnd.threshold == 400)]["mean"].iloc[0]),
            at("kmeans_snapped", 17, 400), at("p_median", 17, 400), at("max_coverage", 17, 400, 400)]
    v800 = [covered_share(distances, vin, parcel, 800), float(rnd[(rnd.model == "parcel") & (rnd.k == 17) & (rnd.threshold == 800)]["mean"].iloc[0]),
            at("kmeans_snapped", 17, 800), at("p_median", 17, 800), at("max_coverage", 17, 800, 800)]
    fig, ax = plt.subplots(figsize=(8, 4))
    x = np.arange(len(names))
    ax.bar(x - 0.2, np.array(v400) * 100, 0.4, color="#a50f15", label="within 400 m")
    ax.bar(x + 0.2, np.array(v800) * 100, 0.4, color="#fc9272", label="within 800 m")
    for i, (a, b) in enumerate(zip(v400, v800)):
        ax.text(i - 0.2, a * 100 + 1, f"{a * 100:.0f}", ha="center", fontsize=8)
        ax.text(i + 0.2, b * 100 + 1, f"{b * 100:.0f}", ha="center", fontsize=8)
    ax.set_xticks(x, names); ax.set_ylabel("residents covered (%)"); ax.set_ylim(0, 110)
    ax.set_title("Seventeen sites, same walking distances (parcel model)"); ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(OUT / "fig_same_k.png", dpi=150); plt.close(fig)

    # reverse k curves at 400 m
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ks = np.arange(1, 21)
    for siting, label, color, thr in (("max_coverage", "greedy max-coverage", "#08519c", 400), ("p_median", "p-median", "#4292c6", None),
                                      ("kmeans_snapped", "k-means snapped", "#9ecae1", None)):
        sub = m[m.siting == siting]
        if thr is not None:
            sub = sub[sub.threshold == thr]
        sub = sub.drop_duplicates("k").set_index("k").reindex(ks)
        ax.plot(ks, sub.covered_400 * 100, marker="o", ms=3, color=color, label=label)
    r = rnd[(rnd.model == "parcel") & (rnd.threshold == 400)].set_index("k").reindex(ks)
    ax.fill_between(ks, (r["mean"] - r["std"]) * 100, (r["mean"] + r["std"]) * 100, color="#d9d9d9", label="random (mean ± 1 sd)")
    ax.plot(ks, r["mean"] * 100, color="#737373", linewidth=1)
    obs = covered_share(distances, vin, parcel, 400)
    ax.axhline(obs * 100, color="#a50f15", linestyle="--", linewidth=1)
    ax.scatter([17], [obs * 100], marker="*", s=160, c="#a50f15", zorder=4, label="Vinted Go, all 17")
    ax.scatter([len(vin_in)], [covered_share(distances, vin_in, parcel, 400) * 100], marker="*", s=160, c="white",
               edgecolors="#a50f15", zorder=4, label=f"Vinted Go, {len(vin_in)} in boundary")
    ax.set_xlabel("number of shops (k)"); ax.set_ylabel("residents within 400 m (%)"); ax.set_xticks(ks)
    ax.set_title("How many shops the observed coverage buys (parcel model, 400 m)")
    ax.legend(fontsize=8, loc="upper left"); fig.tight_layout(); fig.savefig(OUT / "fig_reverse_k.png", dpi=150); plt.close(fig)

    # opening hours effect
    fig, ax = plt.subplots(figsize=(7, 3.8))
    labels = [WINDOW_LABEL[w] for w in WINDOWS]
    for i, (t, color) in enumerate(((400, "#a50f15"), (800, "#fc9272"))):
        vals = [covered_share(distances, access.available_sites(sites, "vinted", w), parcel, t) * 100 for w in WINDOWS]
        ax.bar(np.arange(4) + (i - 0.5) * 0.4, vals, 0.4, color=color, label=f"within {t} m")
        for j, v in enumerate(vals):
            ax.text(j + (i - 0.5) * 0.4, v + 1, f"{v:.1f}", ha="center", fontsize=8)
    ax.set_xticks(np.arange(4), labels); ax.set_ylabel("residents covered (%)"); ax.set_ylim(0, 100)
    ax.set_title("Vinted Go coverage by time window (parcel model)"); ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(OUT / "fig_window_effect.png", dpi=150); plt.close(fig)


# --------------------------------------------------------------------------- main

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    sites, demand, ideal, pois, distances = load()

    a = section_a(sites, demand, distances)
    a.to_csv(OUT / "a_reproduction.csv", index=False)

    b_sites, b_summary, b_tests, fit_resid = section_b(sites, demand, ideal, pois, distances)
    b_sites.to_csv(OUT / "b_site_context.csv", index=False)
    fig_where(b_sites)

    c_table, c_points, c_red = section_c(sites, demand, distances)
    c_table.to_csv(OUT / "c_gap_decomposition.csv", index=False)
    c_points.to_csv(OUT / "c_vinted_points.csv", index=False)

    d = section_d(sites, demand, ideal, distances)
    d.to_csv(OUT / "d_reverse_k.csv", index=False)

    e = section_e(sites, demand, distances)
    e.to_csv(OUT / "e_robustness.csv", index=False)
    fig_robustness(e)

    f_table, f_shift = section_f(sites, demand, distances)
    f_table.to_csv(OUT / "f_block_categories.csv", index=False)

    g, g_att, g_col = section_g(sites, demand, distances)
    g.to_csv(OUT / "g_metric_fixes.csv", index=False)
    g_att.to_csv(OUT / "g_attribution_active.csv", index=False)
    pd.Series(g_col).to_csv(OUT / "g_regression_check.csv")

    h_rows, h_blocks, h_summary = section_h(sites, demand, distances)
    h_rows.to_csv(OUT / "h_newly_covered_by_scenario.csv", index=False)
    h_blocks.to_csv(OUT / "h_block_persistence.csv", index=False)
    h_summary.to_csv(OUT / "h_persistence_summary.csv", index=False)
    fig_robust_gain(h_blocks, sites)
    fig_report_extras(sites, demand, distances)

    full = e[e.scope == "full network"]
    above_mean = full[full.vinted > full.random_mean]
    inside = e[e.scope == "in-boundary only"]

    lines = [
        "# Evaluation: the observed Vinted Go network against siting models",
        "",
        "Generated by `scripts/evaluate.py`. Parcel population model unless stated; coverage = share of the "
        "53,323 residents within the one-way walking distance.",
        "",
        "## A. Reproduction check",
        "",
        md_table(a.assign(vinted_active=a.vinted_active.map(fmt), outputs_locate=a.outputs_locate.map(fmt),
                          abs_diff=a.abs_diff.map(lambda x: f"{x:.2e}"))),
        "",
        "## B. Where the points sit: residents vs. commerce",
        "",
        f"Commercial POIs are OSM `commercial` + `candidate` features within {COMMERCIAL_RADIUS_M} m straight line "
        f"(lon/lat projected with an affine fit on the sites table, max residual {fit_resid:.1f} m). "
        f"Residents are counted within {CATCHMENT_M} m of walking.",
        "",
        md_table(b_summary),
        "",
        md_table(b_tests),
        "",
        "Small samples (17 vs 68): read the tests as supporting evidence, not proof.",
        "",
        "![](fig_people_vs_commerce.png)",
        "",
        "## C. Decomposing the gap (k = 17, 400 m)",
        "",
        md_table(c_table),
        "",
        f"Redundancy at 400 m: the active points' catchments sum to {fmt(c_red['sum_of_catchments'], False)} residents "
        f"but cover {fmt(c_red['union'], False)} distinct residents (overlap ratio {c_red['overlap_ratio']:.2f}); "
        f"{c_red['points_reaching_nobody_400']} of 17 active points reach no resident within 400 m.",
        "",
        md_table(c_points),
        "",
        "## D. Reverse k-sweep: how many shops match the observed network?",
        "",
        md_table(d),
        "",
        "## E. Robustness: does the observed network ever beat random?",
        "",
        f"{len(full)} full-network scenarios (2 population models x 4 windows x 2 unknown-hours rules x 3 thresholds); "
        f"Vinted Go is above the random mean in {len(above_mean)} of them.",
        "",
        md_table(full[(full.threshold == 400)].assign(
            vinted=lambda x: x.vinted.map(fmt), random_mean=lambda x: x.random_mean.map(fmt),
            random_p05=lambda x: x.random_p05.map(fmt), random_p95=lambda x: x.random_p95.map(fmt),
            percentile_vs_random=lambda x: x.percentile_vs_random.map(lambda v: f"{100 * v:.0f}"))
            [["model", "window", "unknown hours", "vinted_sites", "vinted", "random_mean", "random_p05", "random_p95", "percentile_vs_random"]]),
        "",
        "In-boundary variant (Vinted points inside the boundary vs the same number of in-boundary shops), 400 m:",
        "",
        md_table(inside[(inside.threshold == 400)].assign(
            vinted=lambda x: x.vinted.map(fmt), random_mean=lambda x: x.random_mean.map(fmt),
            percentile_vs_random=lambda x: x.percentile_vs_random.map(lambda v: f"{100 * v:.0f}"))
            [["model", "window", "unknown hours", "vinted_sites", "vinted", "random_mean", "percentile_vs_random"]]),
        "",
        "Full grid with 200 and 800 m in `e_robustness.csv`.",
        "",
        "![](fig_robustness.png)",
        "",
        "## F. Who the Vinted Go layer adds over USPS (block model, 400 m)",
        "",
        md_table(f_table.assign(residents=f_table.residents.map(lambda v: f"{v:,.0f}"))),
        "",
        f"Of the {f_shift['residents_already_covered']:,} residents USPS already covers within 400 m, "
        f"{f_shift['of_whom_vinted_is_closer']:,} have a Vinted Go point closer than their USPS site "
        f"(median saving {f_shift['median_saving_m_if_closer']:.0f} m).",
        "",
        "![](fig_block_change.png)",
        "",
    ]
    (OUT / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    print((OUT / "summary.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
