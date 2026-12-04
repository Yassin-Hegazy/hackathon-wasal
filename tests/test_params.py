import numpy as np
import pytest

from wasl.params import BLOCK, PERSONAS, TIMES, Params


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
