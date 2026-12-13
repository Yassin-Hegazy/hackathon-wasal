"""Run the WASL engine end to end and write web/data/wasl_results.json (Contract B).

    python scripts/03_run_optimization.py                 # real data -> wasl_results.json
    python scripts/03_run_optimization.py --synthetic     # mini-Narges -> wasl_results_synthetic.json
    python scripts/03_run_optimization.py --draws 3 --cost-draws 50 --out tmp.json

Only a real-data run writes web/data/wasl_results.json by default, so a quick
synthetic run never overwrites the page's real numbers.

Steps: load Teammate 1's contract files (streets shaded by building shadows unless
--no-shadows), run the optimizer (search, naive, corridor table, synergy trio,
connector routes, robustness), add metrics, and write the JSON Teammate 3's page
reads. See docs/DATA_CONTRACTS.md, Contract B.

Map layers: web/data/streets.geojson (every street with its shade, LTS and safety
bands; streets_synthetic.geojson with --synthetic) and, on real data,
data/processed/shadows_0800/1330/1930.geojson (the shadow polygons).
"""

import argparse
from datetime import datetime, timezone
import json
import logging
from math import ceil
from pathlib import Path
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))          # run straight from a checkout, no install

import geopandas as gpd                                          # noqa: E402
import numpy as np                                               # noqa: E402
from shapely import simplify                                     # noqa: E402

from wasl.demand import assign_buildings, compound_gaps, evaluate  # noqa: E402
from wasl.graph import CostModel, candidate_cost, load_candidates, load_network  # noqa: E402
from wasl.metrics import RANGE_INPUTS, knee, metric_ranges, tier_metrics   # noqa: E402
from wasl.optimizer import optimize                              # noqa: E402
from wasl.params import REAL_SCOOTER_WILLING, Params, assumptions                    # noqa: E402
from wasl.planning import BUS_RATIO, NARGES_BUS_STOPS, modular_candidates  # noqa: E402
from wasl.shadows import shadows_geojson, streets_geojson, sun_positions   # noqa: E402

WEB_DATA = REPO / "web" / "data"
REAL_OUT = WEB_DATA / "wasl_results.json"
SYNTHETIC_OUT = WEB_DATA / "wasl_results_synthetic.json"
STREETS_OUT = WEB_DATA / "streets.geojson"
SYNTHETIC_STREETS_OUT = WEB_DATA / "streets_synthetic.geojson"
REQUIRED = ("ground_graph.graphml", "buildings_3d.gpkg", "audited_candidates.json")
OPTIONAL = ("existing_overpasses.gpkg", "safety_zones.gpkg")


# --- rounding: riders 1 decimal, percentages 1 decimal, EGP whole numbers -------------

def r1(x):
    return None if x is None else round(float(x), 1)


def r3(x):
    return None if x is None else round(float(x), 3)


def egp(x):
    return None if x is None else int(round(float(x)))


def _r1_dict(d: dict) -> dict:
    return {k: r1(v) for k, v in d.items()}


# --- loading ----------------------------------------------------------------------

def check_files(data_dir: Path) -> None:
    """Stop with one clear message listing every missing contract file."""
    missing = [name for name in REQUIRED if not (data_dir / name).exists()]
    if missing:
        sys.exit(f"error: missing contract file(s) in {data_dir}: {', '.join(missing)}\n"
                 f"(see docs/DATA_CONTRACTS.md, Contract A; or run with --synthetic)")
    for name in OPTIONAL:
        if not (data_dir / name).exists():
            print(f"warning: {name} not found in {data_dir}: continuing without it")


def find_data_gaps(net, buildings, candidates: list, p: Params) -> tuple:
    """(snap_failures, data_gaps): everything that would quietly change the answer.

    snap_failures: approved candidates with a missing or invalid cost_egp, or that
    snapped to nothing or only partly (left out of both WASL and naive), footbridges
    and station entrances that couldn't be placed.
    data_gaps: one sentence per problem, those plus missing compound data."""
    failures = CostModel(net, p, candidates).snap_failures
    failures = (failures
                + [dict(id=e["id"], category="footbridge", reason=e["reason"])
                   for e in net.footbridge_errors]
                + [dict(id=f"entrance {e['entrance']}", category="station_entrance",
                        reason=e["reason"]) for e in net.entrance_errors])
    gaps = [f"{f['category']} {f['id']}: {f['reason']}" for f in failures]
    return failures, gaps + compound_gaps(net, buildings)


