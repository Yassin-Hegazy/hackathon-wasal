"""Inclusive urban mobility intelligence for WASL.

Six human-centered geospatial capabilities built strictly on real GBA 3D
footprints, OSM network/POIs, and the WASL routing engine:

1. Objective CPTED Night Safety & Stray-Dog Vulnerability (`build_cpted_safety_zones`)
   Derives repeatable night isolation and vacant-frontage dog risk polygons
   directly from GlobalBuildingAtlas density + OSM active frontages (shops,
   pharmacies, cafes, lit ways) and vacant/construction parcels.
2. Safe Night Spine Candidates (`generate_night_spine_candidates`)
   Identifies the highest-flow dark/isolated walking corridors at 19:30 and
   designs low-cost Solar LED + SOS/CCTV Beacon + Active Kiosk Pad fixes (`L-xx`).
3. Wheelchair Barrier-Cut Finder & ADA Micro-Kits (`find_wheelchair_bottlenecks`)
   Runs graph-theoretic bottleneck analysis on the wheelchair subgraph to locate
   the exact choke-point segments trapping elderly & wheelchair residents, and
   generates targeted 90-160 m ADA Step-Free Curb-Cut Kits (`ADA-xx`).
4. Accessible Low-Floor EV Neighborhood Micro-Shuttle (`generate_ev_shuttle_candidates`)
   Builds hail-and-ride LTS 1-2 EV feeder loops (`EV-xx`) serving wheelchair,
   elderly, and evening-female commuters from far residential clusters (>900 m).
5. Midday Unbroken-Sun Thermal Safety Audit (`thermal_exposure_audit`)
   Measures continuous unbroken direct-sun exposure (>200 m at 13:30) along
   reachable walking routes to protect elderly & heat-vulnerable riders.
6. Fairness-Constrained Policy Frontiers (`compute_equity_frontiers`)
   Computes three live policy bundles per budget (`ridership`, `balanced`,
   `equity_first` / "No One Left Behind") plus Mobility Equity Ratios.
"""

from collections import defaultdict
import json
import math
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET

import geopandas as gpd
import networkx as nx
import numpy as np
from pyproj import Transformer
from scipy.spatial import cKDTree
import shapely
from shapely import STRtree
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from wasl.business import SHUTTLE_SERVICE_OPEX_EGP, site_cost
from wasl.demand import Assignment, evaluate
from wasl.graph import CRS, CostModel, Network
from wasl.optimizer import Optimizer, connector_routes
from wasl.params import Params

_TO_UTM = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
_TO_WGS = Transformer.from_crs(CRS, "EPSG:4326", always_xy=True)

ACTIVE_AMENITIES = {
    "pharmacy", "cafe", "restaurant", "fast_food", "bank", "clinic", "hospital",
    "fuel", "marketplace", "police", "community_centre", "place_of_worship",
}
VACANT_LANDUSE = {"construction", "brownfield", "greenfield", "farmland", "meadow"}


def _wgs(pt) -> list:
    lon, lat = _TO_WGS.transform(float(pt[0]), float(pt[1]))
    return [round(lon, 6), round(lat, 6)]


def _parse_osm_cpted_signals(osm_path: Path):
    """Extract active evening POI points and vacant/construction polygons from OSM."""
    active_pts = []
    vacant_polys = []
    lit_lines = []
    if osm_path is None or not Path(osm_path).exists():
        return active_pts, vacant_polys, lit_lines

    root = ET.parse(osm_path).getroot()
    nodes = {}
    for n in root.iter("node"):
        nid = n.get("id")
        lon, lat = float(n.get("lon")), float(n.get("lat"))
        x, y = _TO_UTM.transform(lon, lat)
        nodes[nid] = (x, y)
        tags = {t.get("k"): t.get("v") for t in n.findall("tag")}
        if tags.get("shop") or tags.get("amenity") in ACTIVE_AMENITIES:
            active_pts.append(Point(x, y))

    for w in root.iter("way"):
        refs = [nd.get("ref") for nd in w.findall("nd") if nd.get("ref") in nodes]
        if len(refs) < 2:
            continue
        tags = {t.get("k"): t.get("v") for t in w.findall("tag")}
        coords = [nodes[r] for r in refs]
        if tags.get("lit") == "yes":
            lit_lines.append(LineString(coords))
        if tags.get("shop") or tags.get("amenity") in ACTIVE_AMENITIES:
            active_pts.append(LineString(coords).centroid)
        is_vacant = (tags.get("landuse") in VACANT_LANDUSE
                     or tags.get("highway") == "construction"
                     or tags.get("building") == "construction")
        if is_vacant:
            if len(coords) >= 4 and refs[0] == refs[-1]:
                poly = Polygon(coords).buffer(0)
                if not poly.is_empty:
                    vacant_polys.append(poly)
            else:
                vacant_polys.append(LineString(coords).buffer(25.0))
    return active_pts, vacant_polys, lit_lines


# ---------------------------------------------------------------------------
# 1. Objective CPTED Night Safety & Stray-Dog Vulnerability GIS Layer
# ---------------------------------------------------------------------------

