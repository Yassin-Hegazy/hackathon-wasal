"""demand.py on the synthetic mini-Narges (see wasl/synthetic.py for the map)."""

import dataclasses
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
from pyproj import Transformer
from shapely.geometry import box

from conftest import node_at, time_ms
from wasl.demand import assign_buildings, evaluate, logit
from wasl.graph import CostModel, load_candidates, load_network
from wasl.params import Params


def _blocks(net, centers, size=10):
    """Test buildings: small squares centred (dx, dy) meters from the station."""
    sx, sy = net.xy[net.station]
    return gpd.GeoDataFrame(
        [dict(bldg_id=f"T-{i}", est_commuters=100, compound_id=None,
              geometry=box(sx + dx - size / 2, sy + dy - size / 2,
                           sx + dx + size / 2, sy + dy + size / 2))
         for i, (dx, dy) in enumerate(centers)], crs="EPSG:32636")


# --- Chunk 2: the S-curve and buildings -> nodes ------------------------------

def test_logit_shape():
    p = Params()
    t0, p_max = p.logit["t0"], p.logit["p_max"]
    assert logit(t0, p) == pytest.approx(p_max / 2)
    assert logit(np.inf, p) == 0 and logit(np.nan, p) == 0
    curve = logit(np.linspace(0, 60, 601), p)
    assert (np.diff(curve) < 0).all()                         # strictly decreasing
    assert 0 < curve.min() and curve.max() < p_max


def test_logit_never_overflows_or_nans():
    with np.errstate(all="raise"):                            # any overflow -> error
        big = logit(np.array([1e6, 1e300, np.inf, 0.0]))
    assert not np.isnan(big).any() and big[2] == 0


def test_buildings_snap_to_nearest_node(net, assignment, buildings):
    assert len(assignment.node) == len(buildings)
    # Building 0 sits at (-300, 140): its nearest node is on the arterial, 60 m south.
    assert assignment.node[0] == node_at(net, -300, 80)
    assert assignment.access_m[0] == pytest.approx(60)
    plain = assignment.compound_id == ""
    assert (assignment.exit_node[plain, 0] == assignment.node[plain]).all()


def test_compound_buildings_leave_only_by_their_gate(net, assignment):
    inside = assignment.compound_id == "C-01"
    assert inside.sum() == 4
    gate = node_at(net, 600, 400)
    assert (assignment.exit_node[inside, 0] == gate).all()
    assert (assignment.exit_node[inside, 1:] == -1).all()     # no other way out
    assert (assignment.node[inside] != gate).any()            # gate isn't always nearest


def test_compound_makes_trip_longer(net, model, assignment, buildings):
    inside = assignment.compound_id == "C-01"
    with pytest.warns(UserWarning, match="compound data missing"):
        no_walls = assign_buildings(net, buildings.drop(columns="compound_id"))
    walled = evaluate(model, assignment).T["captive", "08:00"][inside]
    direct = evaluate(model, no_walls).T["captive", "08:00"][inside]
    assert (walled >= direct).all() and (walled > direct).any()


def test_compound_without_gate_cannot_ride(net, buildings, candidates):
    gate = node_at(net, 600, 400)
    is_gate = net.is_gate.copy()
    is_gate[gate] = False
    no_gate_net = dataclasses.replace(net, is_gate=is_gate)
    with pytest.warns(UserWarning, match="C-01"):
        a = assign_buildings(no_gate_net, buildings)
    inside = a.compound_id == "C-01"
    result = evaluate(CostModel(no_gate_net, candidates=candidates), a)
    for run in Params().route_runs:
        assert np.isinf(result.T[run][inside]).all()
        assert (result.P[run][inside] == 0).all()
        assert np.isfinite(result.T[run][~inside]).any()
    assert (result.building_riders[inside] == 0).all()


def test_missing_gate_compound_data_falls_back_with_warning(net, buildings):
    no_ids = dataclasses.replace(net, gate_compound=None)     # graph without compound_id
    with pytest.warns(UserWarning, match="compound data missing"):
        a = assign_buildings(no_ids, buildings)
    assert (a.exit_node[:, 0] == a.node).all()


