"""Esri World Imagery mosaic around a point -> data/raw/sat/<name>.jpg + .json (bounds in WGS84).

usage: python scripts/sat_tiles.py LAT LON HALF_M ZOOM NAME
Imagery: Esri, Maxar, Earthstar Geographics (credit on screen). Used only for the candidate audit.
"""
import io, json, math, sys, time
from pathlib import Path
import requests
from PIL import Image

lat, lon, half, z, name = float(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
OUT = Path(__file__).resolve().parents[1] / "data" / "raw" / "sat"
OUT.mkdir(parents=True, exist_ok=True)


def tile_xy(la, lo, z):
    n = 2 ** z
    x = (lo + 180) / 360 * n
    y = (1 - math.asinh(math.tan(math.radians(la))) / math.pi) / 2 * n
    return x, y


dlat = half / 111_320
dlon = half / (111_320 * math.cos(math.radians(lat)))
x0, y0 = tile_xy(lat + dlat, lon - dlon, z)
x1, y1 = tile_xy(lat - dlat, lon + dlon, z)
tx0, ty0, tx1, ty1 = int(x0), int(y0), int(x1), int(y1)
W, H = (tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256
img = Image.new("RGB", (W, H))
s = requests.Session(); s.headers["User-Agent"] = "wasl-hackathon-audit/0.1"
for tx in range(tx0, tx1 + 1):
    for ty in range(ty0, ty1 + 1):
        url = f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{ty}/{tx}"
        for k in range(3):
            try:
                r = s.get(url, timeout=20); r.raise_for_status(); break
            except Exception:
                time.sleep(1)
        img.paste(Image.open(io.BytesIO(r.content)).convert("RGB"), ((tx - tx0) * 256, (ty - ty0) * 256))
# crop to the requested box
cx0, cy0, cx1, cy1 = (x0 - tx0) * 256, (y0 - ty0) * 256, (x1 - tx0) * 256, (y1 - ty0) * 256
img = img.crop((int(cx0), int(cy0), int(cx1), int(cy1)))
img.save(OUT / f"{name}.jpg", quality=88)
meta = dict(lat=lat, lon=lon, half_m=half, zoom=z, size=img.size,
            bounds=dict(north=lat + dlat, south=lat - dlat, west=lon - dlon, east=lon + dlon),
            source="Esri World Imagery (Esri, Maxar, Earthstar Geographics)")
(OUT / f"{name}.json").write_text(json.dumps(meta, indent=1))
print(name, img.size)
