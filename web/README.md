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

`web/media/` (gitignored, too big for git) holds the 3D street clip, `street_raised_ai_enhanced.mp4`: a 1280-wide
transcode of `colab/out4d/v3/F_v2/gs3/renders/raised_difix.mp4`. Without it the page says where to put it.
