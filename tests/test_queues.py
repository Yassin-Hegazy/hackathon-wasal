"""Tiny hand-checkable queues plus invariants on the published replay."""
import json
from pathlib import Path

import numpy as np
import pytest

from wasl.queues import Dispatch, Trial, experiment, irregular, replay, sample, timetable


def test_late_checkins_hide_only_recent_downstream_arrivals():
    for arrival, expected in [(3.01, 2), (3, 1)]:
        trial = Trial(((4, 4.5), (arrival,)), ((5, 0, 0),), 20, 5, (0, 2), 2)
        assert replay(trial, 2, Dispatch(1))[0, 3] == expected


def test_irregular_laps_conserve_fleet_and_stop_order():
    visits = irregular(20, 4, [0, 5, 15], 120, .5, np.random.default_rng(123))
    assert list(visits) == sorted(visits)
    for v in range(4):
        vehicle = [(t, i) for t, run, i in visits if run % 4 == v]
        assert all(j == (i + 1) % 3 for (_, i), (_, j) in zip(vehicle, vehicle[1:]))
        laps = np.diff([t for t, i in vehicle if i == 0])
        assert len(laps) >= 4 and np.all((16 <= laps) & (laps <= 24))


def test_period_starts_mid_loop_and_vans_recur_on_cycle():
    events = timetable(20, 4, [0, 3, 7], 21, 0)
    assert events[0] == (0, 0, 0)
    assert events[1] == (2, -1, 2)
    assert (20, 4, 0) in events
    assert len(events) == len(set(events))


def test_spacing_delays_real_vehicles_and_preserves_arrival_stream():
    line = dict(cycle=20, vans=4, offsets=[0, 2, 5], requests={"08:00": [22, 21, 37]})
    free, held = [sample(line, 120, np.random.default_rng(27), "combined", s) for s in (0, .6)]
    assert free.arrivals == held.arrivals and held.reporting_delay == 2
    assert min(np.diff([t for t, _, i in held.visits if i == 0])) >= 3 - 1e-9
    starts = {k:t for t,k,i in free.visits if i == 0}
    assert all(t >= starts.get(k, 0) for t,k,i in held.visits if i == 0)


def test_fallback_uses_observed_gap_not_future_visits():
    rule = Dispatch(1, 0, 0)
    for previous, expected in [(0, 1), (2, 2)]:
        trial = Trial(((4, 4.5), (3,)), ((previous, -1, 0), (5, 0, 0)), 20, 5, (0, 2))
        assert replay(trial, 2, rule)[0, 3] == expected


def test_downstream_hold_and_upstream_deadline():
    # At t=5 there are two people at stop 1, one already waiting at 2.
    # The latter will have waited 12 minutes by the next van.
    trial = Trial(((4, 4.5), (0,)), ((5, 0, 0), (7, 0, 1), (10, 1, 0), (12, 1, 1)),
                  20, 5, (0, 2))
    assert replay(trial, 2, Dispatch()).tolist() == [[2, 0, 2, 2], [1, 1, 1, 1]]
    assert replay(trial, 2, Dispatch(1)).tolist() == [[2, 0, 2, 2], [1, 0, 1, 1]]
    # Delaying either upstream rider would breach the threshold.
    urgent = Trial(((0, .2), (0,)), ((6, 0, 0), (8, 0, 1)), 20, 5, (0, 2))
    assert replay(urgent, 2, Dispatch(1))[:, 3].tolist() == [2, 0]


def test_no_lookahead_and_no_double_count_of_intervening_vehicle():
    for later, dt in [((5.1,), 2), ((1,), 6)]:
        trial = Trial(((4, 4.5), later), ((5, 0, 0),), 20, 5, (0, dt))
        assert replay(trial, 2, Dispatch(1))[0, 3] == 2


def test_no_survivor_bias_and_exact_threshold():
    waits = []
    trial = Trial(((0, 1, 10, 10.01),), ((10, 0, 0),), 20, 5, (0,))
    assert replay(trial, 1, Dispatch(), waits=waits).tolist() == [[3, 2, 4, 1]]
    assert waits == pytest.approx([10, 19, 10, 9.99])


def test_determinism_and_conservation():
    line = dict(cycle=12, vans=3, offsets=[0, 2, 5], requests={"08:00": [22, 21, 37]})
    a = experiment(line, 4, 60, train=4, test=5, seed=123)
    assert a == experiment(line, 4, 60, train=4, test=5, seed=123)
    for seed in range(20):
        trial = sample(line, 60, np.random.default_rng(seed), "pulse")
        for cap in range(5):
            waits = []
            totals = replay(trial, 4, Dispatch(cap), waits=waits)
            assert (totals >= 0).all()
            assert (totals[:, 1] <= totals[:, 0]).all()
            assert (totals[:, 3] <= totals[:, 2]).all()
            assert totals[:, 3].sum() <= 4 * len({run for _, run, _ in trial.visits})
            assert len(waits) == totals[:, 2].sum()
            assert all(0 <= t <= 60 for t in waits)


def test_published_inputs_and_paired_runs():
    root = Path(__file__).resolve().parents[1]
    results = json.loads((root / "web/data/wasl_results.json").read_text(encoding="utf8"))
    inputs = json.loads((root / "docs/shuttle_inputs.json").read_text())
    report = json.loads((root / "web/data/shuttle_replay.json").read_text())
    assert results["meta"]["generated_at"] == inputs["generated_at"] == report["generated_at"]
    for key, tier in results["design"]["tiers"].items():
        rows = {r["id"]: r for r in inputs["tiers"][key]}
        assert set(rows) == set(report["tiers"][key]) == {r["id"] for r in tier["lines"]}
        for line in tier["lines"]:
            row = rows[line["id"]]
            for period, requests in row["requests"].items():
                assert len(requests) == len(line["stops"])
                assert sum(requests) == pytest.approx(line["loads"][period]["requested"])
            cases = report["tiers"][key][line["id"]]["scenarios"]
            assert {"scheduled", "traffic", "pulse", "delay", "irregular", "combined"} <= cases.keys()
            for case in cases.values():
                x, y = case["ordinary"], case["protected"]
                assert x["requested"] == y["requested"]
                assert x["eligible"] == y["eligible"]
                assert (x["late"] - y["late"]) / report["test"] == pytest.approx(case["fewer_late_mean"])