def build_cpted_safety_zones(net: Network, buildings: gpd.GeoDataFrame,
                             osm_path: Path = None) -> gpd.GeoDataFrame:
    """Compute repeatable CPTED night social-safety and stray-dog zones from GBA + OSM.

    Every non-crossing ground edge is audited for:
      * Eyes-on-the-street: GBA buildings within 30 m of the street centerline
      * Active night frontage: OSM shops, pharmacies, cafes, clinics within 60 m
      * Street lighting tag (`lit=yes`) or proximity to vacant/construction land

    Rules (transparent, deterministic, repeatable for all 150+ Cairo stations):
      * Severe isolation (dead frontage > 45 m, 0 buildings within 30 m, 0 active POIs
        within 60 m, unlit, or adjacent to vacant/construction land):
          - social deduction = 9 (score 1 -> grave_danger: women avoid at 19:30)
          - dogs deduction   = 6 (score 4 -> danger: open-lot stray-dog packs)
      * Moderate isolation (0 buildings on shorter link, or 1-2 buildings with 0 active
        POIs and unlit):
          - social deduction = 5 (score 5 -> risk/danger border)
          - dogs deduction   = 4 (score 6 -> risk)
    """
    b = buildings.to_crs(CRS)
    b_geoms = list(b.geometry.values)
    b_tree = STRtree(b_geoms) if b_geoms else None

    active_pts, vacant_polys, lit_lines = _parse_osm_cpted_signals(osm_path)
    poi_tree = STRtree(active_pts) if active_pts else None
    vac_tree = STRtree(vacant_polys) if vacant_polys else None
    lit_tree = STRtree(lit_lines) if lit_lines else None

    buckets = defaultdict(list)  # (kind, deduction, reason) -> [geoms]
    for e in range(net.n_edges):
        if net.is_crossing[e]:
            continue
        geom = net.geoms[e]
        L = float(net.length[e])
        if L < 8.0:
            continue

        b_cnt = len(b_tree.query(geom.buffer(45.0), predicate="intersects")) if b_tree else 0
        poi_cnt = len(poi_tree.query(geom.buffer(70.0), predicate="intersects")) if poi_tree else 0
        is_lit = (len(lit_tree.query(geom.buffer(12.0), predicate="intersects")) > 0) if lit_tree else False
        near_vac = (len(vac_tree.query(geom.buffer(35.0), predicate="intersects")) > 0) if vac_tree else False

        if poi_cnt >= 2 or is_lit:
            continue  # active or lit frontage

        buf = geom.buffer(10.0, cap_style="flat")
        if (b_cnt == 0 and L >= 65.0) or (near_vac and b_cnt == 0):
            buckets[("social", 9, "CPTED dead frontage / vacant parcel: 0 eyes-on-street within 45 m (unlit)")].append(buf)
            buckets[("dogs", 6, "Vacant / dead-frontage perimeter where stray-dog packs congregate after dark")].append(buf)
        elif b_cnt == 0 or (b_cnt <= 2 and poi_cnt == 0 and not net.is_arterial[e] and L >= 45.0):
            buckets[("social", 5, "CPTED low-density unlit residential stretch (<=2 buildings / 0 shops nearby)")].append(buf)
            buckets[("dogs", 4, "Quiet unlit residential edge with stray-dog risk after dark")].append(buf)

    rows = []
    zid = 0
    for (kind, ded, reason), geoms in sorted(buckets.items()):
        merged = unary_union(geoms)
        parts = list(merged.geoms) if merged.geom_type == "MultiPolygon" else [merged]
        for poly in parts:
            if poly.is_empty or poly.area < 120.0:
                continue
            zid += 1
            rows.append(dict(
                zone_id=f"CPTED-{kind[0].upper()}-{zid:03d}",
                kind=kind,
                deduction=int(ded),
                verified=False,                      # a desk estimate, not a field record
                source="CPTED_estimate",
                reason=reason,
                geometry=poly.simplify(2.0, preserve_topology=True),
            ))
    if not rows:
        return gpd.GeoDataFrame(
            columns=["zone_id", "kind", "deduction", "verified", "source", "reason", "geometry"],
            crs=CRS,
        )
    return gpd.GeoDataFrame(rows, crs=CRS)


def safety_zones_geojson(zones: gpd.GeoDataFrame) -> dict:
    """Export CPTED safety zones as compact WGS84 GeoJSON for the web map."""
    if zones is None or len(zones) == 0:
        return dict(type="FeatureCollection", features=[])
    z_wgs = zones.to_crs("EPSG:4326")
    feats = []
    for row in z_wgs.itertuples():
        geom = row.geometry.simplify(0.00003, preserve_topology=True)
        if geom.is_empty:
            continue
        feats.append(dict(
            type="Feature",
            geometry=shapely.geometry.mapping(geom),
            properties=dict(
                zone_id=str(row.zone_id),
                kind=str(row.kind),
                deduction=int(row.deduction),
                severity="grave" if int(row.deduction) >= 8 else ("danger" if int(row.deduction) >= 6 else "risk"),
                reason=str(row.reason),
            ),
        ))
    return dict(type="FeatureCollection", features=feats)


# ---------------------------------------------------------------------------
# 2. Safe Night Spine Candidates (L-xx)
# ---------------------------------------------------------------------------

def _edge_commuter_flow(net: Network, buildings: gpd.GeoDataFrame,
                        edge_mask: np.ndarray = None,
                        weight_fn=None) -> tuple:
    """Compute shortest-path commuter flow on each edge towards station entrances."""
    G = nx.Graph()
    for i in range(net.n_nodes):
        G.add_node(i)
    for e in range(net.n_edges):
        if edge_mask is not None and not edge_mask[e]:
            continue
        u, v = int(net.u[e]), int(net.v[e])
        w = float(weight_fn(e)) if weight_fn else float(net.length[e])
        if not G.has_edge(u, v) or w < G[u][v]["w"]:
            G.add_edge(u, v, w=max(w, 1e-3), edge=e)

    sources = [s for s in net.sources if s in G]
    dist, paths = nx.multi_source_dijkstra(G, sources, weight="w")

    b = buildings.to_crs(CRS)
    cen = b.geometry.centroid
    pts = np.column_stack([cen.x, cen.y])
    n_graph = net.n_graph_nodes if net.n_graph_nodes is not None else net.n_nodes
    _, near = cKDTree(net.xy[:n_graph]).query(pts)
    comm = b["est_commuters"].fillna(0).to_numpy(float)

    flow = np.zeros(net.n_edges, dtype=float)
    for node, c in zip(near, comm):
        if c <= 0:
            continue
        p = paths.get(int(node))
        if not p or len(p) < 2:
            continue
        for a, bb in zip(p, p[1:]):
            e = G[a][bb]["edge"]
            flow[e] += c
    return flow, dist, G


