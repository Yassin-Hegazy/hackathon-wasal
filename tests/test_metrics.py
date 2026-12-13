"""metrics.py: plain arithmetic, checked by hand."""

import dataclasses

import numpy as np
import pytest

from wasl.graph import CostModel
from wasl.metrics import (RANGE_INPUTS, RANGE_OUTPUTS, bundle_metrics, draw_fix_costs,
                          draw_metric_inputs, knee, metric_ranges, tier_metrics)
from wasl.params import CALENDAR_METRICS, Params


def test_hand_example():
    # 100 unlocked riders, 40 of them choice riders, a 330,000 EGP bundle.
    m = bundle_metrics(100, 40, 330_000, Params())
    assert m["cars_removed_day"] == pytest.approx(22)            # 40 x 0.55
    assert m["car_trips_avoided_day"] == pytest.approx(44)       # 22 x 2
    # 44 trips x 20 km x 170 g x 260 days = 38,896,000 g = 38.896 t
    assert m["co2_tons_year"] == pytest.approx(38.896)
    assert m["monthly_fare_revenue_egp"] == pytest.approx(520000 / 12)
    assert m["payback_months"] == pytest.approx(12 * 330000 * 1.1 / (520000 - 9900))
    assert "payback_months_upper" not in m
    assert m["egp_per_rider"] == pytest.approx(3_300)


def test_zero_riders_gives_none_not_a_crash():
    m = bundle_metrics(0, 0, 280_000, Params())
    assert m["payback_months"] is None
    assert m["egp_per_rider"] is None
    assert m["cars_removed_day"] == 0 and m["co2_tons_year"] == 0


def test_empty_bundle_is_zero_or_none():
    m = bundle_metrics(0.0, 0.0, 0.0, Params())
    assert all(v == 0 or v is None for v in m.values())
    assert m["egp_per_rider"] is None and m["payback_months"] is None


def test_metrics_follow_params():
    up = bundle_metrics(100, 40, 330_000, Params().scaled(1.25))
    assert up["cars_removed_day"] == pytest.approx(40 * 0.55 * 1.25)
    assert up["egp_per_rider"] == pytest.approx(3_300)        # cost and riders don't scale


@dataclasses.dataclass
class _Tier:
    wasl_unlocked_riders: float = 100
    wasl_unlocked_by_persona: dict = dataclasses.field(default_factory=lambda: {"choice": 40})
    wasl_cost_egp: float = 330_000
    naive_unlocked_riders: float = 0
    naive_unlocked_by_persona: dict = dataclasses.field(default_factory=lambda: {"choice": 0})
    naive_cost_egp: float = 150_000
    wasl_selected: tuple = ("X-01", "M-01")              # 280,000 + 50,000 = 330,000
    naive_selected: tuple = ("SW-01",)                   # 150,000


# The fixes _Tier picks from, with their costs.
# Approved fixes (only an approved fix's cost is ever read).
_FIXES = [dict(id="X-01", cost_egp=280_000, audit_pass=True),
          dict(id="SW-01", cost_egp=150_000, audit_pass=True),
          dict(id="M-01", cost_egp=50_000, audit_pass=True)]


def test_tier_metrics_for_wasl_and_naive():
    m = tier_metrics(_Tier(), Params())
    assert m["wasl"]["egp_per_rider"] == pytest.approx(3_300)
    assert m["naive"]["egp_per_rider"] is None and m["naive"]["cars_removed_day"] == 0


def test_tier_metrics_on_the_synthetic_city(net, buildings, candidates):
    from wasl.optimizer import optimize
    r = optimize(net, buildings, candidates, Params(), n_draws=0, n_cost_draws=0)
    for t in r.budgets:
        m = tier_metrics(t)
        for side in ("wasl", "naive"):
            for v in m[side].values():
                assert v is None or v >= 0
        empty = not t.wasl_selected
        assert (m["wasl"]["egp_per_rider"] is None) == (t.wasl_unlocked_riders <= 1e-9)
        if empty:
            assert all(v == 0 or v is None for v in m["wasl"].values())


# --- 5th-95th percentile ranges ----------------------------------------------------

def test_draws_move_only_the_four_inputs_within_25_percent():
    p = Params()
    m = draw_metric_inputs(p, n_draws=1000, seed=1)
    assert set(RANGE_INPUTS) == {"fare_egp_per_trip", "car_shift_share",
                                 "car_trip_km_one_way", "car_gco2_per_km"}
    for k in RANGE_INPUTS:
        ratio = m[k] / p.metrics[k]
        assert m[k].shape == (1000,) and ratio.min() >= 0.75 and ratio.max() <= 1.25, k
        assert ratio.max() - ratio.min() > 0.4, k           # they really spread out
    for k in set(p.metrics) - set(RANGE_INPUTS):
        assert m[k] == p.metrics[k], k                       # calendar + upper fare fixed
    assert set(CALENDAR_METRICS) <= set(m) - set(RANGE_INPUTS)
    # Each input draws independently, not one shared multiplier.
    assert not np.allclose(m["fare_egp_per_trip"] / 10, m["car_shift_share"] / 0.55)