def load_inputs(data_dir: Path, p: Params, showcase: bool = False):
    """(net, buildings, candidates, station). With p.use_shadows the buildings cast
    shadows on the streets as the network loads (shadows.py)."""
    check_files(data_dir)
    station = json.loads((data_dir / "audited_candidates.json").read_text())["station"]
    buildings = gpd.read_file(data_dir / "buildings_3d.gpkg")
    candidates = load_candidates(data_dir)
    if showcase:
        if "narges" not in station["name"].lower():
            raise ValueError("The showcase bus-stop coordinates and planning modules are specific to Narges")
        candidates = modular_candidates(candidates, station)
    net = load_network(data_dir, p, buildings=buildings, candidates=candidates,
                       transit_stops=tuple(NARGES_BUS_STOPS.values()) if showcase else ())
    return net, buildings, candidates, station


def shade_summary(net, p: Params) -> dict:
    """The JSON's shadows block: was shade computed, the sun, and mean street shade."""
    street = ~net.is_crossing
    times = {}
    for t, sigma in net.sigma.items():
        sun = (net.suns or {}).get(t)
        times[t] = dict(elevation_deg=r1(sun.elevation) if sun else None,
                        azimuth_deg=r1(sun.azimuth) if sun else None,
                        mean_street_sigma=r3(sigma[street].mean()) if street.any() else None)
    return dict(computed=net.shadows is not None, date=p.shadow_date,
                timezone="Africa/Cairo", times=times)


# --- the JSON ---------------------------------------------------------------------

def _route(feature: dict) -> dict:
    coords = [[round(x, 7), round(y, 7)] for x, y in feature["geometry"]["coordinates"]]
    props = dict(feature["properties"], minutes=r1(feature["properties"]["minutes"]))
    return dict(type="Feature", geometry=dict(type="LineString", coordinates=coords),
                properties=props)


def _objective(o: dict) -> dict:
    return _r1_dict(o)


def _metrics(m: dict) -> dict:
    return dict(cars_removed_day=r1(m["cars_removed_day"]),
                car_trips_avoided_day=r1(m["car_trips_avoided_day"]),
                co2_tons_year=r1(m["co2_tons_year"]),
                monthly_fare_revenue_egp=egp(m["monthly_fare_revenue_egp"]),
                payback_months=r1(m["payback_months"]),
                capital_egp=egp(m["capital_egp"]), annual_expenses_egp=egp(m["annual_expenses_egp"]),
                egp_per_rider=egp(m["egp_per_rider"]))


def _band(b: dict, rounding) -> dict:
    return None if b is None else dict(p5=rounding(b["p5"]), p95=rounding(b["p95"]))


def _ranges(r: dict) -> dict:
    """{side: {output: {"p5", "p95"}}}, rounded like the point values."""
    rounding = dict(cars_removed_day=r1, co2_tons_year=r1, payback_months=r1,
                    egp_per_rider=egp)
    return {side: {k: _band(b, rounding[k]) for k, b in bands.items()}
            for side, bands in r.items()}