def _trace_chain_from_seed(net: Network, G: nx.Graph, flow: np.ndarray,
                           dist: dict, seed_e: int, eligible: np.ndarray,
                           used: set, target_m: float, min_m: float):
    """Grow a contiguous corridor outward from seed_e along eligible high-flow edges."""
    u0, v0 = int(net.u[seed_e]), int(net.v[seed_e])
    du, dv = dist.get(u0, 1e12), dist.get(v0, 1e12)
    near, far = (u0, v0) if du <= dv else (v0, u0)

    seq = [(near, far, seed_e)]
    length = float(net.length[seed_e])
    local_used = {seed_e}

    # Grow outward (away from station)
    prev, cur = near, far
    while length < target_m:
        nxt = []
        for m in G.neighbors(cur):
            if m == prev:
                continue
            e = G[cur][m]["edge"]
            if e in used or e in local_used or not eligible[e]:
                continue
            if dist.get(m, 0.0) >= dist.get(cur, 0.0) - 5.0:
                nxt.append((flow[e], m, e))
        if not nxt:
            break
        f_best, m_best, e_best = max(nxt)
        if f_best <= 0:
            break
        seq.append((cur, m_best, e_best))
        local_used.add(e_best)
        length += float(net.length[e_best])
        prev, cur = cur, m_best

    # Also grow inward toward station if shorter than target_m
    cur = near
    while length < target_m:
        nxt = []
        for m in G.neighbors(cur):
            e = G[cur][m]["edge"]
            if e in used or e in local_used or not eligible[e]:
                continue
            if dist.get(m, 1e12) < dist.get(cur, 1e12):
                nxt.append((flow[e], m, e))
        if not nxt:
            break
        _, m_best, e_best = max(nxt)
        seq.insert(0, (m_best, cur, e_best))
        local_used.add(e_best)
        length += float(net.length[e_best])
        cur = m_best

    if length < min_m:
        return None
    coords = []
    for a, b, e in seq:
        cs = list(net.geoms[e].coords)
        if np.hypot(cs[0][0] - net.xy[a][0], cs[0][1] - net.xy[a][1]) > \
                np.hypot(cs[-1][0] - net.xy[a][0], cs[-1][1] - net.xy[a][1]):
            cs = cs[::-1]
        coords += cs if not coords else cs[1:]
    return dict(edges=[e for _, _, e in seq], line=LineString(coords),
                length_m=length, peak_flow=float(max(flow[e] for _, _, e in seq)))


def generate_night_spine_candidates(net: Network, buildings: gpd.GeoDataFrame,
                                    max_candidates: int = 5) -> list:
    """Generate low-cost Safe Night Spine (`L-xx`) lighting + kiosk candidates on dark high-flow corridors."""
    # Weight streets by walking distance (ignoring night blocks so we see where women WANT to walk)
    mask = ~net.is_crossing
    flow, dist, G = _edge_commuter_flow(net, buildings, edge_mask=mask)

    # Eligible edges: dark/risky at night (social <= 7 or dogs <= 7), within ~1.2 km walking distance
    eligible = np.zeros(net.n_edges, dtype=bool)
    for e in range(net.n_edges):
        if net.is_crossing[e]:
            continue
        if (net.social[e] <= 7 or net.dogs[e] <= 7) and flow[e] > 0:
            u, v = int(net.u[e]), int(net.v[e])
            if min(dist.get(u, 1e9), dist.get(v, 1e9)) <= 1250.0:
                eligible[e] = True

    # Score edges by flow * severity (grave danger gets 2x priority)
    severity = np.where(net.social <= 1, 2.5, np.where(net.social <= 5, 1.5, 1.0))
    order = np.argsort(-(flow * severity * eligible))

    used = set()
    cands = []
    for e in order:
        if len(cands) >= max_candidates:
            break
        if not eligible[e] or e in used or flow[e] <= 0:
            continue
        chain = _trace_chain_from_seed(net, G, flow, dist, int(e), eligible, used,
                                       target_m=240.0, min_m=60.0)
        if chain is None:
            continue
        used.update(chain["edges"])
        L = chain["line"]
        mid = _wgs(L.interpolate(0.5, normalized=True).coords[0])
        sc = site_cost("lighting", length_m=chain["length_m"])
        idx = len(cands) + 1
        cands.append(dict(
            id=f"L-{idx:02d}",
            category="lighting",
            subtype="safe_night_spine",
            title=f"Safe Night Spine {idx}: {chain['length_m']:.0f} m solar LEDs + SOS beacon + kiosk pad",
            length_m=round(chain["length_m"]),
            walkers=int(round(chain["peak_flow"])),
            cost_egp=round(sc["total"], -3),
            bill=sc["items"],
            civil_spec=sc["spec"],
            lat=mid[1],
            lon=mid[0],
            coords_wgs84=[_wgs(pt) for pt in L.coords],
            target_funder="NUCA street lighting + licensed kiosk operator / nearby compound co-sponsorship",
            audit_pass=True,
            site_checked=False,
            audit_evidence=(
                f"Desk estimate, not yet checked on satellite or on site: {chain['length_m']:.0f} m corridor with "
                f"few buildings and no mapped shops (GBA + OSM), modelled ~{int(round(chain['peak_flow']))} commuters/day; "
                f"follows a public street."
            ),
        ))
    return cands


# ---------------------------------------------------------------------------
# 3. Wheelchair Barrier-Cut Bottleneck Finder & ADA Curb-Cut Micro-Kits
# ---------------------------------------------------------------------------

