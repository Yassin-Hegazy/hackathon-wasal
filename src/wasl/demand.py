"""How many commuters ride the monorail, given how long the walk feels.

graph.py gives the perceived minutes from every street node to the station.
This file turns those minutes into riders, in four steps.

1. EVERY BUILDING GETS A TRIP TIME T
   A building walks from its centroid to its nearest street node: the straight
   line x 1.2 (detour factor), at the persona's speed. Then it adds that node's
   time to the station. A building in a walled compound can only leave through
   its compound's gates, so its T is the best over those gates of (walk to the
   gate + the gate's time). A compound with no gate in the graph can't reach
   the station at all. A "gate" fix opens a new gate in a compound's wall: its
   buildings get one more way out (walk to the opening + the time from the
   street node just outside it).

2. T BECOMES A CHANCE OF RIDING (the S-curve)
       P(T) = 0.5 / (1 + exp(0.3 x (T - 11.8)))
   At 11.8 minutes the chance is half the maximum of 0.5. A building that
   can't reach the station (T = infinity) gives P = 0.

3. RIDERS = COMMUTERS x CHANCE, per kind of commuter and time of day
   Of each building's est_commuters (n):
     10% are wheelchair users or elderly,
     90% are standard commuters: 40% captive (no car), 60% choice (have a car).
   At 19:30, 23% of standard commuters are women going home (women's share of
   Egypt's workforce, CAPMAS). They feel the streets as the evening_female
   persona; the other 77% stay captive or choice.

     riders 08:00 = n x [0.9 x (0.4 P_captive + 0.6 P_choice) + 0.1 P_wheelchair]
     riders 13:30 = the same, with the 13:30 times
     riders 19:30 = n x [0.9 x 0.77 x (0.4 P_captive + 0.6 P_choice)
                         + 0.9 x 0.23 x P_evening_female + 0.1 P_wheelchair]
     daily riders = 0.5 x riders 08:00 + 0.2 x riders 13:30 + 0.3 x riders 19:30
     unlocked     = daily riders with the fixes - daily riders with no fixes

   Wheelchair users are only routed at 13:30, when full sun makes the walk
   hardest. That one result is reused for all three time slots.

4. ALSO REPORTED
   * scooter riders: daily riders whose best route rides a scooter part of the way.
   * jaywalk exposure: daily captive riders x the jaywalk links on their route
     (crash risk). The cut is its % drop against no fixes. It can be negative:
     a fix can bring in new captive riders who still jaywalk somewhere else.
   * jaywalks per trip: the same count, but with the riders held at their
     no-fix numbers, so only route changes move it (new riders don't):
         sum over buildings of (no-fix captive riders x jaywalks with the fixes)
         / sum over buildings of (no-fix captive riders)
     weighted over the time slots like everything else. Not a plain average
     over today's riders: a fix that only draws in more riders leaves it unchanged.
   * 15-minute access: % of commuters whose perceived trip is 15 minutes or less.

Money, cars removed and CO2 are metrics.py's job. All numbers live in params.py.
"""

from dataclasses import dataclass, field
import warnings
import weakref

import numpy as np
from scipy.spatial import cKDTree
from scipy.special import expit

from wasl.graph import CRS, CostModel, Network, RouteResult, clean_id
from wasl.params import Params

REPORTED = ("captive", "choice", "wheelchair", "evening_female")


# ---------------------------------------------------------------------------
# The S-curve
# ---------------------------------------------------------------------------

def logit(T, params: Params = None) -> np.ndarray:
    """Chance of riding for a perceived trip of T minutes. T = inf (no route) gives 0.

    expit(x) is 1 / (1 + exp(-x)) without overflow warnings for huge T.
    """
    p = (params or Params()).logit
    T = np.asarray(T, dtype=float)
    reachable = np.isfinite(T)            # inf and NaN both mean "can't get there"
    x = -p["beta"] * (np.where(reachable, T, 0.0) - p["t0"])
    return np.where(reachable, p["p_max"] * expit(x), 0.0)


# ---------------------------------------------------------------------------
# Buildings -> street nodes
# ---------------------------------------------------------------------------