def _budget(t, p: Params, ranges: dict, candidates) -> dict:
    m = tier_metrics(t, p, candidates)
    wasl, naive = _metrics(m["wasl"]), _metrics(m["naive"])
    return dict(
        budget_egp=egp(t.budget_egp),
        wasl_selected=list(t.wasl_selected), wasl_cost_egp=egp(t.wasl_cost_egp),
        wasl_shared_savings_egp=egp(t.wasl_shared_savings_egp),
        wasl_unlocked_riders=r1(t.wasl_unlocked_riders),
        wasl_unlocked_by_persona=_r1_dict(t.wasl_unlocked_by_persona),
        wasl_scooter_riders=r1(t.wasl_scooter_riders),
        wasl_objective=_objective(t.wasl_objective),
        naive_selected=list(t.naive_selected), naive_cost_egp=egp(t.naive_cost_egp),
        naive_unlocked_riders=r1(t.naive_unlocked_riders),
        naive_unlocked_by_persona=_r1_dict(t.naive_unlocked_by_persona),
        naive_objective=_objective(t.naive_objective),
        synergy_bonus_riders=r1(t.synergy_bonus_riders), vs_naive_pct=r1(t.vs_naive_pct),
        jaywalk_risk_cut_pct=r1(t.jaywalk_risk_cut_pct),
        jaywalks_per_trip=r3(t.jaywalks_per_trip),
        access_15m_pct=_r1_dict(t.access_15m_pct),
        # WASL's metrics flat (the mock's keys), then both sides in full for comparison.
        **{k: wasl[k] for k in ("cars_removed_day", "co2_tons_year", "payback_months",
                                "egp_per_rider")},
        wasl_metrics=wasl, naive_metrics=naive,
        metric_ranges=_ranges(ranges),
        connector_routes_geojson=[_route(f) for f in t.connector_routes_geojson])


def _candidate(c: dict) -> dict:
    """A candidate as given, except an approved one's valid cost is written as a whole
    number ("280000" -> 280000). Any other cost_egp (a rejected site's null, or the bad
    value that got an approved one excluded) is passed through untouched, never read."""
    cost = candidate_cost(c) if c.get("audit_pass") else None
    return c if cost is None else dict(c, cost_egp=egp(cost))


def _corridor_row(row: dict) -> dict:
    return dict(row, cost_egp=egp(row["cost_egp"]), standalone_riders=r1(row["standalone_riders"]),
                standalone_J=r1(row["standalone_J"]), swap_J=r1(row["swap_J"]))


def _retention(report: dict) -> dict:
    tiers = {str(t): dict(exact_retention_pct=r1(v["exact_retention_pct"]),
                          mean_jaccard=r3(v["mean_jaccard"]),
                          **{k: r3(val) for k, val in v.items() if k.endswith("_riders_lost")},
                          **({"wasl_ge_naive_pct": r1(v["wasl_ge_naive_pct"])}
                             if "wasl_ge_naive_pct" in v else {}))
             for t, v in report["tiers"].items()}
    return dict({k: v for k, v in report.items() if k != "tiers"}, tiers=tiers)


def _knee(budgets: list, p: Params):
    """pareto_knee, rounded like the riders (None when the curve has no knee)."""
    k = knee(budgets, p)
    return None if k is None else dict(budget_egp=egp(k["budget_egp"]),
                                       marginal_before=r1(k["marginal_before"]),
                                       marginal_after=r1(k["marginal_after"]))


