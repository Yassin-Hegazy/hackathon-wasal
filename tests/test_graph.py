"""graph.py on the synthetic mini-Narges (see wasl/synthetic.py for the map)."""

from pathlib import Path

import numpy as np
import pytest

from conftest import edge_between, node_at, time_ms, wgs_at
from wasl.graph import (CostModel, Overrides, combine_fixes, fix_overrides, load_candidates,
                        load_network, shortest_tree, snap_fixes)
from wasl.params import PERSONAS, TIMES, Params


# --- Chunk 2: loading --------------------------------------------------------

def test_types_are_coerced(net, contract_dir):
    # The graphml on disk is all strings, like OSMnx writes it.
    assert "False" in (contract_dir / "ground_graph.graphml").read_text()
    assert net.is_stairs.dtype == bool and net.is_crossing.dtype == bool
    assert net.is_arterial.dtype == bool and net.is_gate.dtype == bool
    assert net.length.dtype == np.float64
    assert np.issubdtype(net.lts.dtype, np.integer)
    assert net.is_stairs.any() and not net.is_stairs.all()   # "False" did not become True


def test_parallel_links_kept_mirror_copies_dropped(net):
    from collections import Counter
    pairs = Counter((min(a, b), max(a, b)) for a, b in zip(net.u, net.v))
    under_bridge = (min(node_at(net, -800, 20), node_at(net, -800, 80)),
                    max(node_at(net, -800, 20), node_at(net, -800, 80)))
    assert pairs.pop(under_bridge) == 2                 # jaywalk + footbridge both kept
    assert set(pairs.values()) == {1}                   # OSMnx a->b / b->a copies merged


def test_footbridge_added_as_baseline_crossing(net):
    fb = np.flatnonzero(net.crossing_type == "footbridge")
    assert len(fb) == 1
    k = fb[0]
    assert net.is_stairs[k] and net.is_crossing[k]
    assert net.length[k] == pytest.approx(80)           # stairs up and down
    assert {tuple(net.xy[net.u[k]] - net.xy[net.station]),
            tuple(net.xy[net.v[k]] - net.xy[net.station])} == {(-800, 20), (-800, 80)}


def test_curved_geometry_is_read(net):
    stairs = node_at(net, 0, 0), node_at(net, -100, -300)
    k = edge_between(net, *stairs)
    assert len(net.geoms[k].coords) == 3                      # the bend survived
    assert net.length[k] > np.hypot(100, 300)                 # longer than straight


def test_gate_node(net):
    gate = node_at(net, 600, 400)
    assert net.is_gate.sum() == 1 and net.is_gate[gate]
    assert net.gate_compound[gate] == "C-01"
    assert set(net.gate_compound) == {"", "C-01"}             # only gates carry an id


def test_station_found(net):
    assert np.allclose(net.xy[net.station], net.xy[node_at(net, 0, 0)])


def test_safety_scores(net, contract_dir):
    danger = edge_between(net, node_at(net, 200, 200), node_at(net, 200, 300))
    grave = edge_between(net, node_at(net, 0, 400), node_at(net, 0, 500))
    dogs = edge_between(net, node_at(net, 0, -100), node_at(net, 0, -200))
    unverified = edge_between(net, node_at(net, -200, 300), node_at(net, -200, 400))
    assert net.social[danger] == 3 and net.social[grave] == 0 and net.dogs[dogs] == 6
    assert net.social[unverified] == 10                       # ignored by default
    assert (net.social == 10).sum() == net.n_edges - 2        # zones hit one edge each

    net_all = load_network(contract_dir, include_unverified=True)
    assert net_all.social[unverified] == 0


def test_shade_defaults_to_zero(net):
    assert all((s == 0).all() for s in net.sigma.values())


# --- Chunk 3: edge costs -----------------------------------------------------


def _spine_edge(net):
    """(0,80)-(0,200): exposed, continuous sidewalk, no safety zones, under SH-01."""
    return edge_between(net, node_at(net, 0, 80), node_at(net, 0, 200))


def test_costs_finite_and_positive(net):
    m = CostModel(net)
    for persona in PERSONAS:
        for time in TIMES:
            cost, keep = m.base(persona, time)
            assert np.isfinite(cost).all() and (cost > 0).all()
            assert keep.dtype == bool


