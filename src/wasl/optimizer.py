"""Which audited fixes to build for each budget.

THE OBJECTIVE
-------------
For a bundle S of fixes we score

    J(S) = unlocked riders
         + gamma_eq   x (unlocked wheelchair riders + unlocked evening_female riders)
         + gamma_safe x (jaywalk exposure with no fixes - jaywalk exposure with S)

The first part is new monorail riders. The second counts the riders the street
treats worst a second time (equity). The third rewards fewer jaywalks, and goes
negative if a bundle brings in riders who still jaywalk. gamma_eq = 1.0 and
gamma_safe = 0.5 are ASSUMPTIONS, not measurements. They are reported as such,
and the gamma check re-picks every winner with both at 0 and both doubled. The
three parts are always reported separately as well as J.

THE RULES A BUNDLE MUST KEEP
----------------------------
* only audited candidates (audit_pass true) that snap and have a valid cost_egp;
* total cost_egp within the budget;
* no two new crossings within 200 m of each other.

THE SEARCH
----------
1. Exhaustive. List every bundle that keeps the rules at the LARGEST budget,
   and score each one exactly once (cached by its set of ids). Budgets are
   nested, so the winner of each smaller budget is simply the best listed
   bundle that fits it.
2. Fallback, if there are more than params.max_exhaustive such bundles: start
   from the naive pick (or the previous budget's winner, if better) and improve
   it greedily: add, drop or swap one fix while J goes up. It starts from naive,
   so it can never do worse than naive.

THE NAIVE PLANNER WE COMPARE AGAINST
------------------------------------
Ranks fixes by their J alone divided by their cost, and buys them in that
order while they fit. It can't see that two fixes help more together.

ALSO PRODUCED
-------------
corridor ranking (each crossing alone, and swapped into the headline bundle),
the synergy trio (all 8 on/off subsets), connector routes for the map, and
robustness, in two separate checks:
  * demand: 50 worlds with every Params magnitude +-25% (costs fixed), each
    re-routed, re-scoring only a shortlist of the base run's best bundles;
  * cost: 1,000 draws of each cost_egp x U(0.75, 1.25) (demand fixed), re-picked
    from the base run's cache with no routing at all.
"""

from dataclasses import dataclass, field
from itertools import combinations, product
import logging

import numpy as np
from pyproj import Transformer
from shapely.geometry import LineString, Point

from wasl.demand import Assignment, DemandResult, assign_buildings, evaluate
from wasl.graph import CRS, CostModel, candidate_cost
from wasl.params import Params

log = logging.getLogger(__name__)
_TO_UTM = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
_TO_WGS = Transformer.from_crs(CRS, "EPSG:4326", always_xy=True)


# ---------------------------------------------------------------------------
# Scores: the few numbers we keep per bundle (not the per-building arrays)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Score:
    """What we keep of a DemandResult. Small, so thousands of bundles fit in memory."""
    riders: float
    unlocked: float
    unlocked_by_persona: dict
    exposure: float
    jaywalk_risk_cut_pct: float
    jaywalks_per_trip: float
    access_15m_pct: dict
    scooter_riders: float

    @classmethod
    def of(cls, r: DemandResult) -> "Score":
        return cls(r.riders, r.unlocked, dict(r.unlocked_by_persona), r.jaywalk_exposure,
                   r.jaywalk_risk_cut_pct, r.jaywalks_per_trip, dict(r.access_15m_pct),
                   r.scooter_riders)


def objective(s: Score, base: Score, gamma_eq: float, gamma_safe: float) -> dict:
    """The three parts of J, and J itself (see the module docstring)."""
    equity = s.unlocked_by_persona["wheelchair"] + s.unlocked_by_persona["evening_female"]
    safety = base.exposure - s.exposure
    return dict(unlocked=s.unlocked, equity=equity, safety=safety,
                J=s.unlocked + gamma_eq * equity + gamma_safe * safety)


