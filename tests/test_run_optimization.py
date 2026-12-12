"""scripts/03_run_optimization.py end to end on the synthetic city."""

from dataclasses import fields
import importlib.util
import json
import math
from pathlib import Path
import subprocess
import sys

import pytest

from wasl.params import NOT_ASSUMED, SOURCES, Params

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "03_run_optimization.py"
# The mock Teammate 3 built the page against, frozen here (the script overwrites
# web/data/wasl_results.json with real output).
MOCK = REPO / "tests" / "data" / "mock_wasl_results.json"


def _run(*args):
    # The synthetic city through the real-data path (--data-dir) keeps the synthetic tiers: real data
    # defaults to REAL_TIERS (EGP 1-10 M), which this small city's fixes don't need.
    if "--data-dir" in args and "--budget-tiers" not in args:
        args = (*args, "--budget-tiers", ",".join(str(t) for t in Params().budget_tiers),
                "--headline", str(Params().headline_budget))
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True,
                          text=True, cwd=REPO)


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    out = tmp_path_factory.mktemp("results") / "wasl_results.json"
    proc = _run("--synthetic", "--draws", "3", "--cost-draws", "50", "--metric-draws", "200",
                "--out", str(out), "--streets-out", str(out.parent / "streets.geojson"),
                "--shadows-dir", str(out.parent))
    assert proc.returncode == 0, proc.stderr
    return proc, out


@pytest.fixture(scope="module")
def data(run):
    return json.loads(run[1].read_text(encoding="utf-8"))


def _key_paths(x, path=""):
    """Every key path in a JSON value; list items are merged under "[]"."""
    if isinstance(x, dict):
        out = set()
        for k, v in x.items():
            out |= {f"{path}.{k}"} | _key_paths(v, f"{path}.{k}")
        return out
    if isinstance(x, list):
        return set().union(*(_key_paths(v, f"{path}[]") for v in x)) if x else set()
    return set()


def test_prints_runtime_and_search_path(run):
    proc, _ = run
    assert "search path: exhaustive" in proc.stdout and "runtime:" in proc.stdout


def test_json_is_strict_and_round_trips(run):
    text = run[1].read_text(encoding="utf-8")

    def refuse(token):
        raise ValueError(f"non-finite number in JSON: {token}")

    data = json.loads(text, parse_constant=refuse)             # NaN / Infinity -> error
    again = json.loads(json.dumps(data, allow_nan=False))
    assert again == data

    def finite(x):
        if isinstance(x, dict):
            return all(finite(v) for v in x.values())
        if isinstance(x, list):
            return all(finite(v) for v in x)
        return not isinstance(x, float) or math.isfinite(x)
    assert finite(data)


def test_every_mock_key_path_still_exists(data):
    """Teammate 3's page reads the mock's keys: all of them must still be there."""
    mock = json.loads(MOCK.read_text(encoding="utf-8"))
    missing = _key_paths(mock) - _key_paths(data)
    assert not missing, sorted(missing)


def test_meta(data):
    m = data["meta"]
    assert m["mock"] is False and m["synthetic"] is True
    assert m["search_path"] == "exhaustive" and m["generated_at"].endswith("+00:00")
    assert m["n_buildings"] == 30 and m["total_commuters"] > 0
    assert m["headline_budget_egp"] == Params().headline_budget


def test_pareto_knee(data):
    # The synthetic curve flattens after 300k (worked by hand in test_metrics.py).
    k = data["pareto_knee"]
    assert k == dict(budget_egp=300_000, marginal_before=136.1, marginal_after=21.3)


