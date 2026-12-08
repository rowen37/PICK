"""Download OpenStreetMap data and build the pedestrian network."""
from __future__ import annotations

import io
import json
import re
import time
from datetime import datetime, timezone
from xml.sax import SAXParseException, handler, make_parser
from xml.sax.saxutils import quoteattr

import geopandas as gpd
import networkx as nx
import osmnx as ox
import pandas as pd

from . import config

# The Overpass API was unavailable when this was written, so raw data comes from the main OSM
# API `map` call in tiles. The walkable-way test below reproduces OSMnx's built-in "walk"
# filter (osmnx._overpass._get_network_filter) on the raw tags instead of in the query.
EXCLUDED = {
    "highway": "abandoned|bus_guideway|construction|cycleway|motor|no|planned|platform|proposed|raceway|razed|rest_area|services",
    "access": "private",
    "foot": "no",
    "service": "private",
}
SEPARATE_SIDEWALK_KEYS = ("sidewalk", "sidewalk:both", "sidewalk:left", "sidewalk:right")
INDOOR_HIGHWAYS = {"corridor", "elevator", "escalator"}
EXTRA_WAY_TAGS = {"footway", "foot", "sidewalk", "crossing", "layer", "level", "indoor", "informal", "motor_vehicle"}


def is_walkable(tags: dict) -> bool:
    """True when a way passes OSMnx's "walk" filter."""
    if "highway" not in tags or tags.get("area") == "yes":
        return False
    for key, pattern in EXCLUDED.items():
        if key in tags and re.search(pattern, tags[key]):
            return False
    return not any(re.search("separate", tags[key]) for key in SEPARATE_SIDEWALK_KEYS if key in tags)


class OSMReader(handler.ContentHandler):
    """Collects nodes and ways from OSM XML; relations are skipped."""

    def __init__(self) -> None:
        self.nodes: dict[int, tuple[float, float, dict]] = {}
        self.ways: dict[int, tuple[list[int], dict]] = {}
        self.bounds: list[str] | None = None
        self._kind = None
        self._id = 0
        self._position = (0.0, 0.0)
        self._tags: dict = {}
        self._refs: list[int] = []

    def startElement(self, name, attrs):  # noqa: N802
        if name == "bounds":
            self.bounds = [attrs["minlon"], attrs["minlat"], attrs["maxlon"], attrs["maxlat"]]
        elif name == "node":
            self._kind, self._id = "node", int(attrs["id"])
            self._position = (float(attrs["lat"]), float(attrs["lon"]))
            self._tags = {}
        elif name == "way":
            self._kind, self._id = "way", int(attrs["id"])
            self._tags, self._refs = {}, []
        elif name == "relation":
            self._kind = None
        elif name == "tag":
            self._tags[attrs["k"]] = attrs["v"]
        elif name == "nd":
            self._refs.append(int(attrs["ref"]))

    def endElement(self, name):  # noqa: N802
        if name == "node":
            self.nodes[self._id] = (*self._position, self._tags)
        elif name == "way":
            self.ways[self._id] = (self._refs, self._tags)


def read_xml(content: bytes | str) -> OSMReader:
    """Parse OSM XML from bytes or a file path."""
    reader = OSMReader()
    parser = make_parser()
    parser.setContentHandler(reader)
    try:
        parser.parse(io.BytesIO(content) if isinstance(content, bytes) else content)
    except SAXParseException as exc:
        raise RuntimeError(f"could not parse OSM XML ({exc})") from None
    return reader


def write_xml(path, nodes: dict, ways: dict, generator: str) -> None:
    """Write nodes then ways as OSM XML, keeping tags only."""
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(f'<?xml version="1.0" encoding="UTF-8"?>\n<osm version="0.6" generator={quoteattr(generator)}>\n')
        for node_id, (lat, lon, tags) in nodes.items():
            opening = f'<node id="{node_id}" lat="{lat:.7f}" lon="{lon:.7f}"'
            if tags:
                handle.write(opening + ">\n" + _tag_xml(tags) + "</node>\n")
            else:
                handle.write(opening + " />\n")
        for way_id, (refs, tags) in ways.items():
            handle.write(f'<way id="{way_id}">\n' + "".join(f'<nd ref="{ref}" />\n' for ref in refs) + _tag_xml(tags) + "</way>\n")
        handle.write("</osm>\n")