def _crossings_too_close(candidates: list, min_m: float) -> set:
    """Pairs of crossing ids (frozensets) whose lines come within min_m meters."""
    def shape(c):
        pts = [_TO_UTM.transform(*xy) for xy in c.get("coords_wgs84") or []]
        return LineString(pts) if len(pts) >= 2 else Point(_TO_UTM.transform(c["lon"], c["lat"]))
    xs = [(c["id"], shape(c)) for c in candidates if c["category"] == "crossing"]
    return {frozenset((a, b)) for (a, ga), (b, gb) in combinations(xs, 2)
            if ga.distance(gb) < min_m}


class _TooMany(Exception):
    pass


# ---------------------------------------------------------------------------
# The optimizer: scores bundles (cached) and searches them
# ---------------------------------------------------------------------------

class Optimizer:
    """One world (a CostModel, its Params, and the candidates' costs)."""

    def __init__(self, model: CostModel, assignment: Assignment, candidates: list,
                 params: Params = None, costs: dict = None):
        self.model, self.assignment = model, assignment
        self.p = params or model.p
        self.candidates = candidates
        self.order = {c["id"]: k for k, c in enumerate(candidates)}      # file order
        self.category = {c["id"]: c["category"] for c in candidates}
        self.audited = [c["id"] for c in candidates
                        if c.get("audit_pass") and c["id"] in model.fixes]
        # Only the fixes that can be picked (approved, snapped, valid cost: model.fixes
        # holds no others), so a rejected site's cost_egp, maybe null, is never read.
        self.cost = costs or {c["id"]: candidate_cost(c) for c in candidates
                              if c["id"] in self.audited}
        self.too_close = _crossings_too_close(candidates, self.p.min_crossing_spacing_m)
        self.cache = {}                       # frozenset of ids -> Score

    # --- scoring ------------------------------------------------------------------
    def score(self, ids) -> Score:
        key = frozenset(ids)
        if key not in self.cache:
            self.cache[key] = Score.of(evaluate(self.model, self.assignment, self.sorted(key),
                                                self.p))
        return self.cache[key]

    def parts(self, ids, gamma: tuple = None) -> dict:
        g_eq, g_safe = gamma or (self.p.gamma_eq, self.p.gamma_safe)
        return objective(self.score(ids), self.score(()), g_eq, g_safe)

    def J(self, ids, gamma: tuple = None) -> float:
        return self.parts(ids, gamma)["J"]

    def rank_key(self, ids, gamma: tuple = None):
        """Sort key: best J first; ties go to the cheaper, then smaller, bundle."""
        ids = frozenset(ids)
        return (-round(self.J(ids, gamma), 9), self.bundle_cost(ids), len(ids), self.sorted(ids))

    def best(self, bundles, gamma: tuple = None) -> frozenset:
        return min(bundles, key=lambda b: self.rank_key(b, gamma))

    # --- the rules ------------------------------------------------------------------
    def sorted(self, ids) -> list:
        return sorted(ids, key=lambda i: self.order[i])

    def bundle_cost(self, ids) -> float:
        return float(sum(self.cost[i] for i in ids))

    def spaced(self, ids) -> bool:
        return not any(frozenset(pair) in self.too_close for pair in combinations(ids, 2))

    def fits(self, ids, budget: float) -> bool:
        return self.bundle_cost(ids) <= budget + 1e-6 and self.spaced(ids)

    def feasible_bundles(self, budget: float, limit: int = None):
        """Every rule-keeping bundle within budget (the empty one included), or None
        if there are more than `limit`. Cheapest-first order lets us stop a branch
        as soon as the next fix is over budget."""
        ids = sorted(self.audited, key=lambda i: (self.cost[i], self.order[i]))
        out = []

        def grow(start, chosen, spent):
            out.append(frozenset(chosen))
            if limit is not None and len(out) > limit:
                raise _TooMany
            for k in range(start, len(ids)):
                c = ids[k]
                if spent + self.cost[c] > budget + 1e-6:
                    break                              # the rest cost even more
                if self.spaced(chosen + [c]):
                    grow(k + 1, chosen + [c], spent + self.cost[c])

        try:
            grow(0, [], 0.0)
        except _TooMany:
            return None
        return out

    # --- naive planner --------------------------------------------------------------
    def naive(self, budget: float) -> frozenset:
        """Buy fixes by standalone J per EGP while they fit (skipping ones that don't)."""
        ratio = lambda i: self.J({i}) / self.cost[i] if self.cost[i] > 0 else np.inf
        chosen = []
        for i in sorted(self.audited, key=lambda i: (-ratio(i), self.order[i])):
            if self.fits(chosen + [i], budget):
                chosen.append(i)
        return frozenset(chosen)

    # --- search ---------------------------------------------------------------------
    def search(self) -> tuple:
        """({budget: winning bundle}, "exhaustive" | "local_search", feasible count or None)."""
        tiers = sorted(self.p.budget_tiers)
        bundles = self.feasible_bundles(tiers[-1], limit=self.p.max_exhaustive)
        if bundles is not None:
            log.info("optimizer: exhaustive search over %d bundles", len(bundles))
            for b in bundles:
                self.score(b)
            winners = {t: self.best([b for b in bundles if self.fits(b, t)]) for t in tiers}
            return winners, "exhaustive", len(bundles)

        log.info("optimizer: more than %d bundles, greedy + 1-swap local search from naive",
                 self.p.max_exhaustive)
        winners, previous = {}, frozenset()
        for t in tiers:                       # previous winner still fits: keeps tiers nested
            winners[t] = previous = self.local_search(t, self.best([self.naive(t), previous]))
        return winners, "local_search", None

    def local_search(self, budget: float, start: frozenset) -> frozenset:
        """Best single add, drop or swap, repeated while J improves."""
        current = frozenset(start)
        while True:
            outside = [i for i in self.audited if i not in current]
            moves = ([current | {i} for i in outside] + [current - {i} for i in current]
                     + [(current - {o}) | {i} for o in current for i in outside])
            better = [m for m in moves if self.fits(m, budget)
                      and self.rank_key(m) < self.rank_key(current)]
            if not better:
                return current
            current = self.best(better)

    # --- outputs ----------------------------------------------------------------------
    def tier(self, budget: float, wasl: frozenset) -> "TierResult":
        naive = self.naive(budget)
        s, n = self.score(wasl), self.score(naive)
        standalone = sum(self.score({i}).unlocked for i in wasl)
        return TierResult(
            budget_egp=budget, wasl_selected=self.sorted(wasl),
            wasl_cost_egp=self.bundle_cost(wasl), wasl_unlocked_riders=s.unlocked,
            wasl_objective=self.parts(wasl), wasl_unlocked_by_persona=s.unlocked_by_persona,
            wasl_scooter_riders=s.scooter_riders,
            naive_selected=self.sorted(naive), naive_cost_egp=self.bundle_cost(naive),
            naive_unlocked_riders=n.unlocked, naive_objective=self.parts(naive),
            naive_unlocked_by_persona=n.unlocked_by_persona,
            synergy_bonus_riders=s.unlocked - standalone,
            vs_naive_pct=100 * (s.unlocked - n.unlocked) / n.unlocked if n.unlocked else None,
            jaywalk_risk_cut_pct=s.jaywalk_risk_cut_pct, jaywalks_per_trip=s.jaywalks_per_trip,
            access_15m_pct=s.access_15m_pct,
            connector_routes_geojson=connector_routes(self.model, self.sorted(wasl)))

    def corridor_ranking(self, headline: frozenset) -> list:
        """Every crossing alone, and swapped into the headline bundle (see module docstring)."""
        mine = [i for i in headline if self.category[i] == "crossing"]
        budget = self.p.headline_budget
        unsnapped = {f["id"]: f["reason"] for f in self.model.snap_failures}
        rows, excluded = [], []
        for c in self.candidates:
            if c["category"] != "crossing":
                continue
            cid = c["id"]
            if cid not in self.audited:
                # Rejected or excluded: no cost (it may be null in the file; never read).
                blank = dict(id=cid, cost_egp=None, standalone_riders=None,
                             standalone_J=None, swap_J=None, bundle_rank=None)
                if cid in unsnapped:          # passed the audit, but not on the map
                    excluded.append(dict(blank, audit_pass=True,
                                         note=f"excluded: {unsnapped[cid]}"))
                else:
                    rows.append(dict(blank, audit_pass=False,
                                     note=c.get("audit_evidence", "rejected in audit")))
                continue
            row = dict(id=cid, audit_pass=True, cost_egp=self.cost[cid],
                       standalone_riders=self.score({cid}).unlocked,
                       standalone_J=self.J({cid}), swap_J=None, bundle_rank=None, note="")
            if cid in headline:
                row["swap_J"] = self.J(headline)
            elif not mine:
                row["note"] = "headline bundle has no crossing to swap"
            else:
                swaps = [(headline - {m}) | {cid} for m in mine]
                ok = [s for s in swaps if self.fits(s, budget)]
                if ok:
                    row["swap_J"] = max(self.J(s) for s in ok)
                elif all(self.spaced(s) for s in swaps):
                    row["note"] = "over budget"
                else:
                    row["note"] = f"within {self.p.min_crossing_spacing_m:.0f} m of another crossing"
            rows.append(row)

        scored = sorted((r for r in rows if r["swap_J"] is not None), key=lambda r: -r["swap_J"])
        for k, r in enumerate(scored, 1):
            r["bundle_rank"] = k
            r["note"] = (f"best of {len(scored)} audited sites" if k == 1
                         else f"rank {k} of {len(scored)} audited sites")
        unranked = sorted((r for r in rows if r["audit_pass"] and r["swap_J"] is None),
                          key=lambda r: -r["standalone_J"])
        return scored + unranked + excluded + [r for r in rows if not r["audit_pass"]]

    def synergy_trio(self, winners: dict) -> dict:
        """The 3 fixes of the winning bundle that gain most from each other."""
        bundle = winners[self.p.headline_budget]
        if len(bundle) < 3:
            bundle = winners[max(winners)]
        items = self.sorted(bundle)
        alone = lambda ids: sum(self.score({i}).unlocked for i in ids)
        synergy = lambda ids: self.score(ids).unlocked - alone(ids)
        trio = list(max(combinations(items, min(3, len(items))), key=synergy, default=()))
        subsets = {}
        for on in product((False, True), repeat=len(trio)):
            ids = [i for i, flag in zip(trio, on) if flag]
            subsets["+".join(ids) or "none"] = self.score(ids).unlocked
        return dict(ids=trio, subsets=subsets, sum_of_standalones=alone(trio),
                    joint=self.score(trio).unlocked, synergy=synergy(trio))

    def gamma_sensitivity(self, winners: dict) -> dict:
        """Re-pick every winner from the cache with other gammas. No new routing."""
        g_eq, g_safe = self.p.gamma_eq, self.p.gamma_safe
        out = {}
        for name, gamma in (("zero", (0.0, 0.0)), ("double", (2 * g_eq, 2 * g_safe))):
            out[name] = {"gamma_eq": gamma[0], "gamma_safe": gamma[1], "tiers": {}}
            for t, won in winners.items():
                pick = self.best([b for b in self.cache if self.fits(b, t)], gamma)
                out[name]["tiers"][t] = dict(winner=self.sorted(pick), changed=pick != won)
        return out