def test_heat_adds_exactly_the_configured_factor(net):
    m, p, k = CostModel(net), Params(), _spine_edge(net)
    walk_min = net.length[k] / 75.0
    c08, c13 = m.base("choice", "08:00")[0][k], m.base("choice", "13:30")[0][k]
    assert c08 == pytest.approx(walk_min)                  # perfect street at 08:00
    assert c13 - c08 == pytest.approx(walk_min * 3 * p.unit["heat"])   # 0.6 x walk time


def test_penalty_cap(net):
    hot = Params()
    hot.unit["heat"] = 100.0                               # absurd heat -> P far above cap
    m, k = CostModel(net, hot), _spine_edge(net)
    assert m.base("choice", "13:30")[0][k] == pytest.approx(net.length[k] / 75.0 * 3.5)


def test_crossing_minutes(net):
    m, p = CostModel(net), Params()
    k = edge_between(net, node_at(net, 0, 20), node_at(net, 0, 80))   # jaywalk at the station
    walk = 60 / 75.0 * (1 + 1 * 0.1 * 0.5)                 # exposed sidewalk phi 0.5
    assert m.base("captive", "08:00")[0][k] == pytest.approx(walk + 1.5)
    assert m.base("evening_female", "08:00")[0][k] == pytest.approx(walk + 1.5 + 10.0)
    for persona in ("choice", "wheelchair", "scooter"):
        assert not m.base(persona, "08:00")[1][k], persona


def test_wheelchair_blocks(net):
    keep = CostModel(net).base("wheelchair", "08:00")[1]
    assert not keep[net.is_stairs].any()
    assert not keep[net.sidewalk == "stairs_blocked"].any()
    fragmented = (net.sidewalk == "fragmented_ramps") & ~net.is_stairs
    assert keep[fragmented].all()
    times, _ = CostModel(net).base("wheelchair", "08:00")
    assert np.all(times[fragmented] >= 2.9 * net.length[fragmented] / Params().speed_of("wheelchair"))
    assert keep[net.sidewalk == "continuous"].any()


def test_grave_danger_blocks_evening_female_at_night_only(net):
    grave = edge_between(net, node_at(net, 0, 400), node_at(net, 0, 500))
    m = CostModel(net)
    assert not m.base("evening_female", "19:30")[1][grave]
    assert m.base("evening_female", "13:30")[1][grave]
    assert m.base("choice", "19:30")[1][grave]


def test_unverified_zones_change_nothing_unless_asked(net, city, contract_dir, tmp_path):
    # Same city with the unverified zone deleted from the file altogether.
    from dataclasses import replace
    from wasl.synthetic import write_contract_files
    write_contract_files(replace(city, safety_zones=city.safety_zones[city.safety_zones.verified]),
                         tmp_path)
    without = CostModel(load_network(tmp_path))
    default = CostModel(net)
    for persona in PERSONAS:
        for time in TIMES:
            for a, b in zip(default.base(persona, time), without.base(persona, time)):
                assert np.array_equal(a, b)

    unv = edge_between(net, node_at(net, -200, 300), node_at(net, -200, 400))
    m_all = CostModel(load_network(contract_dir, include_unverified=True))
    assert default.base("evening_female", "19:30")[1][unv]
    assert not m_all.base("evening_female", "19:30")[1][unv]


def test_perturbed_params_run(net):
    rng = np.random.default_rng(1)
    for _ in range(5):
        m = CostModel(net, Params().perturbed(rng, 0.25))
        for persona in PERSONAS:
            assert np.isfinite(m.base(persona, "13:30")[0]).all()


# --- Chunk 4: fixes as overrides ---------------------------------------------


ALL_GOOD = ["X-01", "X-02", "X-03", "SH-01", "SW-01", "M-01"]


def _pairs(net, edges):
    """Edge indices -> set of ((dx,dy),(dx,dy)) station-relative endpoints, for readable asserts."""
    rel = lambda i: tuple(np.round(net.xy[i] - net.xy[net.station]).astype(int))
    return {frozenset((rel(net.u[k]), rel(net.v[k]))) for k in edges}


def _vertical(x, ys):
    return {frozenset(((x, a), (x, b))) for a, b in zip(ys, ys[1:])}


def test_each_fix_snaps_where_expected(net, candidates):
    s = snap_fixes(net, candidates)
    x01 = s["X-01"].crossings[0]
    assert {x01["u"], x01["v"]} == {node_at(net, 0, 20), node_at(net, 0, 80)}
    assert _pairs(net, s["SH-01"].shade) == _vertical(0, [80, 200, 300, 400, 500])
    assert _pairs(net, s["SW-01"].sidewalk) == _vertical(0, [0, -100, -200, -300, -400])
    assert list(s["M-01"].docks) == [node_at(net, 0, 1000)]
    (link,) = s["M-01"].connectors
    assert {link["u"], link["v"]} == {node_at(net, 0, 1000), node_at(net, 0, 500)}
    assert link["length"] == pytest.approx(500, abs=0.1)        # coords rounded to ~1 cm