def test_access_walk_is_distance_times_detour_over_speed(net, model):
    # Both buildings snap to the grid corner (-200, 300); one is 20 m farther out.
    near, far = (-190, 300), (-170, 300)
    a = assign_buildings(net, _blocks(net, [near, far]))
    corner = node_at(net, -200, 300)
    assert (a.node == corner).all()
    assert a.access_m[1] - a.access_m[0] == pytest.approx(20)
    r = evaluate(model, a)
    p = model.p
    for persona, time in p.route_runs:
        extra = r.T[persona, time][1] - r.T[persona, time][0]
        assert extra == pytest.approx(20 * p.detour_factor / p.speed_of(persona)), persona


# --- Chunk 3: riders for a bundle ----------------------------------------------

AUDITED = ["X-01", "X-02", "X-03", "SH-01", "SW-01", "M-01"]


def _rows(net, a, dy_min=-np.inf, dy_max=np.inf, dx_min=-np.inf, dx_max=np.inf):
    """Buildings whose nearest node lies in a box (meters from the station)."""
    rel = net.xy[a.node] - net.xy[net.station]
    return ((rel[:, 0] >= dx_min) & (rel[:, 0] <= dx_max)
            & (rel[:, 1] >= dy_min) & (rel[:, 1] <= dy_max))


def test_riders_follow_the_written_formula(model, assignment):
    # Recompute the spec's formula by hand, with its literal numbers.
    r = evaluate(model, assignment, ["X-01", "SH-01"])
    n, P = assignment.commuters, r.P
    cap = lambda t: 0.4 * P["captive", t] + 0.6 * P["choice", t]
    r08 = (n * (0.9 * cap("08:00") + 0.1 * P["wheelchair", "13:30"])).sum()
    r13 = (n * (0.9 * cap("13:30") + 0.1 * P["wheelchair", "13:30"])).sum()
    r19 = (n * (0.9 * 0.77 * cap("19:30") + 0.9 * 0.23 * P["evening_female", "19:30"]
                + 0.1 * P["wheelchair", "13:30"])).sum()
    assert r.riders_by_time == pytest.approx({"08:00": r08, "13:30": r13, "19:30": r19})
    assert r.riders == pytest.approx(0.5 * r08 + 0.2 * r13 + 0.3 * r19)
    assert sum(r.riders_by_persona.values()) == pytest.approx(r.riders)
    assert sum(r.unlocked_by_persona.values()) == pytest.approx(r.unlocked)
    assert r.building_riders.sum() == pytest.approx(r.riders)
    base = evaluate(model, assignment)
    assert r.unlocked == pytest.approx(r.riders - base.riders) and r.unlocked > 0
    assert base.unlocked == 0 and base.fix_ids == [] and r.fix_ids == ["X-01", "SH-01"]


def test_access_follows_the_written_formula(model, assignment):
    r = evaluate(model, assignment, ["X-01"])
    n, T = assignment.commuters, r.T
    pct = lambda hit: 100 * (n * hit).sum() / n.sum()
    assert r.access_15m_pct == pytest.approx({
        "std_08": pct(0.4 * (T["captive", "08:00"] <= 15) + 0.6 * (T["choice", "08:00"] <= 15)),
        "std_13": pct(0.4 * (T["captive", "13:30"] <= 15) + 0.6 * (T["choice", "13:30"] <= 15)),
        "fem_19": pct(T["evening_female", "19:30"] <= 15),
        "whl_13": pct(T["wheelchair", "13:30"] <= 15)})


def test_baseline_is_computed_once(net, candidates, assignment):
    m = CostModel(net, candidates=candidates)
    calls = []
    real = m.route_times
    m.route_times = lambda *args: calls.append(args) or real(*args)
    first = evaluate(m, assignment, ["X-01"])
    assert len(calls) == 16                                   # baseline + bundle, 8 each
    evaluate(m, assignment, ["SW-01"])
    assert len(calls) == 24                                   # bundle only
    assert evaluate(m, assignment) is evaluate(m, assignment)
    assert len(calls) == 24
    assert evaluate(m, assignment, ["X-04"]).fix_ids == []    # rejected: nothing to route
    assert len(calls) == 24 and first.unlocked > 0


def test_params_must_match_the_cost_model(model, assignment):
    with pytest.raises(ValueError):
        evaluate(model, assignment, ["X-01"], Params().scaled(1.25))
    assert evaluate(model, assignment, ["X-01"], Params()).unlocked > 0     # equal is fine


