"""What a bundle is worth: cars off the road, CO2, ticket money and payback.

Plain arithmetic on the optimizer's results. No routing. Per bundle:

    cars removed per day   = unlocked choice riders x car shift share (0.55)
    car trips avoided/day  = cars removed per day x trips per rider per day (2)
    CO2 tonnes per year    = car trips avoided/day x one-way car trip km (20)
                             x gCO2 per km (170) x working days per year (260) / 1,000,000
    monthly fare revenue   = unlocked riders x trips per day x fare (EGP 10)
                             x working days per month (22)
    payback months         = bundle cost / monthly fare revenue
                             (also with the full EGP 20 ticket: payback_months_upper)
    EGP per rider          = bundle cost / unlocked riders

ASSUMPTION: the monorail's extra emissions per new rider are 0, because the
trains run on the same timetable either way.

Where nobody is unlocked, every "per" answer is None, never inf or NaN.
All numbers live in params.py (params.metrics).

metric_ranges() adds a 5th-95th percentile band to four of these numbers by
redrawing the four uncertain inputs (fare, car shift share, car trip km, gCO2/km)
and each fix's cost 1,000 times. The riders don't change, so it needs no routing.

knee() finds the Pareto knee of the budget curve: the tier after which an extra
100k EGP buys far fewer riders than before.
"""

import numpy as np

from wasl.business import SharedConnectorCosts
from wasl.graph import candidate_cost
from wasl.params import Params

_NOBODY = 1e-9        # unlocked riders at or below this count as nobody

# The inputs metric_ranges() redraws, each x U(0.75, 1.25). Trips per day and
# working days are calendar facts, not uncertain magnitudes, so they stay fixed.
RANGE_INPUTS = ("fare_egp_per_trip", "car_shift_share", "car_trip_km_one_way",
                "car_gco2_per_km")
# The outputs that get a range.
RANGE_OUTPUTS = ("cars_removed_day", "co2_tons_year", "payback_months", "egp_per_rider")


def _compute(riders: float, choice: float, cost: float, m: dict) -> dict:
    """The formulas. Values in m, and cost, may be numpy arrays (one entry per
    draw): then the answers are arrays too. riders and choice are plain numbers."""
    nobody = riders <= _NOBODY
    per = lambda top, bottom: None if nobody else top / bottom
    cars = choice * m["car_shift_share"]
    car_trips = cars * m["trips_per_rider_per_day"]
    co2 = (car_trips * m["car_trip_km_one_way"] * m["car_gco2_per_km"]
           * m["working_days_per_year"] / 1e6)
    monthly_trips = riders * m["trips_per_rider_per_day"] * m["working_days_per_month"]
    revenue = monthly_trips * m["fare_egp_per_trip"]
    revenue_upper = monthly_trips * m["fare_egp_per_trip_upper"]
    return dict(cars_removed_day=cars, car_trips_avoided_day=car_trips, co2_tons_year=co2,
                monthly_fare_revenue_egp=revenue, payback_months=per(cost, revenue),
                payback_months_upper=per(cost, revenue_upper),
                egp_per_rider=per(cost, riders))


def bundle_metrics(unlocked_riders: float, unlocked_choice: float, cost_egp: float,
                   params: Params = None) -> dict:
    """Cars, CO2, revenue and payback for one bundle (see the module docstring)."""
    return _compute(unlocked_riders, unlocked_choice, cost_egp, (params or Params()).metrics)


def _sides(tier) -> dict:
    """(riders, choice riders, cost) for WASL's pick and naive's pick in one tier."""
    return dict(wasl=(tier.wasl_unlocked_riders, tier.wasl_unlocked_by_persona["choice"],
                      tier.wasl_cost_egp),
                naive=(tier.naive_unlocked_riders, tier.naive_unlocked_by_persona["choice"],
                       tier.naive_cost_egp))


def tier_metrics(tier, params: Params = None) -> dict:
    """{"wasl": ..., "naive": ...} for one optimizer TierResult."""
    return {side: bundle_metrics(*args, params) for side, args in _sides(tier).items()}


def draw_metric_inputs(params: Params = None, n_draws: int = None, seed: int = 0) -> dict:
    """params.metrics with each RANGE_INPUTS entry replaced by n_draws seeded draws
    of value x U(1 - spread, 1 + spread). The other entries stay plain numbers."""
    p = params or Params()
    n = p.metric_draws if n_draws is None else n_draws
    rng = np.random.default_rng(seed)
    m = dict(p.metrics)
    for k in RANGE_INPUTS:            # fixed order, so the same seed gives the same draws
        m[k] = m[k] * rng.uniform(1 - p.metric_spread, 1 + p.metric_spread, n)
    m["car_shift_share"] = np.minimum(m["car_shift_share"], 1.0)   # a share stays <= 1
    return m


