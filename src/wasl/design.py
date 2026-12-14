"""Design a first-mile network instead of choosing from a fixed list of sites.

The audited candidates pair every scooter dock with its own protected lane to the station. Most of each lane runs
on streets that are already quiet. This module asks a different question: which FEW busy metres must be protected
so that quiet streets join up, and where should many small docks (and shuttle stops) go on that shared network?

It works in two steps:
  1. FastWorld precomputes the walk from every home to every possible stop, with the engine's own perceived
     minutes. Scoring a layout is then array arithmetic, so thousands of layouts can be searched.
  2. Every result is turned back into ordinary candidates (category "lane", "micromobility", "shuttle") and scored
     again by the full engine (demand.evaluate). Only engine numbers are reported.

The rules are fixed in docs/DESIGN_RULES.md.
"""

from dataclasses import dataclass, field
import math
import xml.etree.ElementTree as ET

import numpy as np
from pyproj import Transformer
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree
from scipy.special import expit
from shapely import STRtree
from shapely.geometry import LineString, Point, Polygon

from wasl.business import SOFT_COST, UNIT_COSTS
from wasl.demand import _run_of, _shares

SOFT = 1 + sum(SOFT_COST.values())
LANE_EGP_M = UNIT_COSTS["delineator_post"][1] / 2.5 * SOFT
PAD_EGP = UNIT_COSTS["dock_site_prep"][1] * SOFT
DOCK_EGP = PAD_EGP + 2 * UNIT_COSTS["signage"][1] * SOFT
SIGN_EGP = UNIT_COSTS["signage"][1] * SOFT
UNITS_PER_PAD = 15
TRIPS_PER_SCOOTER_PEAK = 2.0          # ASSUMED: inbound trips one scooter serves in the 2 h morning peak
SCOOTER_EGP_YEAR = 22_000             # ASSUMED: EGP 30k over 3 years + charging, repairs, rebalancing
VAN_EGP_YEAR = 650_000                # team estimate: EGP 1.3M a year for two vans
VAN_PEAK_EGP_YEAR = 475_000           # one driver shift, half the energy
SHUTTLE_BAY_EGP = (UNIT_COSTS["ev_shuttle_bay"][1] + 2 * UNIT_COSTS["signage"][1]
                   + 2 * UNIT_COSTS["solar_led_pole"][1]) * SOFT
TURN_M = 250.0                        # a van may not turn round in the street: it drives round the block instead
STOP_EGP = SIGN_EGP                   # every further pickup point gets a sign
LTS4_FACTOR = 4.0                     # arterial metres count this much when choosing a route
QUIET = ("residential", "service", "unclassified", "living_street")
_WGS = Transformer.from_crs(32636, 4326, always_xy=True)
_UTM = Transformer.from_crs(4326, 32636, always_xy=True)


def _graph(n, u, v, w, directed=False):
    """Sparse graph that keeps the cheapest of parallel links."""
    u, v, w = np.asarray(u, np.int64), np.asarray(v, np.int64), np.maximum(np.asarray(w, float), 1e-6)
    if not directed:
        u, v = np.minimum(u, v), np.maximum(u, v)
    order = np.lexsort((w, u * n + v))
    key = (u * n + v)[order]
    pick = order[np.r_[True, key[1:] != key[:-1]]]
    return csr_matrix((w[pick], (u[pick], v[pick])), shape=(n, n))


PRIVATE_ACCESS = ("private", "no", "permissive", "customers", "destination", "delivery")
NOT_A_STREET = ("parking_aisle", "driveway", "drive-through", "emergency_access")
PRIVATE_LAND = {"leisure": None, "tourism": None, "amenity": None, "military": None,
                "landuse": ("commercial", "retail", "industrial", "military", "education", "religious", "construction")}


def private_grounds(osm_path):
    """Clubs, hotels, schools, malls and the like: a service road inside one is not a public street.

    The first designed loop ran past a club's swimming pool; OpenStreetMap had no access tag on that road, and only
    the satellite check caught it."""
    root = ET.parse(osm_path).getroot()
    pts = {n.get("id"): _UTM.transform(float(n.get("lon")), float(n.get("lat"))) for n in root.iter("node")}
    out = []
    for w in root.iter("way"):
        t = {x.get("k"): x.get("v") for x in w.findall("tag")}
        if not any(k in t and (v is None or t[k] in v) for k, v in PRIVATE_LAND.items()) or t.get("amenity") == "parking":
            continue
        ring = [pts[x.get("ref")] for x in w.findall("nd") if x.get("ref") in pts]
        if len(ring) > 3 and w.findall("nd")[0].get("ref") == w.findall("nd")[-1].get("ref"):
            poly = Polygon(ring).buffer(0)
            if poly.area > 300:
                out.append(poly)
    return out


@dataclass
class Line:
    """One shuttle service: ordered stops (indices into FastWorld.stops), minutes to the station from each."""
    stops: tuple
    minutes: np.ndarray
    cycle_min: float
    cycle_m: float
    vans: int
    peak: bool
    station_stop: int
    coords: list = field(default_factory=list)
    legs: tuple = ()

    @property
    def service_egp(self):
        return self.vans * (VAN_PEAK_EGP_YEAR if self.peak else VAN_EGP_YEAR)

    @property
    def cost(self):
        return SHUTTLE_BAY_EGP + STOP_EGP * max(0, len(self.stops) - 1) + self.service_egp


