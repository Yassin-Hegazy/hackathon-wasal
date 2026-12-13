# The WASL page

Static files, no build step, no outside library: `index.html`, `wasl.css`, `wasl.js` (page and story), `map.js` (the map,
drawn on a canvas from our own data), `line.js` (the whole line), and the 3D scene (`scene.html`, `scene.js`,
`station3d.js`, three.js in `vendor/`). It works without internet.

| File in `data/` | Made by |
|---|---|
| `wasl_results.json`, `catchment.json`, `streets.geojson`, `shadows_*.geojson` | `scripts/20_network_design.py publish` |
| `business_case.json` | `scripts/05_business_case.py` |
| `line.json`, `media/line_density.png` | `scripts/22_line_publish.py` |

The page computes no rider numbers. Everything it shows is read from these files.
