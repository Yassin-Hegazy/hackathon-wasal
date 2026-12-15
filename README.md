# WASL | وصل

**Getting people to the monorail Cairo already built.**
Team 36, 3rd place, GIW26 Geospatial Innovation Hackathon (Track 1: urban mobility in Greater Cairo).

WASL takes one station and one budget and designs the first-mile network around it: where shuttle loops run and stop,
how many vans they need, where scooter docks and protected lanes go. It counts every seat and every cost, then tests the
plan in 50 worlds where its assumptions are wrong. The worked example is **Narges station**, South 90th Street, New Cairo.

## See it

Play the [76-second walkthrough](web/media/WASL_gala.mp4) or use the
[timed presentation notes](docs/GALA_SHOW.md). The film is silent for live narration.

```
Start WASL demo.bat          # Windows, double-click
python -m http.server 8765 -d web      # anywhere, then open http://localhost:8765
```

No internet is needed. Keys: `S` starts the story, `→` `←` move through it, `Esc` leaves it. Outside the story `←` `→`
change the budget, `T` shows today, `H` the sun and shade, `O` the loops from our first plan, `V` the 3D view, `L` the
whole line. In the 3D view `C` plays a 40-second flight.

## What to read

| File | What is in it |
|---|---|
| [docs/GALA.md](docs/GALA.md) | The current numbers, what they mean, and the hard questions |
| [Morning queues](docs/SHUTTLE_REPLAY.md) | How spacing vans and protecting later stops affects long waits |
| [Dock field review](docs/DOCK_PILOT.md) | An alternative within EGP 5M and a [map for QGIS](docs/dock_pilot.geojson) |
| [docs/DESIGN_RULES.md](docs/DESIGN_RULES.md) | Rules written before the search ran, and the two corrections made after |
| [docs/WFEO.md](docs/WFEO.md) | The audit that found the first plan's shuttles had no seats and no timetable |
| [tools/station3d/NOTES.md](tools/station3d/NOTES.md) | How the 3D station was fitted to video frames, its errors and its guesses |
| [data/README.md](data/README.md) | Data sources and licences |

Everything dated before 14 December describes the submitted version and is kept as a record.

## How it works

1. **Map** (`scripts/01`, `19`): building heights from GlobalBuildingAtlas, streets and one-way rules from OpenStreetMap,
   building shade at 08:00, 13:30 and 19:30.
2. **Walk** (`src/wasl/graph.py`, `demand.py`): the trip to the station as a commuter, in the midday heat, as a woman after
   dark and in a wheelchair. A response curve turns minutes into riders.
3. **Design** (`src/wasl/design.py`, `scripts/20`): a fast model that gives the same answer as the full engine searches
   loops, stops, fleets, docks and lanes together.
4. **Check** (`scripts/20 publish`, `23`): 50 test worlds, a comparison with the best plan from the first site list, and
   satellite crops of every stop.
5. **Scale** (`scripts/21`, `22`): the same design at 12 of the line's 22 stations.

## Run it again

```
python scripts/01_clip_gba_and_osm.py && python scripts/19_join_entrances.py
python scripts/20_network_design.py old
python scripts/20_network_design.py designs 1 2 3 5 7.5 10
python scripts/20_network_design.py publish && python scripts/05_business_case.py
python -m pytest -q
```

The source map files are not in the repository (see `data/README.md`).

## Limits

Riders are modelled, not counted: nobody has published ridership for this station. Stops, loops and docks are desk designs
checked on satellite images, not on site. Prices are planning estimates. Buildings: GlobalBuildingAtlas, CC BY-NC 4.0.
Streets: © OpenStreetMap contributors, ODbL.
