"""optimizer.py on the synthetic mini-Narges (see wasl/synthetic.py for the map)."""

from collections import Counter
from itertools import combinations
import dataclasses
import json
import logging
from pathlib import Path

import numpy as np
import pytest
from pyproj import Transformer

from conftest import wgs_at
from real_size import WALK_GRAPH, real_size_city
import wasl.optimizer as optimizer_module
from wasl.demand import evaluate
from wasl.graph import CostModel
from wasl.optimizer import (Optimizer, connector_routes, cost_retention, demand_retention,
                            optimize)
from wasl.params import Params

TO_UTM = Transformer.from_crs("EPSG:4326", "EPSG:32636", always_xy=True)


@pytest.fixture(scope="module")
def result(net, buildings, candidates):
    return optimize(net, buildings, candidates, Params(), n_draws=3, seed=1, top_k=5)


@pytest.fixture(scope="module")
def fallback(net, buildings, candidates):
    p = dataclasses.replace(Params(), max_exhaustive=5, tier_exhaustive=0)
    return optimize(net, buildings, candidates, p, n_draws=0)


@pytest.fixture(scope="module")
def searched(model, assignment, candidates):
    """One Optimizer whose search already ran (its cache holds all 64 bundles)."""
    o = Optimizer(model, assignment, candidates)
    winners, _, _ = o.search()
    return o, winners


@pytest.fixture
def opt(searched):
    return searched[0]


def _j(model, assignment, ids, gamma=(1.0, 0.5)):
    """J written out independently of optimizer.py."""
    r, base = evaluate(model, assignment, ids), evaluate(model, assignment)
    equity = r.unlocked_by_persona["wheelchair"] + r.unlocked_by_persona["evening_female"]
    return r.unlocked + gamma[0] * equity + gamma[1] * (base.jaywalk_exposure - r.jaywalk_exposure)


def _crossing_gap(c1, c2):
    """Meters between two crossing pins (independent of the optimizer's line distance)."""
    a, b = TO_UTM.transform(c1["lon"], c1["lat"]), TO_UTM.transform(c2["lon"], c2["lat"])
    return float(np.hypot(a[0] - b[0], a[1] - b[1]))


def _keeps_rules(ids, budget, candidates):
    by_id = {c["id"]: c for c in candidates}
    chosen = [by_id[i] for i in ids]
    crossings = [c for c in chosen if c["category"] == "crossing"]
    return (all(c["audit_pass"] for c in chosen)
            and sum(c["cost_egp"] for c in chosen) <= budget
            and all(_crossing_gap(a, b) >= 200 for a, b in combinations(crossings, 2)))


# --- Chunk 1: exhaustive search with a cache ----------------------------------------

def test_exhaustive_path_ran_and_logged(net, buildings, candidates, caplog):
    with caplog.at_level(logging.INFO, logger="wasl.optimizer"):
        r = optimize(net, buildings, candidates, Params(), n_draws=0)
    assert r.search_path == "exhaustive" and r.n_feasible == 64      # 6 audited, all fit 1.5M
    assert "exhaustive" in caplog.text


def test_fallback_path_ran_and_logged(net, buildings, candidates, caplog, fallback):
    assert fallback.search_path == "local_search" and fallback.n_feasible is None
    p = dataclasses.replace(Params(), max_exhaustive=5, tier_exhaustive=0)
    with caplog.at_level(logging.INFO, logger="wasl.optimizer"):
        optimize(net, buildings, candidates, p, n_draws=0)
    assert "local search" in caplog.text


def test_brute_force_finds_the_same_winners(result, model, assignment, candidates):
    audited = [c["id"] for c in candidates if c["audit_pass"]]
    every = [list(s) for k in range(len(audited) + 1) for s in combinations(audited, k)]
    J = {frozenset(s): _j(model, assignment, s) for s in every}
    for tier in result.budgets:
        fits = [s for s in every if _keeps_rules(s, tier.budget_egp, candidates)]
        best = max(J[frozenset(s)] for s in fits)
        assert tier.wasl_objective["J"] == pytest.approx(best, abs=1e-9), tier.budget_egp
        winners = [frozenset(s) for s in fits if J[frozenset(s)] > best - 1e-9]
        assert frozenset(tier.wasl_selected) in winners


