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
- `est_commuters` (`int`): estimated residents × **commuter share `0.33`**
- `source_layer` (`"GlobalBuildingAtlas"` | `"Manual_Audit"`)
- `compound_id` (`str`, or null if the building is not in a walled compound): its commuters can only leave through the gate nodes with the same `compound_id`. A compound with no gate in the graph can't reach the station.
- `geometry` (`Polygon`)

### 2. `ground_graph.graphml` (`EPSG:32636`)
Ground-level walkable/drivable OSM graph **excluding** `railway=monorail`, elevated viaducts (`bridge=yes`/`layer>0`), and `highway=construction`.
**Private compound roads are removed, except at verified gates** (see `is_gate`).
Attributes may be saved as strings (OSMnx default); the loader converts them.

Required node attributes:
- `x`, `y` (`float`, EPSG:32636 meters)
- `is_gate` (`bool`): a verified compound gate, the only way in or out of a compound
- `compound_id` (`str`, on gate nodes only): which compound the gate opens; matches `buildings_3d.gpkg`. If no node carries it, every building falls back to its nearest node (with a warning).

Required edge attributes:
- `length` (`float`, meters)
- `highway` (`str`)
- `lts` (`int`: `1`=footway/path, `2`=quiet residential/service, `3`=tertiary collector, `4`=primary/secondary/trunk arterial)
- `is_arterial` (`bool`)
- `is_stairs` (`bool`)
- `sidewalk_quality` (`"continuous"` | `"fragmented_ramps"` | `"arterial_exposed"` | `"stairs_blocked"`)
- `is_crossing` (`bool`): this edge is a link across a road, not along it
- `crossing_type` (`"jaywalk"` | `"footbridge"` | `"signalized"`, empty string if not a crossing). Tag a `jaywalk` link wherever people really run across an arterial today, **even under an existing footbridge**: parallel links between the same two nodes are all kept, and each persona's routing picks its own cheapest one.
- `crossing_width_m` (`float`, curb to curb; `0.0` if not a crossing)

Optional edge attributes:
- `geometry` (WKT `LineString`): the street's real shape; a straight line between the nodes is used if missing
- `sigma_08`, `sigma_13`, `sigma_19` (`float` 0–1): shaded share of the edge at each hour. Not needed: `shadows.py` computes them from `buildings_3d.gpkg` heights when the network loads (after streets are split, so each half gets its own value) and **replaces** any values given here. They are only used with `--no-shadows`, which otherwise means `0` everywhere.

### 3. `existing_overpasses.gpkg` (`EPSG:32636`)
All existing pedestrian bridges / Monorail station concourses so Teammate 2 includes them as existing baseline links and never duplicates them.
Put them **here only, not in the graph**: the loader adds each one as a `footbridge` crossing edge between the points where its two ends meet the street (see *Snapping* below). A footbridge with an end more than `15 m` from any street is left out and reported, never linked to a far-off node.
Columns: `overpass_id` (`str`), `kind` (`str`), `is_stairs` (`bool`; stairs block wheelchairs), `geometry` (`LineString`, one end on each side).

### 3b. `safety_zones.gpkg` (`EPSG:32636`)
Places that make a street feel unsafe. Every edge starts at a score of `10` per kind; each zone it touches subtracts its `deduction` once (floor `0`).
Columns:
- `kind` (`"social"` | `"dogs"`)
- `deduction` (`int` 1–10)
- `reason` (`str`)
- `verified` (`bool`): only verified zones count by default
- `evidence` (`str`)
- `geometry` (`Polygon`)

Score bands: `8–10` safe, `5–7` risk, `2–4` danger, `0–1` grave danger. Social grave danger blocks the `evening_female` persona at `19:30`.

**Lighting is not part of the model.** No lighting layer is needed.