class FastWorld:
    """Walk times from every home to every possible stop, for each traveller and time of day."""

    def __init__(self, model, assignment, spacing_m=35.0, route_tradeoff=0.006, grounds=()):
        self.cm, self.a, self.p = model, assignment, model.p
        # service roads inside private grounds: no stops there, and scooters are not routed through them
        self.private = np.zeros(model.net.n_edges, bool)
        if len(grounds):
            tree = STRtree(list(grounds))
            for e in np.flatnonzero(np.isin(model.net.highway, ("service", "unclassified"))):
                g = model.net.geoms[e]
                self.private[e] = any(grounds[k].intersection(g).length > 0.5 * g.length for k in tree.query(g))
        net, p = model.net, model.p
        self.net = net
        self.home = np.flatnonzero(assignment.commuters > 0)
        self.n = assignment.commuters[self.home].astype(np.float32)
        self.exit_node = assignment.exit_node[self.home]
        self.exit_m = assignment.exit_m[self.home]
        from wasl.demand import evaluate
        self.base = evaluate(model, assignment)
        self.runs = list(p.route_runs)
        self.walk = {r: self.base.T[r][self.home].astype(np.float32) for r in self.runs}
        self.stops = self._stop_nodes(spacing_m)
        self.acc = {r: self._access(r) for r in self.runs}
        # (run, share of all trips) pairs that add up to a day
        self.groups = []
        for t, shares in _shares(p).items():
            for persona, share in shares.items():
                run = _run_of(p, persona, t)
                if share and not (share == 0 and run != (persona, t)):
                    self.groups.append((run, persona, t, p.time_weight[t] * share))
        self.j_weight = {g: 1 + (p.gamma_eq if g[1] in ("wheelchair", "evening_female") else 0) for g in self.groups}
        self.set_routes(route_tradeoff)

    # --- where a stop may go ---------------------------------------------------------------------------------
    def _stop_nodes(self, spacing):
        net = self.net
        quiet = np.isin(net.highway, QUIET) & ~net.is_stairs & ~net.is_crossing & (net.lts <= 2) & ~self.private
        near = np.zeros(net.n_nodes)
        np.add.at(near, self.exit_node[:, 0], self.n)
        nodes = np.unique(np.r_[net.u[quiet], net.v[quiet]])
        nodes = nodes[nodes < net.n_graph_nodes]
        tree = cKDTree(net.xy[nodes])
        weight = np.array([near[nodes[i]].sum() for i in tree.query_ball_point(net.xy[nodes], 60)])
        chosen, taken = [], np.zeros(len(nodes), bool)
        for k in np.argsort(-weight, kind="stable"):
            if taken[k]:
                continue
            chosen.append(nodes[k])
            taken[tree.query_ball_point(net.xy[nodes[k]], spacing)] = True
        return np.array(sorted(chosen))

    def _access(self, run):
        c = self.cm.edge_costs(*run)
        k = c.keep
        g = _graph(self.net.n_nodes, c.u[k], c.v[k], c.cost[k])
        out = np.empty((len(self.home), len(self.stops)), np.float32)
        door = np.where(self.exit_node >= 0, self.exit_m * self.p.detour_factor / self.p.speed_of(run[0]), np.inf)
        node = np.maximum(self.exit_node, 0)
        for s in range(0, len(self.stops), 64):
            d = dijkstra(g, directed=False, indices=self.stops[s:s + 64])
            best = np.full((d.shape[0], len(self.home)), np.inf)
            for col in range(node.shape[1]):
                best = np.minimum(best, d[:, node[:, col]] + door[:, col])
            out[:, s:s + 64] = best.T
        return out

    # --- scooter routes: which busy metres each stop needs ---------------------------------------------------
    def set_routes(self, tradeoff):
        """tradeoff = minutes of riding we accept to avoid one metre of lane (arterial metres count four times)."""
        net, self._scoot = self.net, {}
        usable = ~net.is_stairs & (net.crossing_type != "jaywalk") & ~self.private
        ride = {t: self.cm.edge_costs("scooter", t) for t in self.p.time_weight}
        usable &= ride["08:00"].keep[:net.n_edges]
        self.ride_cost = {t: c.cost[:net.n_edges] for t, c in ride.items()}
        quiet = (np.isin(net.highway, QUIET) & (net.lts <= 2)) | (net.crossing_type == "signalized")
        self.needs_lane = usable & ~quiet
        self.usable = usable
        pay = np.where(self.needs_lane, net.length * np.where(net.lts >= 4, LTS4_FACTOR, 1.0), 0.0)
        e = np.flatnonzero(usable)
        w = self.ride_cost["08:00"][e] + tradeoff * pay[e]
        g = _graph(net.n_nodes, net.u[e], net.v[e], w)
        edge = {}
        for i, cost in zip(e, w):
            key = (min(net.u[i], net.v[i]), max(net.u[i], net.v[i]))
            if key not in edge or cost < edge[key][1]:
                edge[key] = (i, cost)
        dist, pred, _ = dijkstra(g, directed=False, indices=net.sources, return_predecessors=True, min_only=True)
        self.lane_edges, self.ride_min, self.ride_m = [], {t: np.full(len(self.stops), np.inf) for t in ride}, []
        for k, s in enumerate(self.stops):
            path, x = [], int(s)
            while pred[x] >= 0:
                y = int(pred[x])
                path.append(edge[(min(x, y), max(x, y))][0])
                x = y
            ok = np.isfinite(dist[s])
            self.lane_edges.append(frozenset(i for i in path if self.needs_lane[i]) if ok else None)
            self.ride_m.append(float(net.length[path].sum()) if ok and path else 0.0)
            for t in ride:
                self.ride_min[t][k] = self.ride_cost[t][path].sum() if ok else np.inf
        self.tradeoff = tradeoff

    def scooter_minutes(self, run):
        """home x stop: walk to the dock, unlock, ride to the station."""
        if run not in self._scoot:
            self._scoot[run] = self.acc[run] + (self.p.wait["scooter_unlock"] + self.ride_min[run[1]]).astype(np.float32)
        return self._scoot[run]

    # --- scoring ---------------------------------------------------------------------------------------------
    def chance(self, T):
        lo = self.p.logit
        T = np.asarray(T, np.float32)
        return np.float32(lo["p_max"]) * expit(np.float32(-lo["beta"]) * (T - np.float32(lo["t0"])))

    def state(self, docks=(), lines=()):
        """Best minutes per run: anyone's best (walk or shuttle) and the best with a scooter."""
        docks, best, scoot = list(docks), {}, {}
        for r in self.runs:
            t = self.walk[r].copy()
            for ln in lines:
                if ln.peak and r[1] == "13:30":
                    continue
                t = np.minimum(t, (self.acc[r][:, list(ln.stops)] + ln.minutes).min(1))
            best[r] = t
            if r[0] in self.p.scooter_personas:
                scoot[r] = (self.scooter_minutes(r)[:, docks].min(1) if docks
                            else np.full(len(t), np.inf, np.float32))
        return best, scoot

    def total(self, best, scoot, objective=True):
        out = 0.0
        for g in self.groups:
            run, persona, t, share = g
            w = self.j_weight[g] if objective else 1.0
            plain = self.chance(best[run])
            if run in scoot:
                will = self.p.scooter_willing
                plain = will * self.chance(np.minimum(best[run], scoot[run])) + (1 - will) * plain
            out += w * share * float(self.n @ plain)
        return out

    def seats(self, ln, t):
        """Inbound seats a line offers in one time slot (the engine's rule)."""
        if ln.peak and t == "13:30":
            return 0.0
        return 60 * self.p.shuttle_seats * ln.vans / ln.cycle_min * self.p.shuttle_hours[t]

    def score(self, docks=(), lines=(), objective=True):
        """J (or plain riders) of a layout. When a line is full, the people left behind fall back, like in the engine."""
        lines = list(lines)
        if not lines:
            return self.total(*self.state(docks, ()), objective)
        _, scoot = self.state(docks, ())
        by_line = {}
        for r in self.runs:
            rows = [np.full(len(self.n), np.inf, np.float32) if ln.peak and r[1] == "13:30" else
                    (self.acc[r][:, list(ln.stops)] + ln.minutes).min(1) for ln in lines]
            by_line[r] = np.stack(rows, 1)
        parts, asked = [], {}
        for g in self.groups:
            run, persona, t, share = g
            T, k = by_line[run].min(1), by_line[run].argmin(1)
            will = self.p.scooter_willing if run in scoot and len(docks) else 0.0
            for frac, other in ((1 - will, self.walk[run]),
                                (will, np.minimum(self.walk[run], scoot[run]) if will else None)):
                if not frac:
                    continue
                rides = T < other
                w = self.n * np.float32(share * frac)
                chance = self.chance(np.minimum(T, other))
                for i in range(len(lines)):
                    asked[i, t] = asked.get((i, t), 0.0) + float((w * chance * (rides & (k == i))).sum())
                parts.append((g, w, rides, k, chance, other))
        served = {key: min(1.0, self.seats(lines[key[0]], key[1]) / v) if v > 0 else 1.0 for key, v in asked.items()}
        out = 0.0
        for g, w, rides, k, chance, other in parts:
            weight = self.j_weight[g] if objective else 1.0
            full = min(served[i, g[2]] for i in range(len(lines))) < 1
            if full:
                f = np.array([served[i, g[2]] for i in range(len(lines))], np.float32)[k]
                chance = np.where(rides, f * chance + (1 - f) * self.chance(other), chance)
            out += weight * float((w * chance).sum())
        return out

    def dock_boardings(self, docks, lines=(), time="08:00"):
        """Morning-peak scooter boardings at each dock."""
        docks = list(docks)
        if not docks:
            return np.zeros(0)
        best, _ = self.state((), lines)
        out = np.zeros(len(docks))
        for g in self.groups:
            run, persona, t, share = g
            if t != time or persona not in self.p.scooter_personas:
                continue
            m = self.scooter_minutes(run)[:, docks]
            k, T = m.argmin(1), m.min(1)
            riders = self.n * share * self.p.scooter_willing * self.chance(T) * (T < best[run])
            np.add.at(out, k, riders)
        return out

    # --- cost ------------------------------------------------------------------------------------------------
    def lane_m(self, docks):
        edges = frozenset().union(*(self.lane_edges[d] for d in docks)) if docks else frozenset()
        return float(self.net.length[list(edges)].sum()) if edges else 0.0

    def units(self, docks, lines=()):
        """Scooters needed at each dock, from its morning peak (at least 5)."""
        return np.maximum(5, np.ceil(self.dock_boardings(docks, lines) / TRIPS_PER_SCOOTER_PEAK)).astype(int)

    def cost(self, docks=(), lines=(), full=False):
        docks = list(docks)
        total = sum(ln.cost for ln in lines)
        if docks:
            units = self.units(docks, lines)
            extra_pads = np.maximum(0, np.ceil(units / UNITS_PER_PAD) - 1).sum()
            total += len(docks) * DOCK_EGP + extra_pads * PAD_EGP + self.lane_m(docks) * LANE_EGP_M
            if full:
                total += float(units.sum()) * SCOOTER_EGP_YEAR
        return float(total)

    # --- search ----------------------------------------------------------------------------------------------
    def dock_gains(self, best, scoot):
        """J gained by adding each possible dock to the current layout, and the morning boardings it would serve."""
        gain = np.zeros(len(self.stops))
        board = np.zeros(len(self.stops))
        for g in self.groups:
            run, persona, t, share = g
            if run not in scoot:
                continue
            now = np.minimum(best[run], scoot[run])
            m = self.scooter_minutes(run)
            w = (self.n * np.float32(share * self.p.scooter_willing))[:, None]
            # only homes that some dock could still help
            help_ = np.flatnonzero(m.min(1) < now)
            m, w, old = m[help_], w[help_], self.chance(now[help_])[:, None]
            better = m < now[help_][:, None]
            new = np.where(better, self.chance(m), old)
            gain += self.j_weight[g] * ((new - old) * w).sum(0)
            if t == "08:00":
                rode = np.where(scoot[run][help_] < best[run][help_], old[:, 0], 0.0)[:, None]
                board += ((new - rode) * better * w).sum(0)
        return gain, np.maximum(board, 0)

    def grow(self, budget, lines=(), start=(), full=False, power=1.0):
        """Greedy: add the dock with the best J per pound^power until nothing affordable helps."""
        docks = list(start)
        while True:
            best, scoot = self.state(docks, lines)
            gain, board = self.dock_gains(best, scoot)
            have = frozenset().union(*(self.lane_edges[d] for d in docks)) if docks else frozenset()
            extra = np.array([np.inf if e is None else self.net.length[list(e - have)].sum() if e - have else 0.0
                              for e in self.lane_edges])
            price = DOCK_EGP + extra * LANE_EGP_M
            if full:
                price = price + np.maximum(5, board / TRIPS_PER_SCOOTER_PEAK) * SCOOTER_EGP_YEAR
            gain[docks] = -1
            left = budget - self.cost(docks, lines, full)
            ok = (price <= left) & (gain > 0.05)
            placed = False
            for k in np.argsort(-np.where(ok, gain / price ** power, -1))[:6]:
                if ok[k] and self.cost(docks + [int(k)], lines, full) <= budget:
                    docks.append(int(k))
                    placed = True
                    break
            if not placed:
                return docks

    def improve(self, docks, budget, lines=(), full=False, rounds=4):
        """Drop one or two docks, refill greedily, keep the result if J rises."""
        docks, value = list(docks), self.score(docks, lines)
        rng = np.random.default_rng(0)
        for _ in range(rounds):
            before = value
            order = list(range(len(docks)))
            rng.shuffle(order)
            trials = [[d for j, d in enumerate(docks) if j != i] for i in order]
            trials += [[d for d in docks if d not in pair] for pair in
                       ({docks[i], docks[j]} for i, j in zip(order, order[1:]))]
            for kept in trials:
                for power in (1.0, 0.7):
                    new = self.grow(budget, lines, kept, full, power)
                    v = self.score(new, lines)
                    if v > value + 0.05:
                        docks, value = new, v
            if value <= before + 0.05:
                break
        return docks, value

    def design(self, budget, lines=(), full=False, tradeoffs=(0.001, 0.003, 0.006, 0.012, 0.025), rounds=3):
        """Best dock layout for this budget over several route trade-offs."""
        found = None
        for tr in tradeoffs:
            self.set_routes(tr)
            for power in (1.0, 0.6):
                docks = self.grow(budget, lines, (), full, power)
                v = self.score(docks, lines)
                if found is None or v > found[0]:
                    found = (v, docks, tr)
        self.set_routes(found[2])
        docks, v = self.improve(found[1], budget, lines, full, rounds)
        return docks, v, found[2]

    def bound(self, docks, budget, lines=()):
        """An upper limit on J for ANY dock layout on these routes within the budget.

        J is submodular in the set of docks (each home uses its best one), so the best plan cannot beat the current
        one by more than the best marginal gains that fit in a whole budget, with lanes counted as free.
        """
        best, scoot = self.state(docks, lines)
        gain, _ = self.dock_gains(best, scoot)
        room = (budget - sum(ln.cost for ln in lines)) / DOCK_EGP
        g = np.sort(np.maximum(gain, 0))[::-1]
        k = int(room)
        return self.total(best, scoot) + g[:k].sum() + (room - k) * (g[k] if k < len(g) else 0.0)