def build_results(result, p: Params, station: dict, buildings, candidates: list,
                  synthetic: bool, runtime_s: float, n_metric_draws: int = None,
                  seed: int = 0, snap_failures: list = (), data_gaps: list = (),
                  shadows: dict = None) -> dict:
    n_metric_draws = p.metric_draws if n_metric_draws is None else n_metric_draws
    ranges = metric_ranges(result.budgets, candidates, p, n_metric_draws, seed)
    demand = _retention(result.robustness["demand_retention"])
    cost = _retention(result.robustness["cost_retention"])
    trio = result.synergy_trio
    budgets = [_budget(t, p, r, candidates) for t, r in zip(result.budgets, ranges)]
    return dict(
        meta=dict(
            mock=False, mock_note="Real engine output (not a mock).", synthetic=synthetic,
            generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            search_path=result.search_path, n_feasible=result.n_feasible,
            n_evaluated=result.n_evaluated, runtime_s=r1(runtime_s),
            headline_budget_egp=egp(p.headline_budget), scooter_willing=p.scooter_willing,
            station_name=station["name"], lat=station["lat"], lon=station["lon"],
            n_buildings=len(buildings), total_commuters=int(buildings["est_commuters"].sum()),
            calibration_source="Published TOD & HCM parameters (+-25% sensitivity); "
                               "every assumed number is listed under assumptions"),
        assumptions=assumptions(p),
        candidates=[_candidate(c) for c in candidates],
        snap_failures=list(snap_failures), data_gaps=list(data_gaps),
        shadows=shadows,
        corridor_ranking=[_corridor_row(r) for r in result.corridor_ranking],
        baseline=dict(riders=r1(result.baseline["riders"]),
                      access_15m_pct=_r1_dict(result.baseline["access_15m_pct"]),
                      jaywalk_exposure=r1(result.baseline["jaywalk_exposure"]),
                      jaywalks_per_trip=r3(result.baseline["jaywalks_per_trip"])),
        budgets=budgets,
        # From the rounded tiers above, so anyone can recompute it from this file.
        pareto_knee=_knee(budgets, p),
        synergy_trio=dict(ids=list(trio["ids"]), subsets=_r1_dict(trio["subsets"]),
                          sum_of_standalones=r1(trio["sum_of_standalones"]),
                          joint=r1(trio["joint"]), synergy=r1(trio["synergy"])),
        robustness=dict(
            perturbation="demand: every Params magnitude +-25%, re-routed, costs fixed; "
                         "cost: each cost_egp x U(0.75, 1.25), demand fixed",
            n_draws=demand["n_draws"],
            core_retention_pct=demand["tiers"][str(p.headline_budget)]["exact_retention_pct"],
            demand_retention=demand, cost_retention=cost,
            metric_ranges=dict(
                n_draws=n_metric_draws, percentiles=[5, 95],
                drawn=[*RANGE_INPUTS, "cost_egp"],
                perturbation=f"fare, car shift share, car trip km, gCO2/km and each "
                             f"selected fix's cost_egp, each x U({1 - p.metric_spread:.2f}, "
                             f"{1 + p.metric_spread:.2f}) on its own; a bundle's cost is "
                             f"its fixes' drawn costs summed; riders fixed, no routing")),
        gamma_sensitivity={
            name: dict(gamma_eq=g["gamma_eq"], gamma_safe=g["gamma_safe"],
                       tiers={str(t): dict(winner=list(v["winner"]), changed=v["changed"])
                              for t, v in g["tiers"].items()})
            for name, g in result.gamma_sensitivity.items()})


# --- main ------------------------------------------------------------------------

def default_out(synthetic: bool) -> Path:
    """Where the JSON goes without --out. Only real data gets the page's main file."""
    return SYNTHETIC_OUT if synthetic else REAL_OUT


def default_streets_out(synthetic: bool) -> Path:
    """Where the street layer goes without --streets-out (same rule as the JSON)."""
    return SYNTHETIC_STREETS_OUT if synthetic else STREETS_OUT


