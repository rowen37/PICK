"""Study boundary, walking buffer, 2020 Census blocks, and block populations."""
from __future__ import annotations

import json
import time

import geopandas as gpd
import pandas as pd
import requests

from . import config

TIGERWEB = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/tigerWMS_Census2020/MapServer/10/query"
CENSUS_API = "https://api.census.gov/data/2020/dec/pl"
BLOCK_FIELDS = (
    "GEOID,STATE,COUNTY,TRACT,BLOCK,BLKGRP,NAME,MTFCC,FUNCSTAT,AREALAND,AREAWATER,"
    "INTPTLAT,INTPTLON,POP100,HU100"
)


def fetch_boundary(cfg: dict, session: requests.Session) -> gpd.GeoDataFrame:
    """Download the study-area polygon (OpenDataPhilly BID layer) in the project CRS."""
    area = cfg["study_area"]
    where = f"UPPER({area['match_field']}) = UPPER('{area['match_value']}')"
    response = session.get(area["source"], params={"outFields": "*", "where": where, "f": "geojson"}, timeout=120)
    response.raise_for_status()
    features = response.json()["features"]
    if len(features) != 1:
        raise RuntimeError(f"expected one boundary feature for {area['match_value']!r}, got {len(features)}")
    boundary = gpd.GeoDataFrame.from_features(features, crs=4326)
    return boundary[["organization", "geometry"]].to_crs(cfg["crs"])


def fetch_blocks(cfg: dict, session: requests.Session, bounds) -> gpd.GeoDataFrame:
    """2020 Census blocks (TIGERweb) intersecting a WGS84 bounding box."""
    census = cfg["census"]
    params = {
        "geometry": ",".join(f"{value:.6f}" for value in bounds),
        "geometryType": "esriGeometryEnvelope",
        "inSR": 4326,
        "spatialRel": "esriSpatialRelIntersects",
        "where": f"STATE='{census['state_fips']}' AND COUNTY='{census['county_fips']}'",
        "outFields": BLOCK_FIELDS,
        "returnGeometry": "true",
        "f": "geojson",
    }
    response = session.get(TIGERWEB, params=params, timeout=300)
    response.raise_for_status()
    payload = response.json()
    if payload.get("exceededTransferLimit"):
        raise RuntimeError("TIGERweb truncated the block response; query a smaller bounding box")
    blocks = gpd.GeoDataFrame.from_features(payload["features"], crs=4326)
    return blocks.drop_duplicates("GEOID").sort_values("GEOID").reset_index(drop=True)


def fetch_group_quarters(cfg: dict, session: requests.Session, geoids: list[str]) -> pd.DataFrame:
    """P5 group-quarters counts for the given blocks, one Census API call per tract.

    The API only accepts the key as a query parameter, so failures are re-raised without the
    request URL to keep the key out of logs and tracebacks.
    """
    census = cfg["census"]
    variables = list(census["variables"])
    key = config.require_env("CENSUS_API_KEY")
    frames = []
    # GEOID20 = state (2) + county (3) + tract (6) + block (4)
    for tract in sorted({geoid[5:11] for geoid in geoids}):
        params = {
            "get": ",".join(["NAME", *variables]),
            "for": "block:*",
            "in": f"state:{census['state_fips']} county:{census['county_fips']} tract:{tract}",
            "key": key,
        }
        try:
            response = session.get(CENSUS_API, params=params, timeout=120)
        except requests.RequestException as exc:
            raise RuntimeError(f"Census API request failed for tract {tract} ({type(exc).__name__})") from None
        if response.status_code != 200:
            raise RuntimeError(f"Census API returned HTTP {response.status_code} for tract {tract}")
        rows = response.json()
        frames.append(pd.DataFrame(rows[1:], columns=rows[0]))
        time.sleep(0.2)
    table = pd.concat(frames, ignore_index=True)
    table["GEOID"] = table["state"] + table["county"] + table["tract"] + table["block"]
    for variable in variables:
        table[variable] = pd.to_numeric(table[variable], errors="coerce").fillna(0).astype(int)
    return table[["GEOID", *variables]].rename(columns=census["variables"])


def build_study_area(cfg: dict, session: requests.Session) -> None:
    """Write boundary, network area, and block layers to study_area.gpkg."""
    crs = cfg["crs"]
    boundary = fetch_boundary(cfg, session)
    mask = boundary.geometry.union_all()
    network_area = gpd.GeoDataFrame(
        {"name": [cfg["study_area"]["name"]]},
        geometry=[mask.buffer(cfg["network_buffer_m"])],
        crs=crs,
    )

    config.note("downloading 2020 Census blocks for the buffer bounding box")
    blocks = fetch_blocks(cfg, session, network_area.to_crs(4326).total_bounds).to_crs(crs)
    land = blocks[(blocks["AREALAND"] > 0) | (blocks["POP100"] > 0)].copy()
    # a block belongs to the study area when its internal point falls inside the boundary
    internal = gpd.GeoSeries.from_xy(land["INTPTLON"], land["INTPTLAT"], crs=4326).to_crs(crs)
    land["in_buffer"] = land.geometry.intersects(network_area.geometry.iloc[0]).to_numpy()
    land["touches_boundary"] = land.geometry.intersects(mask).to_numpy()
    land["in_study"] = internal.within(mask).to_numpy()

    selected = land[land["in_study"]]
    config.note(f"fetching group-quarters counts for {selected['TRACT'].nunique()} tracts")
    counts = fetch_group_quarters(cfg, session, selected["GEOID"].tolist())
    land = land.merge(counts, on="GEOID", how="left")
    for column in cfg["census"]["variables"].values():
        land[column] = land[column].fillna(0).astype(int)

    mismatch = selected.merge(counts, on="GEOID")
    mismatch = mismatch[mismatch["POP100"] != mismatch["population_check"]]
    if len(mismatch):
        config.note(f"warning: {len(mismatch)} blocks have POP100 different from P1_001N")

    path = cfg["paths"]["processed"] / "study_area.gpkg"
    for frame, layer in ((boundary, "boundary"), (network_area, "network_area"), (land, "blocks")):
        frame.to_file(path, layer=layer, driver="GPKG", engine="pyogrio")

    population = int(land.loc[land["in_study"], "POP100"].sum())
    summary = {
        "boundary_area_km2": round(mask.area / 1e6, 3),
        "network_buffer_m": cfg["network_buffer_m"],
        "blocks_intersecting_boundary": int(land["touches_boundary"].sum()),
        "blocks_selected": int(land["in_study"].sum()),
        "blocks_touching_but_not_selected": int((land["touches_boundary"] & ~land["in_study"]).sum()),
        "population_selected": population,
        "group_quarters_selected": int(land.loc[land["in_study"], "group_quarters"].sum()),
        "student_housing_selected": int(land.loc[land["in_study"], "student_housing"].sum()),
        "population_in_touching_but_not_selected": int(land.loc[land["touches_boundary"] & ~land["in_study"], "POP100"].sum()),
        "pop100_vs_p1_mismatches": int(len(mismatch)),
    }
    (cfg["paths"]["processed"] / "study_area_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    config.note(f"study area: {summary}")
