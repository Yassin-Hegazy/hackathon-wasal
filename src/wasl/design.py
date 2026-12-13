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

    @property
    def service_egp(self):
        return self.vans * (VAN_PEAK_EGP_YEAR if self.peak else VAN_EGP_YEAR)

    @property
    def cost(self):
        return SHUTTLE_BAY_EGP + STOP_EGP * max(0, len(self.stops) - 1) + self.service_egp


class FastWorld:
    """Walk times from every home to every possible stop, for each traveller and time of day."""

    def __init__(self, model, assignment, spacing_m=35.0, route_tradeoff=0.006):
        self.cm, self.a, self.p = model, assignment, model.p
        net, p = model.net, model.p
        self.net = net
        self.home = np.flatnonzero(assignment.commuters > 0)
        self.n = assignment.commuters[self.home]
        self.exit_node = assignment.exit_node[self.home]
        self.exit_m = assignment.exit_m[self.home]
        from wasl.demand import evaluate
        self.base = evaluate(model, assignment)
        self.runs = list(p.route_runs)
        self.walk = {r: self.base.T[r][self.home] for r in self.runs}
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
        quiet = np.isin(net.highway, QUIET) & ~net.is_stairs & ~net.is_crossing & (net.lts <= 2)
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
        net = self.net
        usable = ~net.is_stairs & (net.crossing_type != "jaywalk")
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
        return self.acc[run] + (self.p.wait["scooter_unlock"] + self.ride_min[run[1]]).astype(np.float32)

    # --- scoring ---------------------------------------------------------------------------------------------
    def chance(self, T):
        lo = self.p.logit
        return lo["p_max"] * expit(-lo["beta"] * (T - lo["t0"]))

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
                scoot[r] = (self.scooter_minutes(r)[:, docks].min(1) if docks else np.full(len(t), np.inf))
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

    def score(self, docks=(), lines=(), objective=True):
        return self.total(*self.state(docks, lines), objective)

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
            new = self.chance(np.minimum(now[:, None], m))
            w = self.n * share * self.p.scooter_willing
            gain += self.j_weight[g] * (w @ new - w @ self.chance(now))
            if t == "08:00":
                board += w @ (new * (m < now[:, None]) - 0.0) - w @ ((m < now[:, None]) * np.where(
                    scoot[run] < best[run], self.chance(scoot[run]), 0.0)[:, None])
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
    """Directed street network for vans, with OpenStreetMap one-way rules."""

    def __init__(self, osm_path, centre_xy, keep_m=2300.0):
        root = ET.parse(osm_path).getroot()
        pts = {n.get("id"): _UTM.transform(float(n.get("lon")), float(n.get("lat"))) for n in root.iter("node")}
        rows = []
        for w in root.iter("way"):
            t = {x.get("k"): x.get("v") for x in w.findall("tag")}
            if t.get("highway") not in DRIVE or t.get("access") in ("private", "no") or t.get("area") == "yes":
                continue
            refs = [x.get("ref") for x in w.findall("nd") if x.get("ref") in pts]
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
        self.ns = len(self.station)
        self.pos = {int(s): self.ns + i for i, s in enumerate(self.ok)}

    def line(self, stops, station, vans, peak):
        p = self.w.p
        seq = [station] + [self.pos[s] for s in stops] + [station]
        legs = np.array([self.M[a, b] for a, b in zip(seq, seq[1:])])
        metres = float(legs.sum())
        if not np.isfinite(metres):
            return None
        speed, dwell = p.shuttle_speed_m_per_min, p.shuttle_dwell_min
        cycle = metres / speed + (len(stops) + 1) * dwell
        wait = cycle / vans / 2
        after = np.array([legs[i + 1:].sum() / speed + (len(stops) - 1 - i) * dwell for i in range(len(stops))])
        minutes = (wait + after + dwell + self.station[station][1]).astype(np.float32)
        return Line(tuple(stops), minutes, cycle, metres, vans, peak, station)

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
        out = []
        for ln in lines:
            t = {r: (best[r] if ln.peak and r[1] == "13:30" else
                     np.minimum(best[r], (self.w.acc[r][:, list(ln.stops)] + ln.minutes).min(1))) for r in best}
            out.append(self.w.total(t, scoot) - now)
        return np.array(out)

    def search(self, docks=(), lines=(), vans=(1, 2, 3, 4), peaks=(False, True), seeds=24, max_stops=6, top=40):
        """Grow loops stop by stop from many starting points. Returns [(J gained, line)], best value first."""
        w = self.w
        best, scoot = w.state(docks, lines)
        now = w.total(best, scoot)
        pool = {}
        for v in vans:
            for peak in peaks:
                singles = [ln for s in self.ok for st in range(self.ns)
                           if (ln := self.line([int(s)], st, v, peak)) is not None and ln.cycle_min < 40]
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
                        pool[(ln.stops, ln.station_stop, v, peak)] = (value, ln)
                        if len(ln.stops) >= max_stops:
                            break
                        here = w.net.xy[w.stops[list(ln.stops)]]
                        near = [int(s) for s in self.ok if s not in ln.stops
                                and 120 < np.linalg.norm(here - w.net.xy[w.stops[s]], axis=1).min() < 700]
                        trial = [t for s in near for i in range(len(ln.stops) + 1)
                                 if (t := self.line(list(ln.stops[:i]) + [s] + list(ln.stops[i:]), ln.station_stop,
                                                    v, peak)) is not None and t.cycle_min < 40]
                        trial = sorted(trial, key=lambda t: t.cycle_min)[:220]
                        if not trial:
                            break
                        gt = self.gain(trial, best, scoot, now)
                        k = int(gt.argmax())
                        if gt[k] <= value + 0.5:
                            break
                        value, ln = float(gt[k]), trial[k]
        ranked = sorted(pool.values(), key=lambda q: -q[0] / q[1].cost)
        return ranked[:top]
