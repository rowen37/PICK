#!/usr/bin/env python3
"""Build the compact, browser-ready dataset used by the PICK map explorer.

This deliberately depends only on packages already required by the repository
(NumPy and pandas). GeoPackage polygons are decoded directly so the frontend
can be rebuilt even when GeoPandas/GDAL Python bindings are unavailable.
"""
from __future__ import annotations

import json
import math
import sqlite3
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
RAW_OSM = ROOT / "data" / "raw" / "osm" / "study_area_buffer.osm"
LOCATE = ROOT / "outputs" / "locate"
DESTINATION = Path(__file__).resolve().parent / "data" / "map-data.json"
WINDOWS = ("any time", "wed_noon", "wed_evening", "sat_noon")
THRESHOLDS = (200, 400, 800)


def _wkb_geometry(blob: bytes):
    """Return polygon rings from a GeoPackage geometry blob."""
    flags = blob[3]
    envelope_code = (flags >> 1) & 0b111
    envelope_size = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[envelope_code]
    view = memoryview(blob)[8 + envelope_size :]

    def read(offset: int):
        endian = "<" if view[offset] == 1 else ">"
        kind = struct.unpack_from(endian + "I", view, offset + 1)[0] & 0xFF
        offset += 5
        if kind == 3:  # Polygon
            ring_count = struct.unpack_from(endian + "I", view, offset)[0]
            offset += 4
            rings = []
            for _ in range(ring_count):
                count = struct.unpack_from(endian + "I", view, offset)[0]
                offset += 4
                ring = []
                for _ in range(count):
                    x, y = struct.unpack_from(endian + "dd", view, offset)
                    offset += 16
                    ring.append((x, y))
                rings.append(ring)
            return [rings], offset
        if kind == 6:  # MultiPolygon
            count = struct.unpack_from(endian + "I", view, offset)[0]
            offset += 4
            polygons = []
            for _ in range(count):
                nested, offset = read(offset)
                polygons.extend(nested)
            return polygons, offset
        raise ValueError(f"Unsupported WKB geometry type {kind}")

    return read(0)[0]


def _perpendicular(point, start, end):
    if start == end:
        return math.dist(point, start)
    x, y = point
    x1, y1 = start
    x2, y2 = end
    area = abs((y2 - y1) * x - (x2 - x1) * y + x2 * y1 - y2 * x1)
    return area / math.hypot(y2 - y1, x2 - x1)


def _simplify(points, tolerance=1.5):
    if len(points) <= 4:
        return points
    maximum, index = 0.0, 0
    for i in range(1, len(points) - 1):
        distance = _perpendicular(points[i], points[0], points[-1])
        if distance > maximum:
            maximum, index = distance, i
    if maximum > tolerance:
        left = _simplify(points[: index + 1], tolerance)
        right = _simplify(points[index:], tolerance)
        return left[:-1] + right
    return [points[0], points[-1]]


def polygons():
    path = PROCESSED / "study_area.gpkg"
    with sqlite3.connect(path) as connection:
        boundary_blob = connection.execute("SELECT geom FROM boundary LIMIT 1").fetchone()[0]
        rows = connection.execute(
            "SELECT GEOID, POP100, group_quarters, geom FROM blocks WHERE in_study = 1 ORDER BY GEOID"
        ).fetchall()

    def tidy(polys):
        return [
            [[[round(x, 1), round(y, 1)] for x, y in _simplify(ring)] for ring in polygon]
            for polygon in polys
        ]

    boundary = tidy(_wkb_geometry(boundary_blob))
    blocks = [
        {
            "id": geoid,
            "population": int(population or 0),
            "groupQuarters": int(group_quarters or 0),
            "polygons": tidy(_wkb_geometry(blob)),
        }
        for geoid, population, group_quarters, blob in rows
    ]
    return boundary, blocks