def find_wheelchair_bottlenecks(net: Network, buildings: gpd.GeoDataFrame,
                                params: Params = None, top_k: int = 5) -> dict:
    """Identify the exact choke-point street segments trapping elderly & wheelchair riders.

    Compares:
      * Today's wheelchair subgraph (where ramp gaps add time and stairs are cut)
      * Step-free potential subgraph (if `fragmented_ramps` were levelled to continuous)
    Traces trapped commuter demand along the shortest step-free paths into the station's
    reachable core and generates targeted 90-180 m ADA Step-Free Curb-Cut Kits (`ADA-xx`).
    """
    p = params or Params()
    # 1. Potential wheelchair network (all non-crossing non-stairs edges, plus signalized crossings)
    pot_mask = (~net.is_stairs) & ((~net.is_crossing) | (net.crossing_type == "signalized"))
    # Potential walking minutes at 13:30 if ramps are fixed (still accounting for heat & exposed arterial)
    w_heat = p.weight("wheelchair", "heat")
    w_sw = p.weight("wheelchair", "sidewalk")

    def pot_weight(e):
        phi = 0.0 if net.sidewalk[e] == "fragmented_ramps" else p.phi.get(str(net.sidewalk[e]), 0.5)
        pen = min(w_heat * (1.0 - float(net.sigma["13:30"][e])) + w_sw * phi, p.penalty_cap)
        wait = p.wait["signalized"] if net.crossing_type[e] == "signalized" else 0.0
        return float(net.length[e]) / p.speed_of("wheelchair") * (1.0 + pen) + wait

    # 2. Baseline wheelchair network
    cm = CostModel(net, p)
    base_route = cm.route_times("wheelchair", "13:30")
    base_reachable_nodes = set(np.flatnonzero(np.isfinite(base_route.time)).tolist())

    flow_pot, dist_pot, G_pot = _edge_commuter_flow(net, buildings, edge_mask=pot_mask, weight_fn=pot_weight)

    b = buildings.to_crs(CRS)
    cen = b.geometry.centroid
    pts = np.column_stack([cen.x, cen.y])
    n_graph = net.n_graph_nodes if net.n_graph_nodes is not None else net.n_nodes
    access_m, near = cKDTree(net.xy[:n_graph]).query(pts)
    comm = b["est_commuters"].fillna(0).to_numpy(float)
    whl_comm = comm * p.share["wheelchair"]

    base_T = access_m * p.detour_factor / p.speed_of("wheelchair") + base_route.time[near]
    pot_T = np.array([
        access_m[i] * p.detour_factor / p.speed_of("wheelchair") + dist_pot.get(int(near[i]), np.inf)
        for i in range(len(near))
    ])

    total_comm = float(comm.sum()) or 1.0
    baseline_pct = float(100.0 * (comm * (base_T <= p.access_minutes)).sum() / total_comm)
    potential_pct = float(100.0 * (comm * (pot_T <= p.access_minutes)).sum() / total_comm)
    trapped_mask = (pot_T <= p.access_minutes) & ~(base_T <= p.access_minutes)
    trapped_whl_commuters = float(whl_comm[trapped_mask].sum())

    # 3. Compute flow ONLY from trapped buildings (those within 15 min if ramps are fixed)
    #    so choke-point prioritization targets real unlockable wheelchair homes!
    sources = [s for s in net.sources if s in G_pot]
    _, paths_pot = nx.multi_source_dijkstra(G_pot, sources, weight="w")
    trapped_flow = np.zeros(net.n_edges, dtype=float)
    for i in np.flatnonzero(trapped_mask):
        path = paths_pot.get(int(near[i]))
        if not path or len(path) < 2:
            continue
        for a, bb in zip(path, path[1:]):
            e = G_pot[a][bb]["edge"]
            trapped_flow[e] += comm[i]

    # Rank ramp gaps on routes that could newly meet the access threshold.
    is_fragmented = (net.sidewalk == "fragmented_ramps") & ~net.is_stairs
    boundary_edges = []
    for e in range(net.n_edges):
        if not is_fragmented[e] or trapped_flow[e] <= 0:
            continue
        u, v = int(net.u[e]), int(net.v[e])
        if (u in base_reachable_nodes) or (v in base_reachable_nodes):
            boundary_edges.append(e)

    # Sort boundary edges by trapped commuter flow descending, then fall back to other ramp gaps by affected demand
    boundary_edges.sort(key=lambda e: -trapped_flow[e])
    other_fragmented = [int(e) for e in np.argsort(-trapped_flow)
                     if is_fragmented[e] and trapped_flow[e] > 0 and e not in boundary_edges]
    seed_order = boundary_edges + other_fragmented

    used = set()
    bottlenecks = []
    candidates = []
    for e in seed_order:
        if len(candidates) >= top_k:
            break
        if e in used or trapped_flow[e] <= 0:
            continue
        # Grow a focused 90-180 m ADA step-free chain outward from the reachable boundary
        chain = _trace_chain_from_seed(net, G_pot, trapped_flow, dist_pot, int(e), is_fragmented,
                                       used, target_m=175.0, min_m=20.0)
        if chain is None:
            continue
        used.update(chain["edges"])
        L = chain["line"]
        mid = _wgs(L.interpolate(0.5, normalized=True).coords[0])
        sc = site_cost("ada_curb_kit", length_m=chain["length_m"])
        idx = len(candidates) + 1
        cid = f"ADA-{idx:02d}"
        trapped_here = int(round(chain["peak_flow"] * p.share["wheelchair"]))
        total_here = int(round(chain["peak_flow"]))
        reason = (
            f"Boundary choke-point touching reachable station core; unblocks ~{trapped_here} "
            f"elderly/wheelchair commuters ({total_here} total residents) behind fragmented ramps."
            if e in boundary_edges else
            f"High-flow fragmented-ramp link trapping ~{trapped_here} elderly/wheelchair commuters."
        )
        bottlenecks.append(dict(
            id=cid,
            is_boundary=bool(e in boundary_edges),
            length_m=round(chain["length_m"], 1),
            trapped_wheelchair_commuters=trapped_here,
            trapped_total_commuters=total_here,
            fix_cost_egp=round(sc["total"], -3),
            lon=mid[0],
            lat=mid[1],
            coords_wgs84=[_wgs(pt) for pt in L.coords],
            reason=reason,
        ))
        candidates.append(dict(
            id=cid,
            category="sidewalk",
            subtype="ada_curb_kit",
            title=f"ADA Step-Free Choke-Point Kit {idx}: {chain['length_m']:.0f} m curb ramps + tactile + bollards",
            length_m=round(chain["length_m"]),
            walkers=total_here,
            trapped_wheelchair=trapped_here,
            cost_egp=round(sc["total"], -3),
            bill=sc["items"],
            civil_spec=sc["spec"],
            lat=mid[1],
            lon=mid[0],
            coords_wgs84=[_wgs(pt) for pt in L.coords],
            target_funder="NUCA universal-accessibility works + frontage ramp owners",
            audit_pass=True,
            site_checked=False,
            audit_evidence=(
                f"Desk estimate from the street graph, not yet checked on site: {chain['length_m']:.0f} m "
                f"choke-point where the model cuts off ~{trapped_here} wheelchair/elderly commuters; "
                f"assumed to fit inside the public sidewalk verge."
            ),
        ))

    return dict(
        summary=dict(
            baseline_wheelchair_15m_pct=round(baseline_pct, 2),
            potential_step_free_15m_pct=round(potential_pct, 2),
            trapped_wheelchair_commuters=int(round(trapped_whl_commuters)),
            n_blocked_edges=int((~cm.base("wheelchair", "13:30")[1]).sum()),
            n_fragmented_edges=int(is_fragmented.sum()),
            n_boundary_chokepoints=len(boundary_edges),
        ),
        bottlenecks=bottlenecks,
        candidates=candidates,
    )


