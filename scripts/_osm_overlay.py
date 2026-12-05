"""Debug/audit: draw OSM ways (by highway type) on a satellite crop from sat_tiles.py.
usage: python scripts/_osm_overlay.py NAME [extra.geojson ...]"""
import json, math, sys, xml.etree.ElementTree as ET
from pathlib import Path
from PIL import Image, ImageDraw
R = Path(__file__).resolve().parents[1]
name = sys.argv[1]
meta = json.loads((R / "data/raw/sat" / f"{name}.json").read_text())
img = Image.open(R / "data/raw/sat" / f"{name}.jpg").convert("RGB")
z = meta["zoom"]; b = meta["bounds"]
def txy(la, lo):
    n = 2 ** z
    return (lo + 180) / 360 * n * 256, (1 - math.asinh(math.tan(math.radians(la))) / math.pi) / 2 * n * 256
ox, oy = txy(b["north"], b["west"])
px = lambda la, lo: (txy(la, lo)[0] - ox, txy(la, lo)[1] - oy)
root = ET.parse(R / "data/raw/narges.osm").getroot()
nd = {n.get("id"): (float(n.get("lat")), float(n.get("lon"))) for n in root.iter("node")}
COL = {"primary": (255, 60, 60), "trunk": (255, 60, 60), "primary_link": (255, 120, 120), "secondary": (255, 150, 0),
       "tertiary": (255, 220, 0), "residential": (80, 200, 255), "service": (150, 150, 255), "footway": (0, 255, 120),
       "steps": (255, 0, 255), "pedestrian": (0, 255, 120), "path": (0, 255, 120)}
d = ImageDraw.Draw(img)
for w in root.iter("way"):
    t = {x.get("k"): x.get("v") for x in w.findall("tag")}
    pts = [px(*nd[x.get("ref")]) for x in w.findall("nd") if x.get("ref") in nd]
    if len(pts) < 2: continue
    if "railway" in t:
        d.line(pts, fill=(255, 255, 255), width=2); continue
    h = t.get("highway")
    if not h: continue
    c = COL.get(h, (200, 200, 200))
    wdt = 4 if t.get("bridge") or t.get("layer", "0") not in ("0", "") else 2
    if t.get("access") == "private": c = (120, 60, 60)
    if t.get("footway") == "crossing": c = (255, 255, 255)
    d.line(pts, fill=c, width=wdt)
for n in root.iter("node"):
    t = {x.get("k"): x.get("v") for x in n.findall("tag")}
    if t.get("barrier") in ("gate", "lift_gate"):
        x, y = px(float(n.get("lat")), float(n.get("lon"))); d.ellipse([x - 4, y - 4, x + 4, y + 4], outline=(255, 0, 255), width=2)
    if t.get("entrance") or t.get("railway") in ("station", "stop") or t.get("public_transport") == "station":
        x, y = px(float(n.get("lat")), float(n.get("lon"))); d.rectangle([x - 5, y - 5, x + 5, y + 5], outline=(255, 255, 0), width=2)
for f in sys.argv[2:]:
    for ft in json.loads(Path(f).read_text())["features"]:
        g = ft["geometry"]; cs = g["coordinates"] if g["type"] == "LineString" else [g["coordinates"]]
        p = [px(c[1], c[0]) for c in cs]
        if len(p) > 1: d.line(p, fill=(0, 255, 255), width=4)
        else: x, y = p[0]; d.ellipse([x - 6, y - 6, x + 6, y + 6], outline=(0, 255, 255), width=3)
        lab = ft["properties"].get("id")
        if lab: d.text((p[0][0] + 6, p[0][1] - 12), str(lab), fill=(255, 255, 255))
img.save(R / "data/raw/sat" / f"{name}_osm.jpg", quality=85)
print("ok")
