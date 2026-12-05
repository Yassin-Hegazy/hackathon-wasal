"""Build inclusive urban mobility layers & fairness-constrained frontiers on real Narges data.

Two stages:
  python scripts/09_inclusive_layers.py prep
      1. Computes objective CPTED night safety & stray-dog zones (data/processed/safety_zones.gpkg
         + web/data/safety_zones.geojson) from GlobalBuildingAtlas + OSM.
      2. Runs the Wheelchair Barrier-Cut Finder -> generates ADA-01..ADA-05 micro-kits.
      3. Generates Safe Night Spine lighting candidates (L-01..L-05) on dark high-flow corridors.
      4. Generates Accessible EV Neighborhood Micro-Shuttle loops (EV-01..EV-04).
      5. Merges L-xx, ADA-xx, EV-xx cleanly into data/processed/audited_candidates.json.

  python scripts/09_inclusive_layers.py post
      (Run after scripts/03_run_optimization.py and scripts/05_business_case.py)
      1. Computes Fairness-Constrained Policy Frontiers (ridership / balanced / equity_first)
         across all budget tiers + Mobility Equity Ratios.
      2. Runs Midday Unbroken-Sun (>200 m at 13:30) Thermal Safety Audit (today vs. WASL vs. Equity-First).
      3. Exports compact 120 m Commuter Grid for live Participatory "Flag a Barrier" pinning.
      4. Packages real Colab Depth Pro 2 / MoGe-2 / Depth Anything 3 outputs into the
         Automated ADA Dashcam Scanner manifest (web/data/inclusion.json + web/media/ada/*).
"""

import json
from pathlib import Path
import sys
import time

import geopandas as gpd

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from wasl.demand import assign_buildings  # noqa: E402
from wasl.graph import CostModel, load_candidates, load_network  # noqa: E402
from wasl.inclusion import (  # noqa: E402
    build_ada_scan_manifest,
    build_cpted_safety_zones,
    compute_equity_frontiers,
    export_commuter_grid,
    find_wheelchair_bottlenecks,
    generate_ev_shuttle_candidates,
    generate_night_spine_candidates,
    safety_zones_geojson,
    thermal_exposure_audit,
)
from wasl.optimizer import Optimizer  # noqa: E402
from wasl.params import REAL_SCOOTER_WILLING, Params  # noqa: E402

DATA = REPO / "data" / "processed"
RAW = REPO / "data" / "raw"
WEB_DATA = REPO / "web" / "data"
WEB_MEDIA = REPO / "web" / "media"

REAL_TIERS = (1_000_000, 2_000_000, 3_000_000, 5_000_000, 7_500_000, 10_000_000)
REAL_HEADLINE = 5_000_000
INCLUSIVE_PREFIXES = ("L-", "ADA-", "EV-")


def _colab_dir() -> Path:
    local = REPO / "colab" / "out" / "full"
    if local.exists():
        return local
    sibling = REPO.parent / "hackathon" / "colab" / "out" / "full"
    return sibling


def prep():
    t0 = time.perf_counter()
    p = Params(budget_tiers=REAL_TIERS, headline_budget=REAL_HEADLINE, scooter_willing=REAL_SCOOTER_WILLING)
    buildings = gpd.read_file(DATA / "buildings_3d.gpkg")

    # 1. Load network without safety zones first to build CPTED zones cleanly
    sz_path = DATA / "safety_zones.gpkg"
    if sz_path.exists():
        sz_path.unlink()
    net0 = load_network(DATA, p, buildings=buildings)
    zones = build_cpted_safety_zones(net0, buildings, RAW / "narges.osm")
    zones.to_file(sz_path, driver="GPKG")
    WEB_DATA.mkdir(parents=True, exist_ok=True)
    (WEB_DATA / "safety_zones.geojson").write_text(
        json.dumps(safety_zones_geojson(zones)), encoding="utf-8"
    )
    print(f"CPTED safety zones: {len(zones)} polygons "
          f"(social={(zones['kind'] == 'social').sum()}, dogs={(zones['kind'] == 'dogs').sum()})")

    # 2. Reload network with CPTED zones active (and building shadows)
    net = load_network(DATA, p, buildings=buildings)
    soc_risk = int((net.social <= 7).sum())
    soc_grave = int((net.social <= 1).sum())
    dog_risk = int((net.dogs <= 7).sum())
    print(f"Network night safety: {soc_risk} risky edges ({soc_grave} grave-danger), {dog_risk} stray-dog edges")

    # 3. Strip any previous inclusive candidates so prep is idempotent
    aud_path = DATA / "audited_candidates.json"
    aud = json.loads(aud_path.read_text(encoding="utf-8"))
    base_cands = [c for c in aud["candidates"] if not c["id"].startswith(INCLUSIVE_PREFIXES)]

    # 4. Generate Safe Night Spines (L-xx), Wheelchair Barrier-Cut Kits (ADA-xx), EV Shuttles (EV-xx)
    night_cands = generate_night_spine_candidates(net, buildings, max_candidates=5)
    whl_report = find_wheelchair_bottlenecks(net, buildings, p, top_k=5)
    ada_cands = whl_report["candidates"]
    ev_cands = generate_ev_shuttle_candidates(net, buildings, base_cands, max_candidates=4)

    print("Safe Night Spines:", [(c["id"], c["length_m"], c["cost_egp"]) for c in night_cands])
    print("Wheelchair summary:", whl_report["summary"])
    print("ADA Micro-Kits:", [(c["id"], c["length_m"], c["cost_egp"], c["trapped_wheelchair"]) for c in ada_cands])
    print("EV Shuttle Loops:", [(c["id"], c["n_stops"], c["cost_egp"]) for c in ev_cands])

    aud["candidates"] = base_cands + night_cands + ada_cands + ev_cands
    aud_path.write_text(json.dumps(aud, indent=1, ensure_ascii=False), encoding="utf-8")

    # Save intermediate prep metadata for post stage
    (DATA / "inclusive_prep.json").write_text(json.dumps(dict(
        cpted_summary=dict(
            n_zones=len(zones),
            social_zones=int((zones["kind"] == "social").sum()),
            dog_zones=int((zones["kind"] == "dogs").sum()),
            risky_social_edges=soc_risk,
            grave_danger_edges=soc_grave,
            stray_dog_edges=dog_risk,
            method="Deterministic CPTED audit from GlobalBuildingAtlas 3D footprints (30 m eyes-on-street) + OSM active night frontages (60 m) & vacant parcels",
        ),
        wheelchair_bottlenecks=dict(
            summary=whl_report["summary"],
            bottlenecks=whl_report["bottlenecks"],
        ),
    ), indent=1), encoding="utf-8")
    print(f"prep finished in {time.perf_counter() - t0:.1f} s ({len(aud['candidates'])} total candidates)")