def _tag_xml(tags: dict) -> str:
    return "".join(f"<tag k={quoteattr(key)} v={quoteattr(value)} />\n" for key, value in sorted(tags.items())) if tags else ""


def fetch_osm(cfg: dict, session, path, area: gpd.GeoDataFrame, force: bool = False) -> None:
    """Download every OSM element touching the bounding box of the network area, merged into one XML file."""
    meta_path = path.with_suffix(".json")
    if path.exists() and meta_path.exists() and not force:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        config.note(f"using cached OSM extract {path.name} (fetched {meta['fetched_at']})")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    west, south, east, north = area.to_crs(4326).total_bounds
    pad = cfg["osm"]["bbox_pad_deg"]
    bbox = (west - pad, south - pad, east + pad, north + pad)
    nodes: dict[int, tuple] = {}
    ways: dict[int, tuple] = {}
    tiles: list[dict] = []
    config.note(f"downloading OSM in {cfg['osm']['grid_cols']}x{cfg['osm']['grid_rows']} tiles")
    started = time.time()
    _fetch_tiles(cfg, session, bbox, 0, nodes, ways, tiles)
    config.note(f"downloaded {len(nodes):,} nodes and {len(ways):,} ways in {time.time() - started:.0f} s")
    write_xml(path, nodes, ways, "PICK OSM API tile merge")
    meta = {
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "api": cfg["osm"]["api_base"] + "/map",
        "bbox": list(bbox),
        "tiles": tiles,
        "nodes": len(nodes),
        "ways": len(ways),
        "attribution": "© OpenStreetMap contributors, ODbL 1.0",
    }
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")


def _fetch_tiles(cfg, session, bbox, depth: int, nodes: dict, ways: dict, tiles: list) -> None:
    """Fetch one tile, splitting it in four when the API reports the 50,000-element limit."""
    osm = cfg["osm"]
    west, south, east, north = bbox
    response = session.get(
        f"{osm['api_base']}/map",
        params={"bbox": f"{west:.7f},{south:.7f},{east:.7f},{north:.7f}"},
        timeout=240,
    )
    if response.status_code == 400 and "too many" in response.text.lower():
        if depth >= osm["max_split_depth"]:
            raise RuntimeError(f"tile {bbox} still exceeds the element limit at the maximum split depth")
        mid_lon, mid_lat = (west + east) / 2, (south + north) / 2
        quadrants = [
            (west, south, mid_lon, mid_lat),
            (mid_lon, south, east, mid_lat),
            (west, mid_lat, mid_lon, north),
            (mid_lon, mid_lat, east, north),
        ]
        for quadrant in quadrants:
            _fetch_tiles(cfg, session, quadrant, depth + 1, nodes, ways, tiles)
        return
    if response.status_code != 200:
        raise RuntimeError(f"OSM API returned HTTP {response.status_code} for tile {bbox}")
    tile = read_xml(response.content)
    nodes.update(tile.nodes)
    ways.update(tile.ways)
    tiles.append({"bbox": list(bbox), "depth": depth, "nodes": len(tile.nodes), "ways": len(tile.ways)})
    config.note(f"  tile {len(tiles) + 1} depth={depth}: {len(tile.nodes):,} nodes, {len(tile.ways):,} ways")
    time.sleep(osm["pause_seconds"])