def test_draws_are_seeded():
    a, b = (draw_metric_inputs(Params(), 50, seed=4) for _ in range(2))
    assert all(np.array_equal(a[k], b[k]) for k in RANGE_INPUTS)
    c = draw_metric_inputs(Params(), 50, seed=5)
    assert not np.array_equal(a["fare_egp_per_trip"], c["fare_egp_per_trip"])


def test_fix_costs_draw_per_fix_within_25_percent_and_seeded():
    c = draw_fix_costs(_FIXES, Params(), n_draws=1000, seed=2)
    assert list(c) == ["X-01", "SW-01", "M-01"]
    for fix in _FIXES:
        ratio = c[fix["id"]] / fix["cost_egp"]
        assert ratio.min() >= 0.75 and ratio.max() <= 1.25 and ratio.max() - ratio.min() > 0.4
    # Each fix draws on its own, not one shared multiplier.
    assert not np.allclose(c["X-01"] / 280_000, c["M-01"] / 50_000)
    again = draw_fix_costs(_FIXES, Params(), n_draws=1000, seed=2)
    assert all(np.array_equal(c[k], again[k]) for k in c)
    # A separate stream: the cost draws don't reuse the fare/car draws.
    m = draw_metric_inputs(Params(), n_draws=1000, seed=2)
    assert not np.allclose(c["X-01"] / 280_000, m["fare_egp_per_trip"] / 10)


def test_ranges_bracket_the_point_values_by_hand():
    (r,) = metric_ranges([_Tier()], _FIXES, Params(), n_draws=1000, seed=0)
    point = tier_metrics(_Tier(), Params())
    w = r["wasl"]
    assert set(w) == set(RANGE_OUTPUTS)
    for k in RANGE_OUTPUTS:
        assert w[k]["p5"] < point["wasl"][k] < w[k]["p95"], k
    # cars = 40 x share: one input, so the band is 40 x 0.55 x [~0.775, ~1.225].
    assert w["cars_removed_day"]["p5"] == pytest.approx(22 * 0.775, rel=0.02)
    assert w["cars_removed_day"]["p95"] == pytest.approx(22 * 1.225, rel=0.02)
    # CO2 is a product of three drawn inputs, so its band is wider than cars'.
    co2 = w["co2_tons_year"]
    assert (co2["p95"] - co2["p5"]) / 38.896 > (w["cars_removed_day"]["p95"]
                                                 - w["cars_removed_day"]["p5"]) / 22
    # EGP per rider and payback, recomputed from the same draws by hand:
    # bundle cost = drawn X-01 + drawn M-01 (summed per draw), riders fixed at 100.
    c = draw_fix_costs(_FIXES, Params(), 1000, seed=0)
    fare = draw_metric_inputs(Params(), 1000, seed=0)["fare_egp_per_trip"]
    cost = c["X-01"] + c["M-01"]
    egp = cost / 100
    net = 100 * 2 * 260 * fare - 0.03 * cost
    first = net / 1.1
    payback = 12 * np.where(cost <= first, cost / first, 1 + (cost - first) / (net / 1.1**2))
    assert w["egp_per_rider"]["p5"] == pytest.approx(np.percentile(egp, 5))
    assert w["egp_per_rider"]["p95"] == pytest.approx(np.percentile(egp, 95))
    assert w["payback_months"]["p5"] == pytest.approx(np.percentile(payback, 5))
    assert w["payback_months"]["p95"] == pytest.approx(np.percentile(payback, 95))
    # Two fixes drawn apart partly cancel: narrower than one fix's +-25% would give.
    assert 3_300 * 0.775 < w["egp_per_rider"]["p5"] and w["egp_per_rider"]["p95"] < 3_300 * 1.225
    # Payback now moves with cost as well as fare: wider than fare alone (7.5 / U).
    fare_only = 7.5 / (fare / 10)
    assert (w["payback_months"]["p95"] - w["payback_months"]["p5"]
            > np.percentile(fare_only, 95) - np.percentile(fare_only, 5))


def test_same_fixes_get_the_same_cost_draws_on_both_sides():
    twin = _Tier(naive_unlocked_riders=100, naive_unlocked_by_persona={"choice": 40},
                 naive_cost_egp=330_000, naive_selected=("M-01", "X-01"))
    (r,) = metric_ranges([twin], _FIXES, Params(), n_draws=500, seed=3)
    assert r["wasl"] == r["naive"]


def test_ranges_with_nobody_unlocked():
    (r,) = metric_ranges([_Tier()], _FIXES, Params(), n_draws=100)
    n = r["naive"]                                      # naive unlocks 0 riders
    assert n["payback_months"] is None and n["egp_per_rider"] is None
    assert n["cars_removed_day"] == dict(p5=0, p95=0) and n["co2_tons_year"] == dict(p5=0, p95=0)


