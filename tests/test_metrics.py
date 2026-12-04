"""metrics.py: plain arithmetic, checked by hand."""

import dataclasses

import numpy as np
import pytest

from wasl.graph import CostModel
from wasl.metrics import (RANGE_INPUTS, RANGE_OUTPUTS, bundle_metrics, draw_metric_inputs,
                          metric_ranges, tier_metrics)
from wasl.params import CALENDAR_METRICS, Params


def test_hand_example():
    # 100 unlocked riders, 40 of them choice riders, a 330,000 EGP bundle.
    m = bundle_metrics(100, 40, 330_000, Params())
    assert m["cars_removed_day"] == pytest.approx(22)            # 40 x 0.55
    assert m["car_trips_avoided_day"] == pytest.approx(44)       # 22 x 2
    # 44 trips x 20 km x 170 g x 260 days = 38,896,000 g = 38.896 t
    assert m["co2_tons_year"] == pytest.approx(38.896)
    assert m["monthly_fare_revenue_egp"] == pytest.approx(44_000)   # 100 x 2 x 10 x 22
    assert m["payback_months"] == pytest.approx(7.5)                 # 330,000 / 44,000
    assert m["payback_months_upper"] == pytest.approx(3.75)          # at EGP 20
    assert m["egp_per_rider"] == pytest.approx(3_300)


def test_zero_riders_gives_none_not_a_crash():
    m = bundle_metrics(0, 0, 280_000, Params())
    assert m["payback_months"] is None and m["payback_months_upper"] is None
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


def test_ranges_bracket_the_point_values_by_hand():
    (r,) = metric_ranges([_Tier()], Params(), n_draws=1000, seed=0)
    point = tier_metrics(_Tier(), Params())
    w = r["wasl"]
    assert set(w) == set(RANGE_OUTPUTS)
    for k in ("cars_removed_day", "co2_tons_year", "payback_months"):
        assert w[k]["p5"] < point["wasl"][k] < w[k]["p95"], k
    # cars = 40 x share: one input, so the band is 40 x 0.55 x [~0.775, ~1.225].
    assert w["cars_removed_day"]["p5"] == pytest.approx(22 * 0.775, rel=0.02)
    assert w["cars_removed_day"]["p95"] == pytest.approx(22 * 1.225, rel=0.02)
    # payback = cost / revenue: only the fare moves, 7.5 / [~1.225, ~0.775].
    assert w["payback_months"]["p5"] == pytest.approx(7.5 / 1.225, rel=0.02)
    assert w["payback_months"]["p95"] == pytest.approx(7.5 / 0.775, rel=0.02)
    # CO2 is a product of three drawn inputs, so its band is the widest.
    co2 = w["co2_tons_year"]
    assert (co2["p95"] - co2["p5"]) / 38.896 > (w["cars_removed_day"]["p95"]
                                                 - w["cars_removed_day"]["p5"]) / 22
    # EGP per rider = cost / riders: nothing drawn touches it, so the band is a point.
    assert w["egp_per_rider"] == dict(p5=pytest.approx(3_300), p95=pytest.approx(3_300))


def test_ranges_with_nobody_unlocked():
    (r,) = metric_ranges([_Tier()], Params(), n_draws=100)
    n = r["naive"]                                      # naive unlocks 0 riders
    assert n["payback_months"] is None and n["egp_per_rider"] is None
    assert n["cars_removed_day"] == dict(p5=0, p95=0) and n["co2_tons_year"] == dict(p5=0, p95=0)


def test_ranges_need_no_routing(net, buildings, candidates, monkeypatch):
    from wasl.optimizer import optimize
    r = optimize(net, buildings, candidates, Params(), n_draws=0, n_cost_draws=0)

    def no_routing(*a, **k):
        raise AssertionError("metric_ranges must not route")
    monkeypatch.setattr(CostModel, "route_times", no_routing)
    a = metric_ranges(r.budgets, Params(), n_draws=1000, seed=7)
    b = metric_ranges(r.budgets, Params(), n_draws=1000, seed=7)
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
