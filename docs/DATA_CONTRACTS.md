# WASL | وصل — Inter-Module Data Contracts

These lightweight schemas let **Teammate 1**, **Teammate 2**, and **Teammate 3** build and test independently from Hour 1 without blocking each other.

---

## Contract A: Teammate 1 → Teammate 2 (`data/processed/`)

### 1. `buildings_3d.gpkg` (`EPSG:32636`)
Merged **GlobalBuildingAtlas** (`1.shp`/`2.shp`) + any manually digitized 2025/2026 buildings.
Required columns:
- `bldg_id` (`str`)
- `height_m` (`float`, measured GBA height or audited manual height)
- `height_var` (`float`, GBA height variance; `0.0` for manual)
- `area_m2` (`float`)
- `floors` (`int`)
- `est_commuters` (`int`)
- `source_layer` (`"GlobalBuildingAtlas"` | `"Manual_Audit"`)
- `geometry` (`Polygon`)

### 2. `ground_graph.graphml` (`EPSG:32636`)
Ground-level walkable/drivable OSM graph **excluding** `railway=monorail`, elevated viaducts (`bridge=yes`/`layer>0`), and `highway=construction`.
Required edge attributes:
- `length` (`float`, meters)
- `highway` (`str`)
- `lts` (`int`: `1`=footway/path, `2`=quiet residential/service, `3`=tertiary collector, `4`=primary/secondary/trunk arterial)
- `is_arterial` (`bool`)
- `is_stairs` (`bool`)
- `sidewalk_quality` (`"continuous"` | `"fragmented_ramps"` | `"arterial_exposed"` | `"stairs_blocked"`)

### 3. `existing_overpasses.gpkg` (`EPSG:32636`)
All existing pedestrian bridges / Monorail station concourses so Teammate 2 includes them as existing baseline links and never duplicates them.

### 4. `audited_candidates.json`
Human-verified candidate interventions audited against **Google Satellite + YouTube driving videos**:
```json
{
  "station": {
    "name": "Narges Monorail Station",
    "lat": 30.025453,
    "lon": 31.459884,
    "radius_m": 1550
  },
  "candidates": [
    {
      "id": "X-25",
      "category": "crossing",
      "subtype": "jaywalk_arterial",
      "title": "Perpendicular HAWK Refuge Crossing — East Narges",
      "cost_egp": 280000,
      "lat": 30.025503,
      "lon": 31.463562,
      "coords_wgs84": [[31.46356, 30.02593], [31.46356, 30.02507]],
      "audit_pass": true,
      "audit_evidence": "Verified on Google Satellite & 2025 South Teseen driving video: open curbs both sides, 290m from station bridge, no monorail pillar clash.",
      "civil_spec": "Perpendicular raised HAWK refuge crossing, 2.5m median island, 1:12 ADA ramps, 2m protected e-scooter crossing strip.",
      "target_funder": "NUCA / Monorail Authority + Adjacent Commercial Hub"
    }
  ]
}
```
Categories: `"crossing"` | `"shade"` | `"sidewalk"` | `"micromobility"`.
Sites with `"audit_pass": false` stay in the file with their rejection reason (`audit_evidence`) so we can transparently show judges what was audited and excluded!

---

## Contract B: Teammate 2 → Teammate 3 (`web/data/wasl_results.json`)

```json
{
  "meta": {
    "station_name": "Narges Monorail Station",
    "lat": 30.025453,
    "lon": 31.459884,
    "n_buildings": 6112,
    "total_commuters": 37881,
    "calibration_source": "Published TOD & HCM parameters (±25% sensitivity)"
  },
  "corridor_ranking": [
    { "id": "X-25", "audit_pass": true, "standalone_riders": 45, "bundle_rank": 1, "note": "Optimal feasible crossing" }
  ],
  "baseline": {
    "riders": 120,
    "access_15m_pct": { "std_08": 8.0, "std_13": 4.2, "fem_19": 3.5, "whl_13": 1.1 }
  },
  "budgets": [
    {
      "budget_egp": 750000,
      "wasl_selected": ["X-25", "S-01", "M-01"],
      "wasl_cost_egp": 690000,
      "wasl_unlocked_riders": 420,
      "naive_unlocked_riders": 135,
      "synergy_bonus_riders": 240,
      "vs_naive_pct": 211.1,
      "jaywalk_risk_cut_pct": 52.0,
      "cars_removed_day": 231,
      "co2_tons_year": 276.0,
      "payback_months": 2.4,
      "egp_per_rider": 1642,
      "access_15m_pct": { "std_08": 34.0, "std_13": 28.5, "fem_19": 25.0, "whl_13": 18.2 },
      "connector_routes_geojson": []
    }
  ],
  "synergy_trio": {
    "ids": ["X-25", "S-01", "M-01"],
    "subsets": {}
  },
  "robustness": {
    "perturbation": "±25% cost & demand",
    "core_retention_pct": 85.0
  }
}
```
