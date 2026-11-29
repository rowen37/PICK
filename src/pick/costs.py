"""Cost side: doorstep delivery labour against pickup walking time, scenario-based.

Wages are BLS OES May 2023 values for the Philadelphia MSA (see configs). Handoff minutes per
parcel are placeholder scenarios pending the delivery-time study cited in the README; Vinted's
per-parcel shop compensation is not public and is excluded from every cost row. A pickup trip
collects one parcel — conservative for the walking side.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import access, config, metrics


def value_of_time(cfg: dict) -> dict[str, float]:
    """Resident walking-time values anchored to half the regional mean wage, ±50% for sensitivity."""
    wage = cfg["costs"]["bls_oes"]["all_occupations_mean_hourly_usd"]
    share = cfg["costs"]["bls_oes"]["value_of_time_share_of_mean_wage"]
    central = wage * share
    return {"low": round(central * 0.5, 2), "central": round(central, 2), "high": round(central * 1.5, 2)}


def doorstep_table(cfg: dict) -> pd.DataFrame:
    """Labour hours and cost per 100 parcels for all-doorstep delivery, by handoff scenario."""
    wage = cfg["costs"]["bls_oes"]["mail_carrier_mean_hourly_usd"]
    parcels = cfg["costs"]["parcels"]
    rows = []
    for name, minutes in cfg["costs"]["doorstep_min_per_parcel"].items():
        labour_hours = parcels * minutes / 60
        rows.append({"scenario": name, "min_per_parcel": minutes, "labour_hours": round(labour_hours, 2),
                     "cost_usd": round(labour_hours * wage, 2)})
    return pd.DataFrame(rows)


def pickup_table(cfg: dict, distances: access.Distances, demand: pd.DataFrame, networks: dict[str, list[str]],
                 vot: dict[str, float], window_ids: dict[str, str | None] | None = None) -> pd.DataFrame:
    """Cost of pickup scenarios for 100 parcels, with doorstep delivery kept as the fallback.

    Parcels are allocated across residents in proportion to population. Residents within the
    longest walking threshold of an open site collect at the shop: a round trip at the errand
    walking speed, priced at the value of time. The rest keep doorstep delivery, so each row
    carries its own labour share.
    """
    wage = cfg["costs"]["bls_oes"]["mail_carrier_mean_hourly_usd"]
    parcels, speed = cfg["costs"]["parcels"], cfg["metrics"]["walk_speed_m_per_s"]
    handoff = cfg["costs"]["doorstep_min_per_parcel"]["central"]
    threshold = max(cfg["thresholds_m"])
    point_ids = demand["point_id"].tolist()
    weight = demand["weight"].to_numpy()
    share = weight / weight.sum()

    rows = []
    for name, ids in networks.items():
        nearest = distances.nearest(ids, point_ids)
        covered = np.isfinite(nearest) & (nearest <= threshold)
        parcel_share_walk = float(share[covered].sum())
        walk_minutes = np.where(covered, 2 * nearest / (speed * 60), 0.0)
        row = {
            "network": name,
            "window": (window_ids or {}).get(name) or "any time",
            "sites": len(ids),
            "parcel_share_walk": round(parcel_share_walk, 4),
            "mean_walk_min_per_trip": round(float(np.average(walk_minutes[covered], weights=share[covered])) if covered.any() else 0.0, 1),
            "doorstep_labour_cost_usd": round(parcels * (1 - parcel_share_walk) * handoff / 60 * wage, 2),
        }
        for level, value in vot.items():
            walk_cost = float((parcels * share * walk_minutes).sum() / 60 * value)
            row[f"walk_cost_usd_{level}"] = round(walk_cost, 2)
            row[f"total_cost_usd_{level}"] = round(walk_cost + row["doorstep_labour_cost_usd"], 2)
        rows.append(row)
    return pd.DataFrame(rows)


def _markdown_table(frame: pd.DataFrame) -> str:
    """Render a DataFrame as a markdown table without the tabulate dependency."""
    header = "| " + " | ".join(map(str, frame.columns)) + " |"
    rule = "| " + " | ".join("---" for _ in frame.columns) + " |"
    body = ["| " + " | ".join("" if pd.isna(value) else (f"{value:.2f}" if isinstance(value, float) else str(value))
                               for value in row) + " |" for row in frame.itertuples(index=False)]
    return "\n".join([header, rule] + body)


def build_costs(cfg: dict, session=None) -> None:
    """Write the cost tables for the observed and modelled networks."""
    processed = cfg["paths"]["processed"]
    out = cfg["paths"]["outputs"] / "costs"
    out.mkdir(parents=True, exist_ok=True)
    sites = pd.read_csv(processed / "sites.csv")
    demand = pd.read_csv(processed / "demand_points.csv")
    distances = access.Distances.load(processed)
    vot = value_of_time(cfg)

    doorstep = doorstep_table(cfg)
    doorstep.to_csv(out / "doorstep_scenarios.csv", index=False)

    # demand aggregated over both population models is the same people twice; use the parcel model
    points = demand[demand["model"] == "parcel"]
    networks = {}
    windows = {}
    for name, source in (("usps", "usps"), ("vinted_go", "vinted"), ("candidate_shops", "shop")):
        networks[name] = access.available_sites(sites, source)
        windows[name] = "any time"
        for window in cfg["time_windows"]:
            key = f"{name}@{window['id']}"
            networks[key] = access.available_sites(sites, source, window["id"])
            windows[key] = window["id"]
    networks["usps+vinted_go"] = networks["usps"] + networks["vinted_go"]
    windows["usps+vinted_go"] = "any time"

    k_ref = len(networks["vinted_go"])
    ideal = pd.read_csv(processed / "ideal_points.csv")
    from . import locate

    networks["kmeans_snapped_k_ref"] = locate.snapped_shops(ideal, "parcel", k_ref)
    windows["kmeans_snapped_k_ref"] = "any time"
    pickup = pickup_table(cfg, distances, points, networks, vot, windows)
    pickup.to_csv(out / "pickup_scenarios.csv", index=False)

    lines = [
        "# Costs: doorstep labour against pickup walking time", "",
        f"Parcels: {cfg['costs']['parcels']} per run. Carrier wage: ${cfg['costs']['bls_oes']['mail_carrier_mean_hourly_usd']}/h "
        f"(BLS OES May 2023, Philadelphia MSA, Postal Service Mail Carriers). Resident walking time priced at "
        f"${vot['central']:.2f}/h (half the regional all-occupations mean wage; low ${vot['low']:.2f}, high ${vot['high']:.2f}), "
        f"at a walking speed of {cfg['metrics']['walk_speed_m_per_s']} m/s, round trip, one parcel per trip.", "",
        f"Handoff at the door: {cfg['costs']['doorstep_note']}", "",
        "## All-doorstep baseline", "", _markdown_table(doorstep), "",
        f"All-doorstep at the central scenario: **${float(doorstep.loc[doorstep['scenario'] == 'central', 'cost_usd'].iloc[0]):.2f}** labour per {cfg['costs']['parcels']} parcels.", "",
        "## Pickup scenarios (walking time + doorstep fallback for the rest)", "", _markdown_table(pickup), "",
        "Shop-side per-parcel compensation is excluded: the rate Vinted pays partner shops is not public.", "",
    ]
    (out / "costs.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    config.note(f"costs: doorstep central ${float(doorstep.loc[doorstep['scenario'] == 'central', 'cost_usd'].iloc[0]):.0f}/100 parcels; "
                f"vinted_go walking central ${float(pickup.loc[pickup['network'] == 'vinted_go', 'total_cost_usd_central'].iloc[0]):.0f}")
