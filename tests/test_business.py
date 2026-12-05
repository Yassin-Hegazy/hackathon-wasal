"""Business case: recipe costs, the cost-benefit maths, and the transfer rule (no geo stack needed)."""

import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from wasl import business as B  # noqa: E402

M = dict(working_days_per_year=260, trips_per_rider_per_day=2, fare_egp_per_trip=10, car_shift_share=0.55,
         car_trip_km_one_way=20, car_gco2_per_km=170)


def test_every_recipe_item_has_a_price_with_low_base_high_in_order():
    for (cat, sub), r in B.RECIPES.items():
        for item, qty in r["items"].items():
            lo, base, hi, unit, src = B.UNIT_COSTS[item]
            assert 0 < lo <= base <= hi, item
            assert qty > 0 and src
        assert cat in B.OM_SHARE and cat in B.BUYERS


@pytest.mark.parametrize("key", list(B.RECIPES))
def test_recipe_total_is_hard_cost_plus_soft_costs_and_levels_are_ordered(key):
    lo, base, hi = (B.recipe_cost(*key, lv) for lv in ("low", "base", "high"))
    assert lo["total"] <= base["total"] <= hi["total"]
    assert base["hard"] == pytest.approx(sum(base["lines"].values()))
    assert base["total"] == pytest.approx(base["hard"] * (1 + sum(B.SOFT_COST.values())))


def test_unknown_recipe_falls_back_to_none():
    assert B.recipe_cost("crossing", "no_such_subtype") is None


def test_shared_connector_charges_only_the_common_posts_once():
    shared = [(31.459, 30.025), (31.460, 30.025)]
    docks = [dict(id="M-01", category="micromobility", connector_wgs84=shared,
                  bill={"dock_site_prep": 1, "delineator_post": 40}, cost_egp=160_000),
             dict(id="M-02", category="micromobility", connector_wgs84=list(reversed(shared)) + [(31.458, 30.025)],
                  bill={"dock_site_prep": 1, "delineator_post": 80}, cost_egp=210_000)]
    costs = B.SharedConnectorCosts(docks)
    assert costs.savings(["M-01"]) == {"M-01": 0}
    credit = costs.savings(["M-01", "M-02"])["M-02"]
    assert 0 < credit < 40 * 900 * (1 + sum(B.SOFT_COST.values()))
    bundle = B.Bundle(["M-01", "M-02"], 370_000 - credit, 100, 50)
    assert B.bundle_case(bundle, docks, M, use_recipe=False)["capex"] == round(bundle.cost_egp)


def test_cost_check_flags_the_ratio_and_skips_rejected_sites():
    cands = [dict(id="X-01", category="crossing", subtype="jaywalk_arterial", audit_pass=True, cost_egp=280_000),
             dict(id="X-09", category="crossing", subtype="jaywalk_arterial", audit_pass=False, cost_egp=1)]
    out = B.cost_check(cands)
    assert [r["id"] for r in out] == ["X-01"]
    assert out[0]["ratio_recipe_to_file"] == round(out[0]["recipe_base"] / 280_000, 2)


def test_cba_matches_an_annuity_by_hand():
    r, n = 0.10, 10
    annuity = (1 - (1 + r) ** -n) / r
    c = B.cba(1_000_000, 50_000, 300_000, years=n, rate=r)
    assert c["npv"] == pytest.approx(300_000 * annuity - (1_000_000 + 50_000 * annuity))
    assert c["bcr"] == pytest.approx(300_000 * annuity / (1_000_000 + 50_000 * annuity))
    # discounted payback: the year the cumulative discounted net benefit crosses zero
    cum, t = -1_000_000, 0
    while cum < 0:
        t += 1
        cum += 250_000 * (1 + r) ** -t
    assert t - 1 < c["discounted_payback_years"] <= t


def test_cba_never_pays_back_returns_none():
    assert B.cba(1e9, 0, 1, years=10, rate=0.1)["discounted_payback_years"] is None


def test_cba_reads_the_discount_rate_at_call_time():
    saved = B.REAL_DISCOUNT
    try:
        a = B.cba(1e6, 0, 2e5)["npv"]
        B.REAL_DISCOUNT = 0.03
        assert B.cba(1e6, 0, 2e5)["npv"] > a
    finally:
        B.REAL_DISCOUNT = saved


def test_car_switchers_fare_is_not_counted_twice_in_the_social_view():
    b = B.annual_benefits(riders=100, choice_riders=40, m=M)
    switchers = 40 * 0.55
    assert b["fare"] == pytest.approx(100 * 2 * 10 * 260)
    assert b["fare_from_car_switchers"] == pytest.approx(switchers * 2 * 10 * 260)
    cands = [dict(id="A", category="micromobility", subtype="lts_safe_hub", audit_pass=True, cost_egp=1)]
    case = B.bundle_case(B.Bundle(ids=["A"], cost_egp=1, riders=100, choice_riders=40, categories=["micromobility"]),
                         cands, M)
    bp = case["benefits_per_year"]
    assert bp["social_total"] == pytest.approx(bp["fare"] - bp["fare_from_car_switchers"] + bp["car_costs_avoided"]
                                               + bp["co2_value"], abs=2)


def test_no_riders_means_no_cost_per_rider_and_no_payback():
    cands = [dict(id="A", category="shade", subtype="tree_canopy", audit_pass=True, cost_egp=1)]
    case = B.bundle_case(B.Bundle(ids=["A"], cost_egp=1, riders=0, choice_riders=0, categories=["shade"]), cands, M)
    assert case["egp_per_daily_rider"] is None
    assert case["operator_view"]["payback_years"] is None


def test_file_costs_are_used_when_asked_or_when_no_recipe_exists():
    cands = [dict(id="A", category="crossing", subtype="mystery", audit_pass=True, cost_egp=123_456)]
    bd = B.Bundle(ids=["A"], cost_egp=123_456, riders=10, choice_riders=5, categories=["crossing"])
    assert B.bundle_case(bd, cands, M)["capex"] == 123_456
    cands[0]["subtype"] = "jaywalk_arterial"
    assert B.bundle_case(bd, cands, M, use_recipe=False)["capex"] == 123_456
    assert B.bundle_case(bd, cands, M)["capex"] > 1_000_000


def test_vsl_and_safety_break_even():
    assert B.vsl_egp() == pytest.approx(3086 * 70 * 54.5)
    cands = [dict(id="A", category="crossing", subtype="jaywalk_arterial", audit_pass=True, cost_egp=1)]
    case = B.bundle_case(B.Bundle(ids=["A"], cost_egp=1, riders=10, choice_riders=5, categories=["crossing"]), cands, M)
    yearly = case["capex"] / B.LIFE_YEARS + case["om_per_year"]
    assert case["safety_break_even"]["deaths_per_year"] == pytest.approx(yearly / B.vsl_egp(), abs=1e-3)
    assert not math.isnan(case["safety_break_even"]["serious_injuries_per_year"])