# ---------------------------------------------------------------------------
# Connector routes for the web map
# ---------------------------------------------------------------------------

def connector_routes(model: CostModel, ids) -> list:
    """GeoJSON LineStrings (WGS84 [lon, lat]) from each active dock to the station.

    One choice-rider routing at 08:00 with the bundle on; the route is traced
    back from the dock through the predecessor tree, and each step is drawn with
    the exact link the routing picked (two links can join the same two nodes).
    Empty list if no dock. Properties: from (the dock's id), via (the first new
    crossing on the way, or None), to ("station"), mode ("e-scooter" or "walk"),
    minutes, and the older id / via_scooter.
    """
    fixes = model.overrides(ids)
    if fixes.docks.size == 0:
        return []
    net = model.net
    n = net.n_nodes
    route = model.route_times("choice", "08:00", fixes)
    crossing_ids = {c["fix_id"] for c in fixes.crossings}
    features = []
    for cid in fixes.used:
        for dock in model.fixes[cid].docks:
            if not np.isfinite(route.time[dock]):
                continue                             # no way to the station at all
            path = route.path(int(dock))
            coords, via = [tuple(net.xy[path[0] % n])], []
            for a, b in zip(path, path[1:]):
                e = route.edge_between(a, b)
                if e < 0:
                    continue                         # a dock link: same spot, other layer
                geom, fix_id = model.link(fixes, e)
                coords += _leg(geom, net.xy[a % n], net.xy[b % n])[1:]
                if fix_id in crossing_ids:
                    via.append(fix_id)
            lonlat = [list(_TO_WGS.transform(x, y)) for x, y in coords]
            scoots = bool(route.via_scooter[dock])
            features.append(dict(
                type="Feature", geometry=dict(type="LineString", coordinates=lonlat),
                properties={"from": cid, "via": via[0] if via else None, "to": "station",
                            "mode": "e-scooter" if scoots else "walk",
                            "minutes": float(route.time[dock]), "id": cid,
                            "via_scooter": scoots}))
    return features