@dataclass(eq=False)          # compared by identity: it holds a cache
class Assignment:
    """Where each building joins the street network (arrays indexed by building)."""
    bldg_id: np.ndarray
    commuters: np.ndarray     # est_commuters (n)
    compound_id: np.ndarray   # "" = not in a walled compound
    node: np.ndarray          # nearest street node
    access_m: np.ndarray      # straight-line meters to it
    # The ways out, one column each, padded to the same width (-1 / inf = none).
    # Usually just (node, access_m). For a compound: one column per gate.
    exit_node: np.ndarray     # (buildings, ways out)
    exit_m: np.ndarray
    xy: np.ndarray = None     # building centroids (EPSG:32636), for gate fixes
    # The no-fix result, per CostModel. A weak dict, so a dropped CostModel
    # (e.g. after a robustness run) frees its entry too.
    baseline: weakref.WeakKeyDictionary = field(
        default_factory=weakref.WeakKeyDictionary, repr=False)


def assign_buildings(net: Network, buildings, params: Params = None) -> Assignment:
    """Snap every building centroid to the network, routing compounds through their gates.

    `params` is not used yet: the detour factor is applied in evaluate(), so that
    perturbed params reach it without re-assigning.
    """
    b = buildings.to_crs(CRS)
    centroid = b.geometry.centroid
    pts = np.column_stack([centroid.x, centroid.y])
    # Graph nodes only: the split points prepare_network adds for candidates would
    # otherwise move buildings' exits, and the baseline with them.
    n_graph = net.n_graph_nodes if net.n_graph_nodes is not None else net.n_nodes
    access_m, node = cKDTree(net.xy[:n_graph]).query(pts)
    exit_node, exit_m = node[:, None].copy(), access_m[:, None].copy()

    if "compound_id" in b.columns:
        compound = np.array([clean_id(c) for c in b["compound_id"]], dtype=object)
    else:
        compound = np.full(len(b), "", dtype=object)
    in_compound = compound != ""
    if "compound_id" not in b.columns or (in_compound.any() and net.gate_compound is None):
        warnings.warn("compound data missing (buildings' compound_id or the gates' "
                      "compound_id): every building leaves by its nearest node")
    elif in_compound.any():
        exit_node, exit_m = _gate_exits(net, pts, compound, node, access_m)

    return Assignment(
        bldg_id=b["bldg_id"].to_numpy(), commuters=b["est_commuters"].fillna(0).to_numpy(float),
        compound_id=compound, node=node, access_m=access_m,
        exit_node=exit_node, exit_m=exit_m, xy=pts)


def compound_gaps(net: Network, buildings) -> list:
    """What's missing for walled compounds to be modeled, as plain sentences.

    Empty when buildings carry compound_id, some are in compounds, and every such
    compound has a gate node with the same compound_id. Otherwise assign_buildings
    falls back to nearest nodes (or strands a gateless compound), which a real
    run should not do silently."""
    if "compound_id" not in buildings.columns:
        return ["buildings_3d.gpkg has no compound_id column: walled compounds can't be "
                "modeled, every building would leave by its nearest node"]
    compounds = {clean_id(c) for c in buildings["compound_id"]} - {""}
    if not compounds:
        return ["no building has a compound_id: walled compounds can't be modeled"]
    if net.gate_compound is None:
        return ["no gate node in ground_graph.graphml carries a compound_id: every "
                "building would leave by its nearest node"]
    no_gate = sorted(compounds - set(net.gate_compound[net.is_gate]))
    if no_gate:
        shown = ", ".join(no_gate[:10]) + (f" and {len(no_gate) - 10} more"
                                           if len(no_gate) > 10 else "")
        return [f"{len(no_gate)} compound(s) have no gate node in the graph, so their "
                f"buildings can't reach the station: {shown}"]
    return []


