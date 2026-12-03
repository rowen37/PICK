#!/usr/bin/env python3
"""Render all 5 unified presentation figures (exact 3600 x 1560 px @ 300 DPI each).

Design rules:
  - Pure figure area only (no outer slide title/subtitle/footer).
  - ALL text uses pure black (#000000) Calibri / Carlito.
  - Statistical chart axes, reference lines (solid/dashed/dotted), line curves,
    and scatter/line markers are standardized in pure black (#000000).
  - Maps, bar fills, and histogram fills retain clean semantic color encoding.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, Patch, Rectangle

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ppt_style as ps  # noqa: E402
from ppt_style import BLACK  # noqa: E402

DATA = ROOT / "outputs" / "ppt_data"
OUT = ROOT / "outputs" / "ppt_figures"
CRS = "EPSG:26918"

# Clean semantic colors for maps, bar fills, and histogram fills
COL = {
    "vinted": "#C0392B",
    "vinted_bg": "#FDECEC",
    "model": "#1F4E79",
    "model_bg": "#DBEAFE",
    "shop": "#5B8FB9",
    "grey_bar": "#94A3B8",
    "grey_mid": "#64748B",
    "rand_band": "#E2E8F0",
    "accent": "#D97706",
    "accent_bg": "#FEF3C7",
    "knee_bg": "#FEF3C7",
    "block_fill": "#F1F5F9",
    "street": "#DCE3EA",
    "sidewalk": "#B2C4D6",
    "crossing": "#6D88A3",
}


def _study_bounds(bounds_gdf: gpd.GeoDataFrame, layer: str = "study_boundary", pad_frac: float = 0.04):
    g = bounds_gdf.loc[bounds_gdf["layer"] == layer, "geometry"].iloc[0]
    minx, miny, maxx, maxy = g.bounds
    dx, dy = (maxx - minx) * pad_frac, (maxy - miny) * pad_frac
    return minx - dx, maxx + dx, miny - dy, maxy + dy


# =====================================================================
# FIG 1 — Demand Placement Map (Color Map + Color Bars, Black Axes/Text)
# =====================================================================
def render_fig1() -> None:
    blocks = gpd.read_file(DATA / "fig1_blocks.geojson").to_crs(CRS)
    bounds = gpd.read_file(DATA / "fig2_boundaries.geojson").to_crs(CRS)
    demand = pd.read_csv(DATA / "fig1_demand_points.csv")
    comp = pd.read_csv(DATA / "fig1_model_comparison.csv")
    edges = gpd.read_file(DATA / "fig2_walk_edges.gpkg", layer="edges", engine="pyogrio").to_crs(CRS)

    fig = ps.new_slide_figure()
    gs = fig.add_gridspec(1, 2, width_ratios=[1.36, 1.0], left=0.03, right=0.975, top=0.915, bottom=0.10, wspace=0.25)

    # Left panel: Color map (navy buildings, amber dorms, crimson inset highlight)
    ax_map = fig.add_subplot(gs[0, 0])
    ps.style_map_ax(ax_map)
    for sp in ax_map.spines.values():
        sp.set_edgecolor("#CBD5E1")
    ax_map.set_anchor("W")
    ax_map.set_title("Spatial Distribution of Demand Points (Parcel Model)", loc="left", pad=8, color=BLACK)

    x0, x1, y0, y1 = _study_bounds(bounds, "study_boundary", pad_frac=0.04)
    ax_map.set_xlim(x0, x1)
    ax_map.set_ylim(y0, y1)

    blocks.plot(ax=ax_map, facecolor=COL["block_fill"], edgecolor="#DCE3EA", linewidth=0.35, zorder=1)
    dorm_blocks = blocks[blocks["group_quarters"] > 0]
    dorm_blocks.plot(ax=ax_map, facecolor=COL["accent_bg"], edgecolor="#F59E0B", linewidth=0.55, alpha=0.85, zorder=2)

    parcels = demand[(demand["model"] == "parcel") & (demand["kind"] == "parcel")]
    ax_map.scatter(parcels["x"], parcels["y"], s=2.2, c=COL["model"], alpha=0.58, linewidths=0, zorder=3)
    dorm_pts = demand[(demand["model"] == "parcel") & (demand["kind"] == "block_point") & (~demand["fallback"])]
    ax_map.scatter(dorm_pts["x"], dorm_pts["y"], s=np.clip(dorm_pts["weight"] / 28.0, 12, 65),
                   c=COL["accent"], edgecolor="white", linewidth=0.5, alpha=0.92, zorder=4)
    bounds[bounds["layer"] == "study_boundary"].boundary.plot(ax=ax_map, color=COL["vinted"], linestyle="--", linewidth=1.35, zorder=5)

    zoom_geoid = "421010078001002"
    zb = blocks[blocks["GEOID"] == zoom_geoid].iloc[0]
    zx0, zy0, zx1, zy1 = zb.geometry.bounds
    zpad = 55.0
    ax_map.add_patch(Rectangle((zx0 - zpad, zy0 - zpad), (zx1 - zx0) + 2 * zpad, (zy1 - zy0) + 2 * zpad,
                               fill=False, edgecolor=COL["vinted"], linewidth=1.35, zorder=10))

    ax_in = ax_map.inset_axes([0.58, 0.05, 0.39, 0.42])
    ps.style_map_ax(ax_in)
    for sp in ax_in.spines.values():
        sp.set_edgecolor(COL["vinted"])
        sp.set_linewidth(1.15)
    ax_in.set_xlim(zx0 - zpad, zx1 + zpad)
    ax_in.set_ylim(zy0 - zpad, zy1 + zpad)
    blocks.plot(ax=ax_in, facecolor="#F8FAFC", edgecolor="#CBD5E1", linewidth=0.6, zorder=1)
    blocks[blocks["GEOID"] == zoom_geoid].plot(ax=ax_in, facecolor="#EFF6FF", edgecolor=COL["model"], linewidth=1.1, zorder=2)
    edges.cx[zx0 - zpad:zx1 + zpad, zy0 - zpad:zy1 + zpad].plot(ax=ax_in, color="#CBD5E1", linewidth=0.6, zorder=2)
    z_parcels = parcels[parcels["geoid"].astype(str) == zoom_geoid]
    ax_in.scatter(z_parcels["x"], z_parcels["y"], s=14, c=COL["model"], edgecolor="white", linewidth=0.3, zorder=4)
    ax_in.scatter([zb["block_x"]], [zb["block_y"]], s=85, c=COL["vinted"], marker="X", edgecolor="white", linewidth=0.7, zorder=5)
    ax_in.text(0.03, 0.96, "Zoom: 1 Centroid vs. 61 Buildings", transform=ax_in.transAxes,
               fontsize=8.2, fontweight="bold", color=BLACK, ha="left", va="top",
               bbox=dict(boxstyle="round,pad=0.22", facecolor="white", edgecolor="#CBD5E1", alpha=0.95), zorder=10)

    handles = [
        Line2D([0], [0], marker="o", color="none", markerfacecolor=COL["model"], markersize=5.5, label="Residential buildings (6,451; 77.2% pop.)"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor=COL["accent"], markeredgecolor="white", markersize=6.8, label="Dorm / group quarters blocks (19.8%)"),
        Line2D([0], [0], marker="X", color="none", markerfacecolor=COL["vinted"], markersize=6.8, label="Single Census block centroid (inset)"),
    ]
    ax_map.legend(handles=handles, loc="upper left", frameon=True, facecolor="white", framealpha=0.95,
                  edgecolor="#CBD5E1", fontsize=8.4, handletextpad=0.4, borderpad=0.45, labelcolor=BLACK)
    ps.add_scalebar(ax_map, 500, loc="lower left", pad_x=0.035, pad_y=0.04)

    # Right panel: Color bars + pure black axes/ticks/text
    ax_bar = fig.add_subplot(gs[0, 1])
    ps.style_chart_ax(ax_bar, grid_axis="x")
    ax_bar.set_title("Coverage Sensitivity: Block vs. Parcel Model (400 m)", loc="left", pad=8, color=BLACK)

    order = [
        ("vinted_go", "Observed Vinted Go\n(17 active)"),
        ("kmeans_snapped_k17", "k-means Snapped\n(17 shops)"),
        ("p_median_k17", "Walking p-median\n(17 shops)"),
        ("max_coverage_k17", "Greedy Max-Cov.\n(17 shops)"),
        ("candidate_shops", "All Candidate Shops\n(68 shops)"),
    ]
    y_pos = np.arange(len(order))
    h = 0.34
    blk_vals = [comp[(comp["label"] == k) & (comp["model"] == "block")]["covered_400"].iloc[0] * 100 for k, _ in order]
    par_vals = [comp[(comp["label"] == k) & (comp["model"] == "parcel")]["covered_400"].iloc[0] * 100 for k, _ in order]

    b1 = ax_bar.barh(y_pos + h / 2, blk_vals, height=h, color=COL["grey_bar"], label="Block-centroid model (399 pts)")
    b2 = ax_bar.barh(y_pos - h / 2, par_vals, height=h, color=COL["model"], label="Residential-building model (6,567 pts)")

    for bar, val in zip(b1, blk_vals):
        ax_bar.text(val + 1.0, bar.get_y() + bar.get_height() / 2, f"{val:.1f}%", va="center", ha="left", fontsize=9.0, color=BLACK)
    for bar, val in zip(b2, par_vals):
        ax_bar.text(val + 1.0, bar.get_y() + bar.get_height() / 2, f"{val:.1f}%", va="center", ha="left", fontsize=9.2, fontweight="bold", color=BLACK)

    ax_bar.set_yticks(y_pos)
    ax_bar.set_yticklabels([lbl for _, lbl in order], fontsize=9.2, color=BLACK)
    ax_bar.invert_yaxis()
    ax_bar.set_xlim(0, 96)
    ax_bar.set_ylim(4.65, -0.78)
    ax_bar.set_xlabel("Share of 53,323 residents within 400 m walk (%)", color=BLACK)
    ax_bar.legend(loc="upper center", bbox_to_anchor=(0.48, 1.01), ncol=1,
                  frameon=False, fontsize=8.8, handletextpad=0.45, labelcolor=BLACK)

    ax_bar.text(0.98, 0.895, "Population check\n53,323 = 53,323\nAvg. gap: 1.5 pp",
                transform=ax_bar.transAxes, ha="right", va="top", fontsize=8.8, color=BLACK,
                bbox=dict(boxstyle="round,pad=0.4", facecolor="#F8FAFC", edgecolor="#CBD5E1", linewidth=0.8))

    ps.save_slide_figure(fig, OUT / "fig1_demand_placement.png")


# =====================================================================
# FIG 2 — Study Area Base Map (Full Color Cartography, Black Calibri Text)
# =====================================================================
def render_fig2() -> None:
    bounds = gpd.read_file(DATA / "fig2_boundaries.geojson").to_crs(CRS)
    edges = gpd.read_file(DATA / "fig2_walk_edges.gpkg", layer="edges", engine="pyogrio").to_crs(CRS)
    sites = pd.read_csv(DATA / "fig2_sites.csv")
    net_sum = json.loads((DATA / "fig2_network_summary.json").read_text(encoding="utf-8"))

    fig = ps.new_slide_figure()
    gs = fig.add_gridspec(1, 2, width_ratios=[1.52, 1.0], left=0.03, right=0.975, top=0.915, bottom=0.05, wspace=0.06)

    ax = fig.add_subplot(gs[0, 0])
    ps.style_map_ax(ax)
    for sp in ax.spines.values():
        sp.set_edgecolor("#CBD5E1")
    ax.set_anchor("W")
    ax.set_title("Walkable Street Graph & Observed / Candidate Sites", loc="left", pad=8, color=BLACK)

    x0, x1, y0, y1 = _study_bounds(bounds, "network_buffer_800m", pad_frac=0.03)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)

    bounds[bounds["layer"] == "study_boundary"].plot(ax=ax, facecolor="#F1F5F9", edgecolor="none", zorder=0)
    edges[edges["edge_class"] == "street"].plot(ax=ax, color=COL["street"], linewidth=0.45, zorder=1)
    edges[edges["edge_class"].isin(["sidewalk", "footway_other"])].plot(ax=ax, color=COL["sidewalk"], linewidth=0.55, zorder=2)
    edges[edges["edge_class"] == "crossing"].plot(ax=ax, color=COL["crossing"], linewidth=0.85, zorder=3)

    bounds[bounds["layer"] == "network_buffer_800m"].boundary.plot(ax=ax, color=COL["vinted"], linewidth=1.0, linestyle=":", alpha=0.85, zorder=4)
    bounds[bounds["layer"] == "study_boundary"].boundary.plot(ax=ax, color=COL["vinted"], linewidth=1.55, linestyle="--", zorder=5)

    shops = sites[sites["source"] == "shop"]
    ax.scatter(shops["x"], shops["y"], s=28, c=COL["shop"], edgecolor="white", linewidth=0.5, alpha=0.92, zorder=6)

    v_in = sites[(sites["source"] == "vinted") & (sites["in_study"].astype(bool))]
    v_out = sites[(sites["source"] == "vinted") & (~sites["in_study"].astype(bool))]
    ax.scatter(v_out["x"], v_out["y"], s=125, facecolors="white", edgecolors=BLACK, marker="*", linewidth=1.25, zorder=7)
    ax.scatter(v_in["x"], v_in["y"], s=155, c=BLACK, edgecolors="white", marker="*", linewidth=0.7, zorder=8)

    ax.annotate("7 in-boundary Vinted sites\ncluster along central corridor",
                xy=(482850, 4422550), xytext=(480320, 4424100),
                fontsize=8.8, fontweight="bold", color=BLACK,
                bbox=dict(boxstyle="round,pad=0.32", facecolor="white", edgecolor=BLACK, alpha=0.95, lw=0.75),
                arrowprops=dict(arrowstyle="->", color=BLACK, lw=0.85, connectionstyle="arc3,rad=-0.12"),
                zorder=15)

    ps.add_scalebar(ax, 500, loc="lower right", pad_x=0.03, pad_y=0.04)

    ax_info = fig.add_subplot(gs[0, 1])
    ax_info.set_axis_off()
    ax_info.set_xlim(0, 1)
    ax_info.set_ylim(0, 1)

    cards = [
        ("Walkable Network (OSM)", COL["model"], [
            f"698.8 km connected streets  ({net_sum['nodes']:,} nodes)",
            "325.3 km mapped sidewalks · 12.1 km crossings",
            "Removed: 90 isolated fragments, 14 indoor edges",
        ]),
        ("Observed Vinted Go (Live Scrape)", COL["vinted"], [
            "17 active pickup sites (3 inactive excluded)",
            "7 inside UCD boundary · 10 outside boundary",
            "100% verified weekly operating hours",
        ]),
        ("Candidate Shops (Real OSM POIs)", COL["shop"], [
            "68 active shops (41 in UCD · 27 in buffer)",
            "35 convenience · 16 supermarket · 17 pharmacy",
            "Hours: 27 parsed · 5 unparsed · 36 missing",
        ]),
    ]
    y_top = 0.99
    card_h = 0.215
    gap = 0.028
    for title_c, col, bullets in cards:
        ax_info.add_patch(Rectangle((0.01, y_top - card_h), 0.98, card_h, facecolor="#F8FAFC",
                                    edgecolor="#CBD5E1", linewidth=0.9, zorder=1))
        ax_info.add_patch(Rectangle((0.01, y_top - card_h), 0.016, card_h, facecolor=col,
                                    edgecolor="none", zorder=2))
        ax_info.text(0.055, y_top - 0.030, title_c, fontsize=10.2, fontweight="bold", color=BLACK, va="top")
        for idx, line in enumerate(bullets):
            ax_info.text(0.055, y_top - 0.084 - idx * 0.044, f"•  {line}", fontsize=8.9, color=BLACK, va="top")
        y_top -= (card_h + gap)

    leg_handles = [
        Line2D([0], [0], color=COL["vinted"], lw=1.55, ls="--", label="UCD study boundary"),
        Line2D([0], [0], color=COL["vinted"], lw=1.0, ls=":", label="800 m walking buffer"),
        Line2D([0], [0], marker="*", color="none", markerfacecolor=BLACK, markeredgecolor="white", markersize=11.0, label="Vinted Go (7 in boundary)"),
        Line2D([0], [0], marker="*", color="none", markerfacecolor="white", markeredgecolor=BLACK, markeredgewidth=1.2, markersize=10.0, label="Vinted Go (10 outside)"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor=COL["shop"], markeredgecolor="white", markersize=7.0, label="OSM candidate shop (68)"),
    ]
    ax_info.legend(handles=leg_handles, loc="lower left", bbox_to_anchor=(0.005, 0.0),
                   frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=8.8,
                   ncol=1, handletextpad=0.6, labelspacing=0.30, borderpad=0.5, labelcolor=BLACK)

    ps.save_slide_figure(fig, OUT / "fig2_study_area_base.png")


# =====================================================================
# FIG 3 — Routing Validation & Detours (Black Chart Lines/Dots + Color Histogram & Aldi Map)
# =====================================================================
def render_fig3() -> None:
    det = pd.read_csv(DATA / "fig3_detour_distribution.csv")
    aldi = gpd.read_file(DATA / "fig3_aldi_detour_route.geojson").to_crs(CRS)
    edges = gpd.read_file(DATA / "fig2_walk_edges.gpkg", layer="edges", engine="pyogrio").to_crs(CRS)

    fig = ps.new_slide_figure()
    gs = fig.add_gridspec(1, 2, width_ratios=[1.0, 1.35], left=0.06, right=0.975, top=0.91, bottom=0.115, wspace=0.18)

    # Left: Straight-line vs. actual walking distance — the false-positive zone of radius circles
    ax_l = fig.add_subplot(gs[0, 0])
    ps.style_chart_ax(ax_l, grid_axis="both")
    ax_l.set_title("Straight-Line vs. Actual Walking Distance", loc="left", pad=8, color=BLACK)

    straight, walk = det["straight_m"].to_numpy(), det["network_m"].to_numpy()
    misjudged = (straight <= 400) & (walk > 400)
    # Shade the zone where radius circles say "covered" but the real walk says otherwise
    ax_l.add_patch(Rectangle((100, 400), 300, 420, facecolor=COL["accent_bg"], alpha=0.55, zorder=0))
    ax_l.scatter(straight[~misjudged], walk[~misjudged], s=2.5, c=BLACK, alpha=0.18, linewidths=0, zorder=2)
    ax_l.scatter(straight[misjudged], walk[misjudged], s=4.5, c=COL["accent"], alpha=0.55, linewidths=0, zorder=3)
    ax_l.plot([100, 800], [100, 800], color=BLACK, linestyle="--", linewidth=0.8, zorder=4)
    ax_l.axvline(400, color=BLACK, linestyle=":", linewidth=0.6, alpha=0.5, zorder=1)
    ax_l.axhline(400, color=BLACK, linestyle=":", linewidth=0.6, alpha=0.5, zorder=1)

    ax_l.text(0.03, 0.60, "Radius circles misjudge:\nstraight ≤ 400 m but walk > 400 m\n= 50.6% of pairs within 400 m straight",
              transform=ax_l.transAxes, ha="left", va="top", fontsize=8.6, fontweight="bold", color=BLACK,
              bbox=dict(boxstyle="round,pad=0.4", facecolor="white", edgecolor="#CBD5E1", linewidth=0.8))
    ax_l.text(0.68, 0.335, "y = x\n(straight-line\nassumption)", transform=ax_l.transAxes,
              ha="center", va="top", fontsize=8.0, color=BLACK)

    ax_l.set_xlim(90, 810)
    ax_l.set_ylim(90, 830)
    ax_l.set_xlabel("Straight-line distance (m)", color=BLACK)
    ax_l.set_ylabel("Actual walking distance (m)", color=BLACK)
    ax_l.text(0.975, 0.025,
              "Router verification: 110 / 110 sampled pairs match an independent\nsplit-edge reference exactly (max error 0.000 m)",
              transform=ax_l.transAxes, ha="right", va="bottom", fontsize=7.6, color=BLACK,
              bbox=dict(boxstyle="round,pad=0.35", facecolor="#F8FAFC", edgecolor="#CBD5E1", linewidth=0.7))

    # Right: Color histogram bars + PURE BLACK axes & solid/dashed vertical reference lines
    ax_r = fig.add_subplot(gs[0, 1])
    ps.style_chart_ax(ax_r, grid_axis="y")
    ax_r.set_title("Network / Straight-Line Detour Ratio (Real Sites)", loc="left", pad=8, color=BLACK)

    clipped = det["detour_ratio"].clip(upper=3.2)
    bins = np.linspace(1.0, 3.2, 45)
    ax_r.hist(clipped, bins=bins, color=COL["shop"], edgecolor="white", linewidth=0.45, alpha=0.88, zorder=2)

    med = float(det["detour_ratio"].median())
    p90 = float(det["detour_ratio"].quantile(0.90))
    ax_r.axvline(med, color=BLACK, linewidth=1.05, linestyle="-", zorder=4)
    ax_r.axvline(p90, color=BLACK, linewidth=0.9, linestyle="--", zorder=4)

    ymax = ax_r.get_ylim()[1]
    ax_r.set_ylim(0, ymax * 1.16)
    ax_r.text(med + 0.03, ymax * 1.04, f"Median\n{med:.2f}×", color=BLACK, fontsize=9.2, fontweight="bold", va="top")
    ax_r.text(p90 + 0.03, ymax * 0.80, f"90th pct.\n{p90:.2f}×", color=BLACK, fontsize=9.0, fontweight="bold", va="top")

    ax_r.set_xlim(0.98, 3.25)
    ax_r.set_xticks([1.0, 1.5, 2.0, 2.5, 3.0])
    ax_r.set_xticklabels(["1.0×", "1.5×", "2.0×", "2.5×", "3.0×+"], color=BLACK)
    ax_r.set_xlabel("Walking distance / straight-line distance", color=BLACK)
    ax_r.set_ylabel("Number of sampled O–D pairs", color=BLACK)

    # Aldi color map inset (crimson walk, black dashed straight line, navy Aldi, amber Home)
    ax_in = ax_r.inset_axes([0.46, 0.34, 0.51, 0.60])
    ps.style_map_ax(ax_in)
    for sp in ax_in.spines.values():
        sp.set_edgecolor(COL["vinted"])
        sp.set_linewidth(1.1)

    walk_g = aldi[aldi["kind"] == "walking_route"].geometry.iloc[0]
    str_g = aldi[aldi["kind"] == "straight_line"].geometry.iloc[0]
    pt_aldi = aldi[aldi["kind"] == "site_aldi"].geometry.iloc[0]
    pt_home = aldi[aldi["kind"] == "demand_parcel"].geometry.iloc[0]

    minx, miny, maxx, maxy = walk_g.bounds
    pad = 55.0
    ax_in.set_xlim(minx - pad, maxx + pad)
    ax_in.set_ylim(miny - pad, maxy + pad)
    edges.cx[minx - pad:maxx + pad, miny - pad:maxy + pad].plot(ax=ax_in, color="#CBD5E1", linewidth=0.8, zorder=1)
    gpd.GeoSeries([str_g], crs=CRS).plot(ax=ax_in, color=BLACK, linestyle="--", linewidth=1.35, zorder=3)
    gpd.GeoSeries([walk_g], crs=CRS).plot(ax=ax_in, color=COL["vinted"], linewidth=2.6, zorder=4)
    ax_in.scatter([pt_aldi.x], [pt_aldi.y], s=75, c=COL["model"], marker="s", edgecolor="white", linewidth=0.8, zorder=5)
    ax_in.scatter([pt_home.x], [pt_home.y], s=68, c=COL["accent"], marker="o", edgecolor="white", linewidth=0.8, zorder=5)
    ax_in.text(pt_aldi.x + 12, pt_aldi.y + 4, "Aldi", fontsize=8.6, fontweight="bold", color=BLACK, va="center",
               bbox=dict(boxstyle="round,pad=0.12", facecolor="white", edgecolor="none", alpha=0.88), zorder=6)
    ax_in.text(pt_home.x - 12, pt_home.y - 2, "Home", fontsize=8.6, fontweight="bold", color=BLACK, ha="right", va="center",
               bbox=dict(boxstyle="round,pad=0.12", facecolor="white", edgecolor="none", alpha=0.88), zorder=6)

    ax_in.set_title("Worst Barrier: Aldi (4.74× Detour)", fontsize=9.2, fontweight="bold", color=BLACK, loc="left", pad=3)
    ax_in.text(0.04, 0.05, "— Walk: 518 m   -- Straight: 109 m", transform=ax_in.transAxes,
               fontsize=8.2, fontweight="bold", color=BLACK,
               bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="#CBD5E1", alpha=0.95))

    ps.save_slide_figure(fig, OUT / "fig3_routing_validation_detours.png")


# =====================================================================
# FIG 4 — Siting Coverage Curve (Black Lines/Markers/Axes + Color Bars & Shaded Band)
# =====================================================================
def render_fig4() -> None:
    curves = pd.read_csv(DATA / "fig4_curves.csv")
    rand = pd.read_csv(DATA / "fig4_random_band_999.csv")
    bench = pd.read_csv(DATA / "fig4_same_k_benchmarks.csv")

    fig = ps.new_slide_figure()
    gs = fig.add_gridspec(1, 2, width_ratios=[2.15, 0.85], left=0.06, right=0.975, top=0.91, bottom=0.115, wspace=0.20)

    # Left: All lines, curves, markers, arrows, axes in PURE BLACK; warm amber knee tint & cool grey band
    ax = fig.add_subplot(gs[0, 0])
    ps.style_chart_ax(ax, grid_axis="y")
    ax.set_title("400 m Walking Coverage by Number of Sites (k = 1–20)", loc="left", pad=8, color=BLACK)

    r400 = rand[(rand["model"] == "parcel") & (rand["threshold"] == 400)].sort_values("k")
    ax.fill_between(r400["k"], r400["p05"] * 100, r400["p95"] * 100, color=COL["rand_band"], alpha=0.72, zorder=1)
    ax.plot(r400["k"], r400["mean"] * 100, color=BLACK, linestyle="--", linewidth=0.85, zorder=2)

    p_curves = curves[curves["model"] == "parcel"]
    km = p_curves[(p_curves["siting"] == "kmeans_snapped") & (p_curves["threshold"].isna())].sort_values("k")
    pm = p_curves[(p_curves["siting"] == "p_median") & (p_curves["threshold"].isna())].sort_values("k")
    mc = p_curves[(p_curves["siting"] == "max_coverage") & (p_curves["threshold"] == 400)].sort_values("k")
    ex = p_curves[(p_curves["siting"] == "exact_max_coverage") & (p_curves["threshold"] == 400)].sort_values("k")

    ax.plot(km["k"], km["covered_400"] * 100, color=BLACK, linestyle=":", linewidth=0.9, zorder=3)
    ax.plot(mc["k"], mc["covered_400"] * 100, color=BLACK, linestyle="-.", linewidth=0.9, zorder=4)
    ax.plot(pm["k"], pm["covered_400"] * 100, color=BLACK, linestyle="-", linewidth=1.25, zorder=5)
    ax.scatter(ex["k"], ex["covered_400"] * 100, s=18, marker="D", facecolor="white", edgecolor=BLACK, linewidth=0.7, zorder=6)

    ax.axvspan(10, 12, color=COL["knee_bg"], alpha=0.65, zorder=0)
    ax.text(11.0, 5.5, "Knee\nk* = 10–12", ha="center", va="bottom", fontsize=8.8, fontweight="bold", color=BLACK)

    ax.axvline(17, color=BLACK, linestyle=":", linewidth=0.65, alpha=0.55, zorder=1)

    v17 = bench[(bench["scope"] == "full_network_k17") & (bench["label"].str.contains("Observed"))]["covered_400"].iloc[0] * 100
    r17 = r400[r400["k"] == 17]["mean"].iloc[0] * 100
    pm17 = pm[pm["k"] == 17]["covered_400"].iloc[0] * 100

    ax.scatter([17], [pm17], s=36, color=BLACK, edgecolor="white", linewidth=0.6, zorder=8)
    ax.scatter([17], [r17], s=30, facecolors="white", edgecolors=BLACK, linewidth=0.9, zorder=8)
    ax.scatter([17], [v17], s=78, marker="^", color=BLACK, edgecolor="white", linewidth=0.6, zorder=9)

    ax.annotate("Walking-optimized (p-median)\n74.5% at k=17  (MILP: 74.8%)",
                xy=(17, pm17), xytext=(11.9, 83.2), fontsize=9.1, fontweight="bold", color=BLACK,
                arrowprops=dict(arrowstyle="->", color=BLACK, lw=0.75, connectionstyle="arc3,rad=-0.12"))
    ax.text(20.35, mc[mc["k"] == 20]["covered_400"].iloc[0] * 100 + 1.6, "Greedy / Exact", fontsize=8.6, color=BLACK, va="center")
    ax.text(20.35, km[km["k"] == 20]["covered_400"].iloc[0] * 100 - 1.2, "k-means (dotted)", fontsize=8.6, color=BLACK, va="center")
    ax.text(20.35, r400[r400["k"] == 20]["mean"].iloc[0] * 100, "Random\n(999 draws)", fontsize=8.6, color=BLACK, va="center")

    ax.annotate("Random mean: 40.8%", xy=(17, r17), xytext=(12.9, 49.8), fontsize=8.9, color=BLACK, fontweight="bold",
                arrowprops=dict(arrowstyle="->", color=BLACK, lw=0.75))
    ax.annotate("Observed Vinted Go\n25.3% at k=17", xy=(17, v17), xytext=(13.0, 14.5), fontsize=9.2, fontweight="bold", color=BLACK,
                arrowprops=dict(arrowstyle="->", color=BLACK, lw=0.8))

    ax.set_xlim(1, 24.1)
    ax.set_xticks([1, 4, 7, 10, 12, 15, 17, 20])
    ax.set_ylim(0, 95)
    ax.set_xlabel("Number of pickup sites (k)", color=BLACK)
    ax.set_ylabel("Residents within 400 m walk (%)", color=BLACK)

    # Right sub-panel: Color bars (crimson / grey / navy) + pure black axes/ticks/text
    ax_r = fig.add_subplot(gs[0, 1])
    ps.style_chart_ax(ax_r, grid_axis="y")
    ax_r.set_title("In-Boundary Fair Check (k = 7)", loc="left", pad=8, color=BLACK)

    in_b = bench[bench["scope"] == "in_boundary_k7"]
    bars_spec = [
        ("Observed\nVinted\n(7 in UCD)", in_b[in_b["label"].str.contains("Observed")]["covered_400"].iloc[0] * 100, COL["vinted"]),
        ("Random\n7 shops\n(999 draws)", in_b[in_b["label"].str.contains("Random")]["covered_400"].iloc[0] * 100, COL["grey_mid"]),
        ("Optimized\n7 shops\n(in UCD)", in_b[in_b["label"].str.contains("max-coverage")]["covered_400"].iloc[0] * 100, COL["model"]),
    ]
    xs = np.arange(len(bars_spec))
    vals = [v for _, v, _ in bars_spec]
    cols = [c for _, _, c in bars_spec]
    bs = ax_r.bar(xs, vals, width=0.56, color=cols, zorder=3)
    for bar, v in zip(bs, vals):
        ax_r.text(bar.get_x() + bar.get_width() / 2, v + 1.6, f"{v:.1f}%", ha="center", va="bottom",
                  fontsize=10.0, fontweight="bold", color=BLACK)

    ax_r.set_xticks(xs)
    ax_r.set_xticklabels([lbl for lbl, _, _ in bars_spec], fontsize=8.8, color=BLACK)
    ax_r.set_ylim(0, 62)
    ax_r.set_ylabel("Residents within 400 m walk (%)", color=BLACK)
    ax_r.text(0.5, 0.94, "Even excluding the 10 outside\nVinted sites, the gap persists.",
              transform=ax_r.transAxes, ha="center", va="top", fontsize=8.6, color=BLACK,
              bbox=dict(boxstyle="round,pad=0.35", facecolor="#F8FAFC", edgecolor="#CBD5E1", linewidth=0.75))

    ps.save_slide_figure(fig, OUT / "fig4_siting_coverage_curve.png")


# =====================================================================
# FIG 5 — Observed 17 Vinted vs. Walking-Optimized 17 Shops (Full Color Maps)
# =====================================================================
def render_fig5() -> None:
    bounds = gpd.read_file(DATA / "fig2_boundaries.geojson").to_crs(CRS)
    edges = gpd.read_file(DATA / "fig2_walk_edges.gpkg", layer="edges", engine="pyogrio").to_crs(CRS)
    blocks = gpd.read_file(DATA / "fig5_block_comparison.geojson").to_crs(CRS)
    ws = gpd.read_file(DATA / "fig5_service_streets_400m.geojson").to_crs(CRS)
    sites_cmp = pd.read_csv(DATA / "fig5_sites_comparison.csv")

    fig = ps.new_slide_figure()
    gs = fig.add_gridspec(1, 2, width_ratios=[1.0, 1.0], left=0.03, right=0.975, top=0.91, bottom=0.105, wspace=0.055)

    x0, x1, y0, y1 = _study_bounds(bounds, "study_boundary", pad_frac=0.06)
    study_poly = bounds[bounds["layer"] == "study_boundary"]
    edges_clip = edges.cx[x0:x1, y0:y1]

    v_sites = sites_cmp[sites_cmp["group"] == "vinted_observed_17"]
    m_sites = sites_cmp[sites_cmp["group"] == "p_median_17"]
    ws_v = ws[ws["network"] == "vinted_observed_17"]
    ws_m = ws[ws["network"] == "p_median_17"]

    ax1 = fig.add_subplot(gs[0, 0])
    ps.style_map_ax(ax1)
    for sp in ax1.spines.values():
        sp.set_edgecolor("#CBD5E1")
    ax1.set_xlim(x0, x1)
    ax1.set_ylim(y0, y1)
    ax1.set_title("Observed Vinted Go  ·  25.3% within 400 m", loc="left", pad=8, color=BLACK)

    blocks.plot(ax=ax1, facecolor=COL["block_fill"], edgecolor="#E2E8F0", linewidth=0.3, zorder=1)
    blocks[blocks["vinted_within_400"]].plot(ax=ax1, facecolor=COL["vinted_bg"], edgecolor="#F5B7B1", linewidth=0.35, zorder=2)
    edges_clip.plot(ax=ax1, color=COL["street"], linewidth=0.4, zorder=3)
    ws_v.plot(ax=ax1, color=COL["vinted"], linewidth=1.25, alpha=0.82, zorder=4)
    study_poly.boundary.plot(ax=ax1, color=COL["vinted"], linestyle="--", linewidth=1.45, zorder=5)

    ax1.scatter(v_sites["x"], v_sites["y"], s=165, c=BLACK, marker="*", edgecolor="white", linewidth=0.9, zorder=6)
    ax1.text(0.03, 0.96, "7 active sites inside UCD\n(10 more sit outside boundary)",
             transform=ax1.transAxes, ha="left", va="top", fontsize=8.8, color=BLACK,
             bbox=dict(boxstyle="round,pad=0.35", facecolor="white", edgecolor="#CBD5E1", linewidth=0.8, alpha=0.95))
    ps.add_scalebar(ax1, 500, loc="lower right", pad_x=0.035, pad_y=0.04)

    ax2 = fig.add_subplot(gs[0, 1])
    ps.style_map_ax(ax2)
    for sp in ax2.spines.values():
        sp.set_edgecolor("#CBD5E1")
    ax2.set_xlim(x0, x1)
    ax2.set_ylim(y0, y1)
    ax2.set_title("Walking-Optimized p-median  ·  74.5% within 400 m", loc="left", pad=8, color=BLACK)

    blocks.plot(ax=ax2, facecolor=COL["block_fill"], edgecolor="#E2E8F0", linewidth=0.3, zorder=1)
    blocks[blocks["gain_vs_vinted_p_median"] == "covered_by_both"].plot(ax=ax2, facecolor="#E2E8F0", edgecolor="#CBD5E1", linewidth=0.3, zorder=2)
    blocks[blocks["gain_vs_vinted_p_median"] == "newly_covered_by_model"].plot(ax=ax2, facecolor=COL["model_bg"], edgecolor="#93C5FD", linewidth=0.35, zorder=2)
    edges_clip.plot(ax=ax2, color=COL["street"], linewidth=0.4, zorder=3)
    ws_m.plot(ax=ax2, color=COL["model"], linewidth=1.25, alpha=0.82, zorder=4)
    study_poly.boundary.plot(ax=ax2, color=COL["vinted"], linestyle="--", linewidth=1.45, zorder=5)

    ax2.scatter(m_sites["x"], m_sites["y"], s=68, c=BLACK, marker="s", edgecolor="white", linewidth=0.9, zorder=6)
    ax2.text(0.03, 0.96, "0 / 17 overlap with Vinted\n+159 blocks newly within 400 m",
             transform=ax2.transAxes, ha="left", va="top", fontsize=8.8, fontweight="bold", color=BLACK,
             bbox=dict(boxstyle="round,pad=0.35", facecolor="white", edgecolor="#CBD5E1", linewidth=0.8, alpha=0.95))
    ps.add_scalebar(ax2, 500, loc="lower right", pad_x=0.035, pad_y=0.04)

    handles = [
        Line2D([0], [0], marker="*", color="none", markerfacecolor=BLACK, markeredgecolor="white", markersize=11.0, label="Observed Vinted Go (17)"),
        Line2D([0], [0], color=COL["vinted"], lw=2.0, label="400 m street walkshed (Vinted)"),
        Line2D([0], [0], marker="s", color="none", markerfacecolor=BLACK, markeredgecolor="white", markersize=7.2, label="Model-picked real shop (17)"),
        Line2D([0], [0], color=COL["model"], lw=2.0, label="400 m street walkshed (Model)"),
        Patch(facecolor=COL["model_bg"], edgecolor="#CBD5E1", label="Newly covered residential blocks (+159)"),
    ]
    leg = fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.502, 0.014), ncol=5,
                     frameon=True, facecolor="white", edgecolor="#CBD5E1",
                     fontsize=8.7, handletextpad=0.45, columnspacing=1.1, borderpad=0.42, labelcolor=BLACK)
    leg.get_frame().set_linewidth(0.8)

    ps.save_slide_figure(fig, OUT / "fig5_observed_vs_optimized.png")


# =====================================================================
# FIG M — Four Siting Approaches (One-Page Schematic Overview)
# =====================================================================
def _methods_card(ax: plt.Axes) -> None:
    """Light card frame shared by all four method panels."""
    ax.set_axis_off()
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.add_patch(Rectangle((0.015, 0.02), 0.97, 0.96, facecolor="#F8FAFC",
                            edgecolor="#CBD5E1", linewidth=0.85, zorder=0))


def _street_grid(ax: plt.Axes, seed: int) -> None:
    """Subtle stylized street grid as the schematic backdrop (drawn in square panel coords)."""
    rng = np.random.default_rng(seed)
    for y in np.linspace(0.16, 0.86, 4):
        jitter = rng.uniform(-0.015, 0.015)
        ax.plot([0.05, 0.95], [y + jitter, y - jitter], color="#DCE3EA", linewidth=1.1, zorder=1)
    for x in np.linspace(0.16, 0.86, 4):
        jitter = rng.uniform(-0.015, 0.015)
        ax.plot([x + jitter, x - jitter], [0.05, 0.95], color="#DCE3EA", linewidth=1.1, zorder=1)


def render_methods() -> None:
    """Four siting-approach schematics on physically SQUARE panels + shared bottom legend.

    Short banner canvas (12.0 x 3.85 in = 3600 x 1155 px): circles stay true circles,
    and the strip leaves the slide's lower half free for native PPT text boxes.
    """
    fig = ps.new_slide_figure(height=3.85)
    gs = fig.add_gridspec(1, 4, left=0.03, right=0.975, top=0.78, bottom=0.13, wspace=0.12)

    title_size = 10.5
    callout_style = dict(
        fontsize=7.8,
        fontweight="bold",
        color=BLACK,
        linespacing=1.12,
        bbox=dict(
            boxstyle="round,pad=0.32",
            facecolor="white",
            edgecolor="#CBD5E1",
            linewidth=0.8,
        ),
    )
    # Keep both explanatory callouts on the same inset from the card's top-right edge.
    callout_x = 0.95
    callout_y = 0.945

    def panel(index: int, title: str) -> plt.Axes:
        ax = fig.add_subplot(gs[0, index])
        _methods_card(ax)
        ax.set_aspect("equal", adjustable="box")  # forces a physically square drawing box
        ax.set_title(title, loc="left", pad=4, fontsize=title_size, color=BLACK)
        return ax

    ax1 = panel(0, "Population-Weighted k-means")
    ax2 = panel(1, "p-Median (Walking Distance)")
    ax3 = panel(2, "Greedy Max-Coverage")
    ax4 = panel(3, "Exact MILP (HiGHS)")

    for ax, seed in ((ax1, 41), (ax2, 42), (ax3, 43), (ax4, 44)):
        _street_grid(ax, seed)

    # ---------------- Panel 1: k-means clusters -> snap centres to nearest real shop ----------------
    c1 = np.random.default_rng(140).normal([0.26, 0.74], 0.038, (14, 2))
    c2 = np.random.default_rng(141).normal([0.24, 0.40], 0.034, (12, 2))
    c3 = np.random.default_rng(142).normal([0.74, 0.60], 0.040, (13, 2))
    shops1 = np.array([[0.46, 0.72], [0.42, 0.36], [0.84, 0.56], [0.62, 0.28]])
    for pts, (ex, ey) in zip((c1, c2, c3), ((0.26, 0.74), (0.24, 0.40), (0.74, 0.60))):
        ax1.add_patch(Circle((ex, ey), 0.125, fill=False, edgecolor="#94A3B8", linestyle="--", linewidth=0.9, zorder=2))
        ax1.scatter(pts[:, 0], pts[:, 1], s=np.linspace(8, 24, len(pts)), c=BLACK, alpha=0.45, linewidths=0, zorder=3)
        ax1.scatter([ex], [ey], s=78, c=COL["accent"], marker="X", edgecolor="white", linewidth=0.7, zorder=5)
        shop = shops1[np.argmin(np.hypot(*(shops1 - [ex, ey]).T))]
        ax1.annotate("", xy=tuple(shop), xytext=(ex, ey),
                     arrowprops=dict(arrowstyle="-|>", color=BLACK, lw=0.9, shrinkA=6, shrinkB=7), zorder=6)
    ax1.scatter(shops1[:, 0], shops1[:, 1], s=56, c=COL["model"], marker="s", edgecolor="white", linewidth=0.7, zorder=7)

    # ---------------- Panel 2: p-median assigns every resident to its nearest chosen shop ----------------
    res2 = np.random.default_rng(240).uniform([0.07, 0.07], [0.93, 0.93], (34, 2))
    sizes2 = np.random.default_rng(241).uniform(9, 26, 34)
    chosen2 = np.array([[0.40, 0.68], [0.66, 0.34]])
    for pt in res2:
        shop = chosen2[np.argmin(np.hypot(*(chosen2 - pt).T))]
        ax2.plot([pt[0], shop[0]], [pt[1], shop[1]], color=BLACK, linewidth=0.42, alpha=0.4, zorder=2)
    ax2.scatter(res2[:, 0], res2[:, 1], s=sizes2, c=BLACK, alpha=0.42, linewidths=0, zorder=3)
    ax2.scatter([0.86], [0.84], s=56, facecolors="white", edgecolors=COL["model"], marker="s", linewidth=1.2, zorder=5)
    ax2.scatter(chosen2[:, 0], chosen2[:, 1], s=66, c=COL["model"], marker="s", edgecolor="white", linewidth=0.8, zorder=6)

    # ---------------- Panel 3: greedy max-coverage expands the 400 m threshold circle ----------------
    res3 = np.random.default_rng(340).uniform([0.07, 0.07], [0.93, 0.93], (46, 2))
    chosen3 = np.array([[0.32, 0.66], [0.70, 0.36]])
    radius = 0.21
    for shop in chosen3:
        ax3.add_patch(Circle(tuple(shop), radius, fill=True, facecolor=COL["model_bg"], alpha=0.55,
                              edgecolor=BLACK, linestyle="--", linewidth=0.95, zorder=2))
    d3 = np.min(np.hypot(res3[:, None, 0] - chosen3[None, :, 0], res3[:, None, 1] - chosen3[None, :, 1]), axis=1)
    ax3.scatter(res3[d3 > radius, 0], res3[d3 > radius, 1], s=13, c="#B9C2CC", edgecolors="none", zorder=3)
    ax3.scatter(res3[d3 <= radius, 0], res3[d3 <= radius, 1], s=17, c=COL["model"], alpha=0.85, linewidths=0, zorder=4)
    ax3.scatter(chosen3[:, 0], chosen3[:, 1], s=66, c=COL["model"], marker="s", edgecolor="white", linewidth=0.8, zorder=6)
    ax3.text(callout_x, callout_y, "next pick: max\nnew residents",
             ha="right", va="top", zorder=7, **callout_style)

    # ---------------- Panel 4: exact MILP certifies the global optimum ----------------
    res4 = np.random.default_rng(440).uniform([0.07, 0.07], [0.93, 0.93], (46, 2))
    chosen4 = np.array([[0.34, 0.66], [0.72, 0.36]])
    for shop in chosen4:
        ax4.add_patch(Circle(tuple(shop), radius, fill=True, facecolor=COL["model_bg"], alpha=0.55,
                             edgecolor=BLACK, linestyle="--", linewidth=0.95, zorder=2))
    d4 = np.min(np.hypot(res4[:, None, 0] - chosen4[None, :, 0], res4[:, None, 1] - chosen4[None, :, 1]), axis=1)
    ax4.scatter(res4[d4 > radius, 0], res4[d4 > radius, 1], s=13, c="#B9C2CC", edgecolors="none", zorder=3)
    ax4.scatter(res4[d4 <= radius, 0], res4[d4 <= radius, 1], s=17, c=COL["model"], alpha=0.85, linewidths=0, zorder=4)
    ax4.scatter(chosen4[:, 0], chosen4[:, 1], s=66, c=COL["model"], marker="s", edgecolor="white", linewidth=0.8, zorder=6)
    ax4.text(callout_x, callout_y, "Proven global optimum:\nno better 17-shop set exists",
             ha="right", va="top", zorder=8, **callout_style)

    # ---- Shared symbol legend at the BOTTOM with a comfortable margin ----
    legend_handles = [
        Line2D([0], [0], marker="o", color="none", markerfacecolor=BLACK,
               markeredgewidth=0, alpha=0.7, markersize=5.5,
               label="Residents (dot size = population)"),
        Line2D([0], [0], marker="s", color="none", markerfacecolor=COL["model"],
               markeredgecolor="white", markeredgewidth=0.8, markersize=6.5,
               label="Selected shop"),
        Line2D([0], [0], marker="s", color="none", markerfacecolor="white",
               markeredgecolor=COL["model"], markeredgewidth=1.2, markersize=6.5,
               label="Candidate shop (not selected)"),
        Line2D([0], [0], marker="X", color="none", markerfacecolor=COL["accent"],
               markeredgecolor="white", markeredgewidth=0.7, markersize=7.0,
               label="k-means cluster centre"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor=COL["model_bg"],
               markeredgecolor=BLACK, markeredgewidth=0.9, markersize=9.0,
               label="400 m walking threshold"),
    ]
    fig.legend(handles=legend_handles, loc="lower center", bbox_to_anchor=(0.502, 0.02), ncol=5,
               frameon=False, fontsize=8.4, handlelength=1.0, handletextpad=0.4,
               columnspacing=1.0, labelspacing=0.5, labelcolor=BLACK, alignment="center")

    ps.save_slide_figure(fig, OUT / "fig_methods_overview.png")


def main() -> None:
    render_fig1()
    render_fig2()
    render_fig3()
    render_fig4()
    render_fig5()
    render_methods()
    print(f"Rendered all figures (5 data figures + methods overview) to {OUT}")


if __name__ == "__main__":
    main()
