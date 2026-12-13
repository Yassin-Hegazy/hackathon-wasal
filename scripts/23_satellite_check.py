"""Satellite crops of every designed shuttle stop and loop, for a desk check (Esri World Imagery, credit on screen).

    python scripts/23_satellite_check.py data/processed/designs/full_5.json
-> data/raw/sat/design_sheet.jpg (one tile per stop, 60 m across each way) and design_loops.jpg (the driven loops)
"""
import json, math, subprocess, sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parents[1]
SAT = REPO / "data" / "raw" / "sat"


def project(meta, size):
    b = meta["bounds"]
    merc = lambda la: math.asinh(math.tan(math.radians(la)))
    return lambda lon, lat: ((lon - b["west"]) / (b["east"] - b["west"]) * size[0],
                             (merc(b["north"]) - merc(lat)) / (merc(b["north"]) - merc(b["south"])) * size[1])


def crop(lat, lon, half, zoom, name):
    subprocess.run([sys.executable, str(REPO / "scripts" / "sat_tiles.py"), str(lat), str(lon), str(half), str(zoom), name],
                   check=True, capture_output=True)
    return Image.open(SAT / f"{name}.jpg").convert("RGB"), json.loads((SAT / f"{name}.json").read_text())


def main():
    plan = json.loads(Path(sys.argv[1]).read_text())
    lines = [c for c in plan["candidates"] if c["category"] == "shuttle"]
    font = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 22)
    tiles = []
    for k, c in enumerate(lines):
        for i, (lon, lat) in enumerate(c["hub_coords_wgs84"], 1):
            im, meta = crop(lat, lon, 60, 19, f"stop_{'ABCDEFG'[k]}{i}")
            im = im.resize((520, 520))
            to, d = project(meta, im.size), ImageDraw.Draw(im)
            for q in lines:
                d.line([to(*p) for p in q["service"]["path"]], fill=(0, 220, 235), width=4)
            x, y = to(lon, lat)
            d.ellipse([x - 11, y - 11, x + 11, y + 11], outline=(255, 60, 40), width=5)
            d.rectangle([0, 0, 74, 34], fill=(20, 32, 43))
            d.text((10, 2), f"{'ABCDEFG'[k]}{i}", font=font, fill=(255, 255, 255))
            tiles.append(im)
    cols = 4
    sheet = Image.new("RGB", (cols * 524, math.ceil(len(tiles) / cols) * 524), "white")
    for n, im in enumerate(tiles):
        sheet.paste(im, ((n % cols) * 524, (n // cols) * 524))
    sheet.save(SAT / "design_sheet.jpg", quality=88)
    pts = [p for c in lines for p in c["service"]["path"]]
    lat, lon = (min(p[1] for p in pts) + max(p[1] for p in pts)) / 2, (min(p[0] for p in pts) + max(p[0] for p in pts)) / 2
    half = max((max(p[1] for p in pts) - min(p[1] for p in pts)) * 111320, (max(p[0] for p in pts) - min(p[0] for p in pts)) * 96400) / 2 + 80
    im, meta = crop(lat, lon, half, 17, "design_loops")
    to, d = project(meta, im.size), ImageDraw.Draw(im)
    for k, c in enumerate(lines):
        line = [to(*p) for p in c["service"]["path"]]
        d.line(line, fill="white", width=7); d.line(line, fill=[(0, 200, 215), (255, 150, 40), (150, 120, 255)][k % 3], width=4)
        for i, (a, b) in enumerate(zip(line, line[1:])):           # arrows every few segments
            if i % 6 == 3 and math.dist(a, b) > 8:
                t = math.atan2(b[1] - a[1], b[0] - a[0]); m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                d.polygon([(m[0] + 11 * math.cos(t), m[1] + 11 * math.sin(t)), (m[0] + 8 * math.cos(t + 2.5), m[1] + 8 * math.sin(t + 2.5)),
                           (m[0] + 8 * math.cos(t - 2.5), m[1] + 8 * math.sin(t - 2.5))], fill="white")
        for i, p in enumerate(c["hub_coords_wgs84"], 1):
            x, y = to(*p); d.ellipse([x - 9, y - 9, x + 9, y + 9], fill=(255, 60, 40), outline="white", width=3)
            d.text((x + 12, y - 14), f"{'ABCDEFG'[k]}{i}", font=font, fill="white", stroke_width=3, stroke_fill=(20, 32, 43))
    im.save(SAT / "design_loops.jpg", quality=90)
    print(len(tiles), "stops checked", im.size)


if __name__ == "__main__":
    main()