def test_rejected_candidates_never_used(net, candidates):
    s = snap_fixes(net, candidates)
    assert "X-04" not in s and "X-05" not in s
    fx = combine_fixes(s, ["X-04", "X-05"])
    assert fx.used == [] and fx.crossings == [] and fx.docks.size == 0
    with_rejects = combine_fixes(s, ["X-01", "X-04", "X-05"])
    assert with_rejects.used == ["X-01"]


def test_fixes_never_mutate_the_base(net, candidates):
    before = {k: getattr(net, k).copy() for k in ("u", "v", "length", "sidewalk", "is_stairs",
                                                  "lts", "social", "dogs")}
    sigma13 = net.sigma["13:30"].copy()
    m = CostModel(net)
    base_cost = m.base("wheelchair", "13:30")[0].copy()
    fx = fix_overrides(net, candidates, ALL_GOOD)
    for persona in PERSONAS:
        m.edge_costs(persona, "13:30", fx)
    for k, arr in before.items():
        assert np.array_equal(getattr(net, k), arr), k
    assert np.array_equal(net.sigma["13:30"], sigma13)
    assert np.array_equal(m.base("wheelchair", "13:30")[0], base_cost)


def test_shade_fix_lowers_heat_cost(net, candidates):
    m, k = CostModel(net), _spine_edge(net)
    fx = fix_overrides(net, candidates, ["SH-01"])
    hot, shaded = m.base("choice", "13:30")[0][k], m.edge_costs("choice", "13:30", fx).cost[k]
    walk_min = net.length[k] / 75.0
    assert shaded < hot
    assert shaded == pytest.approx(walk_min * (1 + 0.6 * (1 - 0.9)))


def test_sidewalk_fix_speeds_up_wheelchair_access(net, candidates):
    m = CostModel(net)
    spine = snap_fixes(net, candidates)["SW-01"].sidewalk
    before, keep = m.base("wheelchair", "08:00")
    assert keep[spine].all()
    after = m.edge_costs("wheelchair", "08:00", fix_overrides(net, candidates, ["SW-01"]))
    assert np.all(after.cost[spine] < before[spine])
    assert m.edge_costs("wheelchair", "08:00", fix_overrides(net, candidates, ["SW-01"])).keep[spine].all()


def test_new_crossing_open_to_everyone(net, candidates):
    fx = fix_overrides(net, candidates, ["X-01"])
    for persona in PERSONAS:
        ec = CostModel(net).edge_costs(persona, "19:30", fx)
        assert len(ec.cost) == net.n_edges + 1 and ec.keep[-1] and not ec.jaywalk[-1]


def test_connector_is_ride_only(net, candidates):
    fx = fix_overrides(net, candidates, ["M-01"])
    for persona in ("captive", "choice"):
        ec = CostModel(net).edge_costs(persona, "08:00", fx)
        assert len(ec.cost) == net.n_edges + 1
        assert not ec.keep[-1] and ec.ride[-1]            # nobody walks it, scooters ride it


def test_cost_model_snaps_candidates_once(net, candidates):
    m = CostModel(net, candidates=candidates)
    assert set(m.fixes) == set(ALL_GOOD)                      # rejected sites never snapped
    fx = m.overrides(["X-01", "X-04", "SW-01"])
    assert fx.used == ["X-01", "SW-01"] and len(fx.crossings) == 1
    assert CostModel(net).fixes == {} and CostModel(net).overrides(["X-01"]).used == []


def test_warns_when_candidate_snaps_to_nothing(net, candidates):
    lost = dict(candidates[0], id="X-99", coords_wgs84=[[31.0, 29.0], [31.0, 29.001]])
    with pytest.warns(UserWarning, match="X-99"):
        snap_fixes(net, [lost])


# --- Chunk 5: routing ----------------------------------------------------------


def _meters(net, result, node):
    """Length of the best route (straight lines between nodes; fine on this grid)."""
    path = [p for p in result.path(node) if p < net.n_nodes]
    return sum(np.hypot(*(net.xy[a] - net.xy[b])) for a, b in zip(path, path[1:]))