def test_every_bundle_keeps_the_rules(result, fallback, candidates):
    rejected = {c["id"] for c in candidates if not c["audit_pass"]}
    for r in (result, fallback):
        for tier in r.budgets:
            for ids in (tier.wasl_selected, tier.naive_selected):
                assert _keeps_rules(ids, tier.budget_egp, candidates), (tier.budget_egp, ids)
                assert not rejected & set(ids)


def test_spacing_rule_blocks_close_crossings(net, model, assignment, candidates):
    # A test-only audited crossing at x=400, 100 m east of X-02: those two may
    # never go together. X-01 (x=0) is 400 m away: fine.
    x02 = next(c for c in candidates if c["id"] == "X-02")
    near = dict(x02, id="X-NEAR", coords_wgs84=[wgs_at(net, 400, 20), wgs_at(net, 400, 80)])
    near["lon"], near["lat"] = wgs_at(net, 400, 50)
    cands = candidates + [near]
    o = Optimizer(CostModel(net, candidates=cands), assignment, cands)
    assert frozenset(("X-02", "X-NEAR")) in o.too_close
    assert frozenset(("X-01", "X-NEAR")) not in o.too_close
    bundles = o.feasible_bundles(10_000_000)
    assert bundles and not any({"X-02", "X-NEAR"} <= b for b in bundles)
    assert any({"X-01", "X-NEAR"} <= b for b in bundles)


def test_nested_tiers(result, fallback):
    for r in (result, fallback):
        J = [t.wasl_objective["J"] for t in r.budgets]
        assert all(b >= a - 1e-9 for a, b in zip(J, J[1:])), J


def test_each_bundle_evaluated_exactly_once(net, buildings, candidates, monkeypatch):
    calls = Counter()
    real = optimizer_module.evaluate

    def counting(model, assignment, ids, params):
        calls[id(model), frozenset(ids)] += 1
        return real(model, assignment, ids, params)

    monkeypatch.setattr(optimizer_module, "evaluate", counting)
    r = optimize(net, buildings, candidates, Params(), n_draws=2, top_k=5)
    assert set(calls.values()) == {1}                    # base run and each robustness world
    base_model = Counter(m for m, _ in calls).most_common(1)[0][0]
    assert sum(1 for m, _ in calls if m == base_model) == r.n_evaluated == 64


# --- Chunk 2: naive baseline ------------------------------------------------------

def test_official_wasl_never_worse_than_naive(result, fallback):
    """Only J is guaranteed by construction: the search maximises J, and the naive
    bundle is always one of the bundles it considers (the fallback starts from it).
    Unlocked riders alone are NOT guaranteed (J also counts equity and safety), so
    they are reported (wasl_/naive_unlocked_riders, vs_naive_pct), not asserted."""
    for r in (result, fallback):
        for t in r.budgets:
            assert t.wasl_objective["J"] >= t.naive_objective["J"] - 1e-9, (r.search_path, t)


def test_naive_buys_by_standalone_j_per_egp(opt, candidates):
    cost = {c["id"]: c["cost_egp"] for c in candidates}
    ratio = {i: opt.J({i}) / cost[i] for i in opt.audited}
    order = sorted(opt.audited, key=lambda i: -ratio[i])
    for budget in Params().budget_tiers:
        expect, spent = [], 0
        for i in order:                                  # all synthetic crossings are 300 m apart
            if spent + cost[i] <= budget:
                expect.append(i)
                spent += cost[i]
        assert opt.naive(budget) == frozenset(expect), budget


def test_synergy_bonus_and_vs_naive(result, opt):
    for t in result.budgets:
        alone = sum(opt.score({i}).unlocked for i in t.wasl_selected)
        assert t.synergy_bonus_riders == pytest.approx(t.wasl_unlocked_riders - alone)
        if t.naive_unlocked_riders == 0:
            assert t.vs_naive_pct is None
        else:
            assert t.vs_naive_pct == pytest.approx(
                100 * (t.wasl_unlocked_riders - t.naive_unlocked_riders) / t.naive_unlocked_riders)