def _leg(geom, a_xy, b_xy) -> list:
    """Points of one hop from a to b, along the link's real shape."""
    pts = list(geom.coords)
    if np.hypot(*(np.array(pts[0]) - a_xy)) > np.hypot(*(np.array(pts[-1]) - a_xy)):
        pts.reverse()
    return pts


# ---------------------------------------------------------------------------
# Robustness: does the pick survive if demand, or costs, are 25% off?
# ---------------------------------------------------------------------------

def _overlap(a: frozenset, b: frozenset) -> float:
    """Jaccard overlap of two bundles (two empty bundles agree fully)."""
    return len(a & b) / len(a | b) if a | b else 1.0


def demand_retention(opt: Optimizer, winners: dict, net, buildings, n_draws: int = None,
                     seed: int = 0, top_k: int = None) -> dict:
    """Costs FIXED, every Params magnitude perturbed +-25%: re-route and re-score.

    Each draw builds a new CostModel and assignment with params.perturbed(rng),
    then picks the best bundle from a shortlist (the base run's top bundles per
    budget). The full search is never re-run per draw. Costs don't move, so a
    bundle that fit its budget still does.
    """
    p = opt.p
    n_draws = p.robustness_draws if n_draws is None else n_draws
    top_k = p.robustness_top_k if top_k is None else top_k
    shortlist = {frozenset()}
    for t in winners:
        affordable = [b for b in opt.cache if opt.fits(b, t)]
        shortlist |= set(sorted(affordable, key=opt.rank_key)[:top_k])

    rng = np.random.default_rng(seed)
    kept, overlap, ge_naive = (dict.fromkeys(winners, 0.0) for _ in range(3))
    for _ in range(n_draws):
        pd = p.perturbed(rng)
        world = Optimizer(CostModel(net, pd, opt.candidates),
                          assign_buildings(net, buildings, pd), opt.candidates, pd, opt.cost)
        for t, base_win in winners.items():
            win = world.best([b for b in shortlist if world.fits(b, t)])
            kept[t] += win == base_win
            overlap[t] += _overlap(win, base_win)
            ge_naive[t] += world.J(win) >= world.J(world.naive(t)) - 1e-9
    share = lambda x: x / n_draws if n_draws else 0.0
    return dict(
        perturbation="every Params magnitude +-25%, costs fixed (re-routed)",
        n_draws=n_draws, seed=seed, shortlist_size=len(shortlist),
        tiers={t: dict(exact_retention_pct=100 * share(kept[t]), mean_jaccard=share(overlap[t]),
                       wasl_ge_naive_pct=100 * share(ge_naive[t])) for t in winners})