def test_official_no_scooter_leakage(net, candidates, model, assignment):
    # The far dock is useless until a crossing lets scooters reach the station.
    assert evaluate(model, assignment, ["M-01"]).scooter_riders == 0
    no_connector = [dict(c, coords_wgs84=c["coords_wgs84"][:1]) if c["id"] == "M-01" else c
                    for c in candidates]
    bare = CostModel(net, candidates=no_connector)
    assert evaluate(bare, assignment, ["M-01"]).scooter_riders == 0
    assert evaluate(bare, assignment, ["X-01", "M-01"]).scooter_riders == 0
    assert evaluate(model, assignment, ["X-01"]).scooter_riders == 0
    assert evaluate(model, assignment, ["X-01", "M-01"]).scooter_riders > 0


def test_official_wheelchair_south_cluster(net, model, assignment):
    south = _rows(net, assignment, dy_max=-1)
    assert south.any()

    def south_access(ids):
        T = evaluate(model, assignment, ids).T["wheelchair", "13:30"][south]
        return 100 * (assignment.commuters[south] * (T <= 15)).sum() / assignment.commuters[south].sum()

    for ids in ([], ["X-01", "X-02", "X-03"], ["SH-01", "M-01"]):
        assert south_access(ids) == 0, ids
    assert south_access(["SW-01"]) > 0


def test_monotonic_more_fixes_never_lose_riders(model, assignment):
    rng = np.random.default_rng(11)
    for _ in range(20):
        big = [i for i in AUDITED if rng.random() < 0.6]
        small = [i for i in big if rng.random() < 0.5]
        a, b = evaluate(model, assignment, small), evaluate(model, assignment, big)
        assert b.riders >= a.riders - 1e-9, (small, big)
        for k in a.access_15m_pct:
            assert b.access_15m_pct[k] >= a.access_15m_pct[k] - 1e-9, (k, small, big)
        for run in a.T:
            assert (b.T[run] <= a.T[run] + 1e-9).all(), (run, small, big)


def test_station_crossing_cuts_jaywalk_risk(model, assignment):
    base = evaluate(model, assignment)
    assert base.jaywalk_exposure > 0
    assert evaluate(model, assignment, ["X-01"]).jaywalk_risk_cut_pct > 0


def test_jaywalk_cut_is_not_clipped(model, assignment):
    # Shade on the north spine draws in captive riders who still jaywalk at the
    # station: exposure goes up, and the cut is reported as negative.
    shade = evaluate(model, assignment, ["SH-01"])
    assert shade.jaywalk_exposure > evaluate(model, assignment).jaywalk_exposure
    assert shade.jaywalk_risk_cut_pct < 0


def test_jaywalks_per_trip_holds_riders_at_baseline(model, assignment):
    # Recompute the docstring's definition by hand.
    r, base = evaluate(model, assignment, ["SH-01"]), evaluate(model, assignment)
    n, w = assignment.commuters, model.p.time_weight
    share = lambda t: 0.9 * (0.77 if t == "19:30" else 1) * 0.4
    trips = {t: n * share(t) * base.P["captive", t] for t in w}
    held = sum(w[t] * (trips[t] * r.jaywalks["captive", t]).sum() for t in w)
    assert r.jaywalks_per_trip == pytest.approx(held / sum(w[t] * trips[t].sum() for t in w))
    assert base.jaywalks_per_trip == pytest.approx(
        base.jaywalk_exposure / base.riders_by_persona["captive"])   # same thing with no fixes


def test_shade_leaves_jaywalks_per_trip_unchanged(model, assignment):
    # Shade draws in new captive riders (exposure rises), but changes nobody's route.
    base, shade = evaluate(model, assignment), evaluate(model, assignment, ["SH-01"])
    assert shade.jaywalk_exposure > base.jaywalk_exposure
    assert shade.jaywalks_per_trip == pytest.approx(base.jaywalks_per_trip, abs=1e-9)


def test_shade_adds_no_jaywalk_to_any_route(model, assignment):
    base, shade = evaluate(model, assignment), evaluate(model, assignment, ["SH-01"])
    assert set(shade.jaywalks) == {("captive", t) for t in model.p.time_weight}
    for run, after in shade.jaywalks.items():
        assert (after <= base.jaywalks[run]).all(), run