def test_assumptions_list_every_assumed_param(data):
    a = data["assumptions"]
    for f in fields(Params):
        if f.name in NOT_ASSUMED:
            continue
        value = getattr(Params(), f.name)
        if f.name in a:
            continue
        # A dict field may be listed key by key instead: then every key must be there.
        assert isinstance(value, dict), f"{f.name} missing from assumptions"
        assert {f"{f.name}.{k}" for k in value} <= set(a), f.name
    for name in ("gamma_eq", "gamma_safe", "share.wheelchair", "share.captive",
                 "share.evening_female", "time_weight", "logit.p_max", "logit.beta",
                 "logit.t0", "metrics.fare_egp_per_trip", "metrics.car_shift_share",
                 "metrics.car_trip_km_one_way", "metrics.car_gco2_per_km", "commuter_share",
                 "bands", "monorail_marginal_gco2"):
        assert name in a and a[name]["source"], name
    assert a["commuter_share"]["value"] == 0.33 and a["gamma_safe"]["value"] == 0.5
    assert set(a) == set(SOURCES)


def test_assumptions_list_the_known_limitations(data):
    limits = data["assumptions"]["known_limitations"]["value"]
    assert len(limits) == 4
    assert "fit the top budget at base prices" in limits[0]
    assert "top 20 bundles" in limits[1]
    assert "not calibrated to observed Narges ridership" in limits[2]
    assert "trees and the monorail viaduct are not modeled" in limits[3]


def test_budgets_shape_and_rounding(data):
    tiers = [b["budget_egp"] for b in data["budgets"]]
    assert tiers == list(Params().budget_tiers)
    for b in data["budgets"]:
        assert isinstance(b["wasl_cost_egp"], int)
        assert b["egp_per_rider"] is None or isinstance(b["egp_per_rider"], int)
        assert b["wasl_unlocked_riders"] == round(b["wasl_unlocked_riders"], 1)
        for side in ("wasl_objective", "naive_objective"):
            assert set(b[side]) == {"unlocked", "equity", "safety", "J"}
        for side in ("wasl_metrics", "naive_metrics"):
            assert {"cars_removed_day", "co2_tons_year", "payback_months",
                    "capital_egp", "annual_expenses_egp", "egp_per_rider"} <= set(b[side])
        assert "jaywalks_per_trip" in b
        assert b["cars_removed_day"] == b["wasl_metrics"]["cars_removed_day"]
    empty = data["budgets"][0]
    assert empty["wasl_selected"] == [] and empty["egp_per_rider"] is None
    assert empty["payback_months"] is None and empty["cars_removed_day"] == 0


def test_metric_ranges_per_tier(data):
    outputs = {"cars_removed_day", "co2_tons_year", "payback_months", "egp_per_rider"}
    for b in data["budgets"]:
        for side in ("wasl", "naive"):
            ranges, point = b["metric_ranges"][side], b[f"{side}_metrics"]
            assert set(ranges) == outputs
            for k, band in ranges.items():
                if point[k] is None:
                    assert band is None, (b["budget_egp"], side, k)
                    continue
                assert band["p5"] <= point[k] <= band["p95"], (b["budget_egp"], side, k)
                if k == "egp_per_rider":                   # EGP: whole numbers
                    assert isinstance(band["p5"], int) and isinstance(band["p95"], int)
    mid = next(b for b in data["budgets"] if b["wasl_unlocked_riders"] > 0)["metric_ranges"]
    assert mid["wasl"]["co2_tons_year"]["p5"] < mid["wasl"]["co2_tons_year"]["p95"]
    assert mid["wasl"]["egp_per_rider"]["p5"] < mid["wasl"]["egp_per_rider"]["p95"]
    meta = data["robustness"]["metric_ranges"]
    assert meta["n_draws"] == 200 and meta["percentiles"] == [5, 95]
    assert meta["drawn"] == ["fare_egp_per_trip", "car_shift_share", "car_trip_km_one_way",
                             "car_gco2_per_km", "cost_egp"]