def test_ranges_need_no_routing(net, buildings, candidates, monkeypatch):
    from wasl.optimizer import optimize
    r = optimize(net, buildings, candidates, Params(), n_draws=0, n_cost_draws=0)

    def no_routing(*a, **k):
        raise AssertionError("metric_ranges must not route")
    monkeypatch.setattr(CostModel, "route_times", no_routing)
    a = metric_ranges(r.budgets, candidates, Params(), n_draws=1000, seed=7)
    b = metric_ranges(r.budgets, candidates, Params(), n_draws=1000, seed=7)
    assert a == b and len(a) == len(r.budgets)
    for t, row in zip(r.budgets, a):
        point = tier_metrics(t)
        for side in ("wasl", "naive"):
            for k in RANGE_OUTPUTS:
                if point[side][k] is None:
                    assert row[side][k] is None
                else:
                    band = row[side][k]
                    assert band["p5"] <= point[side][k] * (1 + 1e-9) + 1e-9
                    assert band["p95"] >= point[side][k] * (1 - 1e-9) - 1e-9
            if point[side]["egp_per_rider"] is not None:       # cost draws now move it
                band = row[side]["egp_per_rider"]
                assert band["p5"] < band["p95"]
    # With no spread, the summed fix costs give back each bundle's real cost, so the
    # bands collapse onto the point values (checks the per-bundle summing).
    flat = metric_ranges(r.budgets, candidates, dataclasses.replace(Params(), metric_spread=0.0),
                         n_draws=10)
    for t, row in zip(r.budgets, flat):
        point = tier_metrics(t)
        for side in ("wasl", "naive"):
            for k in RANGE_OUTPUTS:
                if point[side][k] is not None:
                    assert row[side][k]["p5"] == pytest.approx(point[side][k]), (side, k)
                    assert row[side][k]["p95"] == pytest.approx(point[side][k]), (side, k)


# --- knee(): the budget curve's Pareto knee ------------------------------------------

def tiers(*pairs):
    """Hand-made Contract B tiers from (budget_egp, wasl_unlocked_riders) pairs."""
    return [dict(budget_egp=b, wasl_unlocked_riders=r) for b, r in pairs]


# The synthetic city's curve. Steps per 100k EGP: 136.1, 21.3, 4.9, 2.1, 0.
SYNTHETIC = tiers((150_000, 0.0), (300_000, 204.2), (500_000, 246.8), (750_000, 259.0),
                  (1_000_000, 264.3), (1_500_000, 264.3))


def test_knee_by_hand():
    k = knee(SYNTHETIC)
    # 21.3 < 0.25 x 136.1 = 34.0, so returns drop off after 300k.
    assert k["budget_egp"] == 300_000
    assert k["marginal_before"] == pytest.approx(204.2 / 1.5)
    assert k["marginal_after"] == pytest.approx(42.6 / 2)


def test_knee_ignores_tier_order():
    assert knee(list(reversed(SYNTHETIC))) == knee(SYNTHETIC)


def test_knee_follows_knee_fraction():
    # At 0.1 the 21.3 step (15.7% of the steepest) still counts; 4.9 (3.6%) doesn't.
    k = knee(SYNTHETIC, dataclasses.replace(Params(), knee_fraction=0.1))
    assert k["budget_egp"] == 500_000
    assert k["marginal_before"] == pytest.approx(21.3) and k["marginal_after"] == pytest.approx(4.88)


def test_slow_start_is_not_a_knee():
    # 10 riders per 100k, then 100, 80, then 5: the knee is at 400k, not at 100k.
    k = knee(tiers((100_000, 0), (200_000, 10), (300_000, 110), (400_000, 190),
                   (500_000, 195)))
    assert k["budget_egp"] == 400_000 and k["marginal_after"] == pytest.approx(5)


def test_flat_curve_has_no_knee():
    assert knee(tiers((100_000, 50), (200_000, 50), (300_000, 50))) is None
    assert knee(tiers((100_000, 0), (200_000, 0))) is None


def test_steady_returns_have_no_knee():
    assert knee(tiers((100_000, 0), (200_000, 100), (300_000, 200), (400_000, 300))) is None


def test_single_tier_or_none_has_no_knee():
    assert knee(tiers((750_000, 259.0))) is None
    assert knee([]) is None


def test_knee_can_be_the_second_to_last_tier():
    k = knee(tiers((100_000, 0), (200_000, 100), (300_000, 101)))
    assert k == dict(budget_egp=200_000, marginal_before=pytest.approx(100),
                     marginal_after=pytest.approx(1))


def test_a_falling_curve_counts_as_falling():
    # WASL maximizes J, not riders, so riders can drop a little at a bigger budget.
    k = knee(tiers((100_000, 0), (200_000, 100), (300_000, 98)))
    assert k["budget_egp"] == 200_000 and k["marginal_after"] == pytest.approx(-2)
