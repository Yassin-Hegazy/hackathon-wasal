# Data Sources, Ground-Truth Rules & Licensing

Nothing in `data/raw/` or `data/processed/` is committed to git. Each dataset is clipped locally to the **1.55–1.8 km Narges Monorail Station catchment (`30.025453, 31.459884`)** in **`EPSG:32636` (WGS 84 / UTM Zone 36N)**.

| Source | Used For | Licence |
|---|---|---|
| **GlobalBuildingAtlas** (`1.shp`, `2.shp` from GIW26 Drive) | Complete 3D building footprints & measured heights (shadow casting & floor-weighted demand) | **CC BY-NC 4.0** — non-commercial hackathon use only |
| **Manual QGIS Digitizing** (`manual_buildings.geojson`) | Newly constructed 2025/2026 Narges buildings missing from satellite releases | Team-authored |
| **OpenStreetMap** (`api.openstreetmap.org` / OSMnx) | Ground-level road & pedestrian graph (`LTS 1–4`), separated from Monorail viaduct & existing pedestrian bridges | **ODbL 1.0** — attribution required |
| **WorldPop** (100m) | Population calibration benchmark | **CC BY 4.0** |
| **Google Satellite & Credited YouTube Driving Tours** | Physical ground-truth verification of crossings, pillars, compound walls, & street-level Colab depth/heightmap analysis | Credited visual audit only |
| **Published TOD / HCM / LTS Literature** | Transit walk-decay, pedestrian speed, hot-arid thermal impedance, & traffic stress calibration (tested under `±25%` sensitivity) | Standard public literature |

## Strict Data Cleaning Rules
1. **Never route ground pedestrians on `railway=monorail`, `bridge=yes`/`layer>0` viaducts, or `highway=construction`.**
2. **Always extract existing pedestrian overpasses separately** so WASL never recommends a duplicate crossing within `110m` of an existing station bridge.
3. **Commercial Licensing Note:** GlobalBuildingAtlas is `CC BY-NC 4.0` (non-commercial). Any commercial B2B deployment of WASL replaces GlobalBuildingAtlas with **Overture Maps** or commercially licensed 3D building DSMs.