def post():
    t0 = time.perf_counter()
    p = Params(budget_tiers=REAL_TIERS, headline_budget=REAL_HEADLINE, scooter_willing=REAL_SCOOTER_WILLING)
    # same inputs as `03 --showcase`: modular sidewalk/shade sections and the bus stops
    import importlib.util
    spec = importlib.util.spec_from_file_location("run03", REPO / "scripts" / "03_run_optimization.py")
    run03 = importlib.util.module_from_spec(spec); spec.loader.exec_module(run03)
    res0 = json.loads((WEB_DATA / "wasl_results.json").read_text(encoding="utf-8"))
    net, buildings, candidates, _ = run03.load_inputs(DATA, p, bool(res0["meta"].get("modular")))
    cm = CostModel(net, p, candidates)
    assign = assign_buildings(net, buildings, p)
    opt = Optimizer(cm, assign, candidates, p)

    res = json.loads((WEB_DATA / "wasl_results.json").read_text(encoding="utf-8"))
    balanced_winners = {int(b["budget_egp"]): frozenset(b["wasl_selected"]) for b in res["budgets"]}

    # 1. Fairness-Constrained Policy Frontiers (ridership / balanced / equity_first)
    frontiers = compute_equity_frontiers(opt, balanced_winners)

    # 2. Midday Unbroken-Sun Thermal Audit (today vs. headline balanced vs. headline equity_first)
    hl_key = str(REAL_HEADLINE)
    hl_bal = frontiers["tiers"][hl_key]["balanced"]["selected"]
    hl_eq = frontiers["tiers"][hl_key]["equity_first"]["selected"]
    thermal = dict(
        threshold_m=200.0,
        baseline=thermal_exposure_audit(cm, assign, ()),
        balanced_headline=thermal_exposure_audit(cm, assign, hl_bal),
        equity_first_headline=thermal_exposure_audit(cm, assign, hl_eq),
    )

    # 3. Commuter grid for live Participatory Citizen Barrier Pin tool
    grid = export_commuter_grid(buildings, cell_m=120.0)

    # 4. Automated ADA Dashcam Scanner manifest (copies real Colab Depth Pro 2 / MoGe-2 PNGs)
    ada_scan = build_ada_scan_manifest(_colab_dir(), WEB_MEDIA / "ada")

    prep_meta = json.loads((DATA / "inclusive_prep.json").read_text(encoding="utf-8"))
    payload = dict(
        generated_at=res["meta"]["generated_at"],
        headline_budget_egp=REAL_HEADLINE,
        cpted_summary=prep_meta["cpted_summary"],
        wheelchair_bottlenecks=prep_meta["wheelchair_bottlenecks"],
        thermal_audit=thermal,
        equity_frontiers=frontiers,
        ada_scanner=ada_scan,
        commuter_grid=grid,
    )
    (WEB_DATA / "inclusion.json").write_text(json.dumps(payload, indent=1), encoding="utf-8")

    # Print crisp verification summary
    print("\n=== INCLUSION & EQUITY FRONTIER SUMMARY (5M HEADLINE) ===")
    hl = frontiers["tiers"][hl_key]
    for m in ("ridership", "balanced", "equity_first"):
        d = hl[m]
        print(f"  {m:13s}: +{d['unlocked_riders']:5.1f} riders | eq={d['equity_unlocked_riders']:5.1f} ({d['equity_share_pct']:4.1f}%) | "
              f"std08={d['access_15m_pct']['std_08']:4.1f}% fem19={d['access_15m_pct']['fem_19']:4.1f}% whl13={d['access_15m_pct']['whl_13']:4.1f}% | "
              f"picks={d['selected']}")
    print("Thermal (>200 m unbroken midday sun):", thermal)
    print(f"post finished in {time.perf_counter() - t0:.1f} s -> web/data/inclusion.json")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "prep"
    {"prep": prep, "post": post}[cmd]()
