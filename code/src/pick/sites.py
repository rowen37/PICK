"""Pickup sites: USPS counters (manual table), candidate shops (OSM), and Vinted Go points."""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone

import geopandas as gpd
import pandas as pd
from shapely.geometry import LineString, Point, Polygon

from . import config, hours, network

BROAD_AMENITY = {"restaurant", "fast_food", "cafe", "bar", "pub", "pharmacy", "post_office", "parcel_locker", "fuel", "marketplace"}
NAME_STOPWORDS = {"the", "and", "inc", "llc", "store", "shop", "center", "centre", "company", "services", "service", "philadelphia"}
STREET_WORDS = {"ave", "avenue", "st", "street", "rd", "road", "blvd", "dr", "drive", "ln", "lane", "ct", "court", "pl", "place",
                "way", "pike", "n", "s", "e", "w", "nw", "ne", "sw", "se", "north", "south", "east", "west", "upper", "lower"}
MATCH_RADIUS_M = 100
USPS_COLUMNS = ["site_id", "name", "address", "lon", "lat", "hold_for_pickup", "hours_source", "verified", "verified_on",
                "source_url", "notes"] + [f"{day}_{part}" for day in hours.DAYS for part in ("open", "close")]
# manual hours for candidate shops where OSM has none or a rule the parser defers; the day columns
# follow the USPS table, and `hours_source`/`source_url` record where each schedule was verified
SHOP_HOURS_COLUMNS = ["osm_key", "name", "address", "hours_source", "verified", "verified_on", "source_url", "notes"] + [
    f"{day}_{part}" for day in hours.DAYS for part in ("open", "close")]


def read_shop_hours(cfg: dict) -> dict[str, pd.Series]:
    """Manual candidate-shop schedules keyed by OSM element, from data/sites/shop_hours.csv."""
    path = cfg["paths"]["sites"] / "shop_hours.csv"
    if not path.exists():
        return {}
    table = pd.read_csv(path, dtype=str).fillna("")
    config.note(f"loaded manually verified hours for {len(table)} candidate shops from {path.name}")
    return {row["osm_key"]: row for _, row in table.iterrows()}


def shop_schedule(raw_hours: str, manual_row) -> tuple[dict | None, bool]:
    """Schedule for a candidate shop: OSM hours when they parse, the manual table otherwise.

    Returns (schedule, came_from_manual). An OSM `closed` stays closed — the manual table
    only fills shops whose hours cannot be read from OSM, it never overrides them.
    """
    schedule = hours.parse_opening_hours(raw_hours)
    from_manual = False
    if schedule is None and manual_row is not None:
        schedule = hours.from_day_columns(manual_row) or None
        from_manual = schedule is not None
    return schedule, from_manual


def read_layer(path, layer: str) -> gpd.GeoDataFrame:
    return gpd.read_file(path, layer=layer, engine="pyogrio")


def _classify(tags: dict, shop_types: set, amenity_types: set) -> tuple[str, str]:
    """Bucket an OSM element by its pickup relevance and record its shop type."""
    shop, amenity = tags.get("shop"), tags.get("amenity")
    if amenity == "post_office":
        return "post_office", "post_office"
    if amenity == "parcel_locker" or "parcel" in tags.get("vending", ""):
        return "locker", "parcel_locker"
    if shop in shop_types or amenity in amenity_types:
        return "candidate", shop or amenity
    if (shop and shop != "yes") or amenity in BROAD_AMENITY:
        return "commercial", shop or amenity
    return "", ""