def _gate_exits(net, pts, compound, node, access_m):
    """Ways out for every building: its nearest node, or its compound's gates."""
    gates = {cid: np.flatnonzero(net.is_gate & (net.gate_compound == cid))
             for cid in set(compound) - {""}}
    width = max([1] + [len(g) for g in gates.values()])
    exit_node = np.full((len(pts), width), -1)
    exit_m = np.full((len(pts), width), np.inf)
    exit_node[:, 0], exit_m[:, 0] = node, access_m
    for cid, g in gates.items():
        rows = np.flatnonzero(compound == cid)
        exit_node[rows], exit_m[rows] = -1, np.inf         # never the nearest node
        exit_node[rows, :len(g)] = g
        exit_m[rows, :len(g)] = np.linalg.norm(pts[rows][:, None] - net.xy[g][None], axis=2)
    no_gate = sorted(cid for cid, g in gates.items() if len(g) == 0)
    if no_gate:
        warnings.warn(f"compounds {no_gate} have no gate in the graph: "
                      f"their buildings can't reach the station")
    return exit_node, exit_m


# ---------------------------------------------------------------------------
# Riders for one bundle of fixes
# ---------------------------------------------------------------------------

@dataclass
class DemandResult:
    fix_ids: list                 # fixes actually applied (unknown/rejected ids dropped)
    riders: float                 # daily riders (time-weighted)
    riders_by_time: dict          # "08:00" -> riders in that slot
    riders_by_persona: dict       # captive / choice / wheelchair / evening_female, daily
    unlocked: float               # riders - riders with no fixes
    unlocked_by_persona: dict     # choice is what metrics.py turns into cars removed
    scooter_riders: float         # daily riders whose best route rides a scooter
    jaywalk_exposure: float       # daily captive riders x jaywalk links on their route
    jaywalks_per_trip: float      # jaywalks per captive trip, riders held at no-fix numbers
    jaywalk_risk_cut_pct: float   # % drop vs no fixes (can be < 0); None if no baseline jaywalking
    access_15m_pct: dict          # std_08, std_13, fem_19, whl_13 (web contract keys)
    # Per building (same order as the buildings table), for the web heatmap:
    T: dict                       # (persona, time) -> perceived minutes, inf = no route
    P: dict                       # (persona, time) -> chance of riding
    jaywalks: dict                # (captive, time) -> jaywalk links on the route, -1 = no route
    building_riders: np.ndarray   # daily riders from each building
    shuttle_loads: dict = field(default_factory=dict)


def evaluate(cost_model: CostModel, assignment: Assignment, active_fix_ids=(),
             params: Params = None, *, stop_requests=None) -> DemandResult:
    """Riders, jaywalking and 15-minute access with these fixes switched on.

    The no-fix baseline is computed once per CostModel and cached on the assignment.
    Pass an empty dict as stop_requests to collect pre-capacity requests by
    line, time and boarding stop in driving order for a separate queue replay.
    """
    p = params or cost_model.p
    if p != cost_model.p:
        raise ValueError("evaluate() needs the Params the CostModel was built with")
    base = assignment.baseline.get(cost_model)
    if base is None:
        base = _demand(cost_model, assignment, None, p, baseline=None)
        assignment.baseline[cost_model] = base
    fixes = cost_model.overrides(active_fix_ids)
    if not fixes.used:
        return base
    return _demand(cost_model, assignment, fixes, p, baseline=base, stop_requests=stop_requests)


def _run_of(p: Params, persona: str, time: str) -> tuple:
    """Which routing serves this persona at this time: its own, or its only one
    (wheelchair users are routed at 13:30 only)."""
    if (persona, time) in p.route_runs:
        return persona, time
    return next(run for run in p.route_runs if run[0] == persona)


def _shares(p: Params) -> dict:
    """time -> persona -> fraction of a building's commuters walking as that persona."""
    whl, cap, fem = p.share["wheelchair"], p.share["captive"], p.share["evening_female"]
    std = 1 - whl
    evening = _run_of(p, "evening_female", "")[1]
    out = {}
    for t in p.time_weight:
        f = fem if t == evening else 0.0       # women walk as evening_female at 19:30 only
        out[t] = {"captive": std * (1 - f) * cap, "choice": std * (1 - f) * (1 - cap),
                  "wheelchair": whl, "evening_female": std * f}
    return out


