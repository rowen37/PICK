"""Routing: attach points to the walk network and solve walking distances from sites to demand.

A point joins the network at its nearest walkable edge, somewhere along that edge rather than at
a node. Distances are exact along-edge walks: a site and a demand point on the same edge meet
directly, and every other path leaves the edge through one of its two endpoints.
"""
from __future__ import annotations

import json

import geopandas as gpd
import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd
from shapely.geometry import LineString, Point
from shapely.ops import substring

from . import config

INF = float("inf")


def load_graph(cfg: dict) -> nx.MultiDiGraph:
    graph = ox.io.load_graphml(cfg["paths"]["processed"] / "network_walk.graphml")
    # GraphML node ids come back as numpy integers; an np.int64 compared against a tuple node
    # (used by the reference algorithm) makes numpy build an array and raise. Use plain ints.
    return nx.relabel_nodes(graph, {node: int(node) for node in graph})


def edge_line(graph: nx.MultiDiGraph, u, v, key) -> LineString:
    """Edge geometry oriented from u to v; straight edges carry no stored geometry."""
    data = graph.edges[u, v, key]
    if "geometry" not in data:
        return LineString([(graph.nodes[u]["x"], graph.nodes[u]["y"]), (graph.nodes[v]["x"], graph.nodes[v]["y"])])
    line = data["geometry"]
    start = (graph.nodes[u]["x"], graph.nodes[u]["y"])
    return LineString(line.coords[::-1]) if Point(start).distance(Point(line.coords[0])) > 0.5 else line


def snap(graph: nx.MultiDiGraph, xs, ys) -> pd.DataFrame:
    """Attach each point to its nearest walkable edge.

    `along` is the distance along the edge from its lower-numbered node and `offset` the
    straight-line gap from the point to the edge, which counts as the walk to reach the street.
    """
    xs, ys = np.asarray(xs, dtype=float), np.asarray(ys, dtype=float)
    uvk, offset = ox.distance.nearest_edges(graph, xs, ys, return_dist=True)
    rows = []
    for x, y, (u, v, key), off in zip(xs, ys, uvk, offset):
        data = graph.edges[u, v, key]
        line = edge_line(graph, u, v, key)
        along = line.project(Point(x, y))
        if u > v:  # the same physical edge is stored in both directions; measure from one fixed end
            along = line.length - along
        # the router charges the edge's length attribute (a geodesic measure), which can differ
        # from the projected geometry by millimetres; clamp so along never leaves the edge
        length = float(data["length"])
        along = min(max(float(along), 0.0), length)
        projected = line.interpolate(line.project(Point(x, y)))
        rows.append({"u": int(u), "v": int(v), "key": int(key), "along": along, "offset": off, "length": length,
                     "highway": data.get("highway", ""),
                     "snap_x": projected.x, "snap_y": projected.y})
    frame = pd.DataFrame(rows)
    frame["u"], frame["v"] = np.minimum(frame["u"], frame["v"]), np.maximum(frame["u"], frame["v"])
    return frame


def same_edge(a: pd.Series, b) -> np.ndarray | bool:
    """Whether each row of `b` (a DataFrame, or one row) stands on the same network edge as the point `a`."""
    if isinstance(b, pd.Series):
        return bool(a["u"] == b["u"] and a["v"] == b["v"] and a["key"] == b["key"])
    return (b["u"].to_numpy() == a["u"]) & (b["v"].to_numpy() == a["v"]) & (b["key"].to_numpy() == a["key"])


def _attach(graph: nx.MultiDiGraph, row, name) -> None:
    """Join a snapped location to both endpoints of its edge with two-way connector edges.

    Node ids are cast to plain ints: networkx stores whatever object it is given as the
    adjacency key, and numpy integers in a path break comparisons with tuple node names.
    """
    graph.add_node(name)
    for node, leg in ((int(row["u"]), row["along"] + row["offset"]), (int(row["v"]), (row["length"] - row["along"]) + row["offset"])):
        graph.add_edge(name, node, key=0, length=float(leg))
        graph.add_edge(node, name, key=0, length=float(leg))


def solve_from(graph: nx.MultiDiGraph, snapped: pd.DataFrame, labels, cutoff: float) -> list[dict]:
    """For each snapped point: network walking distances to every node within `cutoff` metres."""
    solutions = []
    for index, row in snapped.iterrows():
        name = ("virtual", labels[index])
        _attach(graph, row, name)
        distances = nx.single_source_dijkstra_path_length(graph, name, cutoff=cutoff, weight="length")
        graph.remove_node(name)
        solutions.append(distances)
    return solutions


def _reach(nodes: np.ndarray, distances: dict) -> np.ndarray:
    return np.array([distances.get(node, INF) for node in nodes], dtype=float)


def site_distances(site: pd.Series, distances: dict, demand: pd.DataFrame) -> np.ndarray:
    """Walking distance from one site (with its solved node distances) to every demand point."""
    along, offset = demand["along"].to_numpy(), demand["offset"].to_numpy()
    best = np.minimum(
        _reach(demand["u"].to_numpy(), distances) + along + offset,
        _reach(demand["v"].to_numpy(), distances) + (demand["length"].to_numpy() - along) + offset,
    )
    shared = same_edge(site, demand)
    if shared.any():  # both stand on the same edge: meet along the edge itself
        direct = np.abs(site["along"] - along[shared]) + site["offset"] + offset[shared]
        best[shared] = np.minimum(best[shared], direct)
    return best


