#!/usr/bin/env python3
"""Reproducible cost extension using the repository's published spatial summaries.

Usage: python scripts/cost_final_inputs.py
       python scripts/run_costs_final.py [--tables-only]
Only plotting needs numpy/matplotlib. The accounting and CSV outputs use stdlib.
"""
from __future__ import annotations
import argparse
import csv
from dataclasses import asdict, replace
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from pick.costs_final import Network, Parameters, evaluate, break_even

OUT = ROOT / "outputs" / "costs_final"
KEYS = ["vinted_go", "kmeans_snapped_k_ref", "candidate_shops"]
NAMES = {"vinted_go": "Observed Vinted (17)", "kmeans_snapped_k_ref": "Modeled shops (17)", "candidate_shops": "All candidates (68)"}
SCENARIOS = [
    ("dedicated", "Dedicated trip / 1 parcel", {"walk_fraction": 1.0, "resident_batch": 1.0}),
    ("linked", "25% extra walking / 1 parcel", {"walk_fraction": .25, "resident_batch": 1.0}),
    ("linked_batched", "25% extra walking / 2 parcels", {"walk_fraction": .25, "resident_batch": 2.0}),
]


def read_inputs():
    with (OUT / "network_inputs.csv").open() as f:
        rows = list(csv.DictReader(f))
    networks = [Network(network=r["network"], label=r["label"], sites=int(r["sites"]),
                        coverage=float(r["coverage"]), roundtrip_min=float(r["roundtrip_min"]),
                        window=r["window"], coverage_400=float(r["coverage_400"])) for r in rows]
    return networks, rows


def write_csv(name, rows):
    if not rows:
        return
    with (OUT / name).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tables-only", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    config = json.loads((ROOT / "configs/cost_scenarios.json").read_text())
    p0 = Parameters(**{k: v["value"] for k, v in config["parameters"].items()})
    nets, source_rows = read_inputs()
    quality = {r["network"]: r["source_quality"] for r in source_rows}
    main = [next(n for n in nets if n.network == k) for k in KEYS]
    rows, be = [], []
    for n in nets:
        for scenario in config["scenarios"]:
            sid, label, overrides = scenario["id"], scenario["label"], scenario["overrides"]
            p = replace(p0, **overrides)
            rows.append({"network": n.network, "label": n.label, "source_quality": quality[n.network], "scenario": sid, "scenario_label": label,
                         "sites": n.sites, "coverage": n.coverage, "window": n.window,
                         **asdict(p), **evaluate(n, p)})
            be.append({"network": n.network, "label": n.label, "source_quality": quality[n.network], "scenario": sid, **break_even(n, p)})
    write_csv("scenario_results.csv", rows)
    write_csv("break_even.csv", be)
    grid = []
    for n in main:
        for td in [1, 2, 3, 5]:
            for vot in [8.16, 16.32, 24.48, 32.64]:
                for alpha in [0, .1, .25, .5, 1]:
                    for batch in [1, 2]:
                        p = replace(p0, doorstep_min=td, value_time=vot, walk_fraction=alpha, resident_batch=batch)
                        grid.append({"network": n.network, "doorstep_min": td, "value_time": vot,
                                     "walk_fraction": alpha, "resident_batch": batch, **evaluate(n, p)})
    write_csv("behavior_sensitivity.csv", grid)
    supply = []
    for n in main:
        for carrier_batch in [5, 10, 20]:
            for shop_fee in [0, .25, .5, .75, 1]:
                for shop_min in [.25, .75, 1.5]:
                    p = replace(p0, walk_fraction=.25, resident_batch=2, carrier_batch=carrier_batch,
                                shop_fee=shop_fee, shop_handling_min=shop_min)
                    supply.append({"network": n.network, "carrier_batch": carrier_batch,
                                   "shop_fee": shop_fee, "shop_handling_min": shop_min, **evaluate(n, p)})
    write_csv("supply_sensitivity.csv", supply)
    overhead = []
    for n in main:
        for daily in [100, 250, 500, 1000, 2000]:
            for adoption in [.25, .5, .75, 1]:
                p = replace(p0, fixed_daily=30, daily_parcels=daily, adoption=adoption)
                overhead.append({"network": n.network, "daily_parcels": daily, "adoption": adoption,
                                 "fixed_daily": 30, **evaluate(n, p), **break_even(n, p)})
    write_csv("fixed_overhead_sensitivity.csv", overhead)
    checks = []
    for n, s in zip(nets, source_rows):
        legacy = replace(p0, pickup_stop_min=0, shop_handling_min=0, shop_fee=0,
                         collection_min=0, walk_fraction=1, resident_batch=1)
        out = evaluate(n, legacy)
        checks.append({"network": n.network, "reconstructed_legacy_total": out["resource_cost"],
                       "published_legacy_total": float(s["legacy_total_usd"]),
                       "difference_usd": out["resource_cost"] - float(s["legacy_total_usd"])})
    write_csv("legacy_reconciliation.csv", checks)
    assert max(abs(r["difference_usd"]) for r in checks) < .011
    write_csv("parameter_register.csv", [{"parameter": k, **v} for k, v in config["parameters"].items()])
    metadata = {"base_year": config["base_year"], "normalization_parcels": p0.parcels,
                "spatial_basis": "Published parcel-population summaries; 800 m one-way cutoff; 1.2 m/s",
                "scenario_count": len(rows), "behavior_grid_rows": len(grid), "supply_grid_rows": len(supply),
                "fixed_cost_grid_rows": len(overhead),
                "max_legacy_reconciliation_error_usd": max(abs(r["difference_usd"]) for r in checks),
                "raw_distance_matrix_used": False,
                "interpretation": "Illustrative partial last-mile model; neither actual prices nor a demand forecast."}
    (OUT / "run_summary.json").write_text(json.dumps(metadata, indent=2) + "\n")
    if not args.tables_only:
        plots(main, nets, p0)
    print(json.dumps(metadata, indent=2))