def test_zero_weight_edge_survives():
    r = shortest_tree(3, [0, 1], [1, 2], [0.0, 1.0], [False, False], sources=[0], n_walk=3)
    assert r.time[2] == pytest.approx(1.0) and np.isfinite(r.time[1])


def test_duplicate_pairs_keep_cheapest_not_sum():
    r = shortest_tree(2, [0, 1], [1, 0], [5.0, 1.0], [False, True], sources=[0], n_walk=2)
    assert r.time[1] == pytest.approx(1.0) and r.jaywalks[1] == 1


def test_arterial_wall_for_choice(net, candidates):
    m, home = CostModel(net), node_at(net, 0, 80)
    before = m.route_times("choice", "08:00")
    assert _meters(net, before, home) > 1500                # jaywalk at the station is blocked
    assert before.jaywalks is None                          # only counted for captive
    after = m.route_times("choice", "08:00", fix_overrides(net, candidates, ["X-01"]))
    assert _meters(net, after, home) < 100
    assert after.time[home] < 3


def test_footbridge_not_hidden_by_jaywalk_on_same_nodes(net):
    # The jaywalk under FB-01 is shorter (60 m vs 80 m). If the loader had kept only
    # the shorter link, choice riders (who can't jaywalk) would lose the bridge.
    m, home = CostModel(net), node_at(net, 0, 80)
    path = m.route_times("choice", "08:00").path(home)
    a, b = node_at(net, -800, 80), node_at(net, -800, 20)
    assert (a, b) in list(zip(path, path[1:]))              # crosses via the footbridge
    assert 1600 < _meters(net, m.route_times("choice", "08:00"), home) < 1800   # not the U-turn


def test_captive_jaywalks_until_the_fix(net, candidates):
    m, home = CostModel(net), node_at(net, 0, 80)
    before = m.route_times("captive", "08:00")
    assert before.jaywalks[home] >= 1
    assert before.time[home] < m.route_times("choice", "08:00").time[home]   # quicker than choice
    after = m.route_times("captive", "08:00", fix_overrides(net, candidates, ["X-01"]))
    assert after.jaywalks[home] == 0 and after.time[home] < 3


def test_wheelchair_south_cluster(net, candidates):
    m, south = CostModel(net), node_at(net, 0, -300)
    slow = m.route_times("wheelchair", "08:00").time[south]
    assert np.isfinite(slow)
    fixed = m.route_times("wheelchair", "08:00", fix_overrides(net, candidates, ["SW-01"]))
    assert fixed.time[south] < slow


def test_unreachable_is_marked_not_nan(net):
    # Retain an explicit hard-block scenario to exercise unreachable routes.
    strict = Params(sidewalk_block={"wheelchair": ("stairs_blocked", "fragmented_ramps")})
    r = CostModel(net, strict).route_times("wheelchair", "08:00")
    assert not np.isnan(r.time).any() and np.isinf(r.time).any()
    c = CostModel(net).route_times("captive", "08:00")
    assert c.time[net.station] == 0 and c.jaywalks[net.station] == 0
    lonely = shortest_tree(3, [0], [1], [1.0], [False], sources=[0], n_walk=3)
    assert np.isinf(lonely.time[2]) and lonely.jaywalks[2] == -1


# --- Chunk 6: scooter as a two-layer graph -----------------------------------


def _arterial_dock(net, candidates, with_connector=True):
    """Test candidate: a dock on the north carriageway at x=800, whose connector runs
    600 m along the LTS 4 arterial to the X-01 crossing."""
    m01 = next(c for c in candidates if c["id"] == "M-01")
    lon, lat = wgs_at(net, 800, 80)
    line = [wgs_at(net, 800, 80), wgs_at(net, 0, 80)] if with_connector else [[lon, lat]]
    return dict(m01, id="M-ART", lon=lon, lat=lat, coords_wgs84=line)


def test_ride_layer_never_has_lts4_or_jaywalk(net, candidates):
    m = CostModel(net)
    fx = fix_overrides(net, candidates, ALL_GOOD)
    fx_art = fix_overrides(net, candidates + [_arterial_dock(net, candidates)],
                           ALL_GOOD + ["M-ART"])
    for f in (fx, fx_art):
        for time in TIMES:
            ride = m.edge_costs("scooter", time, f).ride[:net.n_edges]
            assert ride.any()
            assert not (net.lts[ride] == 4).any()
            assert not (net.crossing_type[ride] == "jaywalk").any()
            assert not net.is_stairs[ride].any()