def test_three_parts_add_up_to_j(result):
    for t in result.budgets:
        assert sum(t.wasl_unlocked_by_persona.values()) == pytest.approx(t.wasl_unlocked_riders)
        assert t.wasl_objective["equity"] == pytest.approx(
            t.wasl_unlocked_by_persona["wheelchair"] + t.wasl_unlocked_by_persona["evening_female"])
        for o in (t.wasl_objective, t.naive_objective):
            assert o["J"] == pytest.approx(o["unlocked"] + 1.0 * o["equity"] + 0.5 * o["safety"])
    assert result.assumptions["gamma_eq"] == 1.0 and result.assumptions["gamma_safe"] == 0.5
    assert "assumed" in result.assumptions["note"]


# --- Chunk 3: corridor optimality table ------------------------------------------

FIELDS = {"id", "audit_pass", "cost_egp", "standalone_riders", "standalone_J", "swap_J",
          "bundle_rank", "note"}


def test_corridor_table_lists_every_crossing(result, candidates):
    rows = {r["id"]: r for r in result.corridor_ranking}
    crossings = {c["id"] for c in candidates if c["category"] == "crossing"}
    assert set(rows) == crossings and all(set(r) == FIELDS for r in rows.values())
    for c in candidates:
        if c["category"] == "crossing" and not c["audit_pass"]:
            r = rows[c["id"]]
            assert r["note"] == c["audit_evidence"]
            assert r["standalone_riders"] is r["standalone_J"] is r["swap_J"] is None
            assert r["cost_egp"] is None                 # a rejected site's cost is never read
        elif c["category"] == "crossing":
            assert rows[c["id"]]["cost_egp"] == c["cost_egp"]
    ranked = [r for r in result.corridor_ranking if r["bundle_rank"] is not None]
    assert [r["bundle_rank"] for r in ranked] == list(range(1, len(ranked) + 1))
    assert ranked[0]["note"] == f"best of {len(ranked)} audited sites"
    assert not any("no better" in r["note"].lower() for r in result.corridor_ranking)


def test_swap_test_winning_crossing_is_best(result):
    headline = next(t for t in result.budgets if t.budget_egp == Params().headline_budget)
    winner_j = headline.wasl_objective["J"]
    rows = [r for r in result.corridor_ranking if r["swap_J"] is not None]
    mine = [r for r in rows if r["id"] in headline.wasl_selected]
    assert mine and all(r["swap_J"] == pytest.approx(winner_j) for r in mine)
    assert all(r["swap_J"] <= winner_j + 1e-9 for r in rows)


def test_swap_marks_over_budget(net, model, assignment, candidates):
    o = Optimizer(model, assignment, candidates,
                  costs={**{c["id"]: c["cost_egp"] for c in candidates}, "X-02": 700_000})
    winners, _, _ = o.search()
    headline = winners[Params().headline_budget]
    assert "X-01" in headline
    rows = {r["id"]: r for r in o.corridor_ranking(headline)}
    assert rows["X-02"]["note"] == "over budget" and rows["X-02"]["swap_J"] is None
    assert rows["X-02"]["standalone_J"] is not None


# --- Chunk 4: synergy trio --------------------------------------------------------

MOCK = Path(__file__).resolve().parents[1] / "tests" / "data" / "mock_wasl_results.json"


def test_synergy_trio(result, opt):
    trio = result.synergy_trio
    assert len(trio["ids"]) == 3 and len(trio["subsets"]) == 8
    assert trio["subsets"]["none"] == 0
    mock = json.loads(MOCK.read_text())["synergy_trio"]
    rename = dict(zip(mock["ids"], trio["ids"]))
    as_ours = {"+".join(rename[i] for i in key.split("+")) if key != "none" else "none"
               for key in mock["subsets"]}
    assert set(trio["subsets"]) == as_ours                       # same key format as the mock
    assert set(mock) <= set(trio)                                # ids, subsets, sum..., joint
    joint = "+".join(trio["ids"])
    assert trio["joint"] == trio["subsets"][joint]
    assert trio["sum_of_standalones"] == pytest.approx(sum(trio["subsets"][i] for i in trio["ids"]))