# ---------------------------------------------------------------------------------------------------------------
# Shuttles on real, one-way streets
# ---------------------------------------------------------------------------------------------------------------

DRIVE = {"trunk", "primary", "secondary", "tertiary", "residential", "service", "unclassified", "living_street",
         "trunk_link", "primary_link", "secondary_link", "tertiary_link"}


class DriveNet:
    """Directed street network for vans: OpenStreetMap one-way rules, public streets only."""

    def __init__(self, osm_path, centre_xy, keep_m=2300.0, grounds=()):
        tree = STRtree(list(grounds)) if len(grounds) else None
        root = ET.parse(osm_path).getroot()
        pts = {n.get("id"): _UTM.transform(float(n.get("lon")), float(n.get("lat"))) for n in root.iter("node")}
        rows = []
        for w in root.iter("way"):
            t = {x.get("k"): x.get("v") for x in w.findall("tag")}
            if (t.get("highway") not in DRIVE or t.get("access") in PRIVATE_ACCESS or t.get("area") == "yes"
                    or t.get("motor_vehicle") in PRIVATE_ACCESS or t.get("service") in NOT_A_STREET):
                continue
            refs = [x.get("ref") for x in w.findall("nd") if x.get("ref") in pts]
            if len(refs) < 2:
                continue
            if tree is not None and t["highway"] in ("service", "unclassified"):
                line = LineString([pts[k] for k in refs])
                if any(grounds[k].intersection(line).length > 0.5 * line.length for k in tree.query(line)):
                    continue
            one = t.get("oneway")
            forward, back = one != "-1", one not in ("yes", "1", "true") and t.get("junction") not in (
                "roundabout", "circular")
            for a, b in zip(refs, refs[1:]):
                if min(math.dist(pts[a], centre_xy), math.dist(pts[b], centre_xy)) > keep_m:
                    continue
                d = math.dist(pts[a], pts[b])
                if forward:
                    rows.append((a, b, d))
                if back:
                    rows.append((b, a, d))
        self.ids = sorted({x for a, b, _ in rows for x in (a, b)})
        index = {k: i for i, k in enumerate(self.ids)}
        self.xy = np.array([pts[k] for k in self.ids])
        self.g = _graph(len(self.ids), [index[a] for a, _, _ in rows], [index[b] for _, b, _ in rows],
                        [d for *_, d in rows], directed=True)
        self.tree = cKDTree(self.xy)

    def between(self, nodes):
        """Metres from every node in the list to every other, along legal directions."""
        d, pred = dijkstra(self.g, directed=True, indices=nodes, return_predecessors=True)
        return d, pred