def cost_retention(opt: Optimizer, winners: dict, n_draws: int = None, seed: int = 0) -> dict:
    """Demand FIXED, each cost_egp x U(0.75, 1.25): re-pick from the base cache.

    No routing at all: the bundles' J doesn't depend on cost, so every draw just
    re-checks which cached bundles still fit each budget and takes the best.
    (Only bundles that fit the largest budget at base cost are in the cache.)
    """
    p = opt.p
    n_draws = p.cost_draws if n_draws is None else n_draws
    bundles = list(opt.cache)
    ids = opt.sorted(set().union(*bundles))
    member = np.array([[i in b for i in ids] for b in bundles], dtype=float)
    J = np.array([round(opt.J(b), 9) for b in bundles])
    base_cost = np.array([opt.cost[i] for i in ids])
    spaced = np.array([opt.spaced(b) for b in bundles])

    rng = np.random.default_rng(seed)
    kept, overlap = dict.fromkeys(winners, 0.0), dict.fromkeys(winners, 0.0)
    for _ in range(n_draws):
        cost = member @ (base_cost * rng.uniform(1 - p.cost_spread, 1 + p.cost_spread, len(ids)))
        for t, base_win in winners.items():
            ok = np.flatnonzero(spaced & (cost <= t + 1e-6))
            tied = ok[J[ok] == J[ok].max()]                  # same tie-break as the search
            win = bundles[min(tied, key=lambda k: (cost[k], len(bundles[k]),
                                                  opt.sorted(bundles[k])))]
            kept[t] += win == base_win
            overlap[t] += _overlap(win, base_win)
    share = lambda x: x / n_draws if n_draws else 0.0
    return dict(
        perturbation=f"each cost_egp x U({1 - p.cost_spread:.2f}, {1 + p.cost_spread:.2f}), "
                     f"demand fixed (no routing)",
        n_draws=n_draws, seed=seed, pool_size=len(bundles),
        tiers={t: dict(exact_retention_pct=100 * share(kept[t]), mean_jaccard=share(overlap[t]))
               for t in winners})