def _wgs84_to_utm18(lon: float, lat: float):
    """Project WGS84 coordinates to EPSG:26918 without a GDAL dependency."""
    semi_major = 6378137.0
    flattening = 1 / 298.257223563
    scale = 0.9996
    eccentricity_sq = flattening * (2 - flattening)
    second_eccentricity_sq = eccentricity_sq / (1 - eccentricity_sq)
    latitude = math.radians(lat)
    longitude_delta = math.radians(lon + 75)
    sin_latitude = math.sin(latitude)
    cos_latitude = math.cos(latitude)
    tangent_sq = math.tan(latitude) ** 2
    curvature = second_eccentricity_sq * cos_latitude**2
    radius = semi_major / math.sqrt(1 - eccentricity_sq * sin_latitude**2)
    longitude_term = cos_latitude * longitude_delta
    meridian = semi_major * (
        (1 - eccentricity_sq / 4 - 3 * eccentricity_sq**2 / 64 - 5 * eccentricity_sq**3 / 256) * latitude
        - (3 * eccentricity_sq / 8 + 3 * eccentricity_sq**2 / 32 + 45 * eccentricity_sq**3 / 1024) * math.sin(2 * latitude)
        + (15 * eccentricity_sq**2 / 256 + 45 * eccentricity_sq**3 / 1024) * math.sin(4 * latitude)
        - 35 * eccentricity_sq**3 / 3072 * math.sin(6 * latitude)
    )
    x = 500000 + scale * radius * (
        longitude_term
        + (1 - tangent_sq + curvature) * longitude_term**3 / 6
        + (5 - 18 * tangent_sq + tangent_sq**2 + 72 * curvature - 58 * second_eccentricity_sq)
        * longitude_term**5
        / 120
    )
    y = scale * (
        meridian
        + radius
        * math.tan(latitude)
        * (
            longitude_term**2 / 2
            + (5 - tangent_sq + 9 * curvature + 4 * curvature**2) * longitude_term**4 / 24
            + (61 - 58 * tangent_sq + tangent_sq**2 + 600 * curvature - 330 * second_eccentricity_sq)
            * longitude_term**6
            / 720
        )
    )
    return x, y


def _inside_bounds(points, bounds):
    min_x, min_y, max_x, max_y = bounds
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return not (max(xs) < min_x or min(xs) > max_x or max(ys) < min_y or min(ys) > max_y)


def _tidy_line(points, tolerance):
    simplified = _simplify(points, tolerance)
    return [[round(x, 1), round(y, 1)] for x, y in simplified]


def _road_class(highway):
    major = {
        "motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link",
        "secondary", "secondary_link", "tertiary", "tertiary_link",
    }
    path = {"footway", "cycleway", "path", "pedestrian", "steps", "track", "corridor", "bridleway"}
    if highway in major:
        return "major"
    if highway in path:
        return "path"
    return "local"


def _landuse_class(tags):
    landuse = tags.get("landuse", "")
    leisure = tags.get("leisure", "")
    natural = tags.get("natural", "")
    amenity = tags.get("amenity", "")
    if natural in {"water", "wetland", "bay"} or tags.get("water"):
        return "water"
    if landuse == "residential":
        return "residential"
    if landuse in {"commercial", "retail"}:
        return "commercial"
    if landuse in {"industrial", "railway", "brownfield", "construction"}:
        return "industrial"
    if amenity in {"university", "college", "school", "kindergarten", "hospital", "clinic", "place_of_worship", "library"}:
        return "institutional"
    if landuse in {"education", "religious", "institutional"}:
        return "institutional"
    if amenity in {"parking", "bus_station"}:
        return "transport"
    if (
        landuse in {"grass", "recreation_ground", "allotments", "cemetery", "meadow", "farmland", "flowerbed", "forest"}
        or leisure in {"park", "garden", "pitch", "playground", "schoolyard", "sports_centre", "track", "dog_park", "stadium"}
        or natural in {"wood", "scrub", "grassland", "shrubbery", "sand"}
    ):
        return "openSpace"
    return None