# ---------------------------------------------------------------------------
# 4. Accessible Low-Floor EV Neighborhood Micro-Shuttle Loops (EV-xx)
# ---------------------------------------------------------------------------

def generate_ev_shuttle_candidates(net: Network, buildings: gpd.GeoDataFrame,
                                   audited_docks: list, max_candidates: int = 4) -> list:
    """Build Accessible EV Micro-Shuttle Feeder candidates (`EV-xx`) for far neighborhoods.

    Uses the top satellite-audited far residential clusters (`M-xx`), adding up to 14 stops on a
    hail-and-ride loop along quiet residential (LTS 1-2) streets inside each cluster so
    wheelchair users, elderly riders, and women at 19:30 can board step-free near home
    and ride the scheduled route to Narges station in a lit, air-conditioned low-floor EV pod.
    """
    # Build neighborhood-collector graph (LTS 1-3, non-crossing, non-stairs)
    Gq = nx.Graph()
    for e in range(net.n_edges):
        if (net.is_crossing[e] or net.is_stairs[e] or net.lts[e] > 3
                or (net.highway is not None and net.highway[e] in {"footway", "path", "pedestrian", "cycleway", "steps"})):
            continue
        u, v = int(net.u[e]), int(net.v[e])
        Gq.add_edge(u, v, w=float(net.length[e]))

    # Rank audited docks by far_commuters descending (top 4 distinct residential clusters)
    docks = [c for c in audited_docks if c.get("category") == "micromobility" and c.get("audit_pass")]
    docks.sort(key=lambda c: -(c.get("far_commuters") or 0))

    # Building commuter weights per node (to pick the busiest hail-and-ride loop stops!)
    b = buildings.to_crs(CRS)
    cen = b.geometry.centroid
    pts = np.column_stack([cen.x, cen.y])
    n_graph = net.n_graph_nodes if net.n_graph_nodes is not None else net.n_nodes
    _, near = cKDTree(net.xy[:n_graph]).query(pts)
    node_comm = defaultdict(float)
    for nd, cm_val in zip(near, b["est_commuters"].fillna(0).to_numpy(float)):
        node_comm[int(nd)] += float(cm_val)

    cands = []
    chosen_xy = []
    for d in docks:
        if len(cands) >= max_candidates:
            break
        dx, dy = _TO_UTM.transform(d["lon"], d["lat"])
        if any(math.hypot(dx - ox, dy - oy) < 420.0 for ox, oy in chosen_xy):
            continue
        # Snap center node on quiet graph
        dist_n, center_node = net.node_tree.query((dx, dy))
        center_node = int(center_node)
        if center_node not in Gq:
            # find nearest node in Gq
            q_nodes = list(Gq.nodes)
            if not q_nodes:
                continue
            center_node = min(q_nodes, key=lambda nd: math.hypot(net.xy[nd][0] - dx, net.xy[nd][1] - dy))

        # Collect neighborhood collector nodes within 450 m street distance of the hub (the EV hail-and-ride loop)
        local_dists = nx.single_source_dijkstra_path_length(Gq, center_node, cutoff=450.0, weight="w")
        # Pick up to 14 highest-commuter hail-and-ride stops (spaced >= 65 m apart)
        ranked = sorted(local_dists.keys(), key=lambda nd: (-node_comm.get(nd, 0.0), local_dists[nd]))
        hub_nodes = [center_node]
        for nd in ranked:
            if len(hub_nodes) >= 14:
                break
            if all(np.hypot(*(net.xy[nd] - net.xy[h])) >= 65.0 for h in hub_nodes):
                hub_nodes.append(nd)

        chosen_xy.append((dx, dy))
        hub_coords = [_wgs(net.xy[nd]) for nd in hub_nodes]
        length_m = float(d.get("length_m") or 1400.0)
        sc = site_cost("shuttle", length_m=length_m)
        idx = len(cands) + 1
        cands.append(dict(
            id=f"EV-{idx:02d}",
            category="shuttle",
            subtype="accessible_ev_feeder",
            title=f"Accessible EV Micro-Shuttle Loop {idx} ({len(hub_nodes)} stops, {length_m:.0f} m station leg)",
            length_m=round(length_m),
            n_stops=len(hub_nodes),
            far_commuters=d.get("far_commuters", 0),
            # the budget pays the bay AND the first year of service (vans + drivers): see business.py
            cost_egp=round(sc["total"] + SHUTTLE_SERVICE_OPEX_EGP, -3),
            first_year_service_egp=SHUTTLE_SERVICE_OPEX_EGP,
            bill=sc["items"],
            civil_spec=sc["spec"],
            lat=d["lat"],
            lon=d["lon"],
            coords_wgs84=d["coords_wgs84"],
            connector_wgs84=d.get("connector_wgs84") or d["coords_wgs84"],
            hub_coords_wgs84=hub_coords,
            target_funder="Compound HOAs / Developers (Rehab-Madinaty EV feeder model) + NUCA accessible boarding bay",
            audit_pass=True,
            site_checked=False,
            audit_evidence=(
                f"Bay at the satellite-checked dock site {d['id']}; the loop and its {len(hub_nodes)} hail-and-ride "
                f"stops are a desk estimate, not site-checked. Vans and drivers are an assumed running cost "
                f"(EGP 1.3 M a year), not in the capex."
            ),
        ))
    return cands


