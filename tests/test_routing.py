"""Routing-engine tests on a synthetic three-edge line network."""
import unittest

import networkx as nx
import numpy as np
import pandas as pd
from shapely.geometry import Point

from pick import routing


def line_graph() -> nx.MultiDiGraph:
    """Four nodes at x = 0, 10, 20, 30 joined by 10 m walkable edges, EPSG:26918."""
    graph = nx.MultiDiGraph(crs="EPSG:26918")
    for node, x in ((1, 0.0), (2, 10.0), (3, 20.0), (4, 30.0)):
        graph.add_node(node, x=x, y=0.0)
    for u, v in ((1, 2), (2, 3), (3, 4)):
        graph.add_edge(u, v, key=0, length=10.0, highway="footway")
        graph.add_edge(v, u, key=0, length=10.0, highway="footway")
    return graph


class SnapTests(unittest.TestCase):
    def setUp(self):
        self.graph = line_graph()

    def test_snap_measures_along_and_offset(self):
        frame = routing.snap(self.graph, [15.0], [1.0])
        self.assertEqual((2, 3, 0), (frame["u"][0], frame["v"][0], frame["key"][0]))
        self.assertAlmostEqual(5.0, frame["along"][0], places=6)
        self.assertAlmostEqual(1.0, frame["offset"][0], places=6)
        self.assertAlmostEqual(10.0, frame["length"][0], places=6)

    def test_snap_handles_reverse_storage(self):
        # a point on the first edge, projected against whichever direction nearest_edges returns
        frame = routing.snap(self.graph, [7.5], [0.0])
        self.assertEqual((1, 2, 0), (frame["u"][0], frame["v"][0], frame["key"][0]))
        self.assertAlmostEqual(7.5, frame["along"][0], places=6)

    def test_along_is_clamped_to_edge_length(self):
        # a point beyond the end of the network still reports along within the edge
        frame = routing.snap(self.graph, [31.0], [3.0])
        self.assertLessEqual(frame["along"][0], frame["length"][0])


class DistanceTests(unittest.TestCase):
    def setUp(self):
        self.graph = line_graph()
        self.site = routing.snap(self.graph, [18.0], [-2.0]).iloc[0]  # edge (2,3), along 8, offset 2
        self.demand = routing.snap(self.graph, [15.0, 30.0], [1.0, 3.0])  # edge (2,3) along 5 off 1; edge (3,4) along 10 off 3
        self.assertAlmostEqual(8.0, self.site["along"])
        self.assertAlmostEqual([5.0, 10.0], self.demand["along"].tolist())

    def test_same_edge_pair_meets_along_the_edge(self):
        distances = routing.site_distances(self.site, {}, self.demand.iloc[[0]])
        # 3 m along the edge plus both offsets: |8-5| + 2 + 1
        self.assertAlmostEqual(6.0, distances[0], places=6)

    def test_neighbouring_edge_uses_endpoints(self):
        distances = routing.site_distances(self.site, {3: 4.0, 4: 14.0, 2: 10.0}, self.demand.iloc[[1]])
        # via node 3: 4 + (10 along + 3 offset); via node 4: 14 + (0 + 3)
        self.assertAlmostEqual(17.0, distances[0], places=6)

    def test_solve_from_matches_hand_computed_distances(self):
        solutions = routing.solve_from(self.graph, pd.DataFrame([self.site]), ["s"], 800)
        distances = routing.site_distances(self.site, solutions[0], self.demand)
        self.assertAlmostEqual([6.0, 17.0], distances.tolist(), places=6)

    def test_reachable_streets_covers_everything_on_a_tiny_graph(self):
        solutions = routing.solve_from(self.graph, pd.DataFrame([self.site]), ["s"], 800)
        streets = routing.reachable_streets(self.graph, pd.DataFrame([self.site]), solutions, 800)
        # three physical 10 m edges, all fully within reach
        self.assertEqual({(1, 2), (2, 3), (3, 4)}, {(row["u"], row["v"]) for _, row in streets.iterrows()})
        self.assertAlmostEqual(30.0, streets["meters"].sum(), places=6)

    def test_reachable_streets_clips_at_a_cutoff(self):
        # the site sits on edge (2,3); a 12 m cutoff reaches into the two neighbouring edges
        solutions = routing.solve_from(self.graph, pd.DataFrame([self.site]), ["s"], 12)
        streets = routing.reachable_streets(self.graph, pd.DataFrame([self.site]), solutions, 12)
        meters = streets.set_index(["u", "v"])["meters"]
        self.assertAlmostEqual(2.0, meters.loc[(1, 2)], places=6)  # 12 - 10 via node 2
        self.assertAlmostEqual(10.0, meters.loc[(2, 3)], places=6)  # the site's own edge, fully
        self.assertAlmostEqual(8.0, meters.loc[(3, 4)], places=6)  # 12 - 4 via node 3


class RouteLineTests(unittest.TestCase):
    def setUp(self):
        self.graph = line_graph()
        self.site = routing.snap(self.graph, [18.0], [-2.0]).iloc[0]
        self.demand = routing.snap(self.graph, [15.0, 30.0], [1.0, 3.0])

    def test_same_edge_line_is_a_single_segment(self):
        line = routing.route_line(self.graph, self.site, self.demand.iloc[0])
        # only the on-edge part is drawn; the two door-to-street offsets are not network geometry
        self.assertAlmostEqual(3.0, line.length, places=6)

    def test_neighbouring_edge_line_spans_the_network(self):
        line = routing.route_line(self.graph, self.site, self.demand.iloc[1])
        # 2 m along the origin edge to node 3, then the full 10 m edge to node 4
        self.assertAlmostEqual(12.0, line.length, places=6)
        self.assertAlmostEqual(18.0, line.coords[0][0], places=6)
        self.assertAlmostEqual(30.0, line.coords[-1][0], places=6)

    def test_endpoints_survive_graph_mutation(self):
        routing.route_line(self.graph, self.site, self.demand.iloc[1])
        self.assertFalse(("virtual", "origin") in self.graph)
        self.assertFalse(("virtual", "dest") in self.graph)


if __name__ == "__main__":
    unittest.main()