def osm_basemap(bounds):
    """Extract complete selectable OSM context layers inside the analysis buffer."""
    nodes = {}
    roads = {"major": [], "local": [], "path": []}
    buildings = []
    landuse = {key: [] for key in ("openSpace", "residential", "commercial", "institutional", "industrial", "transport", "water")}

    for _, element in ET.iterparse(RAW_OSM, events=("end",)):
        if element.tag == "node":
            nodes[element.attrib["id"]] = _wgs84_to_utm18(float(element.attrib["lon"]), float(element.attrib["lat"]))
            element.clear()
            continue
        if element.tag != "way":
            continue

        tags = {tag.attrib.get("k"): tag.attrib.get("v") for tag in element.findall("tag")}
        references = [node.attrib.get("ref") for node in element.findall("nd")]
        points = [nodes[reference] for reference in references if reference in nodes]
        if len(points) < 2 or not _inside_bounds(points, bounds):
            element.clear()
            continue

        highway = tags.get("highway")
        if highway and highway not in {"construction", "proposed", "abandoned", "razed"}:
            road_type = _road_class(highway)
            roads[road_type].append(_tidy_line(points, 0.65 if road_type != "path" else 0.9))

        is_closed = len(references) > 3 and references[0] == references[-1]
        if is_closed and tags.get("building") not in {None, "no", "demolished"}:
            buildings.append(_tidy_line(points, 0.35))

        category = _landuse_class(tags) if is_closed else None
        if category:
            landuse[category].append(_tidy_line(points, 0.8))
        element.clear()

    return {"roads": roads, "buildings": buildings, "landuse": landuse}


def site_records(sites):
    fields = [
        "site_id", "source", "name", "shop_type", "address", "x", "y", "in_study",
        "active", "hours_status", "open_wed_noon", "open_wed_evening", "open_sat_noon",
    ]
    output = []
    for row in sites[fields].to_dict("records"):
        clean = {}
        for key, value in row.items():
            if pd.isna(value):
                value = None
            elif isinstance(value, (np.bool_, bool)):
                value = bool(value)
            elif isinstance(value, (np.floating, float)):
                value = round(float(value), 3)
            clean[key] = value
        clean["id"] = clean.pop("site_id")
        clean["inStudy"] = clean.pop("in_study")
        clean["shopType"] = clean.pop("shop_type")
        clean["hoursStatus"] = clean.pop("hours_status")
        clean["openWedNoon"] = clean.pop("open_wed_noon")
        clean["openWedEvening"] = clean.pop("open_wed_evening")
        clean["openSatNoon"] = clean.pop("open_sat_noon")
        output.append(clean)
    return output


def parse_ids(value):
    if pd.isna(value) or not str(value).strip():
        return []
    return str(value).split(";")