# ---------------------------------------------------------------------------
# 5. Midday Unbroken-Sun Thermal Safety Audit (13:30)
# ---------------------------------------------------------------------------

def thermal_exposure_audit(model: CostModel, assignment: Assignment,
                           active_fix_ids=(), sun_threshold: float = 0.25,
                           max_unbroken_m: float = 200.0) -> dict:
    """Measure continuous unbroken direct-sun exposure (>200 m at 13:30) along walking routes."""
    fixes = model.overrides(active_fix_ids) if active_fix_ids else None
    net = model.net
    n = net.n_nodes

    # Effective 13:30 shade per base edge (after any active shade fixes)
    sigma13 = net.sigma["13:30"].copy()
    if fixes is not None and fixes.shade.size:
        sigma13[fixes.shade] = np.maximum(sigma13[fixes.shade], model.p.shade_fix_sigma)

    out = {}
    comm = assignment.commuters
    for persona in ("choice", "wheelchair"):
        route = model.route_times(persona, "13:30", fixes)
        # Walk every node's path to station, tracking max contiguous unshaded meters on WALK layer
        max_sun_node = np.full(n, np.nan)
        for nd in range(n):
            if not np.isfinite(route.time[nd]):
                continue
            path = route.path(nd)
            cur_sun, worst_sun = 0.0, 0.0
            for a, b in zip(path, path[1:]):
                if a >= n or b >= n:
                    # Inside shaded EV shuttle or scooter ride layer: break continuous walk-sun streak
                    cur_sun = 0.0
                    continue
                e = route.edge_between(a, b)
                if e < 0:
                    cur_sun = 0.0
                    continue
                if e < net.n_edges:
                    s = float(sigma13[e])
                    L = float(net.length[e])
                else:
                    s = 0.0
                    geom, _ = model.link(fixes, e)
                    L = float(geom.length)
                if s < sun_threshold:
                    cur_sun += L
                    if cur_sun > worst_sun:
                        worst_sun = cur_sun
                else:
                    cur_sun = 0.0
            max_sun_node[nd] = worst_sun

        # Map to buildings via their chosen exit node
        exits_node = assignment.exit_node[:, 0]
        ok = (exits_node >= 0) & np.isfinite(route.time[np.maximum(exits_node, 0)])
        b_sun = np.where(ok, max_sun_node[np.maximum(exits_node, 0)], np.nan)
        # Filter to buildings actually within 20 min perceived time (likely walkers)
        walkable = ok & (route.time[np.maximum(exits_node, 0)] <= 20.0)
        w_comm = comm[walkable]
        if w_comm.sum() > 0:
            over_pct = float(100.0 * (w_comm * (b_sun[walkable] > max_unbroken_m)).sum() / w_comm.sum())
            mean_m = float((w_comm * b_sun[walkable]).sum() / w_comm.sum())
        else:
            over_pct, mean_m = 0.0, 0.0
        out[persona] = dict(
            pct_exposed_over_200m=round(over_pct, 1),
            mean_max_unbroken_sun_m=round(mean_m, 1),
            reachable_commuters_20m=int(round(w_comm.sum())),
        )
    return out


# ---------------------------------------------------------------------------
# 6. Fairness-Constrained Policy Frontiers & Mobility Equity Ratios
# ---------------------------------------------------------------------------

def _equity_ratios(access_15m: dict) -> dict:
    std08 = max(float(access_15m.get("std_08", 0.0)), 1e-6)
    fem19 = float(access_15m.get("fem_19", 0.0))
    whl13 = float(access_15m.get("whl_13", 0.0))
    return dict(
        women_to_morning_ratio=round(fem19 / std08, 3),
        wheelchair_to_morning_ratio=round(whl13 / std08, 3),
    )


