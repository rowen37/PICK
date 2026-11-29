"""Demand points: Census block internal points, residential properties, and baseline weights.

Baseline allocation follows the study design: each block's population less its group-quarters
residents is spread over the block's residential properties in proportion to livable floor area;
group-quarters residents stay at the block point, and a block with no usable property falls back
to the block point as a whole.
"""
from __future__ import annotations

import json

import geopandas as gpd
import pandas as pd

from . import config

OPA = "https://phl.carto.com/api/v2/sql"
OPA_FIELDS = "parcel_number, location, house_number, street_name, zip_code, category_code, building_code, total_livable_area, unit, the_geom"


def fetch_parcels(cfg: dict, session, geometry) -> gpd.GeoDataFrame:
    """Philadelphia assessed properties intersecting a WGS84 geometry (OPA, via the city Carto API).

    The geometry is sent in the request body (POST) because the union of the study blocks is far
    larger than a GET query string allows.
    """
    shape = geometry if geometry.geom_type in ("Polygon", "MultiPolygon") else geometry.union_all()
    geojson = json.dumps(shape.__geo_interface__, separators=(",", ":"))
    where = (
        "from opa_properties_public "
        f"where ST_Intersects(the_geom, ST_SetSRID(ST_GeomFromGeoJSON('{geojson}'), 4326))"
    )
    response = session.post(OPA, data={"q": f"select {OPA_FIELDS} {where}", "format": "GeoJSON"}, timeout=240)
    response.raise_for_status()
    parcels = gpd.GeoDataFrame.from_features(response.json()["features"], crs=4326)
    count = session.post(OPA, data={"q": f"select count(*) {where}"}, timeout=120).json()["rows"][0]["count"]
    if len(parcels) != int(count):
        raise RuntimeError(f"OPA returned {len(parcels)} of {count} parcels; the Carto response was truncated")
    return parcels


def build_demand(cfg: dict, session) -> None:
    """Write demand points for both population models and their baseline weights."""
    processed = cfg["paths"]["processed"]
    crs = cfg["crs"]
    study = gpd.read_file(processed / "study_area.gpkg", layer="blocks", engine="pyogrio")
    blocks = study[study["in_study"]].copy()

    config.note("downloading assessed properties for the selected blocks")
    shape = gpd.GeoSeries([blocks.geometry.union_all()], crs=crs).to_crs(4326).iloc[0]
    parcels = fetch_parcels(cfg, session, shape).to_crs(crs)
    residential = set(cfg["demand"]["opa_residential_categories"])
    parcels = parcels[parcels["category_code"].astype(str).isin(residential)].copy()
    config.note(f"keeping {len(parcels)} assessed properties in OPA residential categories {sorted(residential)}")
    parcels["total_livable_area"] = pd.to_numeric(parcels["total_livable_area"], errors="coerce").fillna(0)
    # one point per building: condominium units are separate records that share a footprint
    buildings = parcels.dissolve(by="parcel_number", aggfunc={"location": "first", "total_livable_area": "sum", "unit": "size"})
    buildings = buildings[buildings["total_livable_area"] > 0]
    center = buildings.geometry.centroid
    inside = center.within(buildings.geometry)
    center = center.where(inside, buildings.geometry.representative_point())
    center = center.where(inside, buildings.geometry.representative_point()).reset_index(drop=True)
    properties = gpd.GeoDataFrame(
        {"parcel_number": buildings.index.to_numpy(), "location": buildings["location"].to_numpy(),
         "livable_area": buildings["total_livable_area"].to_numpy(), "units": buildings["unit"].to_numpy()},
        geometry=center, crs=crs,
    )
    properties = gpd.sjoin(properties, blocks[["GEOID", "geometry"]], how="inner", predicate="within").drop(columns="index_right")
    config.note(f"{len(parcels)} residential records -> {len(buildings)} buildings -> {len(properties)} points inside selected blocks")

    population = blocks.set_index("GEOID")
    properties["block_livable_area"] = properties.groupby("GEOID")["livable_area"].transform("sum")
    with_area = properties["block_livable_area"] > 0
    share = properties["livable_area"] / properties["block_livable_area"].where(with_area)
    household = (population["POP100"] - population["group_quarters"])  # indexed by GEOID
    properties["weight"] = (share * properties["GEOID"].map(household)).fillna(0.0)
    properties = properties[with_area].copy()

    rows = []
    for geoid, block in population.iterrows():
        point = gpd.GeoSeries.from_xy([block["INTPTLON"]], [block["INTPTLAT"]], crs=4326).to_crs(crs).iloc[0]
        allocated = properties.loc[properties["GEOID"] == geoid, "weight"].sum()
        fallback = block["POP100"] - block["group_quarters"] - allocated
        rows.append({"model": "block", "point_id": f"blk:{geoid}", "geoid": geoid, "kind": "block_point", "weight": float(block["POP100"]),
                     "x": point.x, "y": point.y, "parcel_number": "", "livable_area": 0.0, "fallback": False})
        if block["group_quarters"] > 0 or fallback > 0:
            rows.append({"model": "parcel", "point_id": f"blk:{geoid}", "geoid": geoid, "kind": "block_point",
                         "weight": float(block["group_quarters"] + max(fallback, 0.0)), "x": point.x, "y": point.y,
                         "parcel_number": "", "livable_area": 0.0, "fallback": bool(fallback > 0)})
    for _, row in properties.iterrows():
        rows.append({"model": "parcel", "point_id": f"par:{row['parcel_number']}", "geoid": row["GEOID"], "kind": "parcel",
                     "weight": float(row["weight"]), "x": row.geometry.x, "y": row.geometry.y, "parcel_number": row["parcel_number"],
                     "livable_area": float(row["livable_area"]), "fallback": False})
    demand = pd.DataFrame(rows)
    demand.to_csv(processed / "demand_points.csv", index=False)
    gpd.GeoDataFrame(demand, geometry=gpd.GeoSeries.from_xy(demand["x"], demand["y"], crs=crs), crs=crs).to_file(
        processed / "demand_points.gpkg", layer="demand", driver="GPKG", engine="pyogrio")

    total = int(population["POP100"].sum())
    fallback_blocks = population[(population["POP100"] - population["group_quarters"]) > 0].index.difference(properties["GEOID"])
    summary = {
        "population": total,
        "weight_total_by_model": {model: round(float(group["weight"].sum()), 1) for model, group in demand.groupby("model")},
        "points_by_model": demand["model"].value_counts().to_dict(),
        "property_points": int(len(properties)),
        "group_quarters_at_block_points": int(population["group_quarters"].sum()),
        "blocks_falling_back_to_block_point": int(len(fallback_blocks)),
        "population_falling_back_to_block_point": int((population.loc[fallback_blocks, "POP100"] - population.loc[fallback_blocks, "group_quarters"]).sum()),
        "share_of_population_on_properties": round(float(properties["weight"].sum()) / total, 4),
    }
    (processed / "demand_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    config.note(f"demand: {summary}")