def test_crossing_lowers_jaywalks_per_trip(model, assignment):
    base, crossing = evaluate(model, assignment), evaluate(model, assignment, ["X-01"])
    assert base.jaywalks_per_trip > 0
    assert crossing.jaywalks_per_trip < base.jaywalks_per_trip


def _unlocked(model, assignment, ids):
    return evaluate(model, assignment, ids).unlocked


def test_synergy_dock_and_crossing(model, assignment):
    """Synergy needs fixes on the same route. The far-north homes ride a scooter from
    M-01's dock, but only a crossing lets the scooter reach the station: each fix
    alone does little for them, together they unlock them."""
    dock, crossing = (_unlocked(model, assignment, [i]) for i in ("M-01", "X-01"))
    assert _unlocked(model, assignment, ["M-01", "X-01"]) > dock + crossing


def test_no_synergy_on_disjoint_routes(model, assignment):
    """Synergy needs fixes on the same route. The station crossing only serves homes
    north of the arterial, the south sidewalk only the south cluster: no home uses
    both, so the gains just add up. The model must not invent synergy here."""
    crossing, sidewalk = (_unlocked(model, assignment, [i]) for i in ("X-01", "SW-01"))
    assert _unlocked(model, assignment, ["X-01", "SW-01"]) == pytest.approx(
        crossing + sidewalk, abs=1e-6)


def test_perturbed_params_never_nan(net, candidates, buildings):
    rng = np.random.default_rng(5)
    a = assign_buildings(net, buildings)
    for p in [Params().scaled(0.75), Params().scaled(1.25)] + [Params().perturbed(rng)
                                                               for _ in range(5)]:
        m = CostModel(net, p, candidates)
        for ids in ([], ["X-01"], AUDITED):
            r = evaluate(m, a, ids, p)
            numbers = [r.riders, r.unlocked, r.scooter_riders, r.jaywalk_exposure,
                       *r.riders_by_time.values(), *r.unlocked_by_persona.values(),
                       *r.access_15m_pct.values()]
            assert np.isfinite(numbers).all()
            assert r.jaywalk_risk_cut_pct is None or np.isfinite(r.jaywalk_risk_cut_pct)
            assert not any(np.isnan(v).any() for v in (*r.T.values(), *r.P.values()))
            assert not np.isnan(r.building_riders).any()


# --- Timing ----------------------------------------------------------------------

def _bundle_report(m, a, bundles, repeats):
    out = []
    for name, ids in bundles.items():
        evaluate(m, a, ids)                                   # baseline cached first
        ms = time_ms(lambda: evaluate(m, a, ids), repeats)
        out.append(f"{name}: {ms:.1f} ms/bundle = {60000 / ms:,.0f} bundles/min")
    return "\n  ".join(out)


def test_timing_demand_synthetic(model, assignment, capsys):
    report = _bundle_report(model, assignment, {
        "no dock": ["X-01", "SH-01", "SW-01"], "all fixes": AUDITED}, 20)
    with capsys.disabled():
        print(f"\n[timing] evaluate() synthetic ({len(assignment.node)} buildings):\n  {report}")


WALK_GRAPH = Path(__file__).resolve().parents[1] / "data" / "processed" / "walk_graph.graphml"