### 4. `audited_candidates.json`
Human-verified candidate interventions audited against **Google Satellite + YouTube driving videos**:
```json
{
  "station": {
    "name": "Narges Monorail Station",
    "lat": 30.025453,
    "lon": 31.459884,
    "radius_m": 1550,
    "entrances": [[31.459884, 30.025253], [31.459884, 30.025653]]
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
`station.entrances` (optional, `[[lon, lat], ...]`): every street-level way into the station, e.g. the stairs on **each side** of the arterial. Each is snapped to the nearest street within `15 m` (see *Snapping*), and every route may end at any of them, so a home across the road reaches the station without crossing. If the list is missing, routes end at the single graph node nearest `lat`/`lon` (with a warning): give the entrances whenever the station spans a road.

Categories: `"crossing"` | `"shade"` | `"sidewalk"` | `"micromobility"` | `"gate"`.

Candidate geometry (all coordinates `[lon, lat]`, WGS84):
- `crossing`: `coords_wgs84` is the curb-to-curb line, one point on each curb. Each end must be within `15 m` of a street.
- `shade` / `sidewalk`: `coords_wgs84` is a line along the improved street. Street edges with most of their length within `15 m` of it are upgraded.
- `micromobility`: `lat`/`lon` is the dock (within `15 m` of a street). `coords_wgs84` is the protected connector line the dock comes with: its two ends must each be within `15 m` of a street, and it becomes one new **scooter-only** link (LTS 2, length = the line's length). Existing streets are never upgraded, so it may run along an arterial.
- `gate`: a new opening in a walled compound's wall. `lat`/`lon` is the opening (within `15 m` of the street outside), plus `compound_id` (`str`, matching `buildings_3d.gpkg`). When built, that compound's buildings get one more way out: the straight line to the opening x `1.2`, then the street node just outside it. `coords_wgs84` is not needed.

**Snapping.** Every point above (crossing ends, docks, connector ends, footbridge ends, station entrances) goes to the nearest street edge within `15 m`, not the nearest node: real OSM nodes are often 30–90 m apart. If that spot is more than `1 m` from a node, the loader splits the street there (both halves keep every attribute; lengths in proportion). Crossing links are never split. Buildings still join the network at the nearest node of the graph file itself, so the no-fix baseline doesn't depend on the candidates.

Only candidates with `"audit_pass": true` are ever used by the engine.
**`cost_egp`:** an approved candidate (`audit_pass: true`) needs a finite number `> 0`
(a numeric string like `"280000"` is accepted). One with a missing, `null`, zero,
negative, `NaN` or non-numeric cost is excluded like a snap failure (out of WASL and
naive, listed in Contract B's `snap_failures`), and a real-data run stops on it unless
`--allow-data-gaps` is passed. A rejected candidate's `cost_egp` may be `null` or
missing: it is never read.
Sites with `"audit_pass": false` stay in the file with their rejection reason (`audit_evidence`) so we can transparently show judges what was audited and excluded!

---

## Contract B: Teammate 2 → Teammate 3 (`web/data/wasl_results.json`)

Written by `python scripts/03_run_optimization.py` from the real data in `data/processed`.
`--synthetic` runs the test city and writes `web/data/wasl_results_synthetic.json` instead
(same shape), so only a real-data run writes `wasl_results.json`. Until the first real run,
the committed `wasl_results.json` is synthetic output (`meta.synthetic: true`).
`python scripts/04_export_charts.py` reads this file alone (`--in`) and writes the video
figures (PNG + SVG) and `HEADLINE.md`, the Gate 2 numbers sheet, to `docs/figures/` (`--out`).
Rounding: riders, J, cars, CO2, minutes and percentages to 1 decimal; EGP to whole numbers;
`jaywalks_per_trip` and Jaccard to 3 decimals. A value that can't be computed (e.g. EGP per
rider when nobody is unlocked) is `null`, never `NaN` or `Infinity`. Budget tiers are keyed
as strings (`"750000"`) inside `robustness` and `gamma_sensitivity`.

Top-level blocks:
- `meta`: station, `n_buildings`, `total_commuters`, `mock` (`false` for real output),
  `synthetic`, `generated_at` (UTC), `search_path` (`"exhaustive"` | `"local_search"`),
  `n_feasible`, `n_evaluated`, `runtime_s`, `headline_budget_egp` (the tier the headline
  numbers come from, 750000).
- `assumptions`: every assumed number, `{name: {"value", "source"}}`. A dict-valued
  parameter is listed key by key (`"share.captive"`, `"metrics.fare_egp_per_trip"`).
  `known_limitations.value` is a list of sentences: what the robustness checks and the
  parameters don't cover (show them next to the results).
- `candidates`: `audited_candidates.json`'s candidates, passed through unchanged
  (rejected ones included, with their `audit_evidence`), except that an approved
  candidate's valid `cost_egp` is written as a whole number (`"280000"` becomes
  `280000`). Any other `cost_egp` (a rejected site's `null`, or a bad value that got
  an approved one excluded) is passed through as given, or stays missing.
- `snap_failures`: `[{"id", "category", "reason"}]`, every candidate, footbridge or
  entrance the engine couldn't use: approved candidates with a missing or invalid
  `cost_egp` (reason `"missing/invalid cost_egp: <value>"`, e.g. `null`, `0`, `"abc"`,
  `missing`) or that snapped to nothing or only partly (both kinds left out of WASL and
  naive; a crossing among them shows in `corridor_ranking` as `"excluded: <reason>"`),
  footbridges (`category` `"footbridge"`) and station entrances (`"station_entrance"`).
  Empty when the data is clean.
- `shadows`: building shade used for this run. `computed` (`false` with `--no-shadows`:
  every street unshaded), `date` (`shadow_date`, a hot July day), `timezone`
  (`"Africa/Cairo"`, UTC+3 in summer), and per time (`"08:00"`, `"13:30"`, `"19:30"`) the
  sun's `elevation_deg` and `azimuth_deg` (clockwise from north; `null` without shadows)
  and `mean_street_sigma` (mean shaded share of non-crossing edges, 3 decimals). Shadows
  point away from the sun, length height / tan(elevation) capped at 300 m; shade is
  measured on a strip along each street whose half-width depends on its `highway` type
  (`shade_halfwidth_m` in `assumptions`). Only buildings cast shade (trees and the
  monorail viaduct are not modeled). Sun below the horizon: every street counts as shaded.
- `data_gaps`: one sentence per problem: the snap failures above plus missing compound
  data. A real-data run stops on any gap unless `--allow-data-gaps` is passed, so in a
  real-data file a non-empty list means someone chose to run anyway.
- `corridor_ranking`: one row per crossing candidate: `id`, `audit_pass`, `cost_egp`
  (`null` for a rejected or excluded site), `standalone_riders`, `standalone_J`, `swap_J` (the headline bundle with this crossing
  swapped in), `bundle_rank`, `note` ("best of N audited sites", "over budget", or the
  audit evidence for rejected sites).
- `baseline`: no fixes: `riders`, `access_15m_pct`, `jaywalk_exposure`, `jaywalks_per_trip`.
- `budgets`: one object per tier, smallest first:
  - WASL pick: `wasl_selected`, `wasl_cost_egp`, `wasl_unlocked_riders`,
    `wasl_unlocked_by_persona`, `wasl_scooter_riders`, `wasl_objective`
    (`unlocked`, `equity`, `safety`, `J`);
  - naive pick: `naive_selected`, `naive_cost_egp`, `naive_unlocked_riders`,
    `naive_unlocked_by_persona`, `naive_objective`;
  - `synergy_bonus_riders`, `vs_naive_pct` (`null` if naive unlocks nobody),
    `jaywalk_risk_cut_pct` (can be negative), `jaywalks_per_trip`, `access_15m_pct`
    (`std_08`, `std_13`, `fem_19`, `whl_13`);
  - WASL metrics flat (`cars_removed_day`, `co2_tons_year`, `payback_months`,
    `egp_per_rider`), and both sides in full in `wasl_metrics` and
    `naive_metrics` (adding `capital_egp`, `annual_expenses_egp`, `car_trips_avoided_day` and
    `monthly_fare_revenue_egp`). Discounted operator payback uses a 10% real rate and
    annual net cash flows. Null indicates no recovery within ten years or no riders.
    Unrecovered payback percentiles are also null. The service reservation is removed
    from capital and expensed annually from year one.
  - `metric_ranges`: for `wasl` and `naive`, the 5th-95th percentile `{"p5", "p95"}` of
    `cars_removed_day`, `co2_tons_year`, `payback_months` and `egp_per_rider` over 1,000
    seeded draws. Each draw moves fare, car shift share, car trip km, gCO2/km and every
    selected fix's `cost_egp`, each x U(0.75, 1.25) on its own; a bundle's cost is its
    fixes' drawn costs summed. Riders stay fixed (no routing). Cars and CO2 move with the
    car inputs, `payback_months` with fare and cost, `egp_per_rider` with cost only. A fix
    in both picks gets the same draw. A band is `null` where its point value is `null`;
  - `connector_routes_geojson`: GeoJSON `Feature`s, `LineString` in `[lon, lat]`, from each
    active dock to the station; properties `from`, `via` (first new crossing used, or
    `null`), `to`, `mode` (`"e-scooter"` | `"walk"`), `minutes`, `id`, `via_scooter`.
- `pareto_knee`: where extra money stops paying off: `budget_egp` (the knee tier),
  `marginal_before` and `marginal_after` (extra WASL riders per extra 100k EGP on the step
  into the knee tier and the step out of it). For each step between consecutive tiers the
  marginal is extra riders per 100k EGP; the knee is the last tier before the marginal
  falls below `knee_fraction` (0.25, in `assumptions`) of the steepest step (only steps
  after the steepest count). Computed from the rounded `budgets` above. `null` when the
  curve has no knee: one tier, a flat curve, or returns that never fall that far.
- `synergy_trio`: `ids` (3 fixes of the headline bundle), `subsets` keyed `"none"`,
  `"X-01"`, `"X-01+SH-01"`, ... in `ids` order (the keys depend on the trio: build them
  from `ids`), `sum_of_standalones`, `joint`, `synergy`.
- `robustness`: `core_retention_pct` (demand exact retention at the 750k tier), `n_draws`
  (demand draws), and per tier `demand_retention` (re-routed, costs fixed: exact %,
  mean Jaccard, `wasl_ge_naive_pct`, `mean_riders_lost`, `p95_riders_lost`, `worst_riders_lost`).
  Each `worlds` row records the fixed plan's gain and best evaluated gain at each budget.
  `reoptimized` identifies runs with a fresh search per scenario. Also included are and `cost_retention` (costs only, no routing:
  exact %, mean Jaccard). `metric_ranges` describes the draws behind each tier's
  `metric_ranges`: `n_draws`, `percentiles`, `drawn` (the four inputs and `cost_egp`),
  `perturbation`.
- `gamma_sensitivity`: `zero` and `double`: the winner per tier with other objective
  weights, and whether it `changed`.

### Map layers (also written by `03_run_optimization.py`, WGS84, 6 decimals)

- `web/data/streets.geojson` (Teammate 3's map; `streets_synthetic.geojson` with
  `--synthetic`, same rule as the JSON): one `LineString` `Feature` per network edge
  (split halves and footbridges included), properties `edge` (index), `highway`,
  `sigma_08`, `sigma_13`, `sigma_19` (shaded share 0–1, 3 decimals; all `0` with
  `--no-shadows`), `lts`, `social_band` and `dog_band` (`"safe"` 8–10, `"risk"` 5–7,
  `"danger"` 2–4, `"grave_danger"` 0–1, from the verified safety zones), `crossing_type`
  (`""` for a street).
- `data/processed/shadows_0800.geojson`, `shadows_1330.geojson`, `shadows_1930.geojson`
  (Teammate 1's QGIS and Teammate 3's shadow sweep): one `Polygon` `Feature` per building
  shadow (the footprint included), property `time`. Real-data runs only (`--shadows-dir`
  to write them elsewhere, or for `--synthetic`); none with `--no-shadows`; an empty
  collection if the sun is down.

Example (synthetic city, trimmed: `"..."` marks cut lists):
```json
{
  "meta": {
    "mock": false,
    "mock_note": "Real engine output (not a mock).",
    "synthetic": true,
    "generated_at": "2026-12-04T17:52:37+00:00",
    "search_path": "exhaustive",
    "n_feasible": 64,
    "n_evaluated": 64,
    "runtime_s": 76.2,
    "headline_budget_egp": 750000,
    "station_name": "Narges Monorail Station",
    "lat": 30.025453,
    "lon": 31.459884,
    "n_buildings": 30,
    "total_commuters": 1596,
    "calibration_source": "Published TOD & HCM parameters (+-25% sensitivity); every assumed number is listed under assumptions"
  },
  "assumptions": {
    "gamma_eq": {
      "value": 1.0,
      "source": "ASSUMED objective weight on wheelchair + evening_female riders (see gamma_sensitivity)"
    },
    "metrics.car_shift_share": {
      "value": 0.55,
      "source": "Team TOD parameter table, assumption (conservative New Cairo car/ride-hailing shift)"
    },
    "...": "one entry per assumed number"
  },
  "snap_failures": [],
  "data_gaps": [],
  "shadows": {
    "computed": true,
    "date": "2026-07-15",
    "timezone": "Africa/Cairo",
    "times": {
      "08:00": {
        "elevation_deg": 23.1,
        "azimuth_deg": 77.6,
        "mean_street_sigma": 0.078
      },
      "13:30": {
        "elevation_deg": 79.1,
        "azimuth_deg": 219.9,
        "mean_street_sigma": 0.001
      },
      "19:30": {
        "elevation_deg": 4.7,
        "azimuth_deg": 292.2,
        "mean_street_sigma": 0.448
      }
    }
  },
  "candidates": [
    {
      "id": "X-01",
      "category": "crossing",
      "subtype": "jaywalk_arterial",
      "title": "HAWK Refuge Crossing - Station Axis",
      "cost_egp": 280000,
      "lat": 30.0261747,
      "lon": 31.4598728,
      "coords_wgs84": [
        [
          31.4598812,
          30.0256334
        ],
        [
          31.4598728,
          30.0261747
        ]
      ],
      "audit_pass": true,
      "audit_evidence": "SYNTHETIC: open curbs both sides.",
      "civil_spec": "Perpendicular raised HAWK refuge crossing, 2.5m median island, 1:12 ADA ramps, 2m protected e-scooter crossing strip.",
      "target_funder": "NUCA / Monorail Authority"
    },
    "..."
  ],
  "corridor_ranking": [
    {
      "id": "X-01",
      "audit_pass": true,
      "cost_egp": 280000,
      "standalone_riders": 204.2,
      "standalone_J": 280.5,
      "swap_J": 339.5,
      "bundle_rank": 1,
      "note": "best of 3 audited sites"
    },
    {
      "id": "X-05",
      "cost_egp": null,
      "audit_pass": false,
      "standalone_riders": null,
      "standalone_J": null,
      "swap_J": null,
      "bundle_rank": null,
      "note": "SYNTHETIC: rejected, 50 m from existing footbridge FB-01 (<110 m)."
    },
    "..."
  ],
  "baseline": {
    "riders": 224.5,
    "access_15m_pct": {
      "std_08": 40.5,
      "std_13": 33.8,
      "fem_19": 23.3,
      "whl_13": 0.0
    },
    "jaywalk_exposure": 101.7,
    "jaywalks_per_trip": 0.703
  },
  "budgets": [
    {
      "budget_egp": 750000,
      "wasl_selected": [
        "X-01",
        "SH-01",
        "M-01"
      ],
      "wasl_cost_egp": 610000,
      "wasl_unlocked_riders": 259.0,
      "wasl_unlocked_by_persona": {
        "captive": 32.1,
        "choice": 197.2,
        "wheelchair": 11.0,
        "evening_female": 18.7
      },
      "wasl_scooter_riders": 54.6,
      "wasl_objective": {
        "unlocked": 259.0,
        "equity": 29.6,
        "safety": 101.7,
        "J": 339.5
      },
      "naive_selected": [
        "X-01",
        "X-02",
        "SH-01"
      ],
      "naive_cost_egp": 740000,
      "naive_unlocked_riders": 216.3,
      "naive_unlocked_by_persona": {
        "captive": 15.1,
        "choice": 171.6,
        "wheelchair": 11.0,
        "evening_female": 18.7
      },
      "naive_objective": {
        "unlocked": 216.3,
        "equity": 29.6,
        "safety": 101.7,
        "J": 296.8
      },
      "synergy_bonus_riders": 51.7,
      "vs_naive_pct": 19.7,
      "jaywalk_risk_cut_pct": 100.0,
      "jaywalks_per_trip": 0.0,
      "access_15m_pct": {
        "std_08": 86.5,
        "std_13": 86.5,
        "fem_19": 72.9,
        "whl_13": 18.0
      },
      "cars_removed_day": 108.5,
      "co2_tons_year": 191.8,
      "payback_months": 6.1,
      "egp_per_rider": 2355,
      "wasl_metrics": {
        "cars_removed_day": 108.5,
        "car_trips_avoided_day": 216.9,
        "co2_tons_year": 191.8,
        "monthly_fare_revenue_egp": 113949,
        "payback_months": 6.1,
        "egp_per_rider": 2355
      },
      "naive_metrics": {
        "cars_removed_day": 94.4,
        "car_trips_avoided_day": 188.8,
        "co2_tons_year": 166.9,
        "monthly_fare_revenue_egp": 95167,
        "payback_months": 9.0,
        "egp_per_rider": 3421
      },
      "metric_ranges": {
        "wasl": {
          "cars_removed_day": {"p5": 83.3, "p95": 133.0},
          "co2_tons_year": {"p5": 119.7, "p95": 275.7},
          "payback_months": {"p5": 4.7, "p95": 8.2},
          "egp_per_rider": {"p5": 2000, "p95": 2682}
        },
        "naive": {
          "cars_removed_day": {"p5": 72.5, "p95": 115.7},
          "co2_tons_year": {"p5": 104.1, "p95": 239.9},
          "payback_months": {"p5": 6.9, "p95": 12.1},
          "egp_per_rider": {"p5": 2941, "p95": 3888}
        }
      },
      "connector_routes_geojson": [
        {
          "type": "Feature",
          "geometry": {
            "type": "LineString",
            "coordinates": [
              [
                31.4597445,
                30.0344743
              ],
              [
                31.4598143,
                30.0299637
              ],
              "..."
            ]
          },
          "properties": {
            "from": "M-01",
            "via": "X-01",
            "to": "station",
            "mode": "e-scooter",
            "minutes": 6.2,
            "id": "M-01",
            "via_scooter": true
          }
        }
      ]
    },
    "... one object per budget tier, smallest first"
  ],
  "pareto_knee": {
    "budget_egp": 300000,
    "marginal_before": 136.1,
    "marginal_after": 21.3
  },
  "synergy_trio": {
    "ids": [
      "X-01",
      "SH-01",
      "M-01"
    ],
    "subsets": {
      "none": 0.0,
      "M-01": 0.0,
      "SH-01": 3.0,
      "SH-01+M-01": 3.0,
      "X-01": 204.2,
      "X-01+M-01": 246.8,
      "X-01+SH-01": 216.3,
      "X-01+SH-01+M-01": 259.0
    },
    "sum_of_standalones": 207.2,
    "joint": 259.0,
    "synergy": 51.7
  },
  "robustness": {
    "perturbation": "demand: every Params magnitude +-25%, re-routed, costs fixed; cost: each cost_egp x U(0.75, 1.25), demand fixed",
    "n_draws": 50,
    "core_retention_pct": 100.0,
    "demand_retention": {
      "perturbation": "every Params magnitude +-25%, costs fixed (re-routed)",
      "n_draws": 50,
      "seed": 0,
      "shortlist_size": 49,
      "tiers": {
        "750000": {
          "exact_retention_pct": 100.0,
          "mean_jaccard": 1.0,
          "wasl_ge_naive_pct": 100.0
        },
        "...": "every tier"
      }
    },
    "cost_retention": {
      "perturbation": "each cost_egp x U(0.75, 1.25), demand fixed (no routing)",
      "n_draws": 1000,
      "seed": 0,
      "pool_size": 64,
      "tiers": {
        "750000": {
          "exact_retention_pct": 89.3,
          "mean_jaccard": 0.973
        },
        "...": "every tier"
      }
    },
    "metric_ranges": {
      "n_draws": 1000,
      "percentiles": [5, 95],
      "drawn": ["fare_egp_per_trip", "car_shift_share", "car_trip_km_one_way", "car_gco2_per_km", "cost_egp"],
      "perturbation": "fare, car shift share, car trip km, gCO2/km and each selected fix's cost_egp, each x U(0.75, 1.25) on its own; a bundle's cost is its fixes' drawn costs summed; riders fixed, no routing"
    }
  },
  "gamma_sensitivity": {
    "zero": {
      "gamma_eq": 0.0,
      "gamma_safe": 0.0,
      "tiers": {
        "750000": {
          "winner": [
            "X-01",
            "SH-01",
            "M-01"
          ],
          "changed": false
        },
        "...": "every tier"
      }
    },
    "double": {
      "gamma_eq": 2.0,
      "gamma_safe": 1.0,
      "tiers": {
        "750000": {
          "winner": [
            "X-01",
            "SH-01",
            "M-01"
          ],
          "changed": false
        },
        "...": "every tier"
      }
    }
  }
}
```