class LineDesigner:
    """Find short shuttle loops that bring the most people in, for a given number of vans."""

    def __init__(self, world: FastWorld, drive: DriveNet, max_snap=30.0, station_snap=70.0):
        self.w, self.drive = world, drive
        p = world.p
        d, node = drive.tree.query(world.net.xy[world.stops])
        self.ok = np.flatnonzero(d <= max_snap)               # stops a van can reach
        self.node = node
        entr = world.net.xy[world.net.sources]
        self.station = []                                      # (drive node, walking minutes to the entrance)
        for x in entr:
            for k in drive.tree.query_ball_point(x, station_snap):
                self.station.append((k, float(np.linalg.norm(drive.xy[k] - x)) * 1.2 / p.speed["standard"]))
        best = {}
        for k, walk in self.station:
            best[k] = min(walk, best.get(k, np.inf))
        # one boarding point per 40 m is plenty
        kept = []
        for k, walk in sorted(best.items(), key=lambda q: q[1]):
            if all(np.linalg.norm(drive.xy[k] - drive.xy[j]) > 40 for j, _ in kept):
                kept.append((k, walk))
        self.station = kept[:6]
        self.all_nodes = np.r_[[k for k, _ in self.station], node[self.ok]].astype(int)
        self.D, self.pred = drive.between(self.all_nodes)
        self.M = self.D[:, self.all_nodes]
        self._hops()
        self.ns = len(self.station)
        self.pos = {int(s): self.ns + i for i, s in enumerate(self.ok)}

    def _hops(self):
        """The first and last street node on every leg, to spot a van that would have to turn round at a stop."""
        self.last = self.pred[:, self.all_nodes]
        first = np.full(self.D.shape, -1, np.int32)
        for a, start in enumerate(self.all_nodes):
            order = np.argsort(self.D[a], kind="stable")
            order = order[: int(np.isfinite(self.D[a]).sum())]
            pred, row = self.pred[a].tolist(), [-1] * self.D.shape[1]
            for v in order.tolist():
                q = pred[v]
                if q >= 0:
                    row[v] = v if q == start else row[q]
            first[a] = row
        self.first = first[:, self.all_nodes]

    def line(self, stops, station, vans, peak):
        p = self.w.p
        seq = [station] + [self.pos[s] for s in stops] + [station]
        legs = np.array([self.M[a, b] for a, b in zip(seq, seq[1:])])
        for i, (a, s, b) in enumerate(zip([seq[-2]] + seq[:-2], seq[:-1], seq[1:])):
            if self.last[a, s] == self.first[s, b] >= 0:         # in and out by the same street
                legs[i] += TURN_M
        metres = float(legs.sum())
        if not np.isfinite(metres):
            return None
        speed, dwell = p.shuttle_speed_m_per_min, p.shuttle_dwell_min
        cycle = metres / speed + (len(stops) + 1) * dwell
        wait = cycle / vans / 2
        after = np.array([legs[i + 1:].sum() / speed + (len(stops) - 1 - i) * dwell for i in range(len(stops))])
        minutes = (wait + after + dwell + self.station[station][1]).astype(np.float32)
        return Line(tuple(stops), minutes, cycle, metres, vans, peak, station, legs=tuple(float(x) for x in legs))

    def coords(self, line):
        """The driven loop as lon/lat points."""
        seq = [line.station_stop] + [self.pos[s] for s in line.stops] + [line.station_stop]
        nodes = []
        for a, b in zip(seq, seq[1:]):
            target, leg = int(self.all_nodes[b]), [int(self.all_nodes[b])]
            while leg[-1] != self.all_nodes[a]:
                prev = int(self.pred[a, leg[-1]])
                if prev < 0:
                    break
                leg.append(prev)
            nodes += leg[::-1] if not nodes else leg[::-1][1:]
            assert nodes[-1] == target
        return [[round(v, 7) for v in _WGS.transform(*self.drive.xy[k])] for k in nodes]

    def gain(self, lines, best, scoot, now):
        """J each line adds to the current layout, counting its seats in every time slot."""
        w, out = self.w, []
        before = {}
        for g in w.groups:
            run, _, _, share = g
            will = w.p.scooter_willing if run in scoot and np.isfinite(scoot[run]).any() else 0.0
            for frac, other in ((1 - will, best[run]), (will, np.minimum(best[run], scoot[run]) if will else None)):
                if frac:
                    before.setdefault(g, []).append((w.n * np.float32(share * frac), other, w.chance(other)))
        for ln in lines:
            times = {r: None if ln.peak and r[1] == "13:30" else (w.acc[r][:, list(ln.stops)] + ln.minutes).min(1)
                     for r in best}
            slot = {}
            for g, parts in before.items():
                T = times[g[0]]
                if T is None:
                    continue
                for weight, other, old in parts:
                    k = np.flatnonzero(T < other)
                    if not len(k):
                        continue
                    new = w.chance(T[k])
                    s = slot.setdefault(g[2], [0.0, 0.0])
                    s[0] += w.j_weight[g] * float((weight[k] * (new - old[k])).sum())
                    s[1] += float((weight[k] * new).sum())
            out.append(sum(v * min(1.0, w.seats(ln, t) / ask) if ask > 0 else v for t, (v, ask) in slot.items()))
        return np.array(out)

    def search(self, docks=(), lines=(), vans=(1, 2, 3, 4), peaks=(False, True), seeds=24, max_stops=6, top=40):
        """Grow loops stop by stop from many starting points. Returns [(J gained, line)], best value first."""
        w = self.w
        best, scoot = w.state(docks, lines)
        now = w.total(best, scoot)
        routes = {}
        bays = range(min(self.ns, 4))
        lead = [v for v in (min(vans), 3, max(vans)) if v in vans or v == 3]
        for v in sorted(set(min(max(vans), x) for x in lead)):
            singles = [ln for s in self.ok for st in bays
                       if (ln := self.line([int(s)], st, v, False)) is not None and ln.cycle_min < 40]
            g = self.gain(singles, best, scoot, now)
            start, seen = [], []
            for k in np.argsort(-g):
                xy = w.net.xy[w.stops[singles[k].stops[0]]]
                if all(np.linalg.norm(xy - q) > 150 for q in seen):
                    start.append((g[k], singles[k]))
                    seen.append(xy)
                if len(start) >= seeds:
                    break
            for value, ln in start:
                while True:
                    routes[(ln.stops, ln.station_stop)] = None
                    if len(ln.stops) >= max_stops:
                        break
                    here = w.net.xy[w.stops[list(ln.stops)]]
                    near = [int(s) for s in self.ok if s not in ln.stops
                            and 120 < np.linalg.norm(here - w.net.xy[w.stops[s]], axis=1).min() < 700]
                    trial = [t for s in near for i in range(len(ln.stops) + 1)
                             if (t := self.line(list(ln.stops[:i]) + [s] + list(ln.stops[i:]), ln.station_stop,
                                                v, False)) is not None and t.cycle_min < 40]
                    trial = sorted(trial, key=lambda t: t.cycle_min)[:140]
                    if not trial:
                        break
                    gt = self.gain(trial, best, scoot, now)
                    k = int(gt.argmax())
                    if gt[k] <= value + 0.5:
                        break
                    value, ln = float(gt[k]), trial[k]
        every = [ln for stops, st in routes for v in vans for peak in peaks
                 if (ln := self.line(list(stops), st, v, peak)) is not None]
        pool = {(ln.stops, ln.station_stop, ln.vans, ln.peak): (g, ln)
                for g, ln in zip(self.gain(every, best, scoot, now), every)}
        ranked = sorted(pool.values(), key=lambda q: -q[0] / q[1].cost)
        return ranked[:top]