def _real_size_city(out: Path, n_buildings=7255, seed=3):
    """Contract files from the OSM walk graph with FAKE attributes, plus fake
    buildings, gates and candidates: only the sizes are real."""
    import osmnx as ox
    rng = np.random.default_rng(seed)
    g = ox.project_graph(ox.load_graphml(WALK_GRAPH), to_crs="EPSG:32636")
    lts_of = {"primary": 4, "secondary": 4, "trunk": 4, "tertiary": 3}
    for _, _, d in g.edges(data=True):
        hw = d["highway"] if isinstance(d["highway"], str) else d["highway"][0]
        d.update(lts=lts_of.get(hw, 2 if hw in ("residential", "service", "unclassified") else 1),
                 is_arterial=lts_of.get(hw) == 4, is_stairs=hw == "steps",
                 sidewalk_quality="stairs_blocked" if hw == "steps" else "continuous")
    nodes = list(g.nodes)
    xy = np.array([[g.nodes[n]["x"], g.nodes[n]["y"]] for n in nodes])
    for n in nodes:
        g.nodes[n]["is_gate"] = False
    to_wgs = Transformer.from_crs("EPSG:32636", "EPSG:4326", always_xy=True)
    lat, lon = 30.025453, 31.459884
    sx, sy = Transformer.from_crs("EPSG:4326", "EPSG:32636", always_xy=True).transform(lon, lat)
    dist = np.hypot(xy[:, 0] - sx, xy[:, 1] - sy)

    # Buildings spread over the 1,550 m catchment; 25 compounds with one gate each.
    r, ang = 1550 * np.sqrt(rng.random(n_buildings)), rng.random(n_buildings) * 2 * np.pi
    cx, cy = sx + r * np.cos(ang), sy + r * np.sin(ang)
    compound = np.full(n_buildings, None, dtype=object)
    for k, gi in enumerate(rng.choice(np.flatnonzero(dist < 1500), 25, replace=False)):
        g.nodes[nodes[gi]].update(is_gate=True, compound_id=f"C-{k:02d}")
        near = (np.hypot(cx - xy[gi, 0], cy - xy[gi, 1]) < 120) & (compound == None)  # noqa: E711
        compound[near] = f"C-{k:02d}"
    buildings = gpd.GeoDataFrame(dict(
        bldg_id=[f"F-{i}" for i in range(n_buildings)],
        est_commuters=rng.integers(1, 12, n_buildings), compound_id=compound,
        geometry=[box(x - 5, y - 5, x + 5, y + 5) for x, y in zip(cx, cy)]), crs="EPSG:32636")
    ox.save_graphml(g, out / "ground_graph.graphml")

    # One fix of each kind, snapped onto real nodes.
    wgs = lambda i: list(to_wgs.transform(*xy[i]))
    near_station = np.argsort(dist)
    a = near_station[0]
    b = near_station[(np.abs(np.hypot(*(xy[near_station] - xy[a]).T) - 60)).argmin()]
    index = {n: i for i, n in enumerate(nodes)}
    street = [wgs(a), wgs(index[next(iter(g.neighbors(nodes[a])))])]   # a street leaving a
    dock = int(np.argmax(np.where(dist < 1550, dist, 0)))
    toward = xy[dock] + 0.4 * (np.array([sx, sy]) - xy[dock])
    hub = int(np.hypot(*(xy - toward).T).argmin())
    cand = lambda cid, cat, pts, pin=None: dict(
        id=cid, category=cat, subtype="fake", title=cid, cost_egp=100000,
        lon=(pin or pts[0])[0], lat=(pin or pts[0])[1], coords_wgs84=pts, audit_pass=True,
        audit_evidence="FAKE", civil_spec="", target_funder="")
    (out / "audited_candidates.json").write_text(json.dumps({
        "station": dict(name="Narges", lat=lat, lon=lon, radius_m=1550),
        "candidates": [cand("X-F", "crossing", [wgs(a), wgs(b)]),
                       cand("SW-F", "sidewalk", street), cand("SH-F", "shade", street),
                       cand("M-F", "micromobility", [wgs(dock), wgs(hub)])]}))
    return buildings


@pytest.mark.skipif(not WALK_GRAPH.exists(), reason="data/processed/walk_graph.graphml missing")
def test_timing_demand_real_size(tmp_path, capsys):
    import warnings
    buildings = _real_size_city(tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")                       # fake data: station/snap warnings
        net = load_network(tmp_path)
        m = CostModel(net, candidates=load_candidates(tmp_path))
    assert set(m.fixes) == {"X-F", "SW-F", "SH-F", "M-F"}
    a = assign_buildings(net, buildings)
    report = _bundle_report(m, a, {"no dock": ["X-F", "SW-F", "SH-F"],
                                   "with dock": ["X-F", "SW-F", "SH-F", "M-F"]}, 3)
    with capsys.disabled():
        print(f"\n[timing] evaluate() real size ({net.n_nodes} nodes, {net.n_edges} edges, "
              f"{len(a.node)} buildings, {(a.compound_id != '').sum()} in compounds):"
              f"\n  {report}")