def draw_fix_costs(candidates: list, params: Params = None, n_draws: int = None,
                   seed: int = 0) -> dict:
    """{fix id: n_draws seeded draws of its cost_egp x U(1 - spread, 1 + spread)},
    for the approved candidates with a valid cost_egp (graph.candidate_cost).

    Each fix draws on its own, in candidate-file order, from a stream separate from
    draw_metric_inputs (same seed, different stream), so adding fixes never shifts
    the fare or car draws. A fix in both WASL's and naive's bundle gets the same draw."""
    p = params or Params()
    n = p.metric_draws if n_draws is None else n_draws
    rng = np.random.default_rng([seed, 1])
    out = {}
    for c in candidates:
        # Draw for every candidate, so each fix keeps the same draw whatever its
        # neighbours' costs say; keep only approved fixes with a valid cost (a rejected
        # site's cost_egp may be null and is never read).
        factor = rng.uniform(1 - p.metric_spread, 1 + p.metric_spread, n)
        cost = candidate_cost(c) if c.get("audit_pass") else None
        if cost is not None:
            out[c["id"]] = cost * factor
    return out


def _bundle_cost(ids, costs: dict, n: int):
    """One bundle's cost in every draw: its fixes' drawn costs, summed."""
    return sum((costs[i] for i in ids), np.zeros(n))


def _band(values, n: int):
    """[5th, 95th] percentile of one output over the draws; None stays None."""
    if values is None or n == 0:
        return None
    a = np.broadcast_to(values, (n,))       # an output no draw touches is one number
    return dict(p5=float(np.percentile(a, 5)), p95=float(np.percentile(a, 95)))


def metric_ranges(tiers, candidates: list, params: Params = None, n_draws: int = None,
                  seed: int = 0) -> list:
    """For each tier, {"wasl": {output: {"p5", "p95"}}, "naive": ...} over the
    RANGE_OUTPUTS. Every tier and side sees the same draws, so they compare fairly.

    cars and CO2 move with the four metric inputs; payback with the fare and the
    bundle's drawn cost; egp_per_rider with the drawn cost only."""
    m = draw_metric_inputs(params, n_draws, seed)
    costs = draw_fix_costs(candidates, params, n_draws, seed)
    base_costs = {c["id"]: candidate_cost(c) for c in candidates if c["id"] in costs}
    shared = SharedConnectorCosts(c for c in candidates if c["id"] in costs)
    n = len(m[RANGE_INPUTS[0]])
    out = []
    for tier in tiers:
        row = {}
        for side, (riders, choice, _) in _sides(tier).items():
            ids = getattr(tier, f"{side}_selected")
            cost = _bundle_cost(ids, costs, n)
            for cid, saving in shared.savings(ids).items():
                cost -= saving * costs[cid] / base_costs[cid]
            raw = _compute(riders, choice, cost, m)
            row[side] = {k: _band(raw[k], n) for k in RANGE_OUTPUTS}
        out.append(row)
    return out


def _marginal(lo: dict, hi: dict) -> float:
    """Extra WASL riders per extra 100k EGP between two budget tiers."""
    extra_riders = hi["wasl_unlocked_riders"] - lo["wasl_unlocked_riders"]
    return extra_riders / ((hi["budget_egp"] - lo["budget_egp"]) / 100_000)


def knee(budgets: list, params: Params = None):
    """The Pareto knee: the budget tier after which more money stops paying off.

    budgets: Contract B tier dicts (only budget_egp and wasl_unlocked_riders are read).
    For each step between consecutive tiers, the marginal is the extra riders WASL
    unlocks per extra 100k EGP. The knee is the last tier before the marginal falls
    below params.knee_fraction (0.25) of the steepest step. Only steps after the
    steepest one count as "falling": a slow start (a first tier too small to buy
    anything useful) is not a knee.

    Returns {"budget_egp", "marginal_before", "marginal_after"} (riders per 100k EGP
    on the step into the knee and the step out of it), or None when there is no knee:
    fewer than two tiers, a flat curve, or a marginal that never falls that far."""
    p = params or Params()
    tiers = sorted(budgets, key=lambda t: t["budget_egp"])
    steps = [_marginal(lo, hi) for lo, hi in zip(tiers, tiers[1:])]
    if not steps or max(steps) <= 0:
        return None
    steepest = steps.index(max(steps))
    for i in range(steepest + 1, len(steps)):
        if steps[i] < p.knee_fraction * steps[steepest]:
            # Step i runs from tiers[i] to tiers[i + 1]: the knee is where it starts.
            return dict(budget_egp=tiers[i]["budget_egp"], marginal_before=steps[i - 1],
                        marginal_after=steps[i])
    return None