def reachable_streets(graph: nx.MultiDiGraph, sites: pd.DataFrame, solutions: list[dict], cutoff: float) -> gpd.GeoDataFrame:
    """Street pieces within `cutoff` metres of any site, clipped where an edge is only partly reachable."""
    nearest: dict = {}
    for distances in solutions:
        for node, value in distances.items():
            if value < nearest.get(node, INF):
                nearest[node] = value
    spans: dict = {}
    for node, value in nearest.items():
        if node not in graph:  # the virtual site node is removed once its distances are solved
            continue
        for _, w, key, data in graph.edges(node, keys=True, data=True):
            u, v = min(node, w), max(node, w)
            length = data["length"]
            reach = min(length, cutoff - value)
            if reach <= 0:
                continue
            # measure the reachable part from the reached node's own endpoint of the edge
            interval = (0.0, reach) if node == u else (length - reach, length)
            spans.setdefault((u, v, key), []).append(interval)
    for _, site in sites.iterrows():
        reach = cutoff - site["offset"]
        spans.setdefault((site["u"], site["v"], site["key"]), []).append((site["along"] - reach, site["along"] + reach))

    rows = []
    for (u, v, key), intervals in spans.items():
        line, length = edge_line(graph, u, v, key), graph.edges[u, v, key]["length"]
        merged: list = []
        for start, end in sorted((max(0.0, a), min(length, b)) for a, b in intervals if b > 0 and a < length):
            if merged and start <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], end)
            else:
                merged.append([start, end])
        for start, end in merged:
            rows.append({"u": u, "v": v, "key": key, "meters": end - start, "geometry": substring(line, start, end)})
    return gpd.GeoDataFrame(rows, crs=graph.graph["crs"])


def route_line(graph: nx.MultiDiGraph, origin: pd.Series, dest: pd.Series) -> LineString:
    """Geometry of the shortest walk between two snapped points, including the legs to the street."""
    if same_edge(origin, dest):
        u, v = sorted((origin["u"], origin["v"]))
        line = edge_line(graph, u, v, origin["key"])
        return substring(line, min(origin["along"], dest["along"]), max(origin["along"], dest["along"]))
    origin_node, dest_node = ("virtual", "origin"), ("virtual", "dest")
    _attach(graph, origin, origin_node)
    _attach(graph, dest, dest_node)
    try:
        path = nx.shortest_path(graph, origin_node, dest_node, weight="length")
    finally:
        graph.remove_nodes_from([origin_node, dest_node])
    pieces = []
    for a, b in zip(path, path[1:]):
        point, other = (origin, b) if a == origin_node else (dest, a) if b == dest_node else (None, None)
        if point is None:
            best = min(graph[a][b], key=lambda key: graph.edges[a, b, key]["length"])
            pieces.append(edge_line(graph, a, b, best))
            continue
        leg = edge_line(graph, point["u"], point["v"], point["key"])
        # draw the half of the edge that the path enters or leaves through
        piece = substring(leg, point["along"], leg.length) if other == point["v"] else substring(leg, 0, point["along"])
        pieces.append(piece)
    coords = list(pieces[0].coords)
    for piece in pieces[1:]:
        coords.extend(piece.coords[1:] if piece.length > 0 else [])
    return LineString(coords)


def build_distances(cfg: dict) -> None:
    """Snap every site and demand point to the network and write the site-by-demand distance matrix."""
    processed = cfg["paths"]["processed"]
    cutoff = float(max(cfg["thresholds_m"]))
    graph = load_graph(cfg)
    sites = pd.read_csv(processed / "sites.csv")
    demand = pd.read_csv(processed / "demand_points.csv")
    if (processed / "ideal_points.csv").exists():
        ideal = pd.read_csv(processed / "ideal_points.csv")
        sites = pd.concat([sites, ideal.assign(source="kmeans", hours_status="n/a", active=True)], ignore_index=True)

    config.note(f"snapping {len(sites)} sites and {len(demand)} demand points")
    site_snap = snap(graph, sites["x"], sites["y"])
    demand_snap = snap(graph, demand["x"], demand["y"])
    pd.concat([sites[["site_id", "source", "name"]], site_snap], axis=1).to_csv(processed / "snapped_sites.csv", index=False)
    pd.concat([demand[["point_id", "model"]], demand_snap], axis=1).to_csv(processed / "snapped_demand.csv", index=False)

    config.note("solving walking distances from each site")
    site_solutions = solve_from(graph, site_snap, sites["site_id"], cutoff)
    matrix = np.vstack([site_distances(site_snap.iloc[i], solution, demand_snap) for i, solution in enumerate(site_solutions)])
    matrix[matrix > cutoff] = INF
    np.savez_compressed(processed / "distances.npz", matrix=matrix)
    (processed / "distances_index.json").write_text(json.dumps({"sites": sites["site_id"].tolist(), "demand": demand["point_id"].tolist(), "cutoff_m": cutoff}), encoding="utf-8")
    long = pd.DataFrame({"site_id": np.repeat(sites["site_id"].to_numpy(), len(demand)), "point_id": np.tile(demand["point_id"].to_numpy(), len(sites)), "meters": matrix.ravel()})
    long[np.isfinite(long["meters"])].to_csv(processed / "distances_long.csv.gz", index=False)

    finite = np.isfinite(matrix)
    summary = {
        "sites": len(sites), "demand_points": len(demand), "pairs_within_cutoff": int(finite.sum()),
        "sites_reaching_no_demand": int((~finite.any(axis=1)).sum()),
        "demand_reached_by_no_site": int((~finite.any(axis=0)).sum()),
        "demand_offset_m": demand_snap["offset"].quantile([0.5, 0.9, 0.99, 1.0]).round(1).to_dict(),
        "site_offset_m": site_snap["offset"].quantile([0.5, 0.9, 0.99, 1.0]).round(1).to_dict(),
    }
    (processed / "distances_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    config.note(f"distances: {summary}")
