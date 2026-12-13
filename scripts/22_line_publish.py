"""Publish the whole-line scan for the page: web/data/line.json and a picture of where people live.

    python scripts/22_line_publish.py      # after scripts/21_line_scan.py design <station> ... for each station
"""
import json, math, sys, xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pyogrio
from PIL import Image
from pyproj import Transformer

REPO = Path(__file__).resolve().parents[1]
RAW, LINE, WEB = REPO / "data" / "raw" / "line", REPO / "data" / "processed" / "line", REPO / "web" / "data"
GBA = REPO / "data" / "raw" / "gba" / "extracted" / "MAPS CAIRO 3D" / "Cairo Layers" / "1.shp"
UTM = Transformer.from_crs(4326, 32636, always_xy=True)
ORIGIN = np.array(json.loads((REPO / "web" / "media" / "scene" / "scene.json").read_text())["origin_utm36n"])
BUDGET = 5_000_000


def loc(lon, lat):
    return (np.array(UTM.transform(lon, lat)) - ORIGIN).round(1).tolist()


def tracks():
    """The two monorail tracks, stitched from every station's OpenStreetMap extract."""
    seen, out = set(), []
    for f in [*RAW.glob("*.osm"), REPO / "data" / "raw" / "narges.osm"]:
        root = ET.parse(f).getroot()
        pts = {n.get("id"): (float(n.get("lon")), float(n.get("lat"))) for n in root.iter("node")}
        for w in root.iter("way"):
            t = {x.get("k"): x.get("v") for x in w.findall("tag")}
            if t.get("railway") != "monorail" or w.get("id") in seen or t.get("service"):
                continue
            seen.add(w.get("id"))
            line = [loc(*pts[n.get("ref")]) for n in w.findall("nd") if n.get("ref") in pts]
            if len(line) > 1:
                out.append(line)
    return out


def density(x0, y0, x1, y1, cell=20.0):
    back, to = Transformer.from_crs(32636, 3857, always_xy=True), Transformer.from_crs(3857, 32636, always_xy=True)
    a, b = back.transform(*(ORIGIN + [x0, y0])), back.transform(*(ORIGIN + [x1, y1]))
    g = pyogrio.read_dataframe(GBA, bbox=(a[0], a[1], b[0], b[1]), columns=["height"])
    c = g.geometry.centroid
    x, y = to.transform(c.x.to_numpy(), c.y.to_numpy())
    area = g.geometry.area.to_numpy() * math.cos(math.radians(30.03)) ** 2
    people = np.clip(np.round(g["height"] / 3.3), 1, 20) * area * 0.8 / 40 * 0.33
    w, h = int((x1 - x0) / cell), int((y1 - y0) / cell)
    ix, iy = ((x - ORIGIN[0] - x0) / cell).astype(int), ((y1 - (y - ORIGIN[1])) / cell).astype(int)
    ok = (ix >= 0) & (iy >= 0) & (ix < w) & (iy < h) & (g["height"] >= 2.5) & (area >= 30)
    grid = np.zeros((h, w))
    np.add.at(grid, (iy[ok], ix[ok]), people[ok])
    k = np.clip(np.log1p(grid) / math.log1p(np.percentile(grid[grid > 0], 98)), 0, 1)
    rgba = np.zeros((h, w, 4), np.uint8)
    rgba[..., :3] = (np.array([217, 205, 184]) * (1 - k[..., None]) + np.array([146, 126, 96]) * k[..., None]).astype(np.uint8)
    rgba[..., 3] = (np.where(grid > 0, 90 + 150 * k, 0)).astype(np.uint8)
    Image.fromarray(rgba).save(REPO / "web" / "media" / "line_density.png", optimize=True)
    return dict(src="media/line_density.png", x0=x0, y0=y0, x1=x0 + w * cell, y1=y1)


def split(rows, total):
    """The best way to share one budget between the stations, from each station's designed plans (exact, by DP)."""
    step = 500_000
    best = {0: (0.0, ())}
    for r in rows:
        new = dict(best)
        for spent, (gain, picks) in best.items():
            for budget, riders in r["curve"]:
                s = spent + budget // step
                if s * step <= total and gain + riders > new.get(s, (-1,))[0]:
                    new[s] = (gain + riders, picks + ((r["slug"], budget, riders),))
        best = new
    gain, picks = max(best.values(), key=lambda q: q[0])
    return dict(budget_egp=total, riders=round(gain), picks=[dict(slug=a, budget_egp=b, riders=c) for a, b, c in picks])


def main():
    rows = []
    for f in sorted(LINE.glob("*/plans.json")):
        d = json.loads(f.read_text())
        plan = next((p for p in d["plans"] if p["budget_egp"] == BUDGET), None)
        if plan is None and "--any" in sys.argv:                 # a dry run before every station is finished
            plan = d["plans"][-1]
        if plan is None:
            print("no EGP 5M plan yet:", d["slug"])
            continue
        x, y = loc(d["lon"], d["lat"])
        st = json.loads((f.parent / "station.json").read_text(encoding="utf-8"))
        shuttles = [c for c in plan["candidates"] if c["category"] == "shuttle"]
        rows.append(dict(slug=d["slug"], name=d["name"], x=x, y=y, commuters=d["commuters"], base=d["base_riders"], riders=plan["riders"],
                         cost_egp=plan["cost_egp"], docks=plan["docks"], vans=plan["vans"], assumed=bool(st.get("entrances_assumed")),
                         access0=round(d["access"]["std_08"], 1), access1=round(plan["access"]["std_08"], 1),
                         curve=[[p["budget_egp"], p["riders"]] for p in d["plans"]],
                         paths=[[loc(*q) for q in c["service"]["path"]] for c in shuttles],
                         dockPts=[loc(c["lon"], c["lat"]) for c in plan["candidates"] if c["category"] == "micromobility"]))
    rows.sort(key=lambda r: -r["riders"])
    scanned = [(r["x"], r["y"]) for r in rows]
    others = {}
    for e in json.loads((RAW / "all_stations.json").read_text(encoding="utf-8"))["elements"]:
        if e.get("tags", {}).get("monorail") == "yes" and "lat" in e and e["lat"] < 30.1:
            x, y = loc(e["lon"], e["lat"])
            if min(math.dist((x, y), s) for s in scanned) > 250:
                others[(round(x / 300), round(y / 300))] = dict(x=x, y=y)
    xs, ys = [p[0] for p in scanned], [p[1] for p in scanned]
    box = (min(xs) - 4500, min(ys) - 4500, max(xs) + 4500, max(ys) + 4500)
    splits = [split(rows, b) for b in (5_000_000, 10_000_000, 20_000_000)]
    out = dict(splits=splits, budget_egp=BUDGET, stations=rows, others=list(others.values()), track=tracks(), density=density(*box))
    (WEB / "line.json").write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    for q in splits:
        print(f"EGP {q['budget_egp'] / 1e6:g}M for the line: +{q['riders']}", [(x["slug"], x["budget_egp"] / 1e6) for x in q["picks"]])
    for r in rows:
        print(f"{r['name']:26s} +{r['riders']:6.0f} on {r['base']:6.0f}  {r['commuters']:6d} commuters  {r['vans']} vans {r['docks']} docks  EGP {r['cost_egp']:,}")


if __name__ == "__main__":
    main()