def _exits(a: Assignment, fixes) -> tuple:
    """(exit_node, exit_m) with the bundle's new gates added as extra columns.

    A new gate is one more way out for its compound's buildings only: the
    straight line to the wall opening (x detour later, like every exit), then
    the time of the street node just outside it."""
    gates = [] if fixes is None else fixes.gates
    if not gates:
        return a.exit_node, a.exit_m
    node = np.full((len(a.node), len(gates)), -1)
    meters = np.full((len(a.node), len(gates)), np.inf)
    for k, g in enumerate(gates):
        rows = (a.compound_id == g["compound_id"]) & (g["compound_id"] != "")
        node[rows, k] = g["node"]
        meters[rows, k] = np.linalg.norm(a.xy[rows] - g["xy"], axis=1)
    return np.hstack([a.exit_node, node]), np.hstack([a.exit_m, meters])


def _building_route(exits: tuple, route: RouteResult, speed: float, detour: float, lines=None,
                    boarding=None):
    """Per building: T (best way out), whether that route scoots, and its jaywalks."""
    exit_node, exit_m = exits
    ok = exit_node >= 0
    node = np.where(ok, exit_node, 0)
    t = np.where(ok, exit_m * detour / speed + route.time[node], np.inf)
    best = np.argmin(t, axis=1)
    rows = np.arange(len(t))
    T, chosen = t[rows, best], node[rows, best]
    reached = np.isfinite(T)
    if lines is not None:
        for cid, mask in route.shuttle.items():
            lines[cid] = reached & mask[chosen]
            if boarding is not None:
                # A terminal source is appended to each line. The penultimate
                # node on the selected path is its actual boarding stop.
                starts, inverse = np.unique(chosen[lines[cid]], return_inverse=True)
                boarding[cid] = np.array([route.path(int(s))[-2] for s in starts], dtype=int)[inverse]
    via = reached & route.via_scooter[chosen]
    jay = None if route.jaywalks is None else np.where(reached, route.jaywalks[chosen], -1)
    return T, via, jay


