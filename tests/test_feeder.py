"""Engineering checks for the WFEO revision."""
import numpy as np
import pytest

from conftest import wgs_at
from wasl.business import Bundle, bundle_case, cba
from wasl.demand import evaluate
from wasl.graph import CostModel
from wasl.metrics import bundle_metrics
from wasl.optimizer import connector_routes
from wasl.params import Params


def feeder(net, name='EV-A', stops=(1000, 900, 800)):
    hub = wgs_at(net, 0, stops[0])
    return dict(id=name, category='shuttle', cost_egp=1_900_000, first_year_service_egp=1_300_000,
                audit_pass=True, lon=hub[0], lat=hub[1], coords_wgs84=[hub, wgs_at(net, 0, 0)],
                hub_coords_wgs84=[wgs_at(net, 0, y) for y in stops])


def test_tour_includes_outbound_collection_return_and_dwell(net):
    model = CostModel(net, candidates=[feeder(net)])
    s = model.services['EV-A']
    assert s.cycle_m == pytest.approx(2400, abs=.1)
    assert s.cycle_min == pytest.approx(2400/250 + 4/3, abs=.001)
    assert s.wait_min == pytest.approx(s.cycle_min / 4)
    assert s.seats_per_hour == pytest.approx(960 / s.cycle_min)
    # The first passenger rides via the next pickup and the bay.
    assert s.minutes[0] == pytest.approx(s.wait_min + 1300/250 + 3/3, abs=.001)
    assert s.minutes[-1] == pytest.approx(s.wait_min + 1000/250 + 1/3, abs=.001)
    coords = connector_routes(model, ['EV-A'])[0]['geometry']['coordinates']
    assert coords[0] == coords[-1]
    assert not model.fixes['EV-A'].connectors


def test_capacity_applies_to_boardings_and_denied_riders_keep_other_options(net, candidates, assignment):
    ids = ['X-01', 'M-01']
    params = Params(shuttle_hours={t: .001 for t in Params().time_weight}, scooter_willing=.35)
    model = CostModel(net, params, candidates + [feeder(net)])
    baseline = evaluate(model, assignment, ids)
    actual = evaluate(model, assignment, ids + ['EV-A'])
    loads = actual.shuttle_loads['EV-A']
    assert all(0 < s['served'] == s['seats'] < s['requested'] for s in loads.values())
    assert 0 < actual.riders - baseline.riders <= sum(s['served'] for s in loads.values())
    assert actual.building_riders.sum() == pytest.approx(actual.riders)
    assert sum(actual.riders_by_persona.values()) == pytest.approx(actual.riders)
    assert all(np.all((v >= 0) & (v <= 1)) for v in actual.P.values())


def test_zero_service_recovers_non_ev_result(net, candidates, assignment):
    params = Params(shuttle_hours={t: 0 for t in Params().time_weight}, scooter_willing=.35)
    model = CostModel(net, params, candidates + [feeder(net)])
    ids = ['X-01', 'M-01']
    before, after = [evaluate(model, assignment, selected) for selected in (ids, ids+['EV-A'])]
    assert after.riders == pytest.approx(before.riders)
    assert after.scooter_riders == pytest.approx(before.scooter_riders)
    assert after.access_15m_pct == pytest.approx(before.access_15m_pct)
    assert after.jaywalk_exposure == pytest.approx(before.jaywalk_exposure)
    np.testing.assert_allclose(after.building_riders, before.building_riders)


def test_lines_have_independent_capacity(net, assignment):
    model = CostModel(net, candidates=[feeder(net), feeder(net, 'EV-B', (800, 700))])
    score = evaluate(model, assignment, ['EV-A', 'EV-B'])
    assert set(score.shuttle_loads) == {'EV-A', 'EV-B'}
    for cid, periods in score.shuttle_loads.items():
        for time, load in periods.items():
            assert load['seats'] == pytest.approx(model.services[cid].seats_per_hour * model.p.shuttle_hours[time])
            assert load['served'] <= load['seats']


def test_prepaid_service_is_not_capitalized_or_counted_twice(net):
    c = feeder(net)
    m = bundle_metrics(400, 20, c['cost_egp'], selected=[c])
    assert m['capital_egp'] == 600_000
    assert m['annual_expenses_egp'] == 1_390_000
    expected = cba(600_000, 1_390_000, 400*5200)['discounted_payback_years']
    assert m['payback_months'] == pytest.approx(12*expected)
    b = Bundle(['EV-A'], c['cost_egp'], 400, 20, ['shuttle'])
    file_case = bundle_case(b, [c], Params().metrics, use_recipe=False)
    assert file_case['operator_view']['payback_years'] == round(expected, 2)
    assert bundle_metrics(200, 20, c['cost_egp'], selected=[c])['payback_months'] is None


def test_replay_keeps_all_scenario_losses_auditable():
    import json
    from pathlib import Path
    report = json.loads((Path(__file__).resolve().parents[1] / "web/data/narges_replay.json").read_text())
    assert report["meta"]["reconstructed"]
    demand = report["robustness"]["demand_retention"]
    assert demand["reoptimized"] and len(demand["worlds"]) == 50
    for row in report["budgets"]:
        key = str(row["budget_egp"])
        fixed, best = np.array([world[key] for world in demand["worlds"]]).T
        assert (fixed <= best).all()
        assert demand["tiers"][key]["mean_riders_lost"] == pytest.approx(np.mean(best-fixed), abs=.001)
        assert demand["tiers"][key]["p95_riders_lost"] == pytest.approx(np.percentile(best-fixed, 95), abs=.001)
        assert row["wasl_cost_egp"] <= row["budget_egp"]
        objective = row["wasl_objective"]
        assert report["assumptions"]["gamma_safe"]["value"] == .5
        assert objective["J"] == pytest.approx(objective["unlocked"] + objective["equity"]
                                                + .5 * objective["safety"], abs=.18)
        if row["budget_egp"] <= 5_000_000:
            assert objective["safety"] == 0
        assert "payback_months_upper" not in row


def test_no_silent_loss_of_pickups(net):
    invalid = feeder(net, stops=(1000, 900, 900))
    with pytest.warns(UserWarning, match='missing or duplicate'):
        model = CostModel(net, candidates=[invalid])
    assert model.snap_failures and not model.services


def test_boarding_trace_matches_uncapped_requests(net, candidates, assignment):
    model = CostModel(net, Params(scooter_willing=.35),
                      candidates + [feeder(net), feeder(net, 'EV-B', (800, 700))])
    ids = ['EV-A', 'EV-B', 'M-01']
    by_stop = {}
    result = evaluate(model, assignment, ids, stop_requests=by_stop)
    assert result.riders == pytest.approx(evaluate(model, assignment, ids).riders)
    for line, periods in result.shuttle_loads.items():
        for time, load in periods.items():
            counts = by_stop[line][time]
            assert len(counts) == len(model.services[line].stops)
            assert np.all(counts >= 0)
            assert counts.sum() == pytest.approx(load['requested'])