def extract_pois(cfg: dict, full: network.OSMReader) -> gpd.GeoDataFrame:
    """Commercial OSM points with their routing location: a building entrance when one is mapped."""
    shop_types, amenity_types = set(cfg["candidate_shops"]["shop"]), set(cfg["candidate_shops"]["amenity"])
    records, entrances, building_polygons = [], [], []
    for node_id, (lat, lon, tags) in full.nodes.items():
        kind, shop_type = _classify(tags, shop_types, amenity_types)
        if kind:
            records.append(("node", node_id, lon, lat, kind, shop_type, tags))
        if "entrance" in tags:
            entrances.append((lon, lat, tags.get("entrance")))
    for way_id, (refs, tags) in full.ways.items():
        coords = [(full.nodes[ref][1], full.nodes[ref][0]) for ref in refs if ref in full.nodes]
        if len(coords) < 2:
            continue
        if "building" in tags and len(coords) >= 4 and coords[0] == coords[-1]:
            building_polygons.append(Polygon(coords))
        kind, shop_type = _classify(tags, shop_types, amenity_types)
        if kind:
            shape = Polygon(coords) if coords[0] == coords[-1] else LineString(coords)
            records.append(("way", way_id, shape.centroid.x, shape.centroid.y, kind, shop_type, tags))

    crs = cfg["crs"]
    pois = pd.DataFrame(records, columns=["osm_type", "osm_id", "lon", "lat", "kind", "shop_type", "tags"])
    pois = gpd.GeoDataFrame(pois, geometry=gpd.GeoSeries.from_xy(pois["lon"], pois["lat"], crs=4326).to_crs(crs), crs=crs)
    buildings = gpd.GeoSeries(building_polygons, crs=4326).to_crs(crs)
    doors = gpd.GeoDataFrame(
        {"entrance": [kind for _, _, kind in entrances]},
        geometry=gpd.GeoSeries.from_xy([lon for lon, _, _ in entrances], [lat for _, lat, _ in entrances], crs=4326).to_crs(crs),
        crs=crs,
    )
    walk_node_ids = set(read_layer(cfg["paths"]["processed"] / "network_walk.gpkg", layer="nodes")["osmid"])

    pois["location_source"] = "poi"
    route = gpd.GeoSeries(pois.geometry.copy(), crs=crs)
    for index, row in pois.iterrows():
        if row["osm_type"] == "node" and row["osm_id"] in walk_node_ids:
            pois.at[index, "location_source"] = "poi_on_network"
            continue
        containing = buildings.iloc[list(buildings.sindex.query(row.geometry, predicate="within"))]
        if not len(containing):
            continue
        footprint = containing.union_all()
        candidates = doors.iloc[list(doors.sindex.query(footprint, predicate="within"))]
        if not len(candidates):
            continue
        main = candidates[candidates["entrance"] == "main"]
        if len(main):
            candidates = main
        route[index] = candidates.geometry[candidates.distance(row.geometry).idxmin()]
        pois.at[index, "location_source"] = "entrance"
    route_wgs = route.to_crs(4326)
    pois["route_lon"], pois["route_lat"] = route_wgs.x, route_wgs.y

    for key in ("name", "brand", "addr:housenumber", "addr:street", "opening_hours", "access"):
        pois[key] = pois["tags"].map(lambda tags, key=key: tags.get(key, ""))
    return pois.drop(columns=["lon", "lat", "tags"])


def _flight_text(html: str) -> str:
    """Concatenate the server-rendered props that Next.js streams into the page."""
    decoder, marker = json.JSONDecoder(), "self.__next_f.push("
    parts, position = [], 0
    while (start := html.find(marker, position)) >= 0:
        try:
            chunk, position = decoder.raw_decode(html, start + len(marker))
        except ValueError:
            break
        if isinstance(chunk, list) and len(chunk) > 1 and isinstance(chunk[1], str):
            parts.append(chunk[1])
    return "".join(parts)


def _flight_value(text: str, key: str):
    """Decode the JSON value that follows `"key":` in the streamed props; None when absent."""
    start = text.find(f'"{key}":')
    if start < 0:
        return None
    try:
        value, _ = json.JSONDecoder().raw_decode(text, start + len(key) + 3)
    except ValueError:
        return None
    return value


def _flight_array(text: str, key: str) -> list | None:
    """Decode the array that follows `"key": [` in the streamed props.

    Searching for the opening bracket keeps this clear of translation strings such as
    `"points":"Points"`, which use the same key with a string value.
    """
    marker = f'"{key}":'
    start = text.find(marker)
    while start >= 0 and text[start + len(marker): start + len(marker) + 1] not in ("[", " "):
        start = text.find(marker, start + 1)
    while start >= 0:
        position = start + len(marker)
        while position < len(text) and text[position] == " ":
            position += 1
        if position < len(text) and text[position] == "[":
            try:
                return json.JSONDecoder().raw_decode(text, position)[0]
            except ValueError:
                return None
        start = text.find(marker, start + 1)
    return None


def _locator_page(cfg: dict, session, extra: dict) -> str:
    response = session.get(cfg["vinted_go"]["url"], params={**cfg["vinted_go"]["params"], **extra}, timeout=60)
    if response.status_code != 200:
        raise RuntimeError(f"Vinted Go locator returned HTTP {response.status_code}")
    time.sleep(cfg["vinted_go"]["pause_seconds"])
    return _flight_text(response.text)