def _demand(cm: CostModel, a: Assignment, fixes, p: Params, baseline, stop_requests=None) -> DemandResult:
    """Allocate seats to all would-be boarders, including existing rail riders.

    Demand is split across the service windows by time_weight. If a line fills,
    each interested group gets the same served fraction. Others reconsider rail
    using their best non-shuttle route. No extra fleet is assumed for transfers.
    """
    exits = _exits(a, fixes)
    n = a.commuters
    services = {k: cm.services[k] for k in (fixes.used if fixes else ()) if k in cm.services}
    no_ev = cm.overrides([k for k in fixes.used if k not in services]) if services else fixes
    loads = {cid: {} for cid in services}
    routes, fallback, T, P, jay = {}, {}, {}, {}, {}
    boardings = {}
    if stop_requests is not None:
        for cid, service in services.items():
            stop_requests[cid] = {t: np.zeros(len(service.stops)) for t in p.shuttle_hours}
    access, by_time, by_persona = {}, {}, dict.fromkeys(REPORTED, 0.)
    building = np.zeros(len(n))
    scooter = exposure = held_jaywalks = held_trips = 0.

    def alternatives(run, walk_only, without_ev=False):
        cache = fallback if without_ev else routes
        key = (run, walk_only)
        if key not in cache:
            line = {}
            route = cm.demand_route(*run, no_ev if without_ev else fixes, walk_only=walk_only)
            trace = None
            if stop_requests is not None and not without_ev:
                trace = boardings[key] = {}
            t, via, crossings = _building_route(exits, route, p.speed_of(run[0]), p.detour_factor, line, trace)
            cache[key] = (t, logit(t, p), via, crossings, line)
        return cache[key]

    for time, shares in _shares(p).items():
        weight = p.time_weight[time]
        requests = dict.fromkeys(services, 0.)
        groups = []
        for persona, share in shares.items():
            run = _run_of(p, persona, time)
            if share == 0 and run != (persona, time):
                continue
            willing = p.scooter_willing if (fixes and fixes.docks.size and persona in p.scooter_personas) else 1.
            for walk_only, fraction in ((False, willing), (True, 1 - willing)):
                if walk_only and not fraction:
                    continue
                option = alternatives(run, walk_only)
                t, prob, via, crossings, lines = option
                if not walk_only:
                    T[run] = t  # offered journey time, before allocation
                    if crossings is not None:
                        jay[run] = crossings
                for cid, mask in lines.items():
                    requests[cid] += weight * share * fraction * float(n[mask] @ prob[mask])
                    if stop_requests is not None:
                        stops = boardings[run, walk_only][cid]
                        mass = weight * share * fraction * n[mask] * prob[mask]
                        for j, node in enumerate(services[cid].stops):
                            stop_requests[cid][time][j] += mass[stops == node].sum()
                groups.append((run, walk_only, fraction, share, option))

        rejected = {}
        for cid, requested in requests.items():
            seats = 0.0 if services[cid].peak_only and time == "13:30" else services[cid].seats_per_hour * p.shuttle_hours[time]
            if seats < 0:
                raise ValueError('Negative shuttle service window')
            served = min(requested, seats)
            loads[cid][time] = dict(requested=requested, seats=seats, served=served)
            if requested > served + 1e-9:
                rejected[cid] = 1 - served / requested

        slot = 0.
        for run, walk_only, fraction, share, option in groups:
            t, prob, via, crossings, lines = option
            hit = (t <= p.access_minutes).astype(float)
            scooting = prob * via
            if crossings is not None:
                count = np.maximum(crossings, 0)
                risk = prob * count
            if rejected:
                denied = sum((ratio * lines[cid] for cid, ratio in rejected.items() if cid in lines), np.zeros(len(n)))
                if denied.any():
                    alt_t, alt_p, alt_via, alt_jay, _ = alternatives(run, walk_only, True)
                    def blend(first, other):
                        return (1 - denied) * first + denied * other
                    prob = blend(prob, alt_p)
                    hit = blend(hit, alt_t <= p.access_minutes)
                    scooting = blend(scooting, alt_p * alt_via)
                    if crossings is not None:
                        count = blend(count, np.maximum(alt_jay, 0))
                        risk = blend(risk, alt_p * np.maximum(alt_jay, 0))
            # Reused wheelchair route has a different seat pool in each window.
            if run[1] == time:
                P[run] = P.get(run, 0.) + fraction * prob
                access[run] = access.get(run, 0.) + fraction * hit
            users = n * share * fraction
            riders = users * prob
            total = float(riders.sum())
            slot += total
            by_persona[run[0]] += weight * total
            building += weight * riders
            scooter += weight * float(users @ scooting)
            if crossings is not None:
                exposure += weight * float(users @ risk)
                original = users * (prob if baseline is None else baseline.P[run])
                held_jaywalks += weight * float(original @ count)
                held_trips += weight * float(original.sum())
        by_time[time] = slot
    riders = sum(p.time_weight[t] * by_time[t] for t in by_time)

    base_riders, base_by, base_exposure = ((riders, by_persona, exposure) if baseline is None
                                           else (baseline.riders, baseline.riders_by_persona,
                                                 baseline.jaywalk_exposure))
    cut = 100 * (base_exposure - exposure) / base_exposure if base_exposure > 0 else None
    return DemandResult(
        fix_ids=[] if fixes is None else list(fixes.used),
        riders=riders, riders_by_time=by_time, riders_by_persona=by_persona,
        unlocked=riders - base_riders,
        unlocked_by_persona={k: by_persona[k] - base_by[k] for k in REPORTED},
        scooter_riders=scooter, jaywalk_exposure=exposure,
        jaywalks_per_trip=held_jaywalks / held_trips if held_trips > 0 else 0.0,
        jaywalk_risk_cut_pct=cut,
        access_15m_pct=_access(access, n, p), T=T, P=P, shuttle_loads=loads,
        jaywalks=jay,
        building_riders=building)


def _access(hit, n, p):
    """Share meeting the threshold, after scooter willingness and seat allocation."""
    cap, total = p.share["captive"], n.sum()
    pct = lambda x: float(100 * (n @ x) / total) if total > 0 else 0.
    std = lambda t: cap * hit["captive", t] + (1 - cap) * hit["choice", t]
    return {"std_08": pct(std("08:00")), "std_13": pct(std("13:30")),
            "fem_19": pct(hit["evening_female", "19:30"]), "whl_13": pct(hit["wheelchair", "13:30"])}
