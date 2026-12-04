# Data

Nothing in `raw/` or `processed/` is committed. Each source is fetched by a script in `scripts/`.

| Source | Used for | Licence |
|---|---|---|
| OpenStreetMap (via OSMnx) | Pedestrian and road network | ODbL 1.0 — attribution required, share-alike on derived databases |
| GlobalBuildingAtlas | Building footprints and heights (shade) | CC BY-NC 4.0 — non-commercial only |
| WorldPop | Population density per grid cell | CC BY 4.0 |

GlobalBuildingAtlas is non-commercial. Any commercial deployment replaces it with a commercially licensed building-height source (e.g. Overture Maps buildings, where heights exist).