# ---------------------------------------------------------------------------------------------------------------
# Back to ordinary candidates, so the full engine can score a design
# ---------------------------------------------------------------------------------------------------------------

NOT_CHECKED = "Desk design from the network optimizer (2026-12-14). Not site-checked."


def _lonlat(net, node):
    return [round(v, 7) for v in _WGS.transform(*net.xy[node])]


def to_candidates(world: FastWorld, docks=(), lines=(), designer: LineDesigner = None, full=False, tag=""):
    """The design as engine candidates: one shared lane network, its docks, and its shuttle services."""
    net, out, docks = world.net, [], [int(d) for d in docks]
    units = world.units(docks, lines) if docks else []
    if docks:
        edges = sorted(frozenset().union(*(world.lane_edges[d] for d in docks)))
        metres = float(net.length[edges].sum())
        if edges:
            lon, lat = _lonlat(net, net.u[edges[0]])
            out.append(dict(
                id=f"LN{tag}", category="lane", subtype="shared_network", lat=lat, lon=lon,
                title=f"Shared protected lanes: {metres / 1000:.1f} km on busy streets", length_m=round(metres),
                lts4_m=round(float(net.length[[e for e in edges if net.lts[e] >= 4]].sum())),
                segments_wgs84=[[[round(v, 7) for v in _WGS.transform(x, y)] for x, y in net.geoms[e].coords] for e in edges],
                coords_wgs84=[], cost_egp=round(metres * LANE_EGP_M), bill={"delineator_post": math.ceil(metres / 2.5)},
                civil_spec=f"{metres:.0f} m of protected lane (posts every 2.5 m), only where the street is busy",
                audit_pass=True, site_checked=False, audit_evidence=NOT_CHECKED))
        for k, (d, u) in enumerate(zip(docks, units), 1):
            lon, lat = _lonlat(net, world.stops[d])
            pads = math.ceil(u / UNITS_PER_PAD)
            service = int(u) * SCOOTER_EGP_YEAR if full else 0
            out.append(dict(
                id=f"D{tag}-{k:02d}", category="micromobility", subtype="network_dock", lat=lat, lon=lon,
                title=f"Scooter dock, {int(u)} scooters, {world.ride_m[d] / 1000:.1f} km ride to the station",
                units=int(u), pads=pads, ride_m=round(world.ride_m[d]), coords_wgs84=[],
                cost_egp=round(DOCK_EGP + (pads - 1) * PAD_EGP) + service,
                bill={"dock_site_prep": pads, "signage": 2},
                civil_spec=f"{pads} x 15-unit dock pad(s) with signage and power on the shared lane network",
                audit_pass=True, site_checked=False, audit_evidence=NOT_CHECKED,
                **({"first_year_service_egp": service} if full else {})))
    for k, ln in enumerate(lines, 1):
        stops = [_lonlat(net, world.stops[s]) for s in ln.stops]
        legs = [round(x, 1) for x in ln.legs]
        out.append(dict(
            id=f"SH{tag}-{k}" if len(lines) > 1 else f"SH{tag}", category="shuttle", subtype="designed_feeder",
            lat=stops[0][1], lon=stops[0][0], n_stops=len(stops), length_m=round(ln.cycle_m),
            title=f"Accessible shuttle: {ln.vans} vans, {len(stops)} stops, every {ln.cycle_min / ln.vans:.0f} min"
                  + (" at peak hours" if ln.peak else ""),
            hub_coords_wgs84=stops, coords_wgs84=[],
            service=dict(legs_m=legs, vans=ln.vans, peak_only=ln.peak, path=designer.coords(ln),
                         station_walk_min=round(designer.station[ln.station_stop][1], 3)),
            cost_egp=round(ln.cost), first_year_service_egp=ln.service_egp,
            bill={"ev_shuttle_bay": 1, "signage": 2 + len(stops) - 1, "solar_led_pole": 2},
            civil_spec=f"Accessible shaded bay, {len(stops)} signed stops, {ln.cycle_m / 1000:.1f} km loop on one-way streets",
            audit_pass=True, site_checked=False, audit_evidence=NOT_CHECKED))
    return out