def test_far_dock_needs_crossing_and_connector(net, candidates):
    m, dock = CostModel(net), node_at(net, 0, 1000)
    no_connector = [dict(c, coords_wgs84=c["coords_wgs84"][:1]) if c["id"] == "M-01" else c
                    for c in candidates]
    cases = {
        "dock only": (candidates, ["M-01"], False),
        "crossing only": (candidates, ["X-01"], False),
        "crossing + dock without connector": (no_connector, ["X-01", "M-01"], False),
        "crossing + dock + connector": (candidates, ["X-01", "M-01"], True),
    }
    for name, (cands, ids, rides) in cases.items():
        r = m.route_times("captive", "08:00", fix_overrides(net, cands, ids))
        assert r.via_scooter[dock] == rides, name

    walk_only = m.route_times("captive", "08:00", fix_overrides(net, candidates, ["X-01"]))
    scoot = m.route_times("captive", "08:00", fix_overrides(net, candidates, ["X-01", "M-01"]))
    assert scoot.time[dock] < walk_only.time[dock]
    assert scoot.jaywalks[dock] == 0


def test_connector_along_arterial_makes_dock_reachable(net, candidates):
    m, dock = CostModel(net), node_at(net, 800, 80)
    with_link = candidates + [_arterial_dock(net, candidates)]
    without = candidates + [_arterial_dock(net, candidates, with_connector=False)]
    r_without = m.route_times("captive", "08:00", fix_overrides(net, without, ["X-01", "M-ART"]))
    r_with = m.route_times("captive", "08:00", fix_overrides(net, with_link, ["X-01", "M-ART"]))
    assert not r_without.via_scooter[dock]                  # arterial itself is never rideable
    assert r_with.via_scooter[dock] and r_with.jaywalks[dock] == 0
    assert r_with.time[dock] < r_without.time[dock]


def test_scooter_only_for_captive_and_choice(net, candidates):
    fx = fix_overrides(net, candidates, ["X-01", "M-01"])
    m = CostModel(net)
    for persona in ("wheelchair", "evening_female"):
        assert not m.route_times(persona, "08:00", fx).via_scooter.any()
    assert m.route_times("choice", "08:00", fx).via_scooter.any()


def test_route_times_with_perturbed_params(net, candidates):
    rng = np.random.default_rng(7)
    for scale in (0.75, 1.25):
        m = CostModel(net, Params().scaled(scale))
        fx = fix_overrides(net, candidates, ALL_GOOD)
        for persona in PERSONAS[:-1]:
            for time in TIMES:
                r = m.route_times(persona, time, fx)
                assert not np.isnan(r.time).any()
    m = CostModel(net, Params().perturbed(rng))
    assert np.isfinite(m.route_times("captive", "13:30").time[net.station])


# --- Timing ------------------------------------------------------------------

def timing_report(m, fx, repeats):
    """ms per call for each needed (persona, time), and per bundle (all 8 calls)."""
    per_call = {run: time_ms(lambda: m.route_times(*run, fx), repeats)
                for run in m.p.route_runs}
    bundle = time_ms(lambda: [m.route_times(*run, fx) for run in m.p.route_runs], repeats)
    calls = ", ".join(f"{p[:4]} {t[:2]} {ms:.2f}" for (p, t), ms in per_call.items())
    return f"{calls} | bundle (8 calls) {bundle:.1f} ms"


def test_timing_synthetic(net, candidates, capsys):
    m = CostModel(net)
    snapped = snap_fixes(net, candidates)
    no_dock = timing_report(m, combine_fixes(snapped, ["X-01", "SH-01"]), 20)
    all_on = timing_report(m, combine_fixes(snapped, ALL_GOOD), 20)
    with capsys.disabled():
        print(f"\n[timing] synthetic ({net.n_nodes} nodes, {net.n_edges} edges), ms:"
              f"\n  no dock: {no_dock}\n  all on:  {all_on}")


REAL = Path(__file__).resolve().parents[1] / "data" / "processed"


@pytest.mark.skipif(not (REAL / "ground_graph.graphml").exists(),
                    reason="real data/processed/ground_graph.graphml not delivered yet")
def test_timing_real(capsys):
    real = load_network(REAL)
    snapped = snap_fixes(real, load_candidates(REAL))
    report = timing_report(CostModel(real), combine_fixes(snapped, list(snapped)), 10)
    with capsys.disabled():
        print(f"\n[timing] real ({real.n_nodes} nodes, {real.n_edges} edges), ms:\n  {report}")
