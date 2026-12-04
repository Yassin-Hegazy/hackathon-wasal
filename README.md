# WASL | وصل

Budget-constrained urban connectivity optimizer for Greater Cairo (Track 1: Urban Mobility).

WASL searches combinations of small physical interventions (crossings, shade, micro-mobility docks) around a single transit station and finds the bundle that unlocks the most transit access for a given EGP budget. The core claim: because barriers occur in series, joint bundle optimization outperforms ranking interventions independently under the same budget.

## Pipeline

| Stage | What it produces | Where |
|---|---|---|
| 1. Data | Pedestrian graph (OSM), building heights (GlobalBuildingAtlas), population (WorldPop) clipped to the catchment | `data/`, `scripts/` |
| 2. Graph | Walk network with edge costs: distance, sun exposure, crossing risk | `src/wasl/` |
| 3. Interventions | 12–18 candidate fixes, each with a cost and a graph edit | `src/wasl/` |
| 4. Demand | Mode-shift model: generalized access time → probability of choosing transit | `src/wasl/` |
| 5. Optimizer | Best bundle per budget tier; baselines (standalone ranking, marginal greedy); ±25% sensitivity | `src/wasl/`, `scripts/` |
| 6. Demo | Map with budget slider, before/after catchment | `web/` |

## Setup

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -e .
```

Raw and processed data are not committed. See `data/README.md` for sources and licences.

## Repository layout

```
data/        raw and processed data (git-ignored), sources documented in data/README.md
src/wasl/    Python package: graph, interventions, demand model, optimizer
scripts/     entry points: fetch data, build graph, run optimization, export for web
web/         interactive map (MapLibre GL / deck.gl)
docs/        pitch material, figures, method notes
```