def _write_json(obj, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def write_map_layers(net, p: Params, streets_out: Path, shadows_dir) -> list:
    """streets.geojson for the web map, and one shadows_HHMM.geojson per time for
    QGIS and the video (only when shadows were computed and shadows_dir is set)."""
    _write_json(streets_geojson(net, p), streets_out)
    written = [streets_out]
    if net.shadows is not None and shadows_dir is not None:
        for t, polygons in net.shadows.items():
            path = Path(shadows_dir) / f"shadows_{t.replace(':', '')}.geojson"
            _write_json(shadows_geojson(polygons, t), path)
            written.append(path)
    return written


def write_showcase_layers(net, buildings, candidates, p, station, searches, out_dir, generated_at):
    """Per-building times use the same assignment and routing as the optimized bundles."""
    model = CostModel(net, p, candidates)
    assignment = assign_buildings(net, buildings, p)
    times = ("08:00", "13:30", "19:30")

    def minutes(ids):
        result = evaluate(model, assignment, sorted(ids))
        return [[ceil(t * 10 - 1e-9) if np.isfinite(t) else None for t in result.T["choice", time]]
                for time in times]

    centres = buildings.geometry.centroid.to_crs(4326)
    threshold_min = int(round(p.access_minutes * 10))
    day = [f"{minute // 60:02d}:{minute % 60:02d}" for minute in range(7 * 60, 20 * 60 + 1, 15)]
    solar = sun_positions(station["lat"], station["lon"], p, day)
    data = dict(
        generated_at=generated_at, times=times, threshold=threshold_min,
        buildings=[[round(point.x, 7), round(point.y, 7), int(people)]
                   for point, people in zip(centres, assignment.commuters)],
        scene_rows=[i for i, geometry in enumerate(buildings.geometry) for _ in getattr(geometry, "geoms", [geometry])],
        base=minutes(()),
        modes={mode: {str(budget): minutes(ids) for budget, ids in search.winners.items()}
               for mode, search in searches.items()},
        solar=[[t, round(sun.azimuth, 2), round(sun.elevation, 2)] for t, sun in solar.items()])
    _write_json(data, out_dir / "catchment.json")
    if net.shadows:
        for t, polygons in net.shadows.items():
            layer = shadows_geojson(simplify(polygons, 1.5, preserve_topology=True), t)
            _write_json(layer, out_dir / f"shadows_{t.replace(':', '')}.geojson")


# Real Narges sites are priced bottom-up (scripts/02_corridor_sweep.py): a signalised crossing of South 90th's
# ~65 m is ~EGP 4 M, a shade corridor ~2.3 M, a scooter dock + connector ~0.7-1 M. The synthetic city's
# 150k-1.5M tiers would buy almost nothing here, so real data gets its own tiers.
REAL_TIERS = (1_000_000, 2_000_000, 3_000_000, 5_000_000, 7_500_000, 10_000_000)
REAL_HEADLINE = 5_000_000


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--synthetic", action="store_true",
                    help="use the synthetic mini-Narges instead of data/processed")
    ap.add_argument("--showcase", action="store_true",
                    help="real Narges: modular interventions, bus-hub comparison and map layers")
    ap.add_argument("--data-dir", type=Path, default=REPO / "data" / "processed",
                    help="where Teammate 1's contract files are (default: data/processed)")
    ap.add_argument("--draws", type=int, default=50, help="demand robustness draws")
    ap.add_argument("--workers", type=int, default=1, help="parallel demand scenarios")
    ap.add_argument("--cost-draws", type=int, default=1000, help="cost robustness draws")
    ap.add_argument("--metric-draws", type=int, default=None,
                    help="metrics range draws (default: params, 1000)")
    ap.add_argument("--allow-data-gaps", action="store_true",
                    help="real data: run even if candidates, footbridges or entrances "
                         "don't snap or compound data is missing (they're listed in the JSON)")
    ap.add_argument("--no-shadows", action="store_true",
                    help="don't compute building shadows: every street unshaded (sigma 0)")
    ap.add_argument("--streets-out", type=Path, default=None,
                    help="street layer for the web map (default: web/data/streets.geojson, "
                         "or web/data/streets_synthetic.geojson with --synthetic)")
    ap.add_argument("--shadows-dir", type=Path, default=None,
                    help="where shadows_0800/1330/1930.geojson go (default: the data dir, "
                         "data/processed; with --synthetic none are written unless given)")
    ap.add_argument("--budget-tiers", type=str, default=None,
                    help="comma-separated EGP tiers "
                         "(default: Params' tiers for --synthetic, REAL_TIERS for real data)")
    ap.add_argument("--headline", type=int, default=None, help="headline tier in EGP (must be one of the tiers)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--scooter-willing", type=float, default=None,
                    help="share of commuters who would use a shared e-scooter at all "
                         "(default: REAL_SCOOTER_WILLING for real data, 1.0 for --synthetic)")
    ap.add_argument("--out", type=Path, default=None,
                    help="default: web/data/wasl_results.json, or "
                         "web/data/wasl_results_synthetic.json with --synthetic")
    args = ap.parse_args(argv)
    if args.synthetic and args.showcase:
        ap.error("--showcase needs the real Narges data")
    args.out = default_out(args.synthetic) if args.out is None else args.out
    if args.streets_out is None:
        args.streets_out = default_streets_out(args.synthetic)
    if args.shadows_dir is None and not args.synthetic:
        args.shadows_dir = args.data_dir        # Teammate 1's QGIS reads data/processed

    start = time.perf_counter()
    tiers = (tuple(int(float(x)) for x in args.budget_tiers.split(",")) if args.budget_tiers
             else None if args.synthetic else REAL_TIERS)
    extra = {}
    if tiers:
        extra = dict(budget_tiers=tiers, headline_budget=args.headline or (
            REAL_HEADLINE if tiers == REAL_TIERS else tiers[len(tiers) // 2]))
    elif args.headline:
        extra = dict(headline_budget=args.headline)
    if args.showcase:
        extra["robustness_top_k"] = 10
        logging.basicConfig(level=logging.INFO, format="%(message)s")
    extra["scooter_willing"] = (args.scooter_willing if args.scooter_willing is not None
                                else 1.0 if args.synthetic else REAL_SCOOTER_WILLING)
    p = Params(use_shadows=not args.no_shadows, **extra)
    with tempfile.TemporaryDirectory() as tmp:
        data_dir = args.data_dir
        if args.synthetic:
            from wasl.synthetic import build_city, write_contract_files
            data_dir = Path(tmp)
            write_contract_files(build_city(), data_dir)
        net, buildings, candidates, station = load_inputs(data_dir, p, args.showcase)
    snap_failures, gaps = find_data_gaps(net, buildings, candidates, p)
    if gaps and not args.synthetic and not args.allow_data_gaps:
        sys.exit(f"error: the data in {data_dir} has gaps that would change the answer:\n"
                 + "".join(f"  - {g}\n" for g in gaps)
                 + "Fix the contract files, or pass --allow-data-gaps to run anyway "
                   "(the gaps are then listed in the JSON).")
    for g in gaps:
        print(f"warning: data gap: {g}")
    shade = shade_summary(net, p)
    if args.showcase:
        print(f"Narges inputs loaded: {len(buildings)} buildings and {len(candidates)} options", flush=True)
    result = optimize(net, buildings, candidates, p, n_draws=args.draws, seed=args.seed,
                      n_cost_draws=args.cost_draws, reoptimize=args.showcase, workers=args.workers)
    runtime = time.perf_counter() - start
    out = build_results(result, p, station, buildings, candidates, args.synthetic, runtime,
                        args.metric_draws, args.seed, snap_failures, gaps, shade)
    if args.showcase:
        print(f"Monorail search and sensitivity finished in {runtime:.1f} s; scoring both bus directions", flush=True)
        hub = optimize(net, buildings, candidates, p, n_draws=0, seed=args.seed,
                       n_cost_draws=args.cost_draws, hub=True)
        hub_out = build_results(hub, p, station, buildings, candidates, False, time.perf_counter() - start,
                                0, args.seed, snap_failures, gaps, shade)
        for mode, data in (("monorail", out), ("hub", hub_out)):
            data["meta"].update(generated_at=out["meta"]["generated_at"], scenario=mode, modular=True)
            data["assumptions"]["lighting_scenario"] = dict(
                value="On proposed lighting links with no verified safety zones, the evening model assumes a baseline "
                      "social score of 6/10 and 8/10 after installation. Severe recorded blocks are retained.",
                source="Planning sensitivity, not a measured lighting or safety effect")
        hub_out["meta"].update(bus_ratio=BUS_RATIO, stops=NARGES_BUS_STOPS)
        write_showcase_layers(net, buildings, candidates, p, station, {"monorail": result, "hub": hub},
                              args.out.parent, out["meta"]["generated_at"])
        _write_json(hub_out, args.out.with_name("wasl_hub.json"))

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False, allow_nan=False)
    print("mean street shade: " + ("off (--no-shadows)" if not shade["computed"] else ", ".join(
        f"{t} {v['mean_street_sigma']}" for t, v in shade["times"].items())))
    print(f"search path: {result.search_path} ({result.n_evaluated} bundles scored)")
    print(f"runtime: {runtime:.1f} s")
    print(f"wrote {args.out}")
    for path in write_map_layers(net, p, args.streets_out, args.shadows_dir):
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