def plots(main, nets, p0):
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter
    figdir = OUT / "figures"
    figdir.mkdir(exist_ok=True)
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.titlesize": 13,
                        "axes.labelsize": 10, "axes.spines.top": False, "axes.spines.right": False,
                        "axes.spines.left": False, "axes.edgecolor": "#cbd5de", "grid.color": "#e4e9ed",
                        "savefig.facecolor": "white", "figure.facecolor": "white", "text.color": "#183444",
                        "axes.labelcolor": "#183444", "xtick.color": "#4b6170", "ytick.color": "#4b6170"})
    colors = ["#087f8c", "#253e65", "#d2973b"]
    baseline = evaluate(main[0], p0)["baseline"]
    def save(fig, stem):
        for ext in ["png", "svg", "pdf"]:
            fig.savefig(figdir / f"{stem}.{ext}", dpi=190, bbox_inches="tight")
        plt.close(fig)

    # Separate accounts are not additive: compensation is excluded from resources.
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.8), layout="constrained")
    for ax, key, title in zip(axes, ["provider_cost", "resident_cost", "resource_cost"],
                             ["Provider modeled expense", "Resident time value", "Combined modeled resources"]):
        vals = [evaluate(n, p0)[key] for n in main]
        bars = ax.bar(range(3), vals, color=colors, width=.64)
        ax.bar_label(bars, labels=[f"${v:.0f}" for v in vals], padding=4, fontsize=11)
        ax.set_xticks(range(3), ["Observed\n17 sites", "Modeled\n17 shops", "Potential\n68 shops"])
        ax.set_ylim(0, max(vals + [baseline]) * 1.24)
        ax.set_title(title, loc="left", pad=15)
        ax.set_ylabel("2023 benchmark USD / 100 parcels")
        ax.grid(axis="y", zorder=0); ax.set_axisbelow(True)
        if key != "resident_cost":
            ax.axhline(baseline, color="#9b4a32", lw=1.3, ls="--")
            ax.text(.98, baseline + max(vals) * .015, f"Doorstep ${baseline:.2f}", transform=ax.get_yaxis_transform(), ha="right", fontsize=8.5, color="#9b4a32")
    fig.suptitle("Who bears the cost?  |  Dedicated pickup trips, one parcel per trip", fontsize=15, x=.02, ha="left")
    save(fig, "01_cost_accounts")

    fig, axes = plt.subplots(1, 2, figsize=(11, 5), layout="constrained", sharey=True)
    td = np.linspace(1, 6, 101); alpha = np.linspace(0, 1, 101)
    grids = [np.array([[evaluate(n, replace(p0, doorstep_min=float(d), walk_fraction=float(a), resident_batch=2))["resource_savings"] for d in td] for a in alpha]) for n in main[:2]]
    clim = np.ceil(max(np.max(np.abs(z)) for z in grids) / 25) * 25
    for ax, n, z in zip(axes, main[:2], grids):
        im = ax.pcolormesh(td, alpha, z, cmap="RdYlGn", shading="auto", vmin=-clim, vmax=clim)
        cs = ax.contour(td, alpha, z, levels=[0], colors="#183444", linewidths=1.5)
        ax.clabel(cs, fmt={0: "break-even"}, fontsize=9, manual=[(3.7,.5)])
        ax.scatter([2], [.25], c="white", edgecolors="#183444", s=65, zorder=4)
        ax.set_title(NAMES[n.network], loc="left")
        ax.set_xlabel("Avoided doorstep minutes / parcel")
        ax.yaxis.set_major_formatter(PercentFormatter(1))
    axes[0].set_ylabel("Extra walking as a share of a dedicated round trip")
    fig.colorbar(im, ax=axes, label="Resource savings vs doorstep (USD / 100; positive = savings)", shrink=.88)
    fig.suptitle("The break-even frontier  |  Two parcels per collection trip", fontsize=15, x=.02, ha="left")
    save(fig, "02_break_even_frontier")

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6), layout="constrained", sharey=True)
    for ax, batch in zip(axes, [1, 2]):
        for n, c in zip(main, colors):
            x = np.linspace(0, 1, 101)
            y = [evaluate(n, replace(p0, walk_fraction=float(a), resident_batch=batch))["resource_cost"] for a in x]
            ax.plot(x, y, color=c, label=NAMES[n.network], lw=2.3)
        ax.axhline(baseline, color="#9b4a32", ls="--", lw=1.2, label="All doorstep")
        ax.axvline(.25, color="#9aaab4", lw=.8, ls=":")
        ax.set_title(f"{batch} parcel{'s' if batch > 1 else ''} per resident collection trip", loc="left")
        ax.xaxis.set_major_formatter(PercentFormatter(1)); ax.grid(axis="y")
        ax.set_xlabel("Extra walking / dedicated round-trip walking")
    axes[0].set_ylabel("Modeled resource cost (USD / 100 parcels)")
    axes[1].legend(loc="upper left", frameon=False, fontsize=9)
    fig.suptitle("Collection behavior changes the answer", fontsize=15, x=.02, ha="left")
    save(fig, "03_collection_behavior")

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6), layout="constrained")
    selected = [n for n in nets if n.network.startswith("vinted_go")]
    labels = ["Any time", "Wed noon", "Wed 6 pm", "Sat noon"]
    cov = [n.coverage * 100 for n in selected]
    bars = axes[0].barh(labels, cov, color="#087f8c", height=.58)
    axes[0].bar_label(bars, labels=[f"{x:.1f}%" for x in cov], padding=5)
    axes[0].set_xlim(0,100); axes[0].invert_yaxis(); axes[0].set_xlabel("Population within 800 m (%)")
    axes[0].set_title("Availability changes who can participate", loc="left")
    scatter_y = []
    for n, c in zip(main, colors):
        p = replace(p0, walk_fraction=.25, resident_batch=2)
        scatter_y.append(evaluate(n,p)["resource_cost"])
        axes[1].scatter(n.coverage * 100, scatter_y[-1], color=c, s=85)
        offset = (-135,-25) if n.network == "candidate_shops" else ((-145,12) if n.network == "kmeans_snapped_k_ref" else (10,5))
        axes[1].annotate(NAMES[n.network], (n.coverage*100,evaluate(n,p)["resource_cost"]), xytext=offset, textcoords="offset points", fontsize=9)
    axes[1].axhline(baseline,color="#9b4a32",ls="--",lw=1.2)
    span=max(scatter_y+[baseline])-min(scatter_y+[baseline])
    axes[1].text(68,baseline+max(span*.04,.2),"Doorstep reference",fontsize=9,color="#9b4a32")
    axes[1].set_xlim(65,103); axes[1].set_ylim(min(scatter_y+[baseline])-max(span*.2,2),max(scatter_y+[baseline])+max(span*.45,4))
    axes[1].set_xlabel("Population within 800 m (%)")
    axes[1].set_ylabel("Resource cost (USD / 100)")
    axes[1].set_title("25% extra walking; two parcels/trip", loc="left")
    fig.suptitle("Coverage is access, not observed adoption", fontsize=15, x=.02, ha="left")
    save(fig, "04_coverage_and_hours")

    fig, axes=plt.subplots(1,2,figsize=(11,4.6),layout="constrained")
    all_y = []
    for n,c in zip(main,colors):
        x=np.linspace(50,1000,150)
        y=[evaluate(n,replace(p0,fixed_daily=30,daily_parcels=float(q)))["provider_savings"] for q in x]
        all_y.extend(y)
        axes[0].plot(x,y,color=c,lw=2,label=NAMES[n.network])
    axes[0].axhline(0,color="#9b4a32",lw=1,ls="--")
    axes[0].set_xlabel("All study-area parcels/day\n(before eligibility and adoption)")
    axes[0].set_ylabel("Provider savings (USD / 100 parcels)")
    axes[0].set_ylim(min(all_y+[0])-4,max(all_y+[0])+4); axes[0].grid(axis="y")
    axes[0].set_title("$30 per network per day: illustrative overhead",loc="left")
    axes[0].legend(frameon=False,fontsize=8.5,loc="lower right")
    fees=np.linspace(0,1.25,100)
    for n,c in zip(main[:2],colors[:2]):
        axes[1].plot(fees,[evaluate(n,replace(p0,shop_fee=float(f),fixed_daily=0))["provider_savings"] for f in fees],color=c,lw=2,label=NAMES[n.network])
    axes[1].axhline(0,color="#9b4a32",lw=1,ls="--")
    ceiling = break_even(main[0], replace(p0,fixed_daily=0))["max_shop_fee_provider"]
    if ceiling is not None:
        axes[1].axvline(ceiling,color="#9aaab4",ls=":",lw=1)
        axes[1].text(.97,.90,f"${ceiling:.3f} ceiling\n(no fixed overhead)",transform=axes[1].transAxes,ha="right",va="top",fontsize=9)
    axes[1].set_xlabel("Illustrative equivalent shop fee / pickup parcel (USD)")
    axes[1].set_ylabel("Provider savings (USD / 100 parcels)")
    axes[1].set_title("Actual Vinted commission is unverified",loc="left")
    axes[1].grid(axis="y")
    fig.suptitle("A cash-cost result needs fees and volume",fontsize=15,x=.02,ha="left")
    save(fig,"05_provider_viability")

    fig,ax=plt.subplots(figsize=(9.8,4.5),layout="constrained")
    x=np.array([8.16,16.32,24.48,32.64])
    for n,c in zip(main,colors):
        vals=[evaluate(n,replace(p0,value_time=float(v),walk_fraction=.25,resident_batch=2))["resource_cost"] for v in x]
        ax.plot(x,vals,marker="o",lw=2,color=c,label=NAMES[n.network])
    ax.axhline(baseline,color="#9b4a32",ls="--",label="All doorstep")
    ax.set_xticks(x,[f"${v:.2f}" for v in x]); ax.set_xlabel("Resident time value per hour (assumed, not a DOT calibration)")
    ax.set_ylabel("Resource cost (USD / 100 parcels)"); ax.grid(axis="y"); ax.legend(frameon=False,loc="upper left",fontsize=9)
    ax.set_title("Time valuation matters  |  25% extra walking, two parcels per trip",loc="left",pad=16)
    save(fig,"06_value_of_time")


if __name__ == "__main__":
    run()