def build_network(cfg: dict, session, force: bool = False) -> None:
    """Build the walkable street graph for the study-area buffer and save it in three forms."""
    processed = cfg["paths"]["processed"]
    area = gpd.read_file(processed / "study_area.gpkg", layer="network_area")
    raw = cfg["paths"]["raw"] / "osm" / "study_area_buffer.osm"
    fetch_osm(cfg, session, raw, area, force)

    config.note("reading the OSM extract and keeping walkable ways")
    full = read_xml(str(raw))
    walkable = {way_id: value for way_id, value in full.ways.items() if is_walkable(value[1])}
    needed = {ref for refs, _ in walkable.values() for ref in refs}
    missing = needed - set(full.nodes)
    if missing:
        config.note(f"warning: {len(missing)} way nodes are absent from the extract; those ways break")
    ways_xml = processed / "osm_ways_walk.osm"
    write_xml(ways_xml, {node_id: full.nodes[node_id] for node_id in needed & set(full.nodes)}, walkable, "PICK walk filter")

    ox.settings.useful_tags_way = sorted(set(ox.settings.useful_tags_way) | EXTRA_WAY_TAGS)
    ox.settings.useful_tags_node = sorted(set(ox.settings.useful_tags_node) | {"entrance", "crossing", "barrier", "access", "foot"})
    graph = ox.graph_from_xml(ways_xml, bidirectional=True, simplify=True, retain_all=True)
    graph = ox.projection.project_graph(graph, to_crs=cfg["crs"])
    graph = ox.truncate.truncate_graph_polygon(graph, area.geometry.union_all(), truncate_by_edge=True)
    config.note(f"graph after truncation: {len(graph):,} nodes, {graph.number_of_edges():,} directed edges")
    for _, _, _, data in graph.edges(keys=True, data=True):
        # simplified edges that span several OSM ways carry lists of values; keep one value per edge
        for attribute in ("highway", "footway"):
            if isinstance(data.get(attribute), list):
                data[attribute] = data[attribute][0]
        if isinstance(data.get("name"), list):
            data["name"] = "; ".join(str(value) for value in data["name"])

    if cfg["walk_network"].get("drop_indoor"):
        indoor = [
            (u, v, k)
            for u, v, k, data in graph.edges(keys=True, data=True)
            if data.get("highway") in INDOOR_HIGHWAYS or data.get("indoor") == "yes"
        ]
        graph.remove_edges_from(indoor)
        graph.remove_nodes_from(list(nx.isolates(graph)))
        config.note(f"dropped {len(indoor)} indoor edges (corridors, elevators)")

    components = sorted(nx.weakly_connected_components(graph), key=len, reverse=True)
    largest = components[0]
    dropped = graph.subgraph([node for component in components[1:] for node in component]).copy()
    graph = graph.subgraph(largest).copy()

    nodes_gdf, edges_gdf = ox.convert.graph_to_gdfs(graph)
    # keep one row per physical street: the graph stores both directions
    edges_gdf = _physical(edges_gdf)
    path = processed / "network_walk.gpkg"
    nodes_gdf.reset_index().to_file(path, layer="nodes", driver="GPKG", engine="pyogrio")
    edges_gdf.reset_index().to_file(path, layer="edges", driver="GPKG", engine="pyogrio")
    dropped_km = sum(data["length"] for _, _, _, data in dropped.edges(keys=True, data=True)) / 2000
    if len(dropped):
        _, dropped_edges = ox.convert.graph_to_gdfs(dropped)
        _physical(dropped_edges).reset_index().to_file(processed / "network_dropped.gpkg", layer="edges", driver="GPKG", engine="pyogrio")
    ox.save_graphml(graph, processed / "network_walk.graphml")

    def kind(frame):
        return frame["highway"].astype(str) + ":" + frame.get("footway", pd.Series(index=frame.index, dtype=object)).fillna("-").astype(str)

    summary = {
        "nodes": len(graph),
        "directed_edges": graph.number_of_edges(),
        "street_length_km": round(edges_gdf["length"].sum() / 1000, 2),
        "length_km_by_kind": {kind_: round(float(group["length"].sum()) / 1000, 2) for kind_, group in edges_gdf.groupby(kind(edges_gdf))},
        "components_before": len(components),
        "nodes_dropped": int(len(dropped)),
        "street_length_km_dropped": round(dropped_km, 2),
        "indoor_edges_dropped": len(indoor),
    }
    (processed / "network_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    config.note(f"network: {len(graph):,} nodes, {summary['street_length_km']} km of streets; "
                f"{len(components) - 1} disconnected pieces dropped ({summary['nodes_dropped']} nodes)")


def _physical(edges: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Keep one direction of each edge (u, v, k); a self-loop keeps key 0."""
    u, v, k = (edges.index.get_level_values(level) for level in range(3))
    return edges[((u < v) | ((u == v) & (k == 0)))]