# ---------------------------------------------------------------------------
# One call that runs everything
# ---------------------------------------------------------------------------

@dataclass
class TierResult:
    budget_egp: float
    wasl_selected: list
    wasl_cost_egp: float
    wasl_unlocked_riders: float
    wasl_objective: dict              # unlocked / equity / safety / J
    wasl_unlocked_by_persona: dict    # for metrics.py: choice riders -> cars removed
    wasl_scooter_riders: float
    naive_selected: list
    naive_cost_egp: float
    naive_unlocked_riders: float
    naive_objective: dict
    naive_unlocked_by_persona: dict
    synergy_bonus_riders: float       # wasl unlocked - sum of its fixes' standalone unlocked
    vs_naive_pct: float               # None if naive unlocks nobody
    jaywalk_risk_cut_pct: float
    jaywalks_per_trip: float
    access_15m_pct: dict
    connector_routes_geojson: list


@dataclass
class OptimizerResult:
    search_path: str                  # "exhaustive" | "local_search"
    n_feasible: int                   # bundles listed (None on the local-search path)
    n_evaluated: int                  # distinct bundles scored
    assumptions: dict                 # the gammas: assumed, not measured
    baseline: dict
    corridor_ranking: list
    budgets: list                     # TierResult per budget tier, smallest first
    synergy_trio: dict
    robustness: dict
    gamma_sensitivity: dict
    winners: dict = field(repr=False, default=None)    # budget -> frozenset


def optimize(net, buildings, candidates: list, params: Params = None, n_draws: int = None,
             seed: int = 0, top_k: int = None, n_cost_draws: int = None) -> OptimizerResult:
    """Search, then every output. n_draws / n_cost_draws default to params (50 / 1,000)."""
    p = params or Params()
    if p.headline_budget not in p.budget_tiers:
        raise ValueError("headline_budget must be one of budget_tiers")
    opt = Optimizer(CostModel(net, p, candidates), assign_buildings(net, buildings, p),
                    candidates, p)
    winners, path, n_feasible = opt.search()
    base = opt.score(())
    return OptimizerResult(
        search_path=path, n_feasible=n_feasible, n_evaluated=len(opt.cache),
        assumptions=dict(gamma_eq=p.gamma_eq, gamma_safe=p.gamma_safe,
                         note="assumed weights, not measured: see gamma_sensitivity"),
        baseline=dict(riders=base.riders, access_15m_pct=base.access_15m_pct,
                      jaywalk_exposure=base.exposure, jaywalks_per_trip=base.jaywalks_per_trip),
        corridor_ranking=opt.corridor_ranking(winners[p.headline_budget]),
        budgets=[opt.tier(t, winners[t]) for t in sorted(winners)],
        synergy_trio=opt.synergy_trio(winners),
        robustness=dict(
            demand_retention=demand_retention(opt, winners, net, buildings, n_draws, seed, top_k),
            cost_retention=cost_retention(opt, winners, n_cost_draws, seed)),
        gamma_sensitivity=opt.gamma_sensitivity(winners),
        winners=winners)
