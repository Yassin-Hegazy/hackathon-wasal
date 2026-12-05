# WASL showcase (`web/`)

A static page: no build step, no framework. Leaflet comes from unpkg.

```
python -m http.server 8765 -d web      # then open http://localhost:8765
```

It reads three files from `web/data/`:

| File | Made by | What the page shows |
|---|---|---|
| `wasl_results.json` (Contract B) | `scripts/03_run_optimization.py` | budget tiers, WASL vs one-at-a-time picks, synergy, robustness, routes, assumptions |
| `streets.geojson` | same run | street colour by shade at 08:00 / 13:30 / 19:30 or scooter stress (LTS) |
| `business_case.json` | `scripts/05_business_case.py` | bottom-up cost, payback, benefit per pound, sensitivity |

When `meta.synthetic` is true, a yellow banner says so. Rerun both scripts after the real-data run and reload.

The packaged media include the 3D assets under `web/media/scene/` and the two public-footage-based video clips under `web/media/`.

The packaged Narges demo also reads `wasl_hub.json`, the three `shadows_*.geojson` layers and `catchment.json`. With the processed Narges inputs available, rebuild the same export set before recording.

```
python scripts/03_run_optimization.py --showcase --draws 12
python scripts/05_business_case.py
python scripts/08_transit_scenario.py --showcase
python scripts/04_export_charts.py
```

The selection and map layers follow the same budget in both views. The Monorail + bus tab uses a one-to-one demand assumption, with the bus share evenly split between directions. Financial estimates use the monorail scenario. Teal reach uses the choice rider's modeled trip to the monorail in the selected time slot.