def _search_policy(opt: Optimizer, budget: float, gamma: tuple, start: frozenset,
                   equity_floor_riders: float = 0.0, pure_equity: bool = False) -> frozenset:
    """Greedy + 1-swap local search for a policy (gamma + optional absolute ε-constraint equity floor)."""
    def eq_of(ids) -> float:
        s = opt.score(ids)
        return float(s.unlocked_by_persona["wheelchair"] + s.unlocked_by_persona["evening_female"])

    def val(ids) -> float:
        return eq_of(ids) if pure_equity else opt.J(ids, gamma)

    def rank_key(ids):
        ids = frozenset(ids)
        eq = eq_of(ids)
        meets_floor = (equity_floor_riders <= 0.0) or (eq >= equity_floor_riders - 1e-6)
        # If below floor, prioritize getting closer to floor; once meeting floor, maximize J
        return (0 if meets_floor else 1,
                -round(val(ids) if meets_floor else eq, 9),
                opt.bundle_cost(ids), len(ids), opt.sorted(ids))

    # Build strong starting point: greedy by marginal objective / cost
    greedy = []
    pool = list(opt.audited)
    while True:
        cur_v = val(greedy)
        best_c, best_ratio = None, 0.0
        for c in pool:
            if c in greedy:
                continue
            cand = greedy + [c]
            if not opt.fits(cand, budget):
                continue
            gain = val(cand) - cur_v
            if gain > 1e-6:
                ratio = gain / opt.cost[c]
                if ratio > best_ratio:
                    best_ratio, best_c = ratio, c
        if best_c is None:
            break
        greedy.append(best_c)

    starts = [frozenset(start), frozenset(greedy)]
    valid_starts = [b for b in starts if opt.fits(b, budget)]
    current = min(valid_starts, key=rank_key) if valid_starts else frozenset()

    for _ in range(30):
        outside = [i for i in opt.audited if i not in current]
        moves = ([current | {i} for i in outside]
                 + [current - {i} for i in current]
                 + [(current - {o}) | {i} for o in current for i in outside])
        better = [m for m in moves if opt.fits(m, budget) and rank_key(m) < rank_key(current)]
        if not better:
            break
        current = min(better, key=rank_key)
    return current


def compute_equity_frontiers(opt: Optimizer, balanced_winners: dict) -> dict:
    """Compute 3 live policy modes (`ridership`, `balanced`, `equity_first`) across all budget tiers.

    `equity_first` uses textbook ε-constraint optimization:
      1. Find `eq_max(B)` = max achievable (wheelchair + evening_female) unlocked riders at budget B.
      2. Maximize total riders subject to `equity_unlocked >= 0.85 * eq_max(B)` ("No One Left Behind").
    """
    tiers = sorted(balanced_winners)
    eq_retention = 0.85
    modes = {
        "ridership": dict(label="Max Ridership", gamma=(0.0, 0.0),
                          desc="Maximizes total daily riders only (ignores equity & jaywalk weights)."),
        "balanced": dict(label="WASL Balanced", gamma=(opt.p.gamma_eq, opt.p.gamma_safe),
                         desc="Default WASL objective balancing ridership, inclusive equity, and safety."),
        "equity_first": dict(label="No One Left Behind", gamma=(1.0, 0.5),
                             desc=f"ε-constraint fairness mode: maximizes total riders while guaranteeing >= {int(eq_retention*100)}% of max possible disability & women's night access."),
    }

    out_tiers = {}
    prev_by_mode = {m: frozenset() for m in modes}
    prev_eq_max = frozenset()
    for t in tiers:
        # Compute maximum achievable inclusive riders at this budget for the ε-constraint
        eq_max_bundle = _search_policy(opt, t, (1.0, 0.0), prev_eq_max, pure_equity=True)
        prev_eq_max = eq_max_bundle
        eq_max_s = opt.score(eq_max_bundle)
        eq_max_val = float(eq_max_s.unlocked_by_persona["wheelchair"] + eq_max_s.unlocked_by_persona["evening_female"])
        eq_floor = eq_retention * eq_max_val

        row = {}
        for m, cfg in modes.items():
            if m == "balanced":
                pick = balanced_winners[t]
            elif m == "equity_first":
                # Seed from both previous equity_first and eq_max_bundle so floor is always reachable
                cand_a = _search_policy(opt, t, cfg["gamma"], eq_max_bundle, equity_floor_riders=eq_floor)
                cand_b = _search_policy(opt, t, cfg["gamma"], prev_by_mode[m], equity_floor_riders=eq_floor)
                pick = max((cand_a, cand_b), key=lambda b: (
                    (opt.score(b).unlocked_by_persona["wheelchair"] + opt.score(b).unlocked_by_persona["evening_female"]) >= eq_floor - 1e-6,
                    opt.J(b, cfg["gamma"]),
                ))
            else:
                pick = _search_policy(opt, t, cfg["gamma"], prev_by_mode[m])
            prev_by_mode[m] = pick
            s = opt.score(pick)
            eq_riders = s.unlocked_by_persona["wheelchair"] + s.unlocked_by_persona["evening_female"]
            row[m] = dict(
                selected=opt.sorted(pick),
                cost_egp=int(round(opt.bundle_cost(pick))),
                unlocked_riders=round(float(s.unlocked), 1),
                unlocked_by_persona={k: round(float(v), 1) for k, v in s.unlocked_by_persona.items()},
                equity_unlocked_riders=round(float(eq_riders), 1),
                equity_share_pct=round(float(100.0 * eq_riders / s.unlocked), 1) if s.unlocked > 0 else 0.0,
                access_15m_pct={k: round(float(v), 1) for k, v in s.access_15m_pct.items()},
                equity_ratios=_equity_ratios(s.access_15m_pct),
                connector_routes_geojson=[
                    dict(type="Feature",
                         geometry=dict(type="LineString",
                                       coordinates=[[round(x, 6), round(y, 6)] for x, y in f["geometry"]["coordinates"]]),
                         properties=dict(f["properties"], minutes=round(float(f["properties"]["minutes"]), 1)))
                    for f in connector_routes(opt.model, opt.sorted(pick))
                ],
            )
        r_rid = row["ridership"]["unlocked_riders"]
        r_eq = row["equity_first"]["unlocked_riders"]
        row["tradeoff_vs_ridership_pct"] = round(100.0 * (r_eq - r_rid) / r_rid, 1) if r_rid > 0 else 0.0
        row["eq_max_possible_riders"] = round(eq_max_val, 1)
        out_tiers[str(int(t))] = row

    return dict(
        modes={k: dict(label=v["label"], desc=v["desc"], gamma_eq=v["gamma"][0],
                       gamma_safe=v["gamma"][1], eq_retention_floor=eq_retention if k == "equity_first" else 0.0)
               for k, v in modes.items()},
        baseline_equity_ratios=_equity_ratios(opt.score(()).access_15m_pct),
        tiers=out_tiers,
    )