def _locator_points(cfg: dict, session, bounds: dict, depth: int, points: dict) -> None:
    """Points inside a bounding box; the box is split in four when the locator reports it is too large."""
    text = _locator_page(cfg, session, {"bounds": json.dumps(bounds, separators=(",", ":"))})
    found, error = _flight_array(text, "points"), _flight_value(text, "pointsError")
    if found is None and error is None:
        # the page rendered without the point list: a block or a markup change, not an empty area
        raise RuntimeError("Vinted Go locator page did not contain the point list")
    if error and not found:
        if depth >= cfg["vinted_go"]["max_split_depth"]:
            raise RuntimeError(f"Vinted Go locator still rejects the area at depth {depth}: {bounds}")
        west, south, east, north = bounds["west"], bounds["south"], bounds["east"], bounds["north"]
        mid_lon, mid_lat = (west + east) / 2, (south + north) / 2
        for box in ((west, south, mid_lon, mid_lat), (mid_lon, south, east, mid_lat),
                    (west, mid_lat, mid_lon, north), (mid_lon, mid_lat, east, north)):
            _locator_points(cfg, session, dict(zip(("west", "south", "east", "north"), box)), depth + 1, points)
        return
    for point in found:
        points.setdefault(point["id"], point)


def _point_detail(text: str, point_id: int) -> dict:
    """The point object shown by the detail view, which carries the full weekly business hours."""
    hours_at = text.find('"business_hours":')
    id_at = text.rfind(f'"id":{point_id},', 0, hours_at) if hours_at >= 0 else -1
    object_at = text.rfind("{", 0, id_at + 1) if id_at >= 0 else -1
    if object_at < 0:
        return {}
    try:
        detail, _ = json.JSONDecoder().raw_decode(text, object_at)
    except ValueError:
        return {}
    keys = ("business_hours", "closure_periods", "operational_status", "point_type", "available_sizes", "capacity_state")
    return {key: detail.get(key) for key in keys}