def test_trio_has_the_largest_synergy(result, opt):
    headline = result.winners[Params().headline_budget]
    pool = headline if len(headline) >= 3 else result.winners[max(result.winners)]
    syn = lambda ids: opt.score(ids).unlocked - sum(opt.score({i}).unlocked for i in ids)
    best = max(syn(t) for t in combinations(pool, 3))
    assert result.synergy_trio["synergy"] == pytest.approx(best)


# --- Chunk 5: connector routes ------------------------------------------------------

def test_connector_route_from_dock_to_station(net, model, candidates):
    feats = connector_routes(model, ["X-01", "M-01"])
    assert len(feats) == 1
    f = feats[0]
    assert f["type"] == "Feature" and f["geometry"]["type"] == "LineString"
    coords = np.array(f["geometry"]["coordinates"])
    assert coords.shape[1] == 2 and len(coords) >= 2
    assert np.all((31.40 < coords[:, 0]) & (coords[:, 0] < 31.52))     # lon near Narges
    assert np.all((29.98 < coords[:, 1]) & (coords[:, 1] < 30.07))     # lat near Narges
    dock = next(c for c in candidates if c["id"] == "M-01")
    m = lambda a, b: np.hypot(*np.subtract(TO_UTM.transform(*a), TO_UTM.transform(*b)))
    assert m(coords[0], (dock["lon"], dock["lat"])) < 1               # starts at the dock
    assert m(coords[-1], (31.459884, 30.025453)) < 15                 # ends at the station
    assert f["properties"]["id"] == "M-01" and f["properties"]["via_scooter"]
    assert {k: f["properties"][k] for k in ("from", "via", "to", "mode")} == dict(
        **{"from": "M-01"}, via="X-01", to="station", mode="e-scooter")


def test_no_dock_no_routes(model):
    assert connector_routes(model, []) == []
    assert connector_routes(model, ["X-01", "SH-01"]) == []


def test_tier_routes_only_with_a_dock(result):
    for t in result.budgets:
        assert bool(t.connector_routes_geojson) == ("M-01" in t.wasl_selected)


# --- Chunk 6: robustness and gamma sensitivity -----------------------------------

def _bounded(report, winners):
    assert set(report["tiers"]) == set(winners)
    for tier in report["tiers"].values():
        assert 0 <= tier["exact_retention_pct"] <= 100
        assert 0 <= tier["mean_jaccard"] <= 1
        assert 0 <= tier.get("wasl_ge_naive_pct", 0) <= 100


def test_demand_retention_is_deterministic_and_bounded(net, buildings, searched):
    opt, winners = searched
    a = demand_retention(opt, winners, net, buildings, n_draws=3, seed=7, top_k=5)
    b = demand_retention(opt, winners, net, buildings, n_draws=3, seed=7, top_k=5)
    assert a == b and a["n_draws"] == 3
    _bounded(a, winners)
    for row in a["tiers"].values():
        assert 0 <= row["mean_riders_lost"] <= row["worst_riders_lost"]
        assert 0 <= row["p95_riders_lost"] <= row["worst_riders_lost"]


def test_demand_retention_shortlist_is_deduplicated(net, buildings, searched):
    opt, winners = searched
    r = demand_retention(opt, winners, net, buildings, n_draws=0, top_k=20)
    assert r["shortlist_size"] <= len(opt.cache)        # 6 tiers x 20 would be 120


def test_cost_retention_needs_no_routing(searched):
    opt, winners = searched
    calls = []
    real = opt.model.route_times
    opt.model.route_times = lambda *a: calls.append(a) or real(*a)
    try:
        a = cost_retention(opt, winners, n_draws=1000, seed=7)
        b = cost_retention(opt, winners, n_draws=1000, seed=7)
    finally:
        del opt.model.route_times
    assert calls == []
    assert a == b and a["n_draws"] == 1000 and a["pool_size"] == len(opt.cache)
    _bounded(a, winners)


def test_cost_retention_without_spread_keeps_every_winner(searched, model, assignment,
                                                          candidates):
    opt, winners = searched
    still = Optimizer(model, assignment, candidates)
    still.cache = opt.cache                             # same scores, no re-routing
    still.p = dataclasses.replace(opt.p, cost_spread=0.0)
    r = cost_retention(still, winners, n_draws=20)
    assert all(t["exact_retention_pct"] == 100 for t in r["tiers"].values())