def _script_module():
    spec = importlib.util.spec_from_file_location("run_optimization", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_shadows_block(data):
    sh = data["shadows"]
    assert sh["computed"] is True and sh["date"] == Params().shadow_date
    assert set(sh["times"]) == {"08:00", "13:30", "19:30"}
    noon, morning = sh["times"]["13:30"], sh["times"]["08:00"]
    assert noon["elevation_deg"] > 70 and 60 <= morning["azimuth_deg"] <= 120
    assert noon["mean_street_sigma"] < morning["mean_street_sigma"]


@pytest.fixture(scope="module")
def no_shadows(tmp_path_factory):
    out = tmp_path_factory.mktemp("results") / "no_shadows.json"
    proc = _run("--synthetic", "--no-shadows", "--draws", "1", "--cost-draws", "10",
                "--metric-draws", "10", "--out", str(out),
                "--streets-out", str(out.parent / "streets.geojson"),
                "--shadows-dir", str(out.parent))
    assert proc.returncode == 0, proc.stderr
    assert "mean street shade: off (--no-shadows)" in proc.stdout
    # Without shadows there is no shadow layer to write; the street layer still is.
    assert (out.parent / "streets.geojson").exists()
    assert not list(out.parent.glob("shadows_*"))
    return json.loads(out.read_text(encoding="utf-8"))


def test_no_shadows_falls_back_to_unshaded_streets(no_shadows):
    sh = no_shadows["shadows"]
    assert sh["computed"] is False
    assert all(t["mean_street_sigma"] == 0 for t in sh["times"].values())


def test_shade_only_adds_baseline_riders(data, no_shadows):
    assert data["baseline"]["riders"] >= no_shadows["baseline"]["riders"]


def test_writes_the_map_layers(run):
    folder = run[1].parent
    streets = json.loads((folder / "streets.geojson").read_text(encoding="utf-8"))
    assert streets["type"] == "FeatureCollection" and streets["features"]
    for hhmm in ("0800", "1330", "1930"):
        shadows = json.loads((folder / f"shadows_{hhmm}.geojson").read_text(encoding="utf-8"))
        assert shadows["features"], hhmm                  # the sun is up at all three
        assert f"wrote {folder / f'shadows_{hhmm}.geojson'}" in run[0].stdout


def test_only_a_real_run_writes_the_main_results_file():
    script = _script_module()
    web = REPO / "web" / "data"
    assert script.default_out(synthetic=True) == web / "wasl_results_synthetic.json"
    assert script.default_out(synthetic=False) == web / "wasl_results.json"
    assert script.default_streets_out(synthetic=True) == web / "streets_synthetic.geojson"
    assert script.default_streets_out(synthetic=False) == web / "streets.geojson"


def test_robustness_block(data):
    r = data["robustness"]
    headline = str(Params().headline_budget)
    assert r["core_retention_pct"] == r["demand_retention"]["tiers"][headline]["exact_retention_pct"]
    assert r["demand_retention"]["n_draws"] == 3 and r["cost_retention"]["n_draws"] == 50
    for report in (r["demand_retention"], r["cost_retention"]):
        for tier in report["tiers"].values():
            assert 0 <= tier["exact_retention_pct"] <= 100 and 0 <= tier["mean_jaccard"] <= 1
    assert set(data["gamma_sensitivity"]) == {"zero", "double"}


def test_synergy_subsets_keyed_like_the_mock(data):
    trio = data["synergy_trio"]
    assert len(trio["subsets"]) == 8 and trio["subsets"]["none"] == 0
    assert trio["joint"] == trio["subsets"]["+".join(trio["ids"])]


def test_candidates_passed_through(data, candidates):
    assert data["candidates"] == candidates


def test_missing_real_files_fail_clearly(tmp_path):
    proc = _run("--data-dir", str(tmp_path), "--out", str(tmp_path / "x.json"))
    assert proc.returncode != 0
    for name in ("ground_graph.graphml", "buildings_3d.gpkg", "audited_candidates.json"):
        assert name in proc.stderr
    assert not (tmp_path / "x.json").exists()


# --- Data gaps: a real-data run fails loudly unless told otherwise --------------------

def test_synthetic_run_has_no_data_gaps(data):
    assert data["snap_failures"] == [] and data["data_gaps"] == []


@pytest.fixture(scope="module")
def gappy_dir(city, tmp_path_factory):
    """Real-data-style files with two gaps: a crossing with only one curb on a
    street, and buildings without their compound_id column."""
    import geopandas as gpd
    from test_snapping import half_crossing, write_city
    d = write_city(city, tmp_path_factory.mktemp("gappy"), [half_crossing(city)])
    b = gpd.read_file(d / "buildings_3d.gpkg").drop(columns="compound_id")
    b.to_file(d / "buildings_3d.gpkg", driver="GPKG")
    return d


def test_data_gaps_stop_a_real_run(gappy_dir, tmp_path):
    out = tmp_path / "x.json"
    proc = _run("--data-dir", str(gappy_dir), "--out", str(out))
    assert proc.returncode != 0
    assert "X-07" in proc.stderr and "only one curb end" in proc.stderr
    assert "no compound_id column" in proc.stderr and "--allow-data-gaps" in proc.stderr
    assert not out.exists()


def test_allow_data_gaps_runs_and_lists_them(gappy_dir, tmp_path):
    out = tmp_path / "x.json"
    # A real-data run: keep its map layers out of web/data (shadows go to gappy_dir).
    proc = _run("--data-dir", str(gappy_dir), "--allow-data-gaps", "--draws", "2",
                "--cost-draws", "20", "--metric-draws", "20", "--out", str(out),
                "--streets-out", str(tmp_path / "streets.geojson"))
    assert proc.returncode == 0, proc.stderr
    assert "warning: data gap" in proc.stdout
    assert (gappy_dir / "shadows_1330.geojson").exists()     # real data: next to the inputs
    d = json.loads(out.read_text(encoding="utf-8"))
    assert d["snap_failures"] == [dict(id="X-07", category="crossing",
                                       reason="only one curb end is within 15 m of a street")]
    assert len(d["data_gaps"]) == 2 and d["meta"]["synthetic"] is False
    for b in d["budgets"]:
        assert "X-07" not in b["wasl_selected"] and "X-07" not in b["naive_selected"]


# --- rejected sites may have no cost at all (see also test_candidate_costs.py) -------------

def test_rejected_sites_without_costs_change_nothing(data, tmp_path, monkeypatch):
    # X-04 (rejected) with cost_egp null, X-05 (rejected) with no cost_egp at all,
    # run exactly like test_run_optimization's synthetic run, which they must match.
    script = _script_module()
    monkeypatch.setattr("wasl.synthetic.build_city",
                        lambda: _city_with({"X-04": None, "X-05": "missing"}))
    out = tmp_path / "r.json"
    assert script.main(["--synthetic", "--draws", "3", "--cost-draws", "50",
                        "--metric-draws", "200", "--out", str(out),
                        "--streets-out", str(tmp_path / "streets.geojson")]) == 0
    got = json.loads(out.read_text(encoding="utf-8"))
    for key in data:
        if key not in ("meta", "candidates"):
            assert got[key] == data[key], key
    # The candidates array passes the rejected sites' costs through as given...
    costs = {c["id"]: c.get("cost_egp", "missing") for c in got["candidates"]}
    assert costs["X-04"] is None and costs["X-05"] == "missing"
    assert [c for c in got["candidates"] if c["id"] not in ("X-04", "X-05")] ==         [c for c in data["candidates"] if c["id"] not in ("X-04", "X-05")]
    # ...and the corridor table gives every rejected row a null cost.
    rows = {r["id"]: r for r in got["corridor_ranking"]}
    assert rows["X-04"]["cost_egp"] is None and rows["X-05"]["cost_egp"] is None
    assert rows["X-01"]["cost_egp"] == 280_000


def _city_with(costs: dict):
    from test_candidate_costs import city_with
    return city_with(costs)
