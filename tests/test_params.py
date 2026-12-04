import numpy as np
import pytest

from wasl.params import BLOCK, CALENDAR_METRICS, PERSONAS, TIMES, Params


def test_agreed_numbers():
    p = Params()
    assert p.speed_of("captive") == 75.0
    assert p.speed_of("wheelchair") == pytest.approx(51.67)
    assert p.speed_of("scooter") == pytest.approx(233.3)
    assert p.weight("wheelchair", "heat") == pytest.approx(1.0)      # 5 x 0.2
    assert p.weight("evening_female", "crossing") == pytest.approx(10.0)   # 5 x 2 min
    assert p.weight("choice", "crossing") == BLOCK
    assert p.weight("captive", "crossing") == 0
    assert p.weight("scooter", "crossing") == BLOCK
    assert set(p.levels) == set(PERSONAS)
    assert set(p.heat_on) == set(p.night) == set(TIMES)


def test_scaled_changes_magnitudes_only():
    base = Params()
    up = base.scaled(1.25)
    assert up.speed["standard"] == pytest.approx(93.75)
    assert up.wait["signalized"] == pytest.approx(0.5)
    assert up.penalty_cap == pytest.approx(3.125)
    assert up.levels == base.levels and up.phi == base.phi and up.night == base.night
    assert base.speed["standard"] == 75.0                            # original untouched


def test_perturbed_stays_within_spread():
    base = Params()
    rng = np.random.default_rng(0)
    for _ in range(50):
        p = base.perturbed(rng, 0.25)
        for group in ("speed", "unit", "wait"):
            for k, v in getattr(p, group).items():
                ratio = v / getattr(base, group)[k]
                assert 0.75 <= ratio <= 1.25
    assert base.unit["heat"] == 0.2


def test_demand_numbers():
    p = Params()
    assert p.share == {"wheelchair": 0.10, "captive": 0.40, "evening_female": 0.23}
    assert p.logit == {"p_max": 0.5, "beta": 0.3, "t0": 11.8}
    assert p.time_weight == {"08:00": 0.5, "13:30": 0.2, "19:30": 0.3}
    assert sum(p.time_weight.values()) == pytest.approx(1.0)
    assert p.detour_factor == 1.2 and p.access_minutes == 15.0


def test_demand_numbers_respond_to_scaling():
    up, down = Params().scaled(1.25), Params().scaled(0.75)
    assert up.logit["t0"] == pytest.approx(14.75) and up.logit["beta"] == pytest.approx(0.375)
    assert up.share["captive"] == pytest.approx(0.5)
    assert up.detour_factor == pytest.approx(1.25)      # the 0.2 extra, scaled
    assert down.detour_factor == pytest.approx(1.15)
    assert up.time_weight == Params().time_weight and up.access_minutes == 15.0


def test_perturbed_demand_stays_physical():
    rng = np.random.default_rng(1)
    for _ in range(50):
        p = Params().perturbed(rng)
        assert all(0 <= v <= 1 for v in p.share.values())
        assert 0 < p.logit["p_max"] <= 1
        assert 1.15 <= p.detour_factor <= 1.25


def test_optimizer_numbers():
    p = Params()
    assert (p.gamma_eq, p.gamma_safe) == (1.0, 0.5)
    assert p.budget_tiers == (150_000, 300_000, 500_000, 750_000, 1_000_000, 1_500_000)
    assert p.headline_budget == 750_000 and p.headline_budget in p.budget_tiers
    assert p.min_crossing_spacing_m == 200.0 and p.max_exhaustive == 20_000
    assert (p.robustness_draws, p.robustness_top_k, p.cost_draws) == (50, 20, 1000)
    assert p.cost_spread == 0.25


def test_gammas_and_budgets_are_not_perturbed():
    up, drawn = Params().scaled(1.25), Params().perturbed(np.random.default_rng(2))
    for p in (up, drawn):
        assert (p.gamma_eq, p.gamma_safe) == (1.0, 0.5)
        assert p.budget_tiers == Params().budget_tiers and p.cost_spread == 0.25


def test_metrics_numbers_and_perturbation():
    p = Params()
    assert p.metrics == {"fare_egp_per_trip": 10.0, "fare_egp_per_trip_upper": 20.0,
                         "trips_per_rider_per_day": 2.0, "working_days_per_month": 22.0,
                         "working_days_per_year": 260.0, "car_shift_share": 0.55,
                         "car_trip_km_one_way": 20.0, "car_gco2_per_km": 170.0}
    up = p.scaled(1.25)
    assert up.metrics["fare_egp_per_trip"] == pytest.approx(12.5)
    assert up.metrics["car_shift_share"] == pytest.approx(0.6875)
    rng = np.random.default_rng(3)
    for _ in range(50):
        d = p.perturbed(rng)
        for k, v in d.metrics.items():
            assert 0.75 <= v / p.metrics[k] <= 1.25, k
        assert d.metrics["car_shift_share"] <= 1


def test_calendar_metrics_are_not_perturbed():
    """Trips per day and working days are counts that define the scenario, not
    uncertain magnitudes: +-25% on 260 working days would give a 325-day year."""
    p = Params()
    rng = np.random.default_rng(5)
    for d in (p.scaled(1.25), p.scaled(0.75), *(p.perturbed(rng) for _ in range(20))):
        for k in CALENDAR_METRICS:
            assert d.metrics[k] == p.metrics[k], k
    moved = p.scaled(1.25).metrics
    for k in set(p.metrics) - set(CALENDAR_METRICS):
        assert moved[k] != p.metrics[k], k