def test_result_reports_both_retentions(result):
    assert set(result.robustness) == {"demand_retention", "cost_retention"}
    assert result.robustness["demand_retention"]["n_draws"] == 3
    assert result.robustness["cost_retention"]["n_draws"] == Params().cost_draws == 1000
    for report in result.robustness.values():
        _bounded(report, result.winners)


def test_gamma_sensitivity_needs_no_routing(searched):
    opt, winners = searched
    calls = []
    real = opt.model.route_times
    opt.model.route_times = lambda *a: calls.append(a) or real(*a)
    try:
        g = opt.gamma_sensitivity(winners)
    finally:
        del opt.model.route_times
    assert calls == []
    assert g["zero"]["gamma_eq"] == 0 and g["double"]["gamma_safe"] == 1.0
    for case in g.values():
        assert set(case["tiers"]) == set(winners)
        for t, row in case["tiers"].items():
            assert row["changed"] == (frozenset(row["winner"]) != winners[t])


# --- Timing ------------------------------------------------------------------------

def test_timing_optimizer_synthetic(net, buildings, candidates, capsys):
    import time
    p = Params()
    start = time.perf_counter()
    r = optimize(net, buildings, candidates, p)                 # 50 robustness draws
    total = time.perf_counter() - start
    with capsys.disabled():
        print(f"\n[timing] optimize() synthetic: {total:.1f} s for {r.n_evaluated} bundles "
              f"+ {p.robustness_draws} demand draws x "
              f"{r.robustness['demand_retention']['shortlist_size']} shortlisted "
              f"+ {p.cost_draws} cost draws")


@pytest.mark.skipif(not WALK_GRAPH.exists(), reason="data/processed/walk_graph.graphml missing")
def test_timing_optimizer_real_size_estimate(tmp_path, capsys):
    """Measure the pieces on the real-size graph with 12 fake candidates, then
    extrapolate a full run (exhaustive search + 50 demand draws + 1,000 cost draws)."""
    import time
    import warnings
    from wasl.demand import assign_buildings
    from wasl.graph import load_candidates, load_network
    buildings = real_size_city(tmp_path, many_candidates=True)
    p = Params()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")                       # fake data: snap warnings
        net, cands = load_network(tmp_path), load_candidates(tmp_path)
        start = time.perf_counter()
        model = CostModel(net, p, cands)
        a = assign_buildings(net, buildings, p)
        setup = time.perf_counter() - start
    o = Optimizer(model, a, cands, p)
    assert len(o.audited) == 12
    bundles = o.feasible_bundles(max(p.budget_tiers))
    rng = np.random.default_rng(0)
    sample = [bundles[i] for i in rng.choice(len(bundles), 16, replace=False)]
    o.score(())                                              # baseline cached first
    per = []
    for b in sample:
        start = time.perf_counter()
        o.score(b)
        per.append(time.perf_counter() - start)
    t_bundle = float(np.median(per))
    shortlist = min(len(p.budget_tiers) * p.robustness_top_k, len(bundles))
    per_draw = setup + (shortlist + len(o.audited) + len(p.budget_tiers)) * t_bundle
    base = len(bundles) * t_bundle

    # Cost draws need the full cache: stand-in scores (random riders) for every bundle.
    some = o.score(sample[0])
    for b in bundles:
        o.cache.setdefault(b, dataclasses.replace(some, unlocked=float(rng.random() * 100)))
    winners = {t: o.best([b for b in bundles if o.fits(b, t)]) for t in p.budget_tiers}
    start = time.perf_counter()
    cost_retention(o, winners)
    cost_s = time.perf_counter() - start
    total = base + p.robustness_draws * per_draw + cost_s
    with capsys.disabled():
        print(f"\n[timing] optimizer real size, 12 candidates: {len(bundles)} feasible bundles, "
              f"{t_bundle * 1000:.0f} ms/bundle (median of 16), world setup {setup:.1f} s"
              f"\n  estimate: search {base / 60:.1f} min + demand draws "
              f"{p.robustness_draws} x {per_draw:.1f} s + {p.cost_draws} cost draws {cost_s:.1f} s"
              f" (measured) = {total / 60:.1f} min in all")