def scenario_data(blocks, sites, demand):
    index = json.loads((PROCESSED / "distances_index.json").read_text())
    with np.load(PROCESSED / "distances.npz") as data:
        matrix = data["matrix"]
    site_index = {site: i for i, site in enumerate(index["sites"])}
    demand_index = {point: i for i, point in enumerate(index["demand"])}
    site_lookup = sites.set_index("site_id")
    block_index = {block["id"]: i for i, block in enumerate(blocks)}
    curves = pd.read_csv(LOCATE / "coverage_curves.csv")

    demand_views = {}
    for model in ("block", "parcel"):
        frame = demand[demand["model"] == model].copy()
        frame = frame[frame["point_id"].isin(demand_index) & frame["geoid"].astype(str).isin(block_index)]
        demand_views[model] = {
            "columns": np.array([demand_index[value] for value in frame["point_id"]], dtype=int),
            "weights": frame["weight"].to_numpy(float),
            "blocks": np.array([block_index[str(value)] for value in frame["geoid"]], dtype=int),
        }

    active = sites[sites["active"].astype(bool)]
    observed = {
        "usps": active[active["source"] == "usps"]["site_id"].tolist(),
        "vinted_go": active[active["source"] == "vinted"]["site_id"].tolist(),
        "candidate_shops": active[active["source"] == "shop"]["site_id"].tolist(),
    }
    observed["usps_vinted"] = observed["usps"] + observed["vinted_go"]

    def model_sites(network, model, k, threshold, window):
        def rows_for(w):
            subset = curves[
                (curves["model"] == model)
                & (curves["siting"] == network)
                & (curves["k"] == k)
                & (curves["window"] == w)
            ]
            if network == "max_coverage":
                subset = subset[subset["threshold"] == threshold]
            else:
                subset = subset[subset["threshold"].isna()]
            return subset

        subset = rows_for(window)
        if not len(subset) and window != "any time":
            # no window-optimized row: fall back to the any-time siting (open_at filters it)
            subset = rows_for("any time")
        return parse_ids(subset.iloc[0]["sites"]) if len(subset) else []

    def open_at(site_ids, window):
        if window == "any time":
            return [site for site in site_ids if site in site_index]
        column = {"wed_noon": "open_wed_noon", "wed_evening": "open_wed_evening", "sat_noon": "open_sat_noon"}[window]
        result = []
        for site_id in site_ids:
            if site_id not in site_lookup.index or site_id not in site_index:
                continue
            value = site_lookup.at[site_id, column]
            if pd.isna(value) or bool(value):
                result.append(site_id)
        return result

    scenarios = {}
    block_count = len(blocks)

    def add(key, chosen, model, threshold):
        view = demand_views[model]
        rows = [site_index[site] for site in chosen if site in site_index]
        if rows:
            nearest = matrix[np.ix_(rows, view["columns"])].min(axis=0)
        else:
            nearest = np.full(len(view["columns"]), np.inf)
        covered = nearest <= threshold
        total = view["weights"].sum()
        covered_population = float(view["weights"][covered].sum())
        block_total = np.bincount(view["blocks"], weights=view["weights"], minlength=block_count)
        block_covered = np.bincount(
            view["blocks"], weights=view["weights"] * covered.astype(float), minlength=block_count
        )
        shares = np.divide(block_covered, block_total, out=np.zeros(block_count), where=block_total > 0)
        finite = nearest[np.isfinite(nearest)]
        scenarios[key] = {
            "sites": chosen,
            "siteCount": len(chosen),
            "coverage": round(covered_population / total, 5) if total else 0,
            "coveredPopulation": round(covered_population),
            "medianM": round(float(np.median(finite))) if len(finite) else None,
            "blocks": np.rint(shares * 100).astype(np.uint8).tolist(),
        }

    for network, base_sites in observed.items():
        for model in ("block", "parcel"):
            for window in WINDOWS:
                chosen = open_at(base_sites, window)
                for threshold in THRESHOLDS:
                    add(f"{network}|{model}|{window}|{threshold}|0", chosen, model, threshold)

    for network in ("kmeans_snapped", "p_median", "max_coverage"):
        for model in ("block", "parcel"):
            for k in range(1, 21):
                for threshold in THRESHOLDS:
                    for window in WINDOWS:
                        base_sites = model_sites(network, model, k, threshold, window)
                        chosen = open_at(base_sites, window)
                        add(f"{network}|{model}|{window}|{threshold}|{k}", chosen, model, threshold)
    return scenarios


def demand_sample(frame):
    parcel = frame[frame["model"] == "parcel"].sort_values("weight", ascending=False)
    if len(parcel) > 1800:
        parcel = pd.concat([parcel.head(600), parcel.iloc[600::5]]).head(1800)
    return [
        [round(float(row.x), 1), round(float(row.y), 1), round(float(row.weight), 2), str(row.geoid)]
        for row in parcel.itertuples()
    ]


def main():
    print("Reading spatial layers…")
    boundary, blocks = polygons()
    sites = pd.read_csv(PROCESSED / "sites.csv")
    demand = pd.read_csv(PROCESSED / "demand_points.csv", dtype={"geoid": str})
    print("Computing interactive scenarios…")
    scenarios = scenario_data(blocks, sites, demand)
    xs = [point[0] for polygon in boundary for ring in polygon for point in ring]
    ys = [point[1] for polygon in boundary for ring in polygon for point in ring]
    bounds = [min(xs) - 900, min(ys) - 900, max(xs) + 900, max(ys) + 900]
    print("Extracting complete OpenStreetMap context layers…")
    basemap = osm_basemap(bounds)
    payload = {
        "meta": {
            "title": "PICK · University City",
            "population": 53323,
            "blockCount": len(blocks),
            "demandPointCount": len(demand),
            "bounds": bounds,
            "generatedFrom": "PICK repository outputs",
        },
        "boundary": boundary,
        "blocks": blocks,
        "basemap": basemap,
        "sites": site_records(sites),
        "demand": demand_sample(demand),
        "scenarios": scenarios,
    }
    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    DESTINATION.write_text(json.dumps(payload, separators=(",", ":"), ensure_ascii=False))
    print(f"Built {DESTINATION.relative_to(ROOT)} ({DESTINATION.stat().st_size / 1_000_000:.1f} MB, {len(scenarios):,} scenarios)")


if __name__ == "__main__":
    main()