# ---------------------------------------------------------------------------------------------------------------
# Docks and shuttles together
# ---------------------------------------------------------------------------------------------------------------

class JointDesigner:
    """Spend one budget across shuttle lines and scooter docks, always on whatever helps most per pound next."""

    def __init__(self, world, designer, vans=(1, 2, 3, 4), seeds=10, max_stops=5, log=None):
        self.w, self.L, self.vans, self.seeds, self.max_stops = world, designer, vans, seeds, max_stops
        self.pool, self.log = {}, log or (lambda *_: None)
        self.extend((), ())

    def extend(self, docks, lines):
        """Look for new lines that suit the current plan and keep the good ones."""
        found = self.L.search(docks, lines, self.vans, (False, True), self.seeds, self.max_stops, top=10_000)
        keep = {}
        for value, ln in found:                                  # the best few of every kind
            keep.setdefault((ln.vans, ln.peak, len(ln.stops)), []).append((value, ln))
        for group in keep.values():
            for value, ln in sorted(group, key=lambda q: -q[0])[:5]:
                self.pool[(ln.stops, ln.station_stop, ln.vans, ln.peak)] = ln
        self.log("pool", len(self.pool))

    @staticmethod
    def _key(ln):
        return ln.stops, ln.station_stop, ln.vans, ln.peak

    def grow(self, budget, full, docks=(), lines=(), power=1.0, search=False, max_lines=4):
        w, docks, lines = self.w, list(docks), list(lines)
        while True:
            left = budget - w.cost(docks, lines, full)
            best, scoot = w.state(docks, lines)
            now, options = w.total(best, scoot), []
            if len(lines) < max_lines:
                taken = {self._key(x) for x in lines}
                pool = [ln for k, ln in self.pool.items() if k not in taken and ln.cost <= left]
                if pool:
                    g = self.L.gain(pool, best, scoot, now)
                    price = np.array([ln.cost for ln in pool])
                    options += [(g[k] / price[k] ** power, pool[k]) for k in np.argsort(-g / price ** power)[:1] if g[k] > 0.5]
            gain, board = w.dock_gains(best, scoot)
            have = frozenset().union(*(w.lane_edges[d] for d in docks)) if docks else frozenset()
            extra = np.array([np.inf if e is None else w.net.length[list(e - have)].sum() if e - have else 0.0
                              for e in w.lane_edges])
            price = DOCK_EGP + extra * LANE_EGP_M
            if full:
                price = price + np.maximum(5, board / TRIPS_PER_SCOOTER_PEAK) * SCOOTER_EGP_YEAR
            gain[docks] = -1
            value = np.where((price <= left) & (gain > 0.05), gain / price ** power, -1)
            options += [(value[k], int(k)) for k in np.argsort(-value)[:4] if value[k] > 0]
            placed = False
            for _, item in sorted(options, key=lambda q: -q[0]):
                nd, nl = (docks + [item], lines) if isinstance(item, int) else (docks, lines + [item])
                if w.cost(nd, nl, full) <= budget:
                    docks, lines, placed = nd, nl, True
                    if search and nl:
                        if not isinstance(item, int):
                            self.extend(docks, lines)
                    break
            if not placed:
                return docks, lines

    def design(self, budget, full=False, rounds=3, seed=0):
        w, found = self.w, None
        for power in (1.0, 0.7, 0.4):
            docks, lines = self.grow(budget, full, power=power, search=True)
            v = w.score(docks, lines)
            self.log("grow", power, "docks", len(docks), "lines", [(x.vans, x.peak, len(x.stops)) for x in lines], round(v, 1))
            if found is None or v > found[0]:
                found = (v, docks, lines)
        # One good line can be worth more than the best start per pound: try the strongest ones as starting points.
        best, scoot = w.state()
        pool = [ln for ln in self.pool.values() if ln.cost <= budget]
        if pool:
            g = self.L.gain(pool, best, scoot, w.total(best, scoot))
            for k in np.argsort(-g)[:8]:
                for power in (1.0, 0.5):
                    docks, lines = self.grow(budget, full, (), (pool[k],), power)
                    v = w.score(docks, lines)
                    if v > found[0]:
                        found = (v, docks, lines)
        v, docks, lines = found
        self.log("starts", round(v, 1), "docks", len(docks), "lines", [(x.vans, x.peak, len(x.stops)) for x in lines])
        rng = np.random.default_rng(seed)
        for r in range(rounds):
            before = v
            trials = [(docks, [x for j, x in enumerate(lines) if j != i]) for i in range(len(lines))]
            if lines:
                trials.append(([], lines))
                trials.append((docks, []))
            for size in (1, 2, 3):
                for _ in range(min(12, len(docks))):
                    drop = set(rng.choice(len(docks), min(size, len(docks)), replace=False).tolist())
                    trials.append(([d for j, d in enumerate(docks) if j not in drop], lines))
            for kd, kl in trials:
                for power in (1.0, 0.6):
                    nd, nl = self.grow(budget, full, kd, kl, power)
                    nv = w.score(nd, nl)
                    if nv > v + 0.05:
                        v, docks, lines = nv, nd, nl
            lines = self.polish(docks, lines, budget, full)
            v = w.score(docks, lines)
            self.log("round", r, round(v, 1), "docks", len(docks), "lines", [(x.vans, x.peak, len(x.stops)) for x in lines])
            if v <= before + 0.05:
                break
            if lines:
                self.extend(docks, lines[:-1])
        return docks, lines, v

    def polish(self, docks, lines, budget, full=False):
        """Small moves on every line: shift, add, drop or reorder a stop, change the fleet or the station bay."""
        w, L, lines = self.w, self.L, list(lines)
        xy = w.net.xy[w.stops]
        improved = True
        while improved and lines:
            improved = False
            for i in range(len(lines)):
                ln, rest = lines[i], lines[:i] + lines[i + 1:]
                best, scoot = w.state(docks, rest)
                now = w.total(best, scoot)
                stops, moves = list(ln.stops), []
                near = lambda s, r: [int(q) for q in L.ok if 0 < np.linalg.norm(xy[q] - xy[s]) < r and q not in stops]
                for k in range(len(stops)):
                    moves += [stops[:k] + [q] + stops[k + 1:] for q in near(stops[k], 260)]
                    moves.append(stops[:k] + stops[k + 1:])
                    moves += [stops[:k] + stops[k + 1:j + 1] + [stops[k]] + stops[j + 1:] for j in range(k + 1, len(stops))]
                if len(stops) < self.max_stops + 1:
                    moves += [stops[:k] + [q] + stops[k:] for k in range(len(stops) + 1)
                              for q in {q for s in stops for q in near(s, 450)}]
                trial = [t for m in moves if m and (t := L.line(m, ln.station_stop, ln.vans, ln.peak)) is not None]
                trial += [t for st in range(L.ns) for v in range(max(1, ln.vans - 1), ln.vans + 2)
                          if (t := L.line(stops, st, v, ln.peak)) is not None]
                fixed = w.cost(docks, rest + [ln], full) - ln.cost      # everything but this line
                trial = [t for t in trial if t.cycle_min < 40 and fixed + t.cost <= budget]
                if not trial:
                    continue
                trial = sorted(trial, key=lambda t: t.cycle_min)[:900]
                g = self.L.gain(trial, best, scoot, now)
                k = int(g.argmax())
                if (g[k] > self.L.gain([ln], best, scoot, now)[0] + 0.1
                        and w.cost(docks, rest + [trial[k]], full) <= budget):
                    lines[i] = trial[k]
                    self.pool[self._key(trial[k])] = trial[k]
                    improved = True
        return lines