def fetch_vinted(cfg: dict, session, area, force: bool = False) -> dict:
    """Vinted Go points inside the bounding box of a geometry, each with its weekly hours.

    With `vinted_go.snapshot` set, exactly that dated capture is used (and a missing file is
    an error), so re-runs cannot silently move the observed network to a newer fetch and
    desynchronize it from the precomputed distance matrix.
    """
    snapshot = cfg["vinted_go"].get("snapshot")
    stamp = snapshot or f"{datetime.now(timezone.utc):%Y-%m-%d}"
    path = cfg["paths"]["raw"] / "vinted_go" / f"points_{stamp}.json"
    if snapshot and not path.exists() and not force:
        raise RuntimeError(f"pinned Vinted Go snapshot {path} is missing; fetch it first or clear vinted_go.snapshot")
    if path.exists() and not force:
        payload = json.loads(path.read_text(encoding="utf-8"))
        config.note(f"using cached Vinted Go points fetched {payload['fetched_at']} ({len(payload['points'])} points)")
        return payload
    west, south, east, north = area.to_crs(4326).total_bounds if hasattr(area, "to_crs") else area
    points: dict = {}
    config.note("querying the Vinted Go locator")
    _locator_points(cfg, session, {"west": west, "south": south, "east": east, "north": north}, 0, points)
    details = {}
    for point_id in sorted(points):
        details[point_id] = _point_detail(_locator_page(cfg, session, {"selected_point": point_id}), point_id)
    payload = {
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": cfg["vinted_go"]["url"],
        "points": [points[key] for key in sorted(points)],
        "details": {str(key): value for key, value in details.items()},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    config.note(f"fetched {len(points)} Vinted Go points with weekly hours")
    return payload


def _tokens(text: str) -> set[str]:
    return {token for token in re.findall(r"[a-z0-9]+", str(text).lower()) if len(token) >= 3}


def _same_name(a: str, b: str) -> bool:
    return any(token not in NAME_STOPWORDS for token in _tokens(a) & _tokens(b))


def _address_key(address: str) -> tuple[str, str]:
    """(street number, first street word) for an address like '3906B Chestnut Street'."""
    text = str(address).lower().strip()
    match = re.match(r"^(\d+)[a-z]?(?:\s+(.*))?$", text)
    if not match:
        return "", ""
    words = [word.strip(".,-") for word in (match.group(2) or "").split()]
    words = [word for word in words if word]
    street = next((word for word in words if word not in STREET_WORDS and len(word) > 1), "")
    return match.group(1), street


def _match_osm(point: dict, pois: gpd.GeoDataFrame) -> tuple[str, str]:
    """Find the OSM commercial point for a Vinted Go point: (osm_type/osm_id, how it matched)."""
    location = gpd.GeoSeries([Point(point["lng"], point["lat"])], crs=4326).to_crs(pois.crs).iloc[0]
    nearby = pois.iloc[list(pois.sindex.query(location.buffer(MATCH_RADIUS_M)))].copy()
    if not len(nearby):
        return "", ""
    nearby["distance"] = nearby.distance(location)
    nearby["osm_key"] = nearby["osm_type"] + "/" + nearby["osm_id"].astype(str)
    number, street = _address_key(point["address"])
    same_address = nearby.apply(
        lambda row: bool(number) and _address_key(f"{row['addr:housenumber']} {row['addr:street']}") == (number, street), axis=1
    )
    same_name = nearby["name"].map(lambda name: _same_name(name, point["name"]))
    for label, hits in (("name+address", nearby[same_name & same_address]), ("name", nearby[same_name]), ("address", nearby[same_address])):
        if len(hits):
            return hits.sort_values("distance").iloc[0]["osm_key"], label
    return "", ""


def _hhmm(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


def bootstrap_usps(cfg: dict, pois: gpd.GeoDataFrame) -> pd.DataFrame:
    """Create the manual USPS table from OSM post offices the first time; hours stay unverified."""
    rows = []
    for _, row in pois[pois["kind"] == "post_office"].sort_values("name").iterrows():
        schedule = hours.parse_opening_hours(row["opening_hours"]) or {}
        entry = {
            "site_id": f"usps:{row['osm_type']}/{row['osm_id']}", "name": row["name"],
            "address": f"{row['addr:housenumber']} {row['addr:street']}".strip(), "lon": row["route_lon"], "lat": row["route_lat"],
            "hold_for_pickup": "", "hours_source": "osm" if row["opening_hours"] else "", "verified": False, "verified_on": "",
            "source_url": "https://tools.usps.com/locations/home.htm",
            "notes": "bootstrapped from OSM; verify address, hold-for-pickup and hours on the USPS locator",
        }
        for day, name in enumerate(hours.DAYS):
            spans = schedule.get(day, [])
            entry[f"{name}_open"] = _hhmm(spans[0][0]) if spans else ""
            entry[f"{name}_close"] = _hhmm(spans[0][1]) if spans else ""
        rows.append(entry)
    table = pd.DataFrame(rows, columns=USPS_COLUMNS)
    table.to_csv(cfg["paths"]["sites"] / "usps.csv", index=False)
    config.note(f"wrote {len(table)} OSM post offices to data/sites/usps.csv for manual verification")
    return table


def build_sites(cfg: dict, session, force: bool = False) -> None:
    """Write the unified site table (USPS, Vinted Go, candidate shops, lockers) for the network area."""
    processed = cfg["paths"]["processed"]
    crs = cfg["crs"]
    study = read_layer(processed / "study_area.gpkg", layer="network_area")
    area, boundary = study.geometry.iloc[0], read_layer(processed / "study_area.gpkg", layer="boundary").geometry.union_all()
    pois = extract_pois(cfg, network.read_xml(str(cfg["paths"]["raw"] / "osm" / "study_area_buffer.osm")))
    pois = pois[pois.within(area)].reset_index(drop=True)
    config.note(f"{len(pois)} commercial OSM points in the network area: {pois['kind'].value_counts().to_dict()}")
    pois.drop(columns="geometry").to_csv(processed / "osm_pois.csv", index=False)
    pois["osm_key"] = pois["osm_type"] + "/" + pois["osm_id"].astype(str)

    rows = []
    vinted = fetch_vinted(cfg, session, study, force)
    for point in vinted["points"]:
        detail = vinted["details"].get(str(point["id"]), {})
        key, how = _match_osm(point, pois)
        matched = pois[pois["osm_key"] == key]
        use_entrance = len(matched) and matched["location_source"].iloc[0] == "entrance"
        status = (detail.get("operational_status") or {}).get("status") or "Normal"
        rows.append({
            "site_id": f"vinted:{point['id']}", "source": "vinted", "name": point["name"].strip(),
            "shop_type": matched["shop_type"].iloc[0] if len(matched) else "",
            "address": f"{point['address']}, {point['city']}, {point['postal_code']}",
            "lon": matched["route_lon"].iloc[0] if use_entrance else point["lng"],
            "lat": matched["route_lat"].iloc[0] if use_entrance else point["lat"],
            "location_source": "entrance" if use_entrance else "poi", "schedule": hours.from_business_hours(detail.get("business_hours", [])),
            "hours_source": "vinted", "hours_status": "verified", "active": bool(point.get("active", True)) and status == "Normal",
            "brand": "", "osm_key": key, "match_quality": how, "point_type": point.get("point_type", ""),
        })

    usps_path = cfg["paths"]["sites"] / "usps.csv"
    usps = pd.read_csv(usps_path, dtype=str).fillna("") if usps_path.exists() else bootstrap_usps(cfg, pois)
    for _, row in usps.iterrows():
        schedule = hours.from_day_columns(row)
        verified = str(row["verified"]).lower() == "true"
        rows.append({
            "site_id": row["site_id"], "source": "usps", "name": row["name"], "shop_type": "post_office", "address": row["address"],
            "lon": float(row["lon"]), "lat": float(row["lat"]), "location_source": "manual", "schedule": schedule or None,
            "hours_source": row["hours_source"] or ("manual" if schedule else "none"),
            "hours_status": ("verified" if verified else "unverified") if schedule else "missing",
            "active": True, "brand": "USPS", "osm_key": row["site_id"].removeprefix("usps:"), "match_quality": "manual table",
            "point_type": "post_office",
        })

    sources = {"candidate": "shop", "locker": "locker"}
    manual = read_shop_hours(cfg)
    filled = 0
    for _, row in pois[pois["kind"].isin(sources)].iterrows():
        raw_hours = row["opening_hours"]
        schedule, from_manual = shop_schedule(raw_hours, manual.get(row["osm_key"]))
        closed = schedule == {} or raw_hours.strip().lower() in {"closed", "off"} or "disused" in row["shop_type"]
        if from_manual:
            filled += 1
            override = manual[row["osm_key"]]
            hours_source = override["hours_source"] or "manual"
            hours_status = "verified" if str(override["verified"]).lower() == "true" else "unverified"
        else:
            hours_source = "osm" if raw_hours else "none"
            hours_status = "missing" if not raw_hours else ("osm" if schedule is not None else "unparsed")
        rows.append({
            "site_id": f"{sources[row['kind']]}:{row['osm_key']}", "source": sources[row["kind"]], "name": row["name"],
            "shop_type": row["shop_type"], "address": f"{row['addr:housenumber']} {row['addr:street']}".strip(), "lon": row["route_lon"],
            "lat": row["route_lat"], "location_source": row["location_source"], "schedule": schedule, "hours_source": hours_source,
            "hours_status": hours_status,
            "active": not closed and row["access"] != "private", "brand": row["brand"], "osm_key": row["osm_key"],
            "match_quality": "", "point_type": "",
        })
    if manual:
        config.note(f"manual hours filled the gap for {filled} of {len(manual)} listed shops (OSM hours stay authoritative)")

    sites = pd.DataFrame(rows)
    geometry = gpd.GeoSeries.from_xy(sites["lon"], sites["lat"], crs=4326).to_crs(crs)
    sites["x"], sites["y"] = geometry.x, geometry.y
    sites["in_study"] = geometry.within(boundary)
    sites["hours_json"] = sites["schedule"].map(hours.to_json)
    for window in cfg["time_windows"]:
        sites[f"open_{window['id']}"] = [hours.is_open(schedule, window["weekday"], window["minute"]) for schedule in sites["schedule"]]
    sites = sites.drop(columns="schedule").sort_values(["source", "name"]).reset_index(drop=True)
    sites.to_csv(processed / "sites.csv", index=False)
    gpd.GeoDataFrame(sites, geometry=geometry).to_file(processed / "sites.gpkg", layer="sites", driver="GPKG", engine="pyogrio")
    summary = sites.groupby("source").agg(sites=("site_id", "count"), in_study=("in_study", "sum"), active=("active", "sum"))
    config.note(f"sites by source:\n{summary.to_string()}")
    config.note(f"hours status: {sites['hours_status'].value_counts().to_dict()}")
