"""Checks that the synthetic city really contains the traps the engine tests rely on.

If these fail, the later engine tests would pass or fail for the wrong reason.
"""

import networkx as nx
import numpy as np

from wasl.synthetic import build_city, write_contract_files

REQUIRED_EDGE_ATTRS = {"length", "highway", "lts", "is_arterial", "is_stairs", "sidewalk_quality",
                       "is_crossing", "crossing_type", "crossing_width_m"}
REQUIRED_BLDG_COLS = {"bldg_id", "height_m", "height_var", "area_m2", "floors",
                      "est_commuters", "source_layer", "compound_id", "geometry"}


def _node_at(g, city, dx, dy):
    sx, sy = g.nodes[city.station_node]["x"], g.nodes[city.station_node]["y"]
    return next(n for n, d in g.nodes(data=True)
                if abs(d["x"] - sx - dx) < 1 and abs(d["y"] - sy - dy) < 1)


def _keep(g, pred):
    """Copy of g with only the edges where pred(edge_data) is true (nodes kept)."""
    out = nx.MultiDiGraph()
    out.add_nodes_from(g.nodes(data=True))
    out.add_edges_from((u, v, k, d) for u, v, k, d in g.edges(keys=True, data=True) if pred(d))
    return out


def test_contract_a_columns(city):
    for _, _, d in city.graph.edges(data=True):
        assert REQUIRED_EDGE_ATTRS <= d.keys()
    for _, d in city.graph.nodes(data=True):
        assert "is_gate" in d
    assert REQUIRED_BLDG_COLS <= set(city.buildings.columns)
    assert city.buildings.crs.to_epsg() == 32636


def test_grid_streets_share_nodes_at_intersections(city):
    g = city.graph
    corner = _node_at(g, city, 0, 200)        # x=0 vertical meets y=200 horizontal
    assert g.degree(corner) == 8              # 4 directions x 2 (both ways stored)


def test_arterial_is_a_wall_without_crossing_links(city):
    g = _keep(city.graph, lambda d: not d["is_crossing"])
    north = _node_at(g, city, 0, 80)          # 60 m from the station as the crow flies
    walk = nx.shortest_path_length(g, north, city.station_node, weight="length")
    assert walk > 1500                        # forced detour round the far U-turn


def test_jaywalk_link_at_the_station(city):
    jay = [u for u, v, d in city.graph.edges(data=True) if d["crossing_type"] == "jaywalk"]
    sx = city.graph.nodes[city.station_node]["x"]
    assert any(abs(city.graph.nodes[u]["x"] - sx) < 1 for u in jay)


def test_south_cluster_only_via_ramps_or_stairs(city):
    g = city.graph
    south = _node_at(g, city, 0, -300)
    smooth = _keep(g, lambda d: d["sidewalk_quality"] == "continuous")
    assert nx.has_path(g, city.station_node, south)
    assert not nx.has_path(smooth, city.station_node, south)


def test_walled_compound_has_one_gate_facing_away(city):
    g = city.graph
    gates = [n for n, d in g.nodes(data=True) if d["is_gate"]]
    assert len(gates) == 1 and g.nodes[gates[0]]["compound_id"] == "C-01"
    inside = city.buildings[city.buildings.compound_id == "C-01"]
    assert len(inside) == 4
    walls = inside.total_bounds                          # no street node inside the compound
    assert not any(walls[0] <= d["x"] <= walls[2] and walls[1] <= d["y"] <= walls[3]
                   for _, d in g.nodes(data=True))
    sx, sy = g.nodes[city.station_node]["x"], g.nodes[city.station_node]["y"]
    gx, gy = g.nodes[gates[0]]["x"], g.nodes[gates[0]]["y"]
    cx, cy = inside.geometry.union_all().centroid.coords[0]
    assert np.hypot(gx - sx, gy - sy) > np.hypot(cx - sx, cy - sy)   # gate on the far side


def test_safety_zones(city):
    z = city.safety_zones
    assert {"kind", "deduction", "reason", "verified", "evidence"} <= set(z.columns)
    verified_social = z[(z.kind == "social") & z.verified]
    assert (10 - verified_social.deduction).between(2, 4).any()      # danger
    assert (10 - verified_social.deduction).between(0, 1).any()      # grave danger
    assert ((z.kind == "dogs") & z.verified).any()
    assert (~z.verified).any()


def test_candidates_include_rejected_sites(city):
    cands = city.candidates["candidates"]
    assert any(not c["audit_pass"] for c in cands)
    assert {c["category"] for c in cands} == {"crossing", "shade", "sidewalk", "micromobility"}
    dock = next(c for c in cands if c["category"] == "micromobility")
    assert len(dock["coords_wgs84"]) >= 2      # dock pin + connector line


def test_contract_files_round_trip(tmp_path):
    write_contract_files(build_city(), tmp_path)
    for name in ("ground_graph.graphml", "buildings_3d.gpkg", "existing_overpasses.gpkg",
                 "safety_zones.gpkg", "audited_candidates.json"):
        assert (tmp_path / name).exists()