# ---------------------------------------------------------------------------
# 7. Participatory Commuter Grid & Automated ADA Dashcam Scanner Manifest
# ---------------------------------------------------------------------------

def export_commuter_grid(buildings: gpd.GeoDataFrame, cell_m: float = 120.0) -> list:
    """Compact anonymized 120 m spatial grid of commuters for live Citizen Barrier Pin impact."""
    b = buildings.to_crs(CRS)
    cen = b.geometry.centroid
    comm = b["est_commuters"].fillna(0).to_numpy(float)
    cells = defaultdict(lambda: [0.0, 0.0, 0.0, 0])  # sum_x, sum_y, sum_comm, count
    for x, y, c in zip(cen.x, cen.y, comm):
        if c <= 0:
            continue
        key = (int(math.floor(x / cell_m)), int(math.floor(y / cell_m)))
        acc = cells[key]
        acc[0] += float(x) * float(c)
        acc[1] += float(y) * float(c)
        acc[2] += float(c)
        acc[3] += 1
    out = []
    for sx, sy, sc, cnt in cells.values():
        lon, lat = _TO_WGS.transform(sx / sc, sy / sc)
        out.append([round(lat, 5), round(lon, 5), int(round(sc)), int(cnt)])
    return out


def build_ada_scan_manifest(colab_full_dir: Path, out_media_dir: Path) -> dict:
    """Package real Colab Depth Pro 2 / MoGe-2 / Depth Anything 3 scans as an street-scan gallery."""
    colab_full_dir = Path(colab_full_dir)
    out_media_dir = Path(out_media_dir)
    out_media_dir.mkdir(parents=True, exist_ok=True)

    calib = {}
    calib_path = colab_full_dir / "lane_calibration.json"
    if calib_path.exists():
        calib = json.loads(calib_path.read_text(encoding="utf-8"))

    f_dp2_w = calib.get("F_dp2", {}).get("width_calibrated_to_common_m", 17.9)
    b_dp2_w = calib.get("B_dp2", {}).get("width_calibrated_to_common_m", 19.4)
    f_moge_w = calib.get("F_moge", {}).get("width_calibrated_to_common_m", 19.5)

    frames = [
        dict(
            id="ADA-SCAN-01",
            src_file="H_sbs_12s.png",
            title="Internal Collector Street — Sidewalk 100% Blocked by Parked Cars",
            source="Public YouTube drive (Gawla / جولة) + Depth Pro 2 metric depth",
            ada_check="Minimum Clear Sidewalk Width >= 1.50 m (ISO 21542 / ADA)",
            measured="Seen on the video, not measured: parked cars cover the sidewalk and people walk in the road",
            status="ISSUE",
            fix_type="Anti-parking steel bollards (every 2 m) + levelled driveway ramps (ADA-xx / SW-xx)",
        ),
        dict(
            id="ADA-SCAN-02",
            src_file="B_sbs_16.6s.png",
            title="South 90th Arterial — Pedestrians Jaywalking 5 Unsignalised Lanes",
            source="Public YouTube drive (Explore with Sami) + Depth Pro 2 metric depth",
            ada_check="Step-Free Refuge Crossing Spacing & Signalised Gap",
            measured=f"Carriageway {b_dp2_w:.1f} m (Depth Pro 2, lane-line calibrated), about 5 lanes; no refuge island visible",
            status="ISSUE",
            fix_type="Signalised HAWK refuge crossing + 1:12 ADA curb ramps + tactile strip (X-06)",
        ),
        dict(
            id="ADA-SCAN-03",
            src_file="F_width_t12.5.png",
            title="Narges Station Approach — Multi-Model Metric Width & Curb Height Audit",
            source="Public YouTube drive (5roga) + Depth Pro 2 metric depth",
            ada_check="Crossing Width & Accessible Curb Transition (1:12 max slope)",
            measured=f"Carriageway: Depth Pro 2 {f_dp2_w:.1f} m (lane-line calibrated). MoGe-2 failed our cross-clip check. Kerbs and ramps not measured",
            status="ISSUE",
            fix_type="ADA Step-Free Curb-Cut Kit + audible pedestrian crossing beacon",
        ),
        dict(
            id="ADA-SCAN-04",
            src_file="B_width_t18.5.png",
            title="Station Frontage Shoulder — Parked Cars & Un-Ramped Median Kerb",
            source="Public YouTube drive (Explore with Sami) + Depth Pro 2 metric depth",
            ada_check="Obstacle-Free Station Boarding Approach & Kerb Ramp Continuity",
            measured=f"Carriageway {b_dp2_w:.1f} m; parked cars on the verge seen on the video; kerb height not measured",
            status="ISSUE",
            fix_type="Protected boarding bay + bollards + level sidewalk transition",
        ),
    ]

    copied = []
    for item in frames:
        src = colab_full_dir / item["src_file"]
        if src.exists():
            dst = out_media_dir / item["src_file"]
            shutil.copy2(src, dst)
            copied.append(dict(item, image=f"media/ada/{item['src_file']}"))

    return dict(
        method="Street scans from public dashcam videos: metric depth (Depth Pro 2, lane-line calibrated). Road widths are "
               "measured; sidewalks, kerbs and ramps are only seen on video and need a site visit",
        scalability="The same pipeline can run on dashcam footage of other stations",
        scans=copied,
    )
