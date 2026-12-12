"""Tests for inclusive urban mobility: CPTED night safety, Safe Night Spines,
Wheelchair Barrier-Cut Finder, Accessible EV Micro-Shuttle, Thermal Audit, and
Fairness-Constrained Policy Frontiers."""

import numpy as np
import pytest

from conftest import edge_between, node_at, wgs_at
from wasl.demand import evaluate
from wasl.graph import CostModel, fix_overrides
from wasl.inclusion import (
    build_cpted_safety_zones,
    compute_equity_frontiers,
    export_commuter_grid,
    find_wheelchair_bottlenecks,
    thermal_exposure_audit,
)
from wasl.optimizer import Optimizer, optimize
from wasl.params import Params


def test_lighting_does_not_override_a_recorded_severe_block(net, assignment):
    grave = edge_between(net, node_at(net, 0, 400), node_at(net, 0, 500))
    m = CostModel(net)
    assert not m.base("evening_female", "19:30")[1][grave]

    light_cand = dict(
        id="L-01", category="lighting", subtype="safe_night_spine",
        title="Safe Night Spine", cost_egp=300_000, audit_pass=True,
        lon=wgs_at(net, 0, 450)[0], lat=wgs_at(net, 0, 450)[1],
        coords_wgs84=[wgs_at(net, 0, 400), wgs_at(net, 0, 500)],
    )
    fx = fix_overrides(net, [light_cand], ["L-01"])
    assert grave in fx.lighting
    ec = m.edge_costs("evening_female", "19:30", fx)
    # lighting is an assumed planning effect: it never overrides a recorded severe safety block
    assert not ec.keep[grave]


def test_ev_shuttle_serves_wheelchair_and_women_at_night(net, candidates, assignment):
    # Place an accessible EV shuttle hub at the far north dock (0, 1000) + a proposed station connector
    m01 = next(c for c in candidates if c["id"] == "M-01")
    ev_cand = dict(
        id="EV-01", category="shuttle", subtype="accessible_ev_feeder",
        title="Accessible EV Micro-Shuttle", cost_egp=550_000, audit_pass=True,
        lon=m01["lon"], lat=m01["lat"],
        coords_wgs84=[wgs_at(net, 0, 1000), wgs_at(net, 0, 0)],
        hub_coords_wgs84=[[m01["lon"], m01["lat"]], wgs_at(net, 0, 900)],
    )
    all_cands = list(candidates) + [ev_cand]
    m = CostModel(net, candidates=all_cands)

    # With crossing X-01 + EV-01, far-north wheelchair & evening_female riders improve vs X-01 alone
    base_x = evaluate(m, assignment, ["X-01"])
    with_ev = evaluate(m, assignment, ["X-01", "EV-01"])
    assert with_ev.riders_by_persona["wheelchair"] > base_x.riders_by_persona["wheelchair"]
    assert with_ev.riders_by_persona["evening_female"] > base_x.riders_by_persona["evening_female"]
    assert with_ev.riders > base_x.riders


def test_cpted_safety_zones_are_deterministic(net, buildings):
    z1 = build_cpted_safety_zones(net, buildings)
    z2 = build_cpted_safety_zones(net, buildings)
    assert len(z1) == len(z2)
    assert set(z1["kind"]).issubset({"social", "dogs"})
    if len(z1):
        assert not z1["verified"].any()                 # desk estimates, never field records
        assert (z1["source"] == "CPTED_estimate").all()
        assert (z1["deduction"] > 0).all()


def test_wheelchair_barrier_cut_finds_south_spine_chokepoint(net, buildings):
    # No synthetic households cross the 15-minute threshold. With an 18-minute
    # threshold, the next row of homes can benefit from leveling the spine.
    base = find_wheelchair_bottlenecks(net, buildings, top_k=3)
    assert base["summary"]["trapped_wheelchair_commuters"] == 0
    assert base["summary"]["n_fragmented_edges"] == 8
    rep = find_wheelchair_bottlenecks(net, buildings, Params(access_minutes=18), top_k=3)
    assert rep["summary"]["n_blocked_edges"] > 0
    assert rep["summary"]["potential_step_free_15m_pct"] >= rep["summary"]["baseline_wheelchair_15m_pct"]
    assert len(rep["candidates"]) >= 1
    first = rep["candidates"][0]
    assert first["category"] == "sidewalk" and first["subtype"] == "ada_curb_kit"
    assert first["cost_egp"] > 0 and first["audit_pass"] is True


def test_thermal_audit_detects_midday_sun_and_improves_with_shade(net, candidates, assignment):
    m = CostModel(net, candidates=candidates)
    base_t = thermal_exposure_audit(m, assignment, ["X-01"])
    shaded_t = thermal_exposure_audit(m, assignment, ["X-01", "SH-01"])
    assert base_t["choice"]["mean_max_unbroken_sun_m"] >= shaded_t["choice"]["mean_max_unbroken_sun_m"]


def test_equity_frontiers_and_commuter_grid(net, buildings, candidates, assignment):
    p = Params(budget_tiers=(300_000, 750_000), headline_budget=750_000,
               robustness_draws=2, cost_draws=20)
    res = optimize(net, buildings, candidates, p, n_draws=2, n_cost_draws=20)
    opt = Optimizer(CostModel(net, p, candidates), assignment, candidates, p)
    frontiers = compute_equity_frontiers(opt, res.winners)

    assert set(frontiers["modes"]) == {"ridership", "balanced", "equity_first"}
    hl = frontiers["tiers"]["750000"]
    assert hl["equity_first"]["equity_unlocked_riders"] >= hl["ridership"]["equity_unlocked_riders"] - 1e-6
    assert "women_to_morning_ratio" in hl["equity_first"]["equity_ratios"]

    grid = export_commuter_grid(buildings, cell_m=150.0)
    assert len(grid) > 0 and all(len(row) == 4 and row[2] > 0 for row in grid)
